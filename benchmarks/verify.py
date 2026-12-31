"""Recheck a downloaded River Ferry artifact without Android tools."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from .device import CONFIG, compare, screen


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def files(root):
    return {p.relative_to(root): p.read_bytes() for p in root.rglob("*.smali")}


def verify_replay(root, builds):
    downloaded = {name: h for h, name in (line.split() for line in
                  (root / "downloaded.txt").read_text().splitlines())}
    baseline = files(root / "original")
    require(bool(baseline), "missing replay files")
    for arm in ("original", "smali", "noop", "ticket", "negative"):
        require(downloaded[arm + ".dex"] == builds[arm]["dex_sha256"], arm + " replay input")
        expected = dict(baseline)
        if arm in ("ticket", "negative"):
            patch = builds[arm]["edit"]
            path = Path(patch["file"]).relative_to("smali")
            a, b = patch["start"], patch["end"]
            require(expected[path][a:b] == patch["before"].encode(), "wrong old token")
            expected[path] = expected[path][:a] + patch["after"].encode() + expected[path][b:]
        require(files(root / arm) == expected, arm + " disassembly drift")
    runs = {name: h for h, name in (line.split() for line in
            (root / "replays.txt").read_text().splitlines())}
    require(set(runs) == {f"workers-{w}-{i}.dex" for w in (1, 4) for i in range(1, 7)},
            "incomplete replay")
    require({builds[arm]["dex_sha256"] for arm in ("smali", "noop")} <= set(runs.values()),
            "replay did not reproduce both DEX variants")
    return {"disassembly_matches": True, "same_input_assemblies": runs,
            "distinct_hashes": len(set(runs.values()))}


def verify(root, replay=None):
    builds = json.loads((root / "build.json").read_bytes())
    devices = json.loads((root / "device.json").read_bytes())
    arms = ["original", "package", "smali", "noop", *CONFIG["edits"], "negative"]
    require(set(arms) == set(builds) == set(devices), "missing or extra arms")
    payload = None
    for arm in arms:
        info, device = builds[arm], devices[arm]
        if info["status"] == "blocked":
            require(arm in CONFIG["edits"] and info["stage"] == "edit"
                    and info["import"] == "passed" and info["error"]
                    and device == {"stage": "not_run"}
                    and not (root / (arm + ".apk")).exists(), arm + " invalid block")
            continue
        require(info["status"] == "passed" and info["stage"] == "built", arm + " incomplete")
        stages = ["package", "sign"]
        if arm not in ("original", "package"):
            stages += ["decode", "assembly"]
            if arm != "smali":
                stages += ["import", "export"]
                require(info["token_edits"] == int(arm != "noop"), arm + " edit count")
                if arm != "noop":
                    edit = info["edit"]
                    case = CONFIG["negative"] if arm == "negative" else CONFIG["edits"][arm]
                    require(int(edit["before"], 0) == case["from"]
                            and int(edit["after"], 0) == case["to"], arm + " wrong literal")
        require(all(info.get(s) == "passed" for s in stages), arm + " stage failure")
        apk = root / (arm + ".apk")
        require(sha256(apk.read_bytes()).hexdigest() == info["apk_sha256"], arm + " APK drift")
        with ZipFile(apk) as z:
            require(len(z.namelist()) == len(set(z.namelist())), "duplicate APK entry")
            hashes = {n: sha256(z.read(n)).hexdigest() for n in z.namelist()
                      if not n.startswith("META-INF/")}
        require(hashes.pop("classes.dex") == info["dex_sha256"], arm + " DEX drift")
        if payload is None:
            payload = hashes
        require({"AndroidManifest.xml", "resources.arsc"} <= set(hashes)
                and hashes == payload == info["payload"], arm + " payload drift")
        require(device.get("stage") == "behavior"
                and all(device.get(k) == "passed" for k in ("install", "launch", "restart")),
                arm + " incomplete device run")
        observed = [screen((root / f"{arm}-{i}.xml").read_text())[0]
                    for i in range(len(CONFIG["actions"]))]
        require(device["observed"] == observed, arm + " inconsistent UI record")
        verdict = compare(arm, observed)
        require(verdict["passed"] and all(device.get(k) == v for k, v in verdict.items()),
                arm + " behavior mismatch")
    require(builds["package"]["dex_sha256"] == builds["original"]["dex_sha256"],
            "packaging changed DEX")
    identical = builds["smali"]["dex_sha256"] == builds["noop"]["dex_sha256"]
    require(identical or replay is not None, "DEX mismatch requires separate disassembly replay")
    details = verify_replay(replay, builds) if replay is not None else None
    return {"direct_vs_noop_dex_identical": identical, "replay": details,
            "compiler": CONFIG["compiler"], "build": builds, "device": devices,
            "requested_edits": len(CONFIG["edits"]),
            "successful_edits": sum(bool(devices[a].get("passed")) for a in CONFIG["edits"]),
            "blocked_edits": [a for a in CONFIG["edits"] if builds[a]["status"] == "blocked"],
            "negative_rejected": not devices["negative"]["matches_target"]}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("artifact", type=Path)
    cli.add_argument("--run", type=int, required=True)
    cli.add_argument("--replay", type=Path)
    args = cli.parse_args()
    print(json.dumps(dict(run=args.run, **verify(args.artifact, args.replay)), indent=2))
