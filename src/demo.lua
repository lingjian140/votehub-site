--[[
demo.lua —— 毛玻璃功能块跑起来看看
放进 AndLua 工程，入口执行本文件即可。
]]

require "import"
import "android.widget.*"
import "android.view.*"
import "android.graphics.*"
import "android.graphics.drawable.*"

local 玻璃 = require "liquidglass"

local 密度 = activity.getResources().getDisplayMetrics().density
local function dp(v) return math.floor(v * 密度 + 0.5) end

local 根 = FrameLayout(activity)
根.setBackgroundColor(0xFF0A0A0F)

-- 背景光斑：模糊就是要拿这些东西当底料才看得出来
local 光斑表 = {}
local 色表 = { 0xFF2E5BFF, 0xFFFF3D71, 0xFF00D1C1, 0xFFFFB300, 0xFF8E5BFF }

local function 造光斑(色, 大小, x, y)
    local v = View(activity)
    local d = GradientDrawable()
    d.setShape(GradientDrawable.OVAL)
    d.setColor(色)
    v.setBackgroundDrawable(d)
    local lp = FrameLayout.LayoutParams(大小, 大小)
    lp.setMargins(x, y, 0, 0)
    根.addView(v, lp)
    table.insert(光斑表, { v = v, lp = lp, 大小 = 大小 })
end

for i = 1, 5 do
    造光斑(色表[i], dp(180 + math.random(0, 80)), dp(math.random(0, 260)), dp(math.random(0, 620)))
end

-- 标题
local 标题 = TextView(activity)
标题.setText("Liquid Glass")
标题.setTextSize(28)
标题.setTextColor(0xFFFFFFFF)
标题.setGravity(Gravity.CENTER)
local 标题lp = FrameLayout.LayoutParams(-1, -2)
标题lp.setMargins(0, dp(90), 0, 0)
根.addView(标题, 标题lp)

-- 主玻璃卡
local 卡片 = 玻璃.卡片{
    模糊 = 26,
    圆角 = 28,
    染色 = "#59FFFFFF",
    边框 = "#66FFFFFF",
    边框宽 = 1.5,
    高光 = "#33FFFFFF",
}

local 内容 = LinearLayout(activity)
内容.setOrientation(LinearLayout.VERTICAL)
内容.setPadding(dp(22), dp(20), dp(22), dp(20))
卡片.addView(内容, FrameLayout.LayoutParams(-1, -1))

local 副标 = TextView(activity)
副标.setText("安卓上的真·背景模糊\n纯 View 实现，不碰 Compose")
副标.setTextSize(15)
副标.setTextColor(0xE6FFFFFF)
副标.setLineSpacing(dp(4), 1)
内容.addView(副标)

local function 玻璃按钮(文字, 回调)
    local b = TextView(activity)
    b.setText(文字)
    b.setTextSize(14)
    b.setTextColor(0xFFFFFFFF)
    b.setGravity(Gravity.CENTER)
    b.setPadding(dp(16), dp(9), dp(16), dp(9))
    local d = GradientDrawable()
    d.setCornerRadius(dp(20))
    d.setColor(0x33FFFFFF)
    d.setStroke(dp(1), 0x59FFFFFF)
    b.setBackgroundDrawable(d)
    b.setOnClickListener(luajava.createProxy("android.view.View$OnClickListener", {
        onClick = function(v) 回调(b) end,
    }))
    return b
end

local 小卡

local 按钮1 = 玻璃按钮("加模糊", function()
    玻璃.设置(卡片, "模糊", 44)
    玻璃.刷新(卡片)
    玻璃.刷新(小卡)
end)

local 按钮2 = 玻璃按钮("换底料", function()
    local 屏宽 = 根.getWidth()
    for i = 1, #光斑表 do
        local 项 = 光斑表[i]
        项.lp.setMargins(math.random(0, math.max(1, 屏宽 - 项.大小)), math.random(0, dp(700)), 0, 0)
        项.v.setLayoutParams(项.lp)
    end
    根.post(luajava.createProxy("java.lang.Runnable", {
        run = function()
            玻璃.刷新(卡片)
            玻璃.刷新(小卡)
        end,
    }))
end)

local 按钮行参数 = LinearLayout.LayoutParams(-2, -2)
按钮行参数.setMargins(0, dp(18), 0, 0)
local 按钮行 = LinearLayout(activity)
按钮行.setOrientation(LinearLayout.HORIZONTAL)
按钮行.addView(按钮1)
local 间隔 = LinearLayout.LayoutParams(-2, -2)
间隔.setMargins(dp(10), 0, 0, 0)
按钮行.addView(按钮2, 间隔)
内容.addView(按钮行, 按钮行参数)

local 卡片lp = FrameLayout.LayoutParams(dp(300), dp(220))
卡片lp.gravity = Gravity.CENTER
卡片lp.topMargin = dp(40)
根.addView(卡片, 卡片lp)

-- 小胶囊卡，圆角用满，验证小尺寸下的表现
小卡 = 玻璃.卡片{
    模糊 = 16,
    圆角 = 60,
    染色 = "#47FFFFFF",
    边框 = "#40FFFFFF",
    边框宽 = 1,
}
local 小文字 = TextView(activity)
小文字.setText("pill · liquid")
小文字.setTextSize(13)
小文字.setTextColor(0xB3FFFFFF)
小文字.setGravity(Gravity.CENTER)
小卡.addView(小文字, FrameLayout.LayoutParams(-1, -1))

local 小卡lp = FrameLayout.LayoutParams(dp(150), dp(46))
小卡lp.gravity = Gravity.CENTER
小卡lp.topMargin = dp(200)
根.addView(小卡, 小卡lp)

activity.setContentView(根)
