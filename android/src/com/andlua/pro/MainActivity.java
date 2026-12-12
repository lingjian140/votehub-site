package com.andlua.pro;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.ViewGroup;
import android.widget.ScrollView;
import android.widget.TextView;

import org.luaj.vm2.Globals;
import org.luaj.vm2.LuaError;
import org.luaj.vm2.lib.jse.CoerceJavaToLua;
import org.luaj.vm2.lib.jse.JsePlatform;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.PrintWriter;
import java.io.StringWriter;

public class MainActivity extends Activity {

    private Globals g;
    private String stage = "init";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            stage = "globals";
            g = JsePlatform.standardGlobals();
            g.set("activity", CoerceJavaToLua.coerce(this));
            g.set("this", CoerceJavaToLua.coerce(this));

            stage = "boot.lua";
            g.load(readText("boot.lua"), "@boot.lua").call();

            stage = "main.lua";
            g.load(readText("main.lua"), "@main.lua").call();

            stage = "done";
        } catch (Throwable t) {
            showError(t);
        }
    }

    private void showError(Throwable t) {
        StringWriter sw = new StringWriter();
        t.printStackTrace(new PrintWriter(sw));
        String msg = "[" + stage + "]\n" + sw.toString();

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.BLACK);
        TextView tv = new TextView(this);
        tv.setText(msg);
        tv.setTextColor(0xFFFF6666);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        tv.setPadding(32, 96, 32, 32);
        sv.addView(tv, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(sv);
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
