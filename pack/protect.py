#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AndLua 工程打包加固（对抗静态分析 / AI 反编译版）

分层：
  1. 标识符重命名：local / 参数 / 循环变量全部换成 _0x 随机短名
  2. 数字常量转十六进制，长字符串 XOR 后拆两半拼接
  3. 源码按行切成 2~4 段，每段独立文件独立 IV 加密
  4. 资源文件套 PNG 魔数头部，file 命令都会认错
  5. 混入 2~3 倍数量的诱饵模块（伪造密文 + 随机校验），清单里真假同构
  6. 密钥分片 + XOR 掩码，sha256 逐段校验，反调试 + 包名校验

用法：
    python3 pack/protect.py 源目录 输出目录
    python3 pack/protect.py ./src ./build --entry main --package com.xxx.app
    python3 pack/protect.py ./src ./build --no-obfuscate
"""

import argparse
import base64
import hashlib
import os
import random
import re
import secrets
import shutil
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

长括号 = re.compile(r"\[(=*)\[")
转义表 = {"a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11}
关键字 = {
    "and", "break", "do", "else", "elseif", "end", "false", "for", "function",
    "goto", "if", "in", "local", "nil", "not", "or", "repeat", "return",
    "then", "true", "until", "while",
}
import struct
import zlib


# ---------------------------------------------------------------- 词法

def 词法(src):
    """返回 token 列表 [(类型, 值)]，类型 name/num/str/long/op/ws"""
    出 = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in " \t\r\n":
            j = i
            while j < n and src[j] in " \t\r\n":
                j += 1
            出.append(("ws", src[i:j]))
            i = j
            continue
        if src.startswith("--", i):
            m = 长括号.match(src, i + 2)
            if m:
                收 = "]" + m.group(1) + "]"
                j = src.find(收, m.end())
                i = n if j < 0 else j + len(收)
            else:
                j = src.find("\n", i)
                i = n if j < 0 else j
            continue
        if c == "[":
            m = 长括号.match(src, i)
            if m:
                收 = "]" + m.group(1) + "]"
                j = src.find(收, m.end())
                if j < 0:
                    出.append(("long", src[i:]))
                    i = n
                else:
                    出.append(("long", src[i:j + len(收)]))
                    i = j + len(收)
                continue
        if c in ("'", '"'):
            值, 结束 = 读字符串(src, i)
            出.append(("str", src[i:结束]))
            i = 结束
            continue
        if c.isdigit():
            j = i
            while j < n:
                if src[j] == "." and j + 1 < n and src[j + 1] == ".":
                    break
                if src[j].isalnum() or src[j] == ".":
                    j += 1
                else:
                    break
            出.append(("num", src[i:j]))
            i = j
            continue
        if c.isalpha() or c == "_" or ord(c) > 127:
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_" or ord(src[j]) > 127):
                j += 1
            出.append(("name", src[i:j]))
            i = j
            continue
        if src.startswith("...", i):
            出.append(("op", "..."))
            i += 3
            continue
        if src.startswith("..", i) or src.startswith("==", i) or src.startswith("~=", i) \
                or src.startswith("<=", i) or src.startswith(">=", i) or src.startswith("::", i):
            出.append(("op", src[i:i + 2]))
            i += 2
            continue
        出.append(("op", c))
        i += 1
    return 出


def 读字符串(src, i):
    q = src[i]
    i += 1
    buf = bytearray()
    n = len(src)
    while i < n:
        c = src[i]
        if c == q:
            return bytes(buf), i + 1
        if c == "\\":
            i += 1
            if i >= n:
                break
            e = src[i]
            if e in 转义表:
                buf.append(转义表[e]); i += 1
            elif e in "\\\"'":
                buf.append(ord(e)); i += 1
            elif e == "\n":
                buf.append(10); i += 1
            elif e == "x":
                buf.append(int(src[i + 1:i + 3], 16)); i += 3
            elif e == "z":
                i += 1
                while i < n and src[i] in " \t\r\n\v\f":
                    i += 1
            elif e.isdigit():
                j = i
                while j < n and j < i + 3 and src[j].isdigit():
                    j += 1
                buf.append(int(src[i:j]) & 0xFF); i = j
            elif e == "u":
                j = src.find("}", i)
                buf.extend(chr(int(src[i + 2:j], 16)).encode("utf-8")); i = j + 1
            else:
                buf.extend(e.encode("utf-8")); i += 1
        else:
            buf.extend(c.encode("utf-8")); i += 1
    return bytes(buf), i


# ---------------------------------------------------------------- 作用域分析

def 块配对(tokens):
    """返回每个块起始 token 下标对应的结束 token 下标"""
    栈 = []
    结束 = {}
    待压 = []
    for i, (类, 值) in enumerate(tokens):
        if 类 != "name" and 类 != "op":
            continue
        if 类 == "name" and 值 in ("if", "elseif"):
            待压.append((i, 值))
            continue
        if 类 == "name" and 值 == "then":
            if 待压:
                起, 种 = 待压.pop()
                if 种 == "if":
                    栈.append(起)
            continue
        if 类 == "name" and 值 in ("do", "function", "repeat"):
            栈.append(i)
            continue
        if 类 == "name" and 值 in ("end", "until"):
            if 栈:
                起 = 栈.pop()
                结束[起] = i
    for 起 in 栈:
        结束[起] = len(tokens) - 1
    return 结束


def 重命名(tokens):
    结束 = 块配对(tokens)
    作用域 = []  # [(声明下标, 名字, 结束下标)]

    def 当前块尾(位置):
        """找覆盖该位置的最内层块尾"""
        候选 = [v for k, v in 结束.items() if k <= 位置 <= v]
        return min(候选) if 候选 else len(tokens) - 1

    新名池 = {}

    def 新名(旧):
        if 旧 not in 新名池:
            新名池[旧] = "_0x%x" % random.randint(0x1000, 0xfffff)
        return 新名池[旧]

    def 收集局部(起, 尾):
        """local a, b, c = ..."""
        i = 起 + 1
        括号 = 0
        名们 = []
        while i < 尾:
            类, 值 = tokens[i]
            if 类 == "op" and 值 == "<":
                括号 += 1
            elif 类 == "op" and 值 == ">":
                括号 -= 1
            elif 类 == "name" and 括号 == 0:
                名们.append(i)
            elif 类 == "op" and 值 == "," and 括号 == 0:
                pass
            elif 类 in ("op", "name") and 值 in ("=",):
                break
            elif 类 == "ws":
                pass
            elif 类 == "op" and 值 == ",":
                pass
            else:
                if 类 == "name" and 值 not in 关键字:
                    pass
                else:
                    break
            i += 1
            if 类 not in ("name", "ws") and 值 not in (",", "<", ">"):
                break
        return 名们

    # 收集 local 声明
    i = 0
    n = len(tokens)
    while i < n:
        类, 值 = tokens[i]
        if 类 == "name" and 值 == "local":
            j = i + 1
            while j < n:
                类2, 值2 = tokens[j]
                if 类2 == "ws":
                    j += 1
                    continue
                if 类2 == "name" and 值2 == "function":
                    # local function 的名字属于 local 所在的外层作用域
                    k = j + 1
                    while k < n and tokens[k][0] == "ws":
                        k += 1
                    if k < n and tokens[k][0] == "name" and tokens[k][1] not in 关键字:
                        作用域.append((k, tokens[k][1], 当前块尾(i)))
                    break
                if 类2 == "name" and 值2 not in 关键字:
                    作用域.append((j, 值2, 当前块尾(i)))
                    j += 1
                    continue
                if 类2 == "op" and 值2 in (",", "<", ">"):
                    j += 1
                    continue
                break
            i = j
            continue
        # 函数参数
        if 类 == "name" and 值 == "function":
            j = i + 1
            深度 = 0
            找到 = False
            while j < n:
                类2, 值2 = tokens[j]
                if 类2 == "op" and 值2 == "(":
                    深度 += 1
                    找到 = True
                    j += 1
                    continue
                if 找到 and 深度 == 1 and 类2 == "name" and 值2 not in 关键字:
                    作用域.append((j, 值2, 当前块尾(j)))
                if 类2 == "op" and 值2 == "(":
                    深度 += 1
                elif 类2 == "op" and 值2 == ")":
                    深度 -= 1
                    if 深度 == 0:
                        break
                j += 1
            i = j + 1
            continue
        # for 循环变量：只取 for 到 = / in 之间
        if 类 == "name" and 值 == "for":
            j = i + 1
            while j < n:
                类2, 值2 = tokens[j]
                if 类2 == "name" and 值2 in ("do", "=", "in"):
                    break
                if 类2 == "name" and 值2 not in 关键字:
                    作用域.append((j, 值2, 当前块尾(j)))
                j += 1
            i = j
            continue
        i += 1

    作用域.sort()
    改名 = {}
    for 声明, 旧, 尾 in 作用域:
        改名[声明] = (旧, 新名(旧), 尾)

    # 反向查：每个 token 属于哪个最近声明
    结果 = []
    for idx, (类, 值) in enumerate(tokens):
        新值 = 值
        if 类 == "name" and 值 not in 关键字:
            命中 = None
            for 声明, 旧, 尾 in 作用域:
                if 旧 == 值 and 声明 <= idx <= 尾:
                    命中 = (声明, 旧, 尾)
            if 命中:
                声明, 旧, 尾 = 命中
                # 跳过字段访问 name.field / name:method
                前 = tokens[idx - 1] if idx > 0 else ("op", "")
                if 前[1] in (".", ":"):
                    结果.append((类, 值))
                    continue
                # 跳过表 key：{ name = ... } / , name =
                后 = tokens[idx + 1] if idx + 1 < len(tokens) else ("op", "")
                k = idx + 1
                while k < len(tokens) and tokens[k][0] == "ws":
                    k += 1
                后有效 = tokens[k] if k < len(tokens) else ("op", "")
                if 后有效[1] == "=" and 前[1] in ("{", ",", ";"):
                    结果.append((类, 值))
                    continue
                新值 = 改名[声明][1]
        结果.append((类, 新值))
    return 结果


# ---------------------------------------------------------------- 混淆输出

def 异或十六进制(数据, 密钥):
    return "".join("%02x" % (b ^ 密钥[k % len(密钥)]) for k, b in enumerate(数据))


def 数字混淆(值):
    if 值.startswith("0x") or 值.startswith("0X"):
        return 值
    if re.fullmatch(r"\d{1,9}", 值):
        return "0x%x" % int(值)
    return 值


def 输出(tokens, 串密钥):
    出 = []
    for 类, 值 in tokens:
        if 类 == "ws":
            出.append(值)
        elif 类 == "num":
            出.append(数字混淆(值))
        elif 类 == "str":
            实, _ = 读字符串(值, 0)
            if len(实) > 16:
                半 = len(实) // 2
                出.append('(__S("%s")..__S("%s"))' % (
                    异或十六进制(实[:半], 串密钥),
                    异或十六进制(实[半:], 串密钥)))
            else:
                出.append('(__S("%s"))' % 异或十六进制(实, 串密钥))
        else:
            出.append(值)
    return "".join(出)


def ASCII化(tokens):
    """LuaJ 只认 ASCII 标识符，中文名统一换成短名（顺带也是混淆）"""
    池 = {}
    出 = []
    for 类, 值 in tokens:
        if 类 == "name" and any(ord(ch) > 127 for ch in 值):
            if 值 not in 池:
                池[值] = "_0x%x" % random.randint(0x1000, 0xffffff)
            出.append((类, 池[值]))
        else:
            出.append((类, 值))
    return 出


def 混淆(src, 串密钥):
    tokens = 词法(src)
    tokens = 重命名(tokens)
    tokens = ASCII化(tokens)
    return 输出(tokens, 串密钥)


# ---------------------------------------------------------------- 加密

def 补齐(数据):
    填 = 16 - len(数据) % 16
    return 数据 + bytes([填]) * 填


def 加密(密钥, 明文):
    iv = secrets.token_bytes(16)
    加 = Cipher(algorithms.AES(密钥), modes.CBC(iv)).encryptor()
    return iv + 加.update(补齐(明文)) + 加.finalize()


def PNG头(宽=1080, 高=1920):
    """构造合法 PNG 头，file / 图片库都会认成真实 PNG"""
    ihdr = struct.pack(">IIBBBBB", 宽, 高, 8, 6, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr
    chunk += struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk


头部长度 = len(PNG头())


def 打包载荷(密文):
    """PNG 头 + 二进制密文，file 会认成 PNG"""
    return PNG头() + 密文


def 随机名():
    return hashlib.sha256(secrets.token_bytes(16)).hexdigest()[:20] + ".dat"


# ---------------------------------------------------------------- 引导器

引导器模板 = r"""-- runtime bootstrap, do not edit
local CFG = {
    entry = "@@入口@@",
    pkg = "@@包名@@",
    antidebug = @@反调试@@,
    skey = "@@串密钥@@",
    aes = { @@AES分片@@ },
    modules = {
@@模块清单@@
    },
}

