#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AndLua 工程打包加固工具

叠加的保护（按强度）：
  1. 源码级混淆：删注释、字符串常量 XOR 加密成 __S("hex")
  2. AES-256-CBC 全量加密每个 lua 文件，每文件随机 IV，IV 放密文头部
  3. 资源文件名随机化，看不出哪个文件对应哪个模块
  4. 生成入口 lua 引导器：运行时 javax.crypto 解密再 loadstring
  5. 密钥分片 + XOR 掩码，静态扒不出完整 key
  6. 每个资源 sha256 校验，被替换就自尽
  7. 反调试 + 包名校验（防二次打包）

用法：
    python3 pack/protect.py 源目录 输出目录
    python3 pack/protect.py ./src ./build --entry main --package com.xxx.app
    python3 pack/protect.py ./src ./build --no-obfuscate      # 只加密不混淆

输出目录直接就是 AndLua 工程根：入口 lua + assets/*.dat + 其他文件原样拷贝。
"""

import argparse
import base64
import hashlib
import os
import re
import secrets
import shutil
import sys

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

长括号 = re.compile(r"\[(=*)\[")
转义表 = {"a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11}


# ---------------------------------------------------------------- 字符串混淆

def 读字符串(src, i):
    """从 i 处的引号开始，返回 (实际字节, 结束位置)"""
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
                buf.append(转义表[e])
                i += 1
            elif e in "\\\"'":
                buf.append(ord(e))
                i += 1
            elif e == "\n":
                buf.append(10)
                i += 1
            elif e == "x":
                buf.append(int(src[i + 1:i + 3], 16))
                i += 3
            elif e == "z":
                i += 1
                while i < n and src[i] in " \t\r\n\v\f":
                    i += 1
            elif e.isdigit():
                j = i
                while j < n and j < i + 3 and src[j].isdigit():
                    j += 1
                buf.append(int(src[i:j]) & 0xFF)
                i = j
            elif e == "u":
                j = src.find("}", i)
                buf.extend(chr(int(src[i + 2:j], 16)).encode("utf-8"))
                i = j + 1
            else:
                buf.extend(e.encode("utf-8"))
                i += 1
        else:
            buf.extend(c.encode("utf-8"))
            i += 1
    return bytes(buf), i


def 异或十六进制(数据, 密钥):
    return "".join("%02x" % (b ^ 密钥[k % len(密钥)]) for k, b in enumerate(数据))


def 混淆(src, 串密钥):
    出 = []
    i, n = 0, len(src)
    while i < n:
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
        c = src[i]
        if c == "[":
            m = 长括号.match(src, i)
            if m:
                收 = "]" + m.group(1) + "]"
                j = src.find(收, m.end())
                if j < 0:
                    出.append(src[i:])
                    break
                出.append(src[i:j + len(收)])
                i = j + len(收)
                continue
        if c in ("'", '"'):
            值, i = 读字符串(src, i)
            # 加括号，保证 require (__S("...")) 这种无括号调用也合法
            出.append('(__S("%s"))' % 异或十六进制(值, 串密钥))
            continue
        出.append(c)
        i += 1
    return "".join(出)


# ---------------------------------------------------------------- AES 加密

def 补齐(数据):
    填 = 16 - len(数据) % 16
    return 数据 + bytes([填]) * 填


def 加密(密钥, 明文):
    iv = secrets.token_bytes(16)
    加 = Cipher(algorithms.AES(密钥), modes.CBC(iv)).encryptor()
    return iv + 加.update(补齐(明文)) + 加.finalize()


def 资源名(模块名, 盐):
    return hashlib.sha256((模块名 + 盐).encode()).hexdigest()[:16] + ".dat"


# ---------------------------------------------------------------- 引导器

引导器模板 = r"""-- AndLua 加固引导器（由 pack/protect.py 生成，别手改）
local 配置 = {
    入口 = "@@入口@@",
    包名 = "@@包名@@",
    反调试 = @@反调试@@,
    串密钥 = "@@串密钥@@",
    AES密钥 = { @@AES分片@@ },
    模块 = {
@@模块清单@@
    },
}

local function 异或(a, b)
    local 结果, 位 = 0, 1
    for _ = 1, 8 do
        local x, y = a % 2, b % 2
        if x ~= y then 结果 = 结果 + 位 end
        a, b, 位 = math.floor(a / 2), math.floor(b / 2), 位 * 2
    end
    return 结果
end

local function 致命()
    if activity then pcall(function() activity.finish() end) end
    os.exit()
end

if 配置.反调试 then
    local ok, 调试 = pcall(luajava.bindClass, "android.os.Debug")
    if ok and 调试 then
        local 命中 = false
        pcall(function() if 调试.isDebuggerConnected() then 命中 = true end end)
        pcall(function() if 调试.waitingForDebugger() then 命中 = true end end)
        if 命中 then 致命() end
    end
end

if 配置.包名 ~= "" and activity then
    if activity.getPackageName() ~= 配置.包名 then 致命() end
end

-- 密钥分片还原：静态文件里只有掩码后的碎片
local 密钥 = {}
for i = 1, #配置.AES密钥 do
    local 片 = 配置.AES密钥[i]
    for k = 1, #片 do 密钥[#密钥 + 1] = string.char(异或(片[k], 165)) end
end
local 密钥串 = table.concat(密钥)

local Base64 = luajava.bindClass("android.util.Base64")
local Cipher = luajava.bindClass("javax.crypto.Cipher")
local SecretKeySpec = luajava.bindClass("javax.crypto.spec.SecretKeySpec")
local IvParameterSpec = luajava.bindClass("javax.crypto.spec.IvParameterSpec")
local Arrays = luajava.bindClass("java.util.Arrays")
local MessageDigest = luajava.bindClass("java.security.MessageDigest")

local function 读资源(名)
    local 流 = activity.getAssets().open(名)
    local 输出 = java.io.ByteArrayOutputStream()
    local 缓冲 = luajava.newArray("byte", 8192)
    while true do
        local n = 流.read(缓冲)
        if n <= 0 then break end
        输出.write(缓冲, 0, n)
    end
    流.close()
    return 输出.toByteArray()
end

local function 摘要(字节)
    local 摘 = MessageDigest.getInstance("SHA-256").digest(字节)
    local 出 = {}
    for i = 1, #摘 do 出[i] = string.format("%02x", 摘[i] % 256) end
    return table.concat(出)
end

local function 解密资源(项)
    local 原始 = 读资源(项.文件)
    if 项.校验 and 摘要(原始):sub(1, 16) ~= 项.校验 then 致命() end
    local 整体 = Base64.decode(原始, 0)
    local 长度 = #整体
    local iv = Arrays.copyOfRange(整体, 0, 16)
    local 密文 = Arrays.copyOfRange(整体, 16, 长度)
    local 解 = Cipher.getInstance("AES/CBC/PKCS5Padding")
    解.init(Cipher.DECRYPT_MODE, SecretKeySpec(密钥串, "AES"), IvParameterSpec(iv))
    local 明文 = 解.doFinal(密文)
    return luajava.newInstance("java.lang.String", 明文, "UTF-8")
end

-- 字符串常量还原
local 串密钥字节 = {}
for i = 1, #配置.串密钥, 2 do
    串密钥字节[#串密钥字节 + 1] = tonumber(string.sub(配置.串密钥, i, i + 1), 16)
end

function _G.__S(十六进制串)
    local 出 = {}
    local 键长 = #串密钥字节
    for i = 1, #十六进制串, 2 do
        local 位 = math.floor(i / 2)
        local b = tonumber(string.sub(十六进制串, i, i + 1), 16)
        出[#出 + 1] = string.char(异或(b, 串密钥字节[位 % 键长 + 1]))
    end
    return table.concat(出)
end

for i = 1, #配置.模块 do
    local 项 = 配置.模块[i]
    local 源码 = 解密资源(项)
    local 块 = loadstring(源码, "@" .. 项.名 .. ".lua")
    if not 块 then 致命() end
    package.preload[项.名] = 块
end

-- AndLua 若自带 require，先走预载，保证加密模块能被 require 到
local 原require = require
function require(名)
    local 预 = package.preload[名]
    if 预 then
        if package.loaded[名] ~= nil then return package.loaded[名] end
        local 值 = 预(名)
        if 值 ~= nil then package.loaded[名] = 值 end
        return package.loaded[名]
    end
    return 原require(名)
end

local 入口块 = package.preload[配置.入口]
if not 入口块 then 致命() end
入口块()
"""


def 生成引导器(入口, 包名, 反调试, 串密钥, aes密钥, 模块表):
    分片 = []
    每片 = 8
    for i in range(0, len(aes密钥), 每片):
        片 = aes密钥[i:i + 每片]
        # XOR 掩码 0xA5，静态看不出原 key
        分片.append("{" + ",".join(str(b ^ 0xA5) for b in 片) + "}")
    清单 = "\n".join(
        '        { 名 = "%s", 文件 = "%s", 校验 = "%s" },' % (名, 文, 校验)
        for 名, 文, 校验 in 模块表
    )
    return (引导器模板
            .replace("@@入口@@", 入口)
            .replace("@@包名@@", 包名)
            .replace("@@反调试@@", "true" if 反调试 else "false")
            .replace("@@串密钥@@", 串密钥.hex())
            .replace("@@AES分片@@", ", ".join(分片))
            .replace("@@模块清单@@", 清单))


# ---------------------------------------------------------------- 主流程

def 模块名(路径):
    相对 = os.path.splitext(路径)[0]
    return 相对.replace(os.sep, ".").replace("/", ".")


def 主函数():
    解析 = argparse.ArgumentParser(description="AndLua 工程打包加固")
    解析.add_argument("源目录")
    解析.add_argument("输出目录")
    解析.add_argument("--entry", default="main", help="入口模块名，默认 main")
    解析.add_argument("--package", default="", help="包名校验，防二次打包")
    解析.add_argument("--no-obfuscate", action="store_true", help="只加密不混淆")
    解析.add_argument("--no-antidebug", action="store_true", help="关闭反调试检查")
    参数 = 解析.parse_args()

    源 = os.path.abspath(参数.源目录)
    出 = os.path.abspath(参数.输出目录)
    if not os.path.isdir(源):
        print("源目录不存在:", 源)
        return 1

    入口模块 = 参数.entry
    if 入口模块.endswith(".lua"):
        入口模块 = 入口模块[:-4]

    if os.path.isdir(出):
        shutil.rmtree(出)
    os.makedirs(os.path.join(出, "assets"), exist_ok=True)

    密钥 = secrets.token_bytes(32)
    串密钥 = secrets.token_bytes(8)
    盐 = secrets.token_hex(8)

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
        相对 = os.path.relpath(全, 源)
        名 = 模块名(相对)
        with open(全, "rb") as f:
            源文 = f.read().decode("utf-8")
        if not 参数.no_obfuscate:
            源文 = 混淆(源文, 串密钥)
        密 = 加密(密钥, 源文.encode("utf-8"))
        文 = 资源名(名, 盐)
        载荷 = base64.b64encode(密)
        with open(os.path.join(出, "assets", 文), "wb") as f:
            f.write(载荷)
        模块表.append((名, 文, hashlib.sha256(载荷).hexdigest()[:16]))

    入口文件 = os.path.join(出, 入口模块 + ".lua")
    with open(入口文件, "w", encoding="utf-8") as f:
        f.write(生成引导器(入口模块, 参数.package, not 参数.no_antidebug,
                           串密钥, 密钥, 模块表))

    print("完成:", 出)
    print("  模块 %d 个，入口 %s.lua" % (len(模块表), 入口模块))
    print("  AES-256-CBC + XOR 字符串 + 文件名随机化 + 完整性校验 + 反调试")
    return 0


if __name__ == "__main__":
    sys.exit(主函数())
