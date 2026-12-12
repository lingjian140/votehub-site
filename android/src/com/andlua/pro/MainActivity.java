package com.andlua.pro;

import android.app.Activity;
import android.os.Bundle;

import org.luaj.vm2.Globals;
import org.luaj.vm2.lib.jse.CoerceJavaToLua;
import org.luaj.vm2.lib.jse.JsePlatform;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;

/**
 * 最小 AndLua 运行时：LuaJ + Android 类包装
 * 启动流程：boot.lua 注册控件构造器 -> main.lua 解密执行真实业务代码
 */
public class MainActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            Globals g = JsePlatform.standardGlobals();
            g.set("activity", CoerceJavaToLua.coerce(this));
            g.set("this", CoerceJavaToLua.coerce(this));
            g.load(readText("boot.lua"), "@boot.lua").call();
            g.load(readText("main.lua"), "@main.lua").call();
        } catch (Throwable t) {
            t.printStackTrace();
        }
    }

    private String readText(String name) throws Exception {
        InputStream in = getAssets().open(name);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) {
            out.write(buf, 0, n);
        }
        in.close();
        return new String(out.toByteArray(), "UTF-8");
    }
}
