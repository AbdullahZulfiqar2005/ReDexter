"""Provision an isolated Android 11 test image on an authorized Colab CPU VM."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import subprocess as sp
import urllib.request
import xml.etree.ElementTree as ET

SDK = Path("/content/sdk")
HOME = Path("/content/avds")
BASE = "https://dl.google.com/android/repository/"
IMAGE = "system-images/android-30/default/x86_64"
SERIAL = "emulator-5580"


def install(key):
    sub = "sys-img/android/" if key.startswith("system-images") else ""
    xml = sub + ("sys-img2-3.xml" if sub else "repository2-3.xml")
    root = ET.parse(urllib.request.urlopen(BASE + xml, timeout=60))
    for package in root.findall("remotePackage"):
        if package.get("path") != key or package.find("channelRef").get("ref") != "channel-0":
            continue
        for a in package.findall("archives/archive"):
            if a.findtext("host-os", "linux") != "linux":
                continue
            name = a.findtext("complete/url")
            path = SDK / Path(name).name
            print("Downloading", name, flush=True)
            sp.run(["curl", "-fsSL", "--retry", "3", "-o", path, BASE + sub + name], check=True)
            checksum = a.find("complete/checksum")
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, checksum.get("type", "sha1")).hexdigest()
            if actual != checksum.text or path.stat().st_size != int(a.findtext("complete/size")):
                raise ValueError(name)
            dest = (SDK / IMAGE).parent if sub else SDK
            dest.mkdir(parents=True, exist_ok=True)
            sp.run(["unzip", "-qo", path, "-d", dest], check=True)
            return
    raise ValueError(key)


def boot():
    import google.colab
    if Path("/content/drive/MyDrive").exists():
        raise RuntimeError("Use a fresh private VM")
    SDK.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(install, ["emulator", "platform-tools", IMAGE.replace("/", ";"),
                                "platforms;android-30", "build-tools;35.0.0"]))
    avd = HOME / "trial.avd"
    avd.mkdir(parents=True)
    (HOME / "trial.ini").write_text(f"path={avd}\ntarget=android-30\n")
    (avd / "config.ini").write_text(f"""AvdId=trial
avd.ini.displayname=trial
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=2
hw.ramSize=1536
hw.lcd.width=540
hw.lcd.height=960
hw.lcd.density=240
hw.keyboard=yes
hw.gpu.enabled=yes
hw.gpu.mode=swiftshader
hw.audioInput=no
hw.audioOutput=no
disk.dataPartition.size=2048M
image.sysdir.1={IMAGE}/
tag.id=default
tag.display=Default
""")
    os.environ.update(ANDROID_HOME=str(SDK), ANDROID_AVD_HOME=str(HOME))
    sp.run([SDK / "platform-tools/adb", "start-server"], check=True)
    cmd = [SDK / "emulator/emulator", "-avd", "trial", "-no-window", "-no-audio",
           "-no-boot-anim", "-no-snapshot", "-gpu", "swiftshader", "-port", "5580",
           "-camera-back", "none", "-camera-front", "none", "-wipe-data"]
    if not os.access("/dev/kvm", os.R_OK | os.W_OK):
        os.environ["ANDROID_I_WANT_MY_TCG"] = "yes"
        cmd.extend(["-accel", "off"])
    os.execv(cmd[0], cmd)


if __name__ == "__main__":
    boot()
