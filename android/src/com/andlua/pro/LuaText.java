package com.andlua.pro;

import java.util.HashMap;
import java.util.Map;

/** LuaJ 只认 ASCII 标识符，把中文名统一换成短名，同时避开字符串和注释 */
public final class LuaText {

    private LuaText() {
    }

    public static String asciify(String src) {
        StringBuilder out = new StringBuilder(src.length() + 64);
        Map<String, String> pool = new HashMap<>();
        int n = src.length();
        int i = 0;
        while (i < n) {
            char c = src.charAt(i);
            // 注释
            if (c == '-' && i + 1 < n && src.charAt(i + 1) == '-') {
                int end = src.indexOf('\n', i);
                if (end < 0) {
                    out.append(src, i, n);
                    break;
                }
                out.append(src, i, end);
                i = end;
                continue;
            }
            // 长括号字符串
            if (c == '[') {
                int eq = 0;
                int j = i + 1;
                while (j < n && src.charAt(j) == '=') {
                    eq++;
                    j++;
                }
                if (j < n && src.charAt(j) == '[') {
                    String close = "]" + repeat('=', eq) + "]";
                    int end = src.indexOf(close, j + 1);
                    int stop = end < 0 ? n : end + close.length();
                    out.append(src, i, stop);
                    i = stop;
                    continue;
                }
            }
            // 引号字符串
            if (c == '"' || c == '\'') {
                int j = i + 1;
                while (j < n) {
                    char d = src.charAt(j);
                    if (d == '\\') {
                        j += 2;
                        continue;
                    }
                    if (d == c) {
                        j++;
                        break;
                    }
                    j++;
                }
                out.append(src, i, Math.min(j, n));
                i = Math.min(j, n);
                continue;
            }
            // 标识符
            if (isIdent(c)) {
                int j = i;
                boolean hasCn = false;
                while (j < n && isIdent(src.charAt(j))) {
                    if (isCn(src.charAt(j))) {
                        hasCn = true;
                    }
                    j++;
                }
                String word = src.substring(i, j);
                if (hasCn) {
                    String rep = pool.get(word);
                    if (rep == null) {
                        rep = "_z" + Integer.toHexString(word.hashCode());
                        pool.put(word, rep);
                    }
                    out.append(rep);
                } else {
                    out.append(word);
                }
                i = j;
                continue;
            }
            out.append(c);
            i++;
        }
        return out.toString();
    }

    private static boolean isIdent(char c) {
        return Character.isLetterOrDigit(c) || c == '_';
    }

    private static boolean isCn(char c) {
        return c > 127;
    }

    private static String repeat(char c, int n) {
        StringBuilder sb = new StringBuilder(n);
        for (int i = 0; i < n; i++) {
            sb.append(c);
        }
        return sb.toString();
    }
}
