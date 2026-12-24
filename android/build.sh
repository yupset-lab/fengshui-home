#!/usr/bin/env bash
# Build the Android APK without Gradle (aapt2 + javac + d8 + apksigner).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
# Toolchain lookup:
#   JAVA_HOME                -> JDK 17 (JDK 21 triggers an internal d8 8.2 bug)
#   ANDROID_HOME / ANDROID_SDK_ROOT -> Android SDK (platform 34 + build-tools 34.0.0)
#   FENGSHUI_TC              -> optional fallback dir containing jdk17/ and android-sdk/
TC="${FENGSHUI_TC:-$HOME/.local/share/fengshui-toolchain}"
export JAVA_HOME="${JAVA_HOME:-$TC/jdk17}"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$TC/android-sdk}}"
BT="$SDK/build-tools/${BUILD_TOOLS_VERSION:-34.0.0}"
PLATFORM="$SDK/platforms/android-${PLATFORM_VERSION:-34}/android.jar"
if [ ! -x "$JAVA_HOME/bin/javac" ]; then
  echo "ERROR: JDK 17 not found. Set JAVA_HOME to a JDK 17 installation." >&2; exit 1
fi
if [ ! -f "$PLATFORM" ] || [ ! -x "$BT/aapt2" ]; then
  echo "ERROR: Android SDK 34 not found under $SDK. Set ANDROID_HOME or install platforms;android-34 and build-tools;34.0.0." >&2; exit 1
fi
export PATH="$JAVA_HOME/bin:$PATH"
VERSION_NAME="0.2.0"
OUT="$HERE/build"

rm -rf "$OUT"
mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex"

python3 "$HERE/tools/make_icon.py" >/dev/null

echo "[1/5] aapt2 compile + link resources"
"$BT/aapt2" compile --dir "$HERE/res" -o "$OUT/res.zip"
"$BT/aapt2" link -o "$OUT/base.apk" -I "$PLATFORM" \
  --manifest "$HERE/AndroidManifest.xml" -R "$OUT/res.zip" \
  --java "$OUT/gen" --auto-add-overlay \
  --min-sdk-version 26 --target-sdk-version 31 \
  --version-code 2 --version-name "$VERSION_NAME"

echo "[2/5] javac"
find "$HERE/src" "$OUT/gen" -name '*.java' > "$OUT/sources.txt"
javac --release 11 -encoding UTF-8 -classpath "$PLATFORM" -d "$OUT/classes" @"$OUT/sources.txt"

echo "[3/5] d8 dex"
find "$OUT/classes" -name '*.class' > "$OUT/classes.txt"
"$BT/d8" --lib "$PLATFORM" --min-api 26 --release --output "$OUT/dex" @"$OUT/classes.txt"

echo "[4/5] package + zipalign"
cp "$OUT/base.apk" "$OUT/unaligned.apk"
(cd "$OUT/dex" && zip -q -j "$OUT/unaligned.apk" classes.dex)
"$BT/zipalign" -f -p 4 "$OUT/unaligned.apk" "$OUT/aligned.apk"

echo "[5/5] sign"
KS="$HERE/keystore/debug.jks"
if [ ! -f "$KS" ]; then
  mkdir -p "$HERE/keystore"
  keytool -genkeypair -keystore "$KS" -alias fengshui -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass android -keypass android -dname "CN=Fengshui, OU=Dev, O=Fengshui, L=Home, ST=Home, C=CN" >/dev/null 2>&1
fi
APK="$OUT/paikan-v$VERSION_NAME.apk"
"$BT/apksigner" sign --ks "$KS" --ks-key-alias fengshui --ks-pass pass:android --key-pass pass:android \
  --out "$APK" "$OUT/aligned.apk"
"$BT/apksigner" verify "$APK"
echo "OK: $APK ($(du -h "$APK" | cut -f1))"
