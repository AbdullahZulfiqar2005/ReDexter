#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
sdk=/content/sdk
p="${TRIAL_PLATFORM:-$sdk/android-11/android.jar}"
b="${TRIAL_TOOLS:-$sdk/android-15}"
mkdir -p classes dex
javac --release 11 -cp "$p" -d classes Observer.java
"$b/d8" --lib "$p" --min-api 27 --output dex classes/org/redexter/observer/*.class
"$b/aapt" package -f -M AndroidManifest.xml -I "$p" -F unsigned.apk
(cd dex && "$b/aapt" add ../unsigned.apk classes.dex)
"$b/zipalign" -f 4 unsigned.apk aligned.apk
export TRIAL_PASS
TRIAL_PASS=$(openssl rand -hex 20)
keytool -genkeypair -keystore observer.p12 -alias observer -keyalg RSA -storepass:env TRIAL_PASS -dname CN=Observer -validity 2
"$b/apksigner" sign --ks observer.p12 --ks-pass env:TRIAL_PASS --out observer.apk aligned.apk
"$b/apksigner" verify observer.apk
