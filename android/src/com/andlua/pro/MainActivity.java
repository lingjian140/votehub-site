package com.andlua.pro;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.DialogInterface;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.List;

public class MainActivity extends Activity {

    ProjectStore store;
    private FrameLayout root;
    private EditorPage current;

    private static final String TEMPLATE =
            "require \"import\"\n"
                    + "import \"android.widget.*\"\n"
                    + "import \"android.view.*\"\n"
                    + "\n"
                    + "local 密度 = activity.getResources().getDisplayMetrics().density\n"
                    + "local function dp(v) return 密度 * v end\n"
                    + "\n"
                    + "local 根 = LinearLayout(activity)\n"
                    + "根.setOrientation(LinearLayout.VERTICAL)\n"
                    + "根.setBackgroundColor(0xFF101014)\n"
                    + "根.setPadding(dp(24), dp(60), dp(24), dp(24))\n"
                    + "\n"
                    + "local 标题 = TextView(activity)\n"
                    + "标题.setText(\"Hello AndLua\")\n"
                    + "标题.setTextSize(26)\n"
                    + "标题.setTextColor(0xFFFFFFFF)\n"
                    + "根.addView(标题)\n"
                    + "\n"
                    + "local 副标 = TextView(activity)\n"
                    + "副标.setText(\"在手机上直接写 Lua\")\n"
                    + "副标.setTextSize(14)\n"
                    + "副标.setTextColor(0xFF8899AA)\n"
                    + "根.addView(副标)\n"
                    + "\n"
                    + "activity.setContentView(根)\n";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        store = new ProjectStore(this);
        root = new FrameLayout(this);
        root.setBackgroundColor(0xFF0E0E12);
        setContentView(root);
        showList();
    }

    void showList() {
        current = null;
        root.removeAllViews();

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setBackgroundColor(0xFF0E0E12);
        page.setPadding(dp(16), dp(40), dp(16), dp(16));

        TextView title = new TextView(this);
        title.setText("AndLua Pro");
        title.setTextSize(24);
        title.setTextColor(0xFFFFFFFF);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        page.addView(title);

        TextView sub = new TextView(this);
        sub.setText("项目");
        sub.setTextSize(12);
        sub.setTextColor(0xFF6B7A8F);
        sub.setPadding(0, dp(6), 0, dp(10));
        page.addView(sub);

        ScrollView sv = new ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        sv.addView(list);
        page.addView(sv, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        List<String> names = store.list();
        if (names.isEmpty()) {
            TextView empty = new TextView(this);
            empty.setText("还没有项目，点下面新建");
            empty.setTextColor(0xFF556070);
            empty.setTextSize(13);
            empty.setPadding(0, dp(24), 0, 0);
            list.addView(empty);
        }
        for (final String name : names) {
            list.addView(projectRow(name));
        }

        TextView add = new TextView(this);
        add.setText("+ 新建项目");
        add.setTextSize(15);
        add.setTextColor(0xFF101014);
        add.setGravity(Gravity.CENTER);
        add.setBackgroundColor(0xFF7FDBB6);
        add.setPadding(0, dp(14), 0, dp(14));
        add.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                newProject();
            }
        });
        LinearLayout.LayoutParams ap = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        ap.topMargin = dp(10);
        page.addView(add, ap);

        root.addView(page, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
    }

    private View projectRow(final String name) {
        TextView t = new TextView(this);
        t.setText(name);
        t.setTextSize(16);
        t.setTextColor(0xFFE0E6EE);
        t.setPadding(dp(14), dp(16), dp(14), dp(16));
        t.setBackgroundColor(0xFF161A22);
        t.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                open(name);
            }
        });
        t.setOnLongClickListener(new View.OnLongClickListener() {
            public boolean onLongClick(View v) {
                confirmDelete(name);
                return true;
            }
        });
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        p.bottomMargin = dp(8);
        t.setLayoutParams(p);
        return t;
    }

    private void newProject() {
        final EditText input = new EditText(this);
        input.setHint("项目名");
        input.setTextColor(0xFFFFFFFF);
        input.setHintTextColor(0xFF556070);
        new AlertDialog.Builder(this)
                .setTitle("新建项目")
                .setView(input)
                .setPositiveButton("创建", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) {
                        String name = input.getText().toString().trim();
                        if (name.length() == 0) {
                            return;
                        }
                        name = name.replace("/", "_");
                        try {
                            store.create(name, TEMPLATE);
                        } catch (Exception ignored) {
                        }
                        open(name);
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    private void confirmDelete(final String name) {
        new AlertDialog.Builder(this)
                .setMessage("删除项目 " + name + " ?")
                .setPositiveButton("删除", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int w) {
                        store.delete(name);
                        showList();
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void open(String name) {
        String code;
        try {
            code = store.read(name);
        } catch (Exception e) {
            code = "-- 读取失败\n";
        }
        current = new EditorPage(this, name, code);
        root.removeAllViews();
        root.addView(current, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
    }

    void backToList() {
        if (current != null) {
            current.save();
        }
        showList();
    }

    public void onDirty(String project, String code) {
        // 预留：自动保存可以挂这里
    }

    @Override
    public void onBackPressed() {
        if (current != null) {
            backToList();
        } else {
            super.onBackPressed();
        }
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }
}