local function xor8(a, b)
    local r, bitv = 0, 1
    for _ = 1, 8 do
        local x, y = a % 2, b % 2
        if x ~= y then r = r + bitv end
        a, b, bitv = math.floor(a / 2), math.floor(b / 2), bitv * 2
    end
    return r
end

local function die()
    if activity then pcall(function() activity.finish() end) end
    os.exit()
end

if CFG.antidebug then
    local ok, dbg = pcall(luajava.bindClass, "android.os.Debug")
    if ok and dbg then
        local hit = false
        pcall(function() if dbg.isDebuggerConnected() then hit = true end end)
        pcall(function() if dbg.waitingForDebugger() then hit = true end end)
        if hit then die() end
    end
end

if CFG.pkg ~= "" and activity then
    if activity.getPackageName() ~= CFG.pkg then die() end
end

local keyBuf = {}
for i = 1, #CFG.aes do
    local shard = CFG.aes[i]
    for k = 1, #shard do keyBuf[#keyBuf + 1] = string.char(xor8(shard[k], 165)) end
end
local keyStr = table.concat(keyBuf)

local Cipher = luajava.bindClass("javax.crypto.Cipher")
local SecretKeySpec = luajava.bindClass("javax.crypto.spec.SecretKeySpec")
local IvParameterSpec = luajava.bindClass("javax.crypto.spec.IvParameterSpec")
local Arrays = luajava.bindClass("java.util.Arrays")
local MessageDigest = luajava.bindClass("java.security.MessageDigest")

