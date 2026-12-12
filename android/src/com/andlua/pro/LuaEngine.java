package com.andlua.pro;

import android.content.Context;

import org.luaj.vm2.Globals;
import org.luaj.vm2.lib.jse.CoerceJavaToLua;
import org.luaj.vm2.lib.jse.JsePlatform;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.io.PrintWriter;
import java.io.StringWriter;

public class LuaEngine {

    private final Globals g;
    private final ByteArrayOutputStream buf = new ByteArrayOutputStream();

    public LuaEngine(Context ctx, String bootCode) throws Exception {
        g = JsePlatform.standardGlobals();
        g.set("activity", CoerceJavaToLua.coerce(ctx));
        g.set("this", CoerceJavaToLua.coerce(ctx));
        g.STDOUT = new PrintStream(buf, true, "UTF-8");
        g.load(bootCode, "@boot.lua").call();
    }

    public String run(String code) {
        buf.reset();
        try {
            g.load(code, "@main.lua").call();
        } catch (Throwable t) {
            StringWriter sw = new StringWriter();
            t.printStackTrace(new PrintWriter(sw));
            try {
                buf.write(sw.toString().getBytes("UTF-8"));
            } catch (Exception ignored) {
            }
        }
        try {
            return buf.toString("UTF-8");
        } catch (Exception e) {
            return "";
        }
    }

    public String drain() {
        try {
            return buf.toString("UTF-8");
        } catch (Exception e) {
            return "";
        }
    }
}
