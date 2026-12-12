-- AndLua-compatible shim: class globals + callable constructors + nested classes
local PKGS = {
    ["android.widget"] = {
        "TextView", "LinearLayout", "FrameLayout", "RelativeLayout", "ImageView",
        "Button", "EditText", "ScrollView", "HorizontalScrollView", "ProgressBar",
        "CheckBox", "RadioButton", "Switch", "ListView", "GridView", "GridLayout",
        "ImageButton", "Space", "Toast",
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

local function shortName(full)
    return full:match("([%w_]+)$")
end

local function wrap(full)
    local real = luajava.bindClass(full)
    local t = {}
    setmetatable(t, {
        __index = function(_, k)
            local ok, v = pcall(function() return real[k] end)
            if ok and v ~= nil then return v end
            local ok2, nest = pcall(luajava.bindClass, full .. "$" .. k)
            if ok2 and nest then return wrap(full .. "$" .. k) end
            return nil
        end,
        __call = function(_, ...)
            return luajava.newInstance(full, ...)
        end,
    })
    return t
end

_G.__wrap = wrap

function import(name)
    if name:sub(-2) == ".*" then
        local pkg = name:sub(1, -3)
        for _, cls in ipairs(PKGS[pkg] or {}) do
            _G[shortName(cls)] = wrap(pkg .. "." .. cls)
        end
    else
        _G[shortName(name)] = wrap(name)
    end
end

for pkg, list in pairs(PKGS) do
    for _, cls in ipairs(list) do
        _G[shortName(cls)] = wrap(pkg .. "." .. cls)
    end
end
