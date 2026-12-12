-- 最小 AndLua 兼容层：类名全局 + 可调用构造 + 静态成员/嵌套类转发
local 类表 = {
    ["android.widget"] = {
        "TextView", "LinearLayout", "FrameLayout", "RelativeLayout", "ImageView",
        "Button", "EditText", "ScrollView", "HorizontalScrollView", "ProgressBar",
        "CheckBox", "RadioButton", "Switch", "ListView", "GridView", "GridLayout",
        "ImageButton", "Space", "Toast", "LinearLayout$LayoutParams",
    },
    ["android.view"] = {
        "View", "ViewGroup", "Gravity", "MotionEvent", "LayoutInflater",
        "WindowManager", "SurfaceView", "TextureView",
    },
    ["android.graphics"] = {
        "Color", "Rect", "RectF", "Paint", "Canvas", "Bitmap", "BitmapShader",
        "LinearGradient", "RadialGradient", "Path", "Shader", "Matrix", "Typeface",
        "PorterDuff", "PixelFormat", "Region",
    },
    ["android.graphics.drawable"] = {
        "GradientDrawable", "BitmapDrawable", "ColorDrawable", "Drawable",
        "LayerDrawable", "StateListDrawable", "ShapeDrawable", "ClipDrawable",
    },
    ["android.text"] = {"TextUtils", "Html", "SpannableString"},
    ["android.util"] = {"TypedValue", "DisplayMetrics", "Log"},
    ["android.os"] = {"Build", "Bundle", "Handler", "Looper", "Vibrator", "Environment"},
    ["android.animation"] = {"ValueAnimator", "ObjectAnimator", "Animator"},
    ["android.app"] = {"Activity", "Dialog", "AlertDialog"},
}

local function 简单名(全名)
    return 全名:match("([%w_]+)$")
end

local function 包装(全名)
    local 真 = luajava.bindClass(全名)
    local 表 = {}
    setmetatable(表, {
        __index = function(_, 键)
            local ok, 值 = pcall(function() return 真[键] end)
            if ok and 值 ~= nil then return 值 end
            local ok2, 嵌套 = pcall(luajava.bindClass, 全名 .. "$" .. 键)
            if ok2 and 嵌套 then return 包装(全名 .. "$" .. 键) end
            return nil
        end,
        __call = function(_, ...)
            return luajava.newInstance(全名, ...)
        end,
    })
    return 表
end

_G.__wrap = 包装

function import(名)
    if 名:sub(-2) == ".*" then
        local 包 = 名:sub(1, -3)
        for _, 类 in ipairs(类表[包] or {}) do
            _G[简单名(类)] = 包装(包 .. "." .. 类)
        end
    else
        _G[简单名(名)] = 包装(名)
    end
end

for 包, 列表 in pairs(类表) do
    for _, 类 in ipairs(列表) do
        _G[简单名(类)] = 包装(包 .. "." .. 类)
    end
end