local function readAsset(name)
    local s = activity.getAssets().open(name)
    local out = luajava.newInstance("java.io.ByteArrayOutputStream")
    local buf = luajava.newArray("byte", 8192)
    while true do
        local n = s.read(buf)
        if n <= 0 then break end
        out.write(buf, 0, n)
    end
    s.close()
    return out.toByteArray()
end

local function sha256hex(bytes)
    local d = MessageDigest.getInstance("SHA-256").digest(bytes)
    local out = {}
    for i = 1, #d do out[i] = string.format("%02x", d[i] % 256) end
    return table.concat(out)
end

local function loadPart(part)
    local raw = readAsset(part.file)
    if sha256hex(raw):sub(1, 12) ~= part.sum then return nil end
    local all = Arrays.copyOfRange(raw, @@头长@@, #raw)
    local iv = Arrays.copyOfRange(all, 0, 16)
    local body = Arrays.copyOfRange(all, 16, #all)
    local c = Cipher.getInstance("AES/CBC/PKCS5Padding")
    c.init(Cipher.DECRYPT_MODE, SecretKeySpec(keyStr, "AES"), IvParameterSpec(iv))
    local plain = c.doFinal(body)
    return luajava.newInstance("java.lang.String", plain, "UTF-8")
end

local sKey = {}
for i = 1, #CFG.skey, 2 do
    sKey[#sKey + 1] = tonumber(string.sub(CFG.skey, i, i + 1), 16)
end

function _G.__S(hex)
    local out = {}
    local kl = #sKey
    for i = 1, #hex, 2 do
        local pos = math.floor(i / 2)
        local b = tonumber(string.sub(hex, i, i + 1), 16)
        out[#out + 1] = string.char(xor8(b, sKey[pos % kl + 1]))
    end
    return table.concat(out)
end

local compile = loadstring or load

for i = 1, #CFG.modules do
    local item = CFG.modules[i]
    local parts = {}
    local okAll = true
    for k = 1, #item.parts do
        local ok, txt = pcall(loadPart, item.parts[k])
        if not ok or not txt then okAll = false break end
        parts[k] = txt
    end
    if okAll then
        local src = table.concat(parts)
        local chunk = compile(src, "@" .. item.name .. ".lua")
        if chunk then package.preload[item.name] = chunk end
    end
end

local rawRequire = require
function require(name)
    local pre = package.preload[name]
    if pre then
        if package.loaded[name] ~= nil then return package.loaded[name] end
        local v = pre(name)
        if v ~= nil then package.loaded[name] = v end
        return package.loaded[name]
    end
    return rawRequire(name)
end

local entry = package.preload[CFG.entry]
if not entry then die() end
entry()
"""


def 生成引导器(入口, 包名, 反调试, 串密钥, aes密钥, 模块表):
    分片 = []
    每片 = 8
    for i in range(0, len(aes密钥), 每片):
        分片.append("{" + ",".join(str(b ^ 0xA5) for b in aes密钥[i:i + 每片]) + "}")
    行们 = []
    for 项 in 模块表:
        片文 = ", ".join('{ file = "%s", sum = "%s" }' % (f, c) for f, c in 项["片"])
        行们.append('        { name = "%s", parts = { %s } },' % (项["名"], 片文))
    清单 = "\n".join(行们)
    return (引导器模板
            .replace("@@入口@@", 入口)
            .replace("@@包名@@", 包名)
            .replace("@@反调试@@", "true" if 反调试 else "false")
            .replace("@@串密钥@@", 串密钥.hex())
            .replace("@@头长@@", str(头部长度))
            .replace("@@AES分片@@", ", ".join(分片))
            .replace("@@模块清单@@", 清单))


# ---------------------------------------------------------------- 主流程

def 模块名(路径):
    相对 = os.path.splitext(路径)[0]
    return 相对.replace(os.sep, ".").replace("/", ".")


def 切段(源码):
    行 = 源码.splitlines(True)
    if len(行) < 6:
        return [源码]
    段数 = min(4, max(2, len(行) // 20 + 2))
    每段 = max(1, len(行) // 段数)
    return ["".join(行[i:i + 每段]) for i in range(0, len(行), 每段)]


def 主函数():
    解析 = argparse.ArgumentParser(description="AndLua 工程打包加固")
    解析.add_argument("源目录")
    解析.add_argument("输出目录")
    解析.add_argument("--entry", default="main", help="入口模块名，默认 main")
    解析.add_argument("--package", default="", help="包名校验")
    解析.add_argument("--decoys", default="auto", help="诱饵模块数量，auto 或数字")
    解析.add_argument("--no-obfuscate", action="store_true")
    解析.add_argument("--no-antidebug", action="store_true")
    参数 = 解析.parse_args()

    源 = os.path.abspath(参数.源目录)
    出 = os.path.abspath(参数.输出目录)
    if not os.path.isdir(源):
        print("源目录不存在:", 源)
        return 1

    入口模块 = 参数.entry[:-4] if 参数.entry.endswith(".lua") else 参数.entry

    if os.path.isdir(出):
        shutil.rmtree(出)
    资源目录 = os.path.join(出, "assets")
    os.makedirs(资源目录, exist_ok=True)

    密钥 = secrets.token_bytes(32)
    串密钥 = secrets.token_bytes(8)

    脚本 = []
    for 根, _, 文件们 in os.walk(源):
        for 文 in 文件们:
            全 = os.path.join(根, 文)
            if 文.endswith(".lua"):
                脚本.append(全)
            else:
                相对 = os.path.relpath(全, 源)
                目标 = os.path.join(出, 相对)
                os.makedirs(os.path.dirname(目标) or 出, exist_ok=True)
                shutil.copy2(全, 目标)

    模块表 = []
    for 全 in sorted(脚本):
        名 = 模块名(os.path.relpath(全, 源))
        with open(全, "rb") as f:
            源文 = f.read().decode("utf-8")
        if not 参数.no_obfuscate:
            源文 = 混淆(源文, 串密钥)
        片表 = []
        for 段 in 切段(源文):
            密 = 加密(密钥, 段.encode("utf-8"))
            文 = 随机名()
            载荷 = 打包载荷(密)
            with open(os.path.join(资源目录, 文), "wb") as f:
                f.write(载荷)
            片表.append((文, hashlib.sha256(载荷).hexdigest()[:12]))
        模块表.append({"名": 名, "片": 片表, "真": True})

    # 诱饵：格式完全一致，校验值随机，运行期必然解密失败被跳过
    份数 = len(模块表) * 2 if 参数.decoys == "auto" else int(参数.decoys)
    for _ in range(份数):
        文 = 随机名()
        垃圾 = secrets.token_bytes(random.randint(200, 4000))
        载荷 = PNG头() + 垃圾
        with open(os.path.join(资源目录, 文), "wb") as f:
            f.write(载荷)
        模块表.append({"名": "%08x" % random.getrandbits(32),
                       "片": [(文, hashlib.sha256(secrets.token_bytes(8)).hexdigest()[:12])],
                       "真": False})

    random.shuffle(模块表)

    入口文件 = os.path.join(出, 入口模块 + ".lua")
    with open(入口文件, "w", encoding="utf-8") as f:
        f.write(生成引导器(入口模块, 参数.package, not 参数.no_antidebug,
                           串密钥, 密钥, 模块表))

    真片 = sum(len(m["片"]) for m in 模块表 if m["真"])
    print("完成:", 出)
    print("  真模块 %d 个 / %d 片，诱饵 %d 个" % (
        sum(1 for m in 模块表 if m["真"]), 真片, 份数))
    print("  AES-256-CBC + 标识符重命名 + 代码切分 + PNG 伪装 + 诱饵 + 反调试")
    return 0


if __name__ == "__main__":
    sys.exit(主函数())
