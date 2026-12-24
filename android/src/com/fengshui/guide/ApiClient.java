package com.fengshui.guide;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/** Tiny HTTP client for the local analysis backend. */
final class ApiClient {
    interface Progress { void onProgress(long sent, long total); }

    static final String PREFS = "fengshui_prefs";
    static final String KEY_URL = "server_url";
    static final String KEY_HISTORY = "history";
    /** Placeholder for first launch; the real address of your own server is entered in Settings. */
    static final String DEFAULT_URL = "http://192.168.1.100:8790";
    static final String VERSION = "0.2.0";

    private ApiClient() {}

    static String normalize(String u) {
        if (u == null) return DEFAULT_URL;
        u = u.trim();
        if (u.isEmpty()) return DEFAULT_URL;
        if (!u.startsWith("http://") && !u.startsWith("https://")) u = "http://" + u;
        while (u.endsWith("/")) u = u.substring(0, u.length() - 1);
        return u;
    }

    static String baseUrl(Context c) {
        SharedPreferences sp = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        return normalize(sp.getString(KEY_URL, DEFAULT_URL));
    }

    static void setBaseUrl(Context c, String u) {
        c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_URL, normalize(u)).apply();
    }

    static String hostLabel(Context c) {
        String b = baseUrl(c);
        String s = b.replaceFirst("^https?://", "");
        return s.length() > 26 ? s.substring(0, 24) + "…" : s;
    }

    private static String readAll(InputStream is) throws IOException {
        if (is == null) return "";
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
        is.close();
        return new String(bos.toByteArray(), StandardCharsets.UTF_8);
    }

    static JSONObject getJson(String url, int timeoutMs) throws Exception {
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setConnectTimeout(Math.min(timeoutMs, 8000));
        conn.setReadTimeout(timeoutMs);
        conn.setRequestMethod("GET");
        conn.setRequestProperty("Accept", "application/json");
        conn.setRequestProperty("User-Agent", "fengshui-android/" + VERSION);
        int code = conn.getResponseCode();
        String body = readAll(code >= 400 ? conn.getErrorStream() : conn.getInputStream());
        conn.disconnect();
        if (code < 200 || code >= 300) throw new IOException("HTTP " + code + " " + body);
        return new JSONObject(body);
    }

    static JSONObject health(String base) throws Exception {
        return getJson(base + "/api/health", 5000);
    }

    static JSONObject getJob(String base, String id) throws Exception {
        return getJson(base + "/api/jobs/" + id, 12000);
    }

    static JSONArray getJobs(String base) throws Exception {
        return getJson(base + "/api/jobs", 8000).optJSONArray("jobs");
    }

    /** Build the style query string shared by /api/jobs and /api/jobs/{id}/reanalyze. */
    static String styleQuery(String style, String sitting, int period) {
        if (style == null || style.isEmpty()) style = "modern";
        StringBuilder sb = new StringBuilder("style=").append(style);
        if (sitting != null && !sitting.isEmpty()) {
            try {
                sb.append("&sitting=").append(java.net.URLEncoder.encode(sitting, "UTF-8"));
            } catch (Exception ignored) {}
        }
        if (period > 0) sb.append("&period=").append(period);
        return sb.toString();
    }

    /** POST the raw MP4 body to /api/jobs. Returns the created job JSON. */
    static JSONObject upload(String base, File file, String style, String sitting, int period, Progress cb) throws Exception {
        String url = base + "/api/jobs?" + styleQuery(style, sitting, period);
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(180000);
        conn.setRequestProperty("Content-Type", "video/mp4");
        conn.setRequestProperty("User-Agent", "fengshui-android/" + VERSION);
        long total = file.length();
        conn.setFixedLengthStreamingMode(total);
        try (OutputStream os = conn.getOutputStream(); FileInputStream fis = new FileInputStream(file)) {
            byte[] buf = new byte[64 * 1024];
            long sent = 0;
            int n;
            while ((n = fis.read(buf)) > 0) {
                os.write(buf, 0, n);
                sent += n;
                if (cb != null) cb.onProgress(sent, total);
            }
            os.flush();
        }
        int code = conn.getResponseCode();
        String body = readAll(code >= 400 ? conn.getErrorStream() : conn.getInputStream());
        conn.disconnect();
        if (code < 200 || code >= 300) throw new IOException("服务器返回 " + code + "：" + body);
        return new JSONObject(body);
    }

    /** Re-run analysis on an existing server-side video with a different report style. */
    static JSONObject reanalyze(String base, String sourceId, String style, String sitting, int period) throws Exception {
        String url = base + "/api/jobs/" + sourceId + "/reanalyze?" + styleQuery(style, sitting, period);
        HttpURLConnection conn = (HttpURLConnection) new URL(url).openConnection();
        conn.setRequestMethod("POST");
        conn.setDoOutput(true);
        conn.setConnectTimeout(8000);
        conn.setReadTimeout(30000);
        conn.setRequestProperty("Content-Type", "application/json");
        conn.setRequestProperty("User-Agent", "fengshui-android/" + VERSION);
        conn.setFixedLengthStreamingMode(0);
        try (OutputStream os = conn.getOutputStream()) {
            os.flush();
        }
        int code = conn.getResponseCode();
        String body = readAll(code >= 400 ? conn.getErrorStream() : conn.getInputStream());
        conn.disconnect();
        if (code < 200 || code >= 300) throw new IOException("服务器返回 " + code + "：" + body);
        return new JSONObject(body);
    }

    // ---------------------------------------------------------------- local history
    static JSONArray history(Context c) {
        SharedPreferences sp = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        try {
            return new JSONArray(sp.getString(KEY_HISTORY, "[]"));
        } catch (Exception e) {
            return new JSONArray();
        }
    }

    static void addHistory(Context c, String id, String title, String base, String styleLabel) {
        try {
            JSONArray old = history(c);
            JSONArray out = new JSONArray();
            JSONObject item = new JSONObject();
            item.put("id", id);
            item.put("title", title == null || title.isEmpty() ? "陪你看宅报告" : title);
            item.put("base", base);
            item.put("time", System.currentTimeMillis());
            if (styleLabel != null && !styleLabel.isEmpty()) item.put("style_label", styleLabel);
            out.put(item);
            for (int i = 0; i < old.length() && out.length() < 30; i++) {
                JSONObject o = old.optJSONObject(i);
                if (o == null) continue;
                if (id.equals(o.optString("id"))) continue;
                out.put(o);
            }
            c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putString(KEY_HISTORY, out.toString()).apply();
        } catch (Exception ignored) {}
    }
}
