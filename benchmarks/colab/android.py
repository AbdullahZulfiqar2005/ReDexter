"""Small, logged wrappers for a disposable Colab worker."""
import os
import secrets
import shutil
import subprocess
import zipfile

from .inputs import Blocked, digest, inspect_zip, partition, repack


def bootstrap():
    packages = ["openjdk-17-jdk-headless", "libsmali-java", "aapt", "zipalign", "apksigner"]
    env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
    for args in (["update"], ["install", "-y", *packages]):
        subprocess.run(["apt-get", "-qq", *args], stdin=subprocess.DEVNULL, check=True,
                       timeout=600, env=env)


class Android:
    def __init__(self, root):
        self.root = root
        self.key = root / "demo.p12"
        self.password = secrets.token_hex(24)
        self.log = root / "tools.log"

    def run(self, *args, timeout=360, key=False):
        cmd = list(map(str, args))
        env = os.environ.copy()
        if key:
            env["TRIAL_PASS"] = self.password
        with self.log.open("a") as log:
            print("$", *cmd, file=log, flush=True)
            result = subprocess.run(cmd, text=True, errors="replace", env=env, timeout=timeout,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT)
            log.write(result.stdout)
        if result.returncode:
            raise RuntimeError(f"{cmd[0]} exited {result.returncode}: {result.stdout[-450:]}")
        return result.stdout.strip()

    def prepare(self):
        for command in ("java", "keytool", "aapt", "zipalign", "apksigner"):
            if not shutil.which(command):
                raise Blocked(f"missing {command}")
        self.run("keytool", "-genkeypair", "-keystore", self.key, "-storepass:env", "TRIAL_PASS",
                 "-keypass:env", "TRIAL_PASS", "-alias", "test", "-keyalg", "RSA", "-keysize",
                 "2048", "-validity", "7", "-dname", "CN=Temporary Test", key=True)
        return {name: self.run(*cmd)[:240] for name, cmd in {
            "java": ["java", "-version"], "aapt": ["aapt", "version"],
            "apksigner": ["apksigner", "version"],
            "smali": ["java", "-cp", "/usr/share/java/*", "org.jf.smali.Main", "--version"],
            "packages": ["dpkg-query", "-W", "libsmali-java", "zipalign", "apksigner"]}.items()}

    def inspect(self, apk, app):
        if not apk.is_file() or apk.is_symlink() or digest(apk) != app["sha256"]:
            raise Blocked("input missing, linked or SHA-256 mismatch")
        dex, payload = inspect_zip(apk)
        badging = self.run("aapt", "dump", "badging", apk)
        line = next((s for s in badging.splitlines() if s.startswith("package:")), "")
        if f"name='{app['package']}'" not in line or " split=" in line:
            raise Blocked("package mismatch or split APK")
        self.run("apksigner", "verify", apk)
        return {"dex": dex, "payload": payload, "badging": [
            s for s in badging.splitlines() if s.startswith(("package:", "sdkVersion:",
                "targetSdkVersion:", "native-code:", "launchable-activity:"))]}

    def smali(self, action, src, out):
        tool = "baksmali" if action == "disassemble" else "smali"
        self.run("java", "-Xmx3g", "-cp", "/usr/share/java/*", f"org.jf.{tool}.Main",
                 action, "--api", "28", "--jobs", "1", src, "-o", out, timeout=900)

    def decode(self, apk, meta, folder):
        folder.mkdir()
        with zipfile.ZipFile(apk) as archive:
            for name in meta["dex"]:
                dex = folder.parent / name
                with archive.open(name) as stream, dex.open("xb") as dst:
                    shutil.copyfileobj(stream, dst)
                target = folder / partition(name)
                self.smali("disassemble", dex, target)
                if not any(target.rglob("*.smali")):
                    raise Blocked(f"empty partition {name}")

    def assemble(self, source, meta, work):
        paths = {}
        for name in meta["dex"]:
            dest = work / name
            self.smali("assemble", source / partition(name), dest)
            paths[name] = dest
        return paths

    def package(self, apk, meta, paths, work, stage, *, compresslevel=None):
        unsigned, aligned, final = (work / file for file in ("unsigned.apk", "aligned.apk", "test.apk"))
        repack(apk, paths, unsigned, compresslevel=compresslevel)
        self.run("zipalign", "-p", "4", unsigned, aligned)
        stage("sign")
        self.run("apksigner", "sign", "--ks", self.key, "--ks-pass", "env:TRIAL_PASS",
                 "--out", final, aligned, key=True)
        self.run("apksigner", "verify", final)
        stage("payload")
        dex, payload = inspect_zip(final)
        expected = {n: digest(p) for n, p in paths.items()} if paths else meta["dex"]
        if dex != expected or payload != meta["payload"]:
            raise ValueError("DEX, resource or manifest bytes changed during packaging")
        unsigned.unlink()
        aligned.unlink()
        return final, {"apk_sha256": digest(final), "dex": dex}
