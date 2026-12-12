--[[
liquidglass.lua —— AndLua 毛玻璃（Liquid Glass）属性功能块
把 Compose 版 AndroidLiquidGlass 的观感搬到 AndLua 的 View 体系上，
纯 Android 原生 API + LuaJ 反射，不依赖 Compose / jar / dex。

用法：
    local 玻璃 = require "liquidglass"

    local 卡片 = 玻璃.卡片{
        模糊   = 24,           -- 背景模糊强度（px）
        圆角   = 20,
        染色   = "#59FFFFFF",  -- 玻璃底色，ARGB
        边框   = "#40FFFFFF",
        边框宽 = 1.5,
        高光   = "#26FFFFFF",  -- 顶部高光渐变
    }
    卡片.addView(某个TextView)

    给现成控件挂属性：
    玻璃.应用(view, { 模糊 = 30, 圆角 = 14 })
    玻璃.设置(view, "模糊", 40)   -- 改单个属性，自动重绘
    玻璃.刷新(view)               -- 背景动了（滚动/换图）手动刷
    玻璃.移除(view)               -- 还原成原背景

说明：
    实现是「截图背景 -> 降采样模糊 -> 回填圆角玻璃」，真·背景模糊，不是半透明贴图。
    控件尺寸变化会自动重算；父容器内容滚动时自己调 刷新。
]]

pcall(require, "import")
import "android.graphics.Bitmap"
import "android.graphics.BitmapShader"
import "android.graphics.Canvas"
import "android.graphics.Color"
import "android.graphics.LinearGradient"
import "android.graphics.Paint"
import "android.graphics.Rect"
import "android.graphics.RectF"
import "android.graphics.drawable.BitmapDrawable"
import "android.view.View"
import "android.widget.FrameLayout"

local 玻璃 = {}

-- 以 view.hashCode() 为键，避免 Java 对象在 Lua 侧被包成不同 userdata 导致查不到
local 状态表 = {}

local 默认属性 = {
    模糊 = 20,
    圆角 = 16,
    染色 = "#59FFFFFF",
    边框 = "#33FFFFFF",
    边框宽 = 1,
    高光 = "#26FFFFFF",
}

-- Java 嵌套类 / 枚举拿不稳，统一 pcall 兜底
local 类缓存 = {}
local function 类(名)
    local 缓 = 类缓存[名]
    if 缓 ~= nil then
        if 缓 == false then return nil end
        return 缓
    end
    local ok, c = pcall(luajava.bindClass, 名)
    if ok and c then
        类缓存[名] = c
        return c
    end
    类缓存[名] = false
    return nil
end

local 瓦片类 = 类("android.graphics.Shader$TileMode")
local 样式类 = 类("android.graphics.Paint$Style")
local 图配置类 = 类("android.graphics.Bitmap$Config")

local function 图配置()
    if 图配置类 then return 图配置类.ARGB_8888 end
    local ok, c = pcall(function() return Bitmap.Config.ARGB_8888 end)
    if ok then return c end
    return nil
end

local function 活动()
    return rawget(_G, "activity") or rawget(_G, "this")
end

local function 转颜色(值, 兜底)
    if 值 == nil then return 兜底 end
    if type(值) == "number" then return 值 end
    local s = tostring(值)
    if s:sub(1, 1) ~= "#" then return 兜底 end
    local ok, c = pcall(Color.parseColor, s)
    if ok then return c end
    return 兜底
end

-- 降采样模糊：大比例缩两次再拉回原尺寸，双线性插值自然糊，比逐像素快得多
local function 模糊位图(源, 强度)
    local w, h = 源.getWidth(), 源.getHeight()
    if w <= 1 or h <= 1 then return 源 end
    local 级 = math.max(2, math.floor((强度 or 20) / 3))
    local 一层 = Bitmap.createScaledBitmap(
        源,
        math.max(1, math.floor(w / 级)),
        math.max(1, math.floor(h / 级)), true)
    local 二层 = Bitmap.createScaledBitmap(
        一层,
        math.max(1, math.floor(w / (级 * 2))),
        math.max(1, math.floor(h / (级 * 2))), true)
    return Bitmap.createScaledBitmap(二层, w, h, true)
end

-- 截图：把根布局画进 Bitmap；画之前先把自己藏起来，免得糊到自己脸上
local function 截背景(view, w, h)
    if view.getWindowToken() == nil then return nil end
    if view.getVisibility() ~= View.VISIBLE then return nil end

    local 根 = view.getRootView()
    local 根宽, 根高 = 根.getWidth(), 根.getHeight()
    if 根宽 <= 0 or 根高 <= 0 then return nil end

    local 位置 = Rect()
    if not view.getGlobalVisibleRect(位置) then return nil end

    view.setVisibility(View.INVISIBLE)
    local 全图 = Bitmap.createBitmap(根宽, 根高, 图配置())
    local 画图成功 = pcall(function()
        根.draw(Canvas(全图))
    end)
    view.setVisibility(View.VISIBLE)
    if not 画图成功 then return nil end

    local x = math.max(0, math.min(位置.left, 根宽 - 1))
    local y = math.max(0, math.min(位置.top, 根高 - 1))
    local 宽 = math.min(w, 根宽 - x)
    local 高 = math.min(h, 根高 - y)
    if 宽 <= 0 or 高 <= 0 then return nil end

    local 裁片 = Bitmap.createBitmap(全图, x, y, 宽, 高)
    if 宽 ~= w or 高 ~= h then
        return Bitmap.createScaledBitmap(裁片, w, h, true)
    end
    return 裁片
end

