#!/usr/bin/env bash
# Only run on the hosted Linux worker. Never install SDK components locally.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
sdk="$ANDROID_HOME"
export PATH="$sdk/cmdline-tools/latest/bin:$sdk/build-tools/35.0.0:$sdk/platform-tools:$sdk/emulator:$PATH"
sudo apt-get update -qq
sudo apt-get install -y libsmali-java
if [[ ! -f "$sdk/platforms/android-35/android.jar" || ! -f "$sdk/build-tools/35.0.0/aapt" ]]; then
  sdkmanager "platforms;android-35" "build-tools;35.0.0"
fi
work="$RUNNER_TEMP/trip"
mkdir -p "$work" evidence
export KEY_PASS
KEY_PASS=$(openssl rand -hex 20)
keytool -genkeypair -keystore "$work/key.p12" -storepass:env KEY_PASS -keypass:env KEY_PASS \
  -alias test -keyalg RSA -keysize 2048 -validity 7 -dname "CN=Disposable Demo"
build() {
  local name="$1" src="$2" base="$work/$1"
  mkdir -p "$base"
  java -cp '/usr/share/java/*' org.jf.smali.Main assemble --api 28 "$src/smali" -o "$base/classes.dex"
  aapt package -f -M fixtures/FieldTrip/AndroidManifest.xml -I "$sdk/platforms/android-35/android.jar" \
    -A fixtures/FieldTrip/assets -F "$base/unsigned.apk"
  (cd "$base" && zip -q unsigned.apk classes.dex)
  zipalign -f 4 "$base/unsigned.apk" "$base/aligned.apk"
  apksigner sign --ks "$work/key.p12" --ks-pass env:KEY_PASS --out "evidence/$name.apk" "$base/aligned.apk"
  apksigner verify --verbose "evidence/$name.apk" > "evidence/$name.signature.txt"
  unzip -p "evidence/$name.apk" classes.dex > "$base/recovered.dex"
  cmp "$base/classes.dex" "$base/recovered.dex"
  unzip -p "evidence/$name.apk" assets/note.txt | cmp - fixtures/FieldTrip/assets/note.txt
  java -cp '/usr/share/java/*' org.jf.baksmali.Main disassemble --api 28 --use-locals "$base/recovered.dex" -o "$base/smali"
}
build original fixtures/FieldTrip
mkdir "$work/input"
cp -r "$work/original/smali" "$work/input/"
python3 -m scripts.field_trip "$work/input" "$work/trial"
cp "$work/trial/"{plan.json,evidence.json,changes.diff} evidence/
for arm in control edited; do
  build "$arm" "$work/trial/$arm"
  diff -ru "$work/trial/$arm/smali" "$work/$arm/smali"
  cp -r "$work/$arm/smali" "evidence/$arm"
done
cmp "$work/original/classes.dex" "$work/control/classes.dex"
sha256sum evidence/*.apk "$work"/*/classes.dex | tee evidence/checksums.txt
echo 'All three APKs signed and verified. Both disassemblies match expected text.' >> "$GITHUB_STEP_SUMMARY"
