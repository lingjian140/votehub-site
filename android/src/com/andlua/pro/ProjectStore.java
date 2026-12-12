package com.andlua.pro;

import android.content.Context;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class ProjectStore {

    private final File root;

    public ProjectStore(Context c) {
        root = new File(c.getFilesDir(), "projects");
        if (!root.exists()) {
            root.mkdirs();
        }
    }

    public List<String> list() {
        List<String> out = new ArrayList<>();
        File[] fs = root.listFiles();
        if (fs != null) {
            for (File f : fs) {
                if (f.isDirectory()) {
                    out.add(f.getName());
                }
            }
        }
        Collections.sort(out);
        return out;
    }

    public File file(String name) {
        return new File(new File(root, name), "main.lua");
    }

    public void create(String name, String code) throws IOException {
        File f = file(name);
        File dir = f.getParentFile();
        if (dir != null && !dir.exists()) {
            dir.mkdirs();
        }
        if (!f.exists() && !f.createNewFile()) {
            throw new IOException("create failed");
        }
        write(name, code);
    }

    public String read(String name) throws IOException {
        return readText(file(name));
    }

    public void write(String name, String code) throws IOException {
        Writer w = new OutputStreamWriter(new FileOutputStream(file(name)), "UTF-8");
        try {
            w.write(code);
        } finally {
            w.close();
        }
    }

    public void delete(String name) {
        deleteTree(new File(root, name));
    }

    private void deleteTree(File f) {
        File[] fs = f.listFiles();
        if (fs != null) {
            for (File c : fs) {
                deleteTree(c);
            }
        }
        f.delete();
    }

    public static String readText(File f) throws IOException {
        InputStream in = new FileInputStream(f);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        try {
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
        } finally {
            in.close();
        }
        return new String(out.toByteArray(), "UTF-8");
    }

    public static String readAsset(Context c, String name) throws IOException {
        InputStream in = c.getAssets().open(name);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        try {
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
        } finally {
            in.close();
        }
        return new String(out.toByteArray(), "UTF-8");
    }
}