-- 模糊底 + 染色 + 高光 + 描边，压成一张圆角玻璃图
local function 合成玻璃(底图, w, h, 配置)
    local 圆角 = math.max(0, math.min(配置.圆角 or 0, math.min(w, h) / 2))
    local 成品 = Bitmap.createBitmap(w, h, 图配置())
    local 画布 = Canvas(成品)
    local 笔 = Paint(Paint.ANTI_ALIAS_FLAG)
    local 矩形 = RectF(0, 0, w, h)

    -- 底：BitmapShader 画圆角，圆角外自然透明
    if 瓦片类 then
        local 着色 = BitmapShader(底图, 瓦片类.CLAMP, 瓦片类.CLAMP)
        笔.setShader(着色)
        画布.drawRoundRect(矩形, 圆角, 圆角, 笔)
        笔.setShader(nil)
    else
        画布.drawBitmap(底图, 0, 0, 笔)
    end

    -- 染色
    local 染色 = 转颜色(配置.染色, 0x59FFFFFF)
    if Color.alpha(染色) > 0 then
        if 样式类 then 笔.setStyle(样式类.FILL) end
        笔.setColor(染色)
        画布.drawRoundRect(矩形, 圆角, 圆角, 笔)
    end

    -- 顶部高光，玻璃那点水润全靠它
    local 高光 = 转颜色(配置.高光, 0)
    if Color.alpha(高光) > 0 and 瓦片类 then
        local 渐变 = LinearGradient(0, 0, 0, h * 0.65, 高光, 0x00FFFFFF, 瓦片类.CLAMP)
        笔.setShader(渐变)
        画布.drawRoundRect(矩形, 圆角, 圆角, 笔)
        笔.setShader(nil)
    end

    -- 描边
    local 边框宽 = tonumber(配置.边框宽) or 0
    local 边框色 = 转颜色(配置.边框, 0)
    if 边框宽 > 0 and Color.alpha(边框色) > 0 and 样式类 then
        笔.setStyle(样式类.STROKE)
        笔.setStrokeWidth(边框宽)
        笔.setColor(边框色)
        local 内 = 边框宽 / 2
        local 内圆角 = math.max(0, 圆角 - 内)
        画布.drawRoundRect(RectF(内, 内, w - 内, h - 内), 内圆角, 内圆角, 笔)
    end

    local 当前活动 = 活动()
    if 当前活动 then
        成品.setDensity(当前活动.getResources().getDisplayMetrics().densityDpi)
    end
    return 成品
end

local function 取状态(view)
    return 状态表[view.hashCode()]
end

local function 绑定监听(view, 状态)
    if 状态.监听 then return end
    local 监听 = luajava.createProxy("android.view.View$OnLayoutChangeListener", {
        onLayoutChange = function(v, l, t, r, b, ol, ot, orr, ob)
            if (r - l) ~= (orr - ol) or (b - t) ~= (ob - ot) then
                玻璃.刷新(v)
            end
        end,
    })
    状态.监听 = 监听
    view.addOnLayoutChangeListener(监听)
end

function 玻璃.刷新(view)
    local 状态 = 取状态(view)
    if not 状态 or 状态.刷新中 then return view end
    if not 活动() then return view end

    local w, h = view.getWidth(), view.getHeight()
    if w <= 0 or h <= 0 then return view end

    状态.刷新中 = true
    local ok, err = pcall(function()
        local 底 = 截背景(view, w, h)
        if not 底 then return end
        local 成品 = 合成玻璃(模糊位图(底, 状态.配置.模糊), w, h, 状态.配置)
        view.setBackground(BitmapDrawable(活动().getResources(), 成品))
    end)
    状态.刷新中 = nil
    if not ok and 状态.错误 == nil then
        状态.错误 = tostring(err)
        print("liquidglass: " .. 状态.错误)
    end
    return view
end

function 玻璃.应用(view, 属性)
    local 配置 = {}
    for k, v in pairs(默认属性) do 配置[k] = v end
    if 属性 then
        for k, v in pairs(属性) do 配置[k] = v end
    end
    配置.模糊 = math.max(0, tonumber(配置.模糊) or 20)
    配置.圆角 = math.max(0, tonumber(配置.圆角) or 0)
    配置.边框宽 = math.max(0, tonumber(配置.边框宽) or 0)

    local 状态 = { 配置 = 配置, view = view }
    local 旧 = 状态表[view.hashCode()]
    if 旧 and 旧.监听 then
        pcall(function() view.removeOnLayoutChangeListener(旧.监听) end)
    end
    状态表[view.hashCode()] = 状态

    绑定监听(view, 状态)
    玻璃.刷新(view)
    return view
end

function 玻璃.设置(view, 键, 值)
    local 状态 = 取状态(view)
    if not 状态 then return 玻璃.应用(view, { [键] = 值 }) end
    状态.配置[键] = 值
    return 玻璃.刷新(view)
end

function 玻璃.移除(view)
    local 键 = view.hashCode()
    local 状态 = 状态表[键]
    if 状态 and 状态.监听 then
        pcall(function() view.removeOnLayoutChangeListener(状态.监听) end)
    end
    状态表[键] = nil
    view.setBackground(nil)
    return view
end

-- 新建一个玻璃容器；内容直接 addView 进去，自动压在玻璃之上
function 玻璃.卡片(属性)
    local 容器 = FrameLayout(活动())
    玻璃.应用(容器, 属性)
    return 容器
end

-- 一次给一批控件上玻璃：玻璃.批量({ a, b, c }, { 模糊 = 24 })
function 玻璃.批量(视图列表, 属性)
    for i = 1, #视图列表 do
        玻璃.应用(视图列表[i], 属性)
    end
    return 视图列表
end

return 玻璃
