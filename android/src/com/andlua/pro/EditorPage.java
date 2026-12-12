package com.andlua.pro;

import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.text.Editable;
import android.text.Spannable;
import android.text.TextWatcher;
import android.text.style.ForegroundColorSpan;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class EditorPage extends LinearLayout {

    private static final int C_KEY = 0xFF4FC1FF;
    private static final int C_STR = 0xFFCE9178;
    private static final int C_CMT = 0xFF6A9955;
    private static final int C_NUM = 0xFFB5CEA8;

    private static final Pattern P_CMT = Pattern.compile("--[^\n]*");
    private static final Pattern P_STR = Pattern.compile("\"[^\"\n]*\"|'[^'\n]*'");
    private static final Pattern P_NUM = Pattern.compile("\\b\\d+\\b");
    private static final Pattern P_KEY = Pattern.compile(
            "\\b(local|function|end|if|then|else|elseif|for|while|do|return|break|"
                    + "nil|true|false|and|or|not|in|repeat|until|require|import)\\b");

    private final MainActivity host;
    private final String project;
    private final EditText editor;
    private final TextView console;
    private boolean painting;

    public EditorPage(MainActivity host, final String project, String code) {
        super(host);
        this.host = host;
        this.project = project;
        setOrientation(VERTICAL);
        setBackgroundColor(0xFF0E0E12);

        LinearLayout bar = new LinearLayout(host);
        bar.setOrientation(HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(10), dp(10), dp(10), dp(10));

        TextView back = button("<");
        back.setOnClickListener(new OnClickListener() {
            public void onClick(View v) {
                host.backToList();
            }
        });
        bar.addView(back);

        TextView title = new TextView(host);
        title.setText(project);
        title.setTextColor(0xFFDDDDDD);
        title.setTextSize(15);
        title.setSingleLine(true);
        bar.addView(title, lp(1, WRAP, 0));

        TextView save = button("保存");
        save.setOnClickListener(new OnClickListener() {
            public void onClick(View v) {
                save();
                toast("已保存");
            }
        });
        bar.addView(save);

        TextView run = button("运行");
        run.setOnClickListener(new OnClickListener() {
            public void onClick(View v) {
                save();
                Intent it = new Intent(host, RunActivity.class);
                it.putExtra("project", project);
                host.startActivity(it);
            }
        });
        bar.addView(run);
        addView(bar, lp(MATCH, WRAP, 0));

        editor = new EditText(host);
        editor.setText(code);
        editor.setTextSize(13);
        editor.setTypeface(Typeface.MONOSPACE);
        editor.setTextColor(0xFFE6E6E6);
        editor.setBackgroundColor(0xFF12121A);
        editor.setPadding(dp(12), dp(12), dp(12), dp(12));
        editor.setGravity(Gravity.TOP | Gravity.START);
        editor.setHorizontallyScrolling(true);
        editor.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        addView(editor, lp(MATCH, 1, 0));

        console = new TextView(host);
        console.setText("// 控制台");
        console.setTextSize(11);
        console.setTypeface(Typeface.MONOSPACE);
        console.setTextColor(0xFF7FDBB6);
        console.setBackgroundColor(0xFF08080C);
        console.setPadding(dp(10), dp(8), dp(10), dp(8));
        ScrollView cs = new ScrollView(host);
        cs.setBackgroundColor(0xFF08080C);
        cs.addView(console);
        addView(cs, lp(MATCH, dp(110), 0));

        editor.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) {
            }

            public void onTextChanged(CharSequence s, int a, int b, int c) {
            }

            public void afterTextChanged(Editable e) {
                if (!painting) {
                    paint(e);
                }
                host.onDirty(project, e.toString());
            }
        });
        if (code != null && code.length() < 200000) {
            paint(editor.getText());
        }
    }

    private void paint(Editable e) {
        painting = true;
        try {
            String s = e.toString();
            ForegroundColorSpan[] old = e.getSpans(0, e.length(), ForegroundColorSpan.class);
            for (ForegroundColorSpan sp : old) {
                e.removeSpan(sp);
            }
            mark(e, s, P_CMT, C_CMT);
            mark(e, s, P_STR, C_STR);
            mark(e, s, P_KEY, C_KEY);
            mark(e, s, P_NUM, C_NUM);
        } catch (Throwable ignored) {
        } finally {
            painting = false;
        }
    }

    private void mark(Editable e, String s, Pattern p, int color) {
        Matcher m = p.matcher(s);
        while (m.find()) {
            e.setSpan(new ForegroundColorSpan(color), m.start(), m.end(),
                    Spannable.SPAN_EXCLUSIVE_EXCLUSIVE);
        }
    }

    public void save() {
        try {
            host.store.write(project, editor.getText().toString());
        } catch (Exception ignored) {
        }
    }

    private TextView button(String text) {
        TextView t = new TextView(host);
        t.setText(text);
        t.setTextColor(0xFF9AD1FF);
        t.setTextSize(14);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(12), dp(6), dp(12), dp(6));
        return t;
    }

    private void toast(String s) {
        android.widget.Toast.makeText(host, s, android.widget.Toast.LENGTH_SHORT).show();
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private static final int MATCH = LayoutParams.MATCH_PARENT;
    private static final int WRAP = LayoutParams.WRAP_CONTENT;

    private LinearLayout.LayoutParams lp(int w, int h, int pad) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(w, h);
        p.setMargins(pad, pad, pad, pad);
        return p;
    }
}
