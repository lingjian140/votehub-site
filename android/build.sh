#!/usr/bin/env bash
# AndLua 工程 -> APK（不走 Gradle，直接用 SDK 命令行，省得跟 JDK 版本打架）
set -e

SDK=${ANDROID_SDK_ROOT:-/opt/android-sdk}
BT=$SDK/build-tools/34.0.0
PLATFORM=$SDK/platforms/android-34/android.jar
ROOT=$(cd "$(dirname "$0")" && pwd)
SRC=$(realpath "${1:-"$ROOT/../src"}")
OUT=$(realpath -m "${2:-"$ROOT/../dist"}")
WORK=$(mktemp -d)

echo "[1/6] 混淆加密 Lua 源码"
rm -rf "$WORK/assets"
python3 "$ROOT/../pack/protect.py" "$SRC" "$WORK/lua" --entry main --package com.andlua.pro
mkdir -p "$WORK/assets"
cp "$ROOT/assets/boot.lua" "$WORK/assets/"
cp "$WORK/lua/main.lua" "$WORK/assets/main.lua"
cp "$WORK/lua/assets/"*.dat "$WORK/assets/"

echo "[2/6] 编译 Java"
if [ ! -f "$ROOT/libs/luaj-jse.jar" ]; then
    echo "  下载 LuaJ..."
    mkdir -p "$ROOT/libs"
    curl -sL -o "$ROOT/libs/luaj-jse.jar" \
        https://repo1.maven.org/maven2/org/luaj/luaj-jse/3.0.1/luaj-jse-3.0.1.jar
fi
mkdir -p "$WORK/classes"
javac -source 8 -target 8 -nowarn \
    -encoding UTF-8 \
    -bootclasspath "$PLATFORM" \
    -classpath "$ROOT/libs/luaj-jse.jar" \
    -d "$WORK/classes" \
    $(find "$ROOT/src" -name '*.java') 2>&1 | grep -v "bootstrap class path" || true

echo "[3/6] d8 转 dex"
"$BT/d8" --lib "$PLATFORM" --min-api 21 --release \
    --output "$WORK" \
    $(find "$WORK/classes" -name '*.class') \
    "$ROOT/libs/luaj-jse.jar"

echo "[4/6] aapt2 链接资源"
"$BT/aapt2" link \
    -o "$WORK/base.apk" \
    -I "$PLATFORM" \
    --manifest "$ROOT/AndroidManifest.xml" \
    -A "$WORK/assets" \
    --min-sdk-version 21 --target-sdk-version 34

echo "[5/6] 塞 dex"
cd "$WORK"
cp base.apk aligned.apk
zip -q -j aligned.apk classes.dex

echo "[6/6] 对齐 + 签名"
"$BT/zipalign" -f 4 aligned.apk aligned2.apk
KS="$ROOT/debug.keystore"
if [ ! -f "$KS" ]; then
    keytool -genkeypair -keystore "$KS" -alias andlua -keyalg RSA -keysize 2048 \
        -validity 10000 -storepass android -keypass android \
        -dname "CN=AndLuaPro, O=AndLuaPro, C=CN" >/dev/null 2>&1
fi
mkdir -p "$OUT"
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
    --out "$OUT/AndLuaPro.apk" aligned2.apk
"$BT/apksigner" verify --print-certs "$OUT/AndLuaPro.apk" | head -3

echo "APK: $OUT/AndLuaPro.apk"
ls -lh "$OUT/AndLuaPro.apk"
rm -rf "$WORK"
