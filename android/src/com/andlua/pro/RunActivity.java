package com.andlua.pro;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.widget.ScrollView;
import android.widget.TextView;

public class RunActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("运行");

        final TextView console = new TextView(this);
        console.setText("正在运行...");
        console.setTextSize(11);
        console.setTypeface(Typeface.MONOSPACE);
        console.setTextColor(0xFF7FDBB6);
        console.setBackgroundColor(Color.BLACK);
        console.setPadding(24, 40, 24, 24);

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(Color.BLACK);
        sv.addView(console);
        setContentView(sv);

        final String project = getIntent().getStringExtra("project");

        new Handler().post(new Runnable() {
            public void run() {
                try {
                    String code = ProjectStore.readText(new ProjectStore(RunActivity.this).file(project));
                    String boot = ProjectStore.readAsset(RunActivity.this, "boot.lua");
                    LuaEngine engine = new LuaEngine(RunActivity.this, boot);
                    String out = engine.run(LuaText.asciify(code));
                    if (out == null || out.trim().length() == 0) {
                        out = "运行结束，没有输出";
                    }
                    console.setText(out);
                } catch (Throwable t) {
                    console.setText("启动失败:\n" + android.util.Log.getStackTraceString(t));
                }
            }
        });
    }
}
