package com.mjpilot.android;

import android.util.Log;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.net.ssl.HttpsURLConnection;

/** Look only at public Android releases of this repository. */
final class ReleaseCheck {
    private static final String API = "https://api.github.com/repos/MuyueLee/mjpilot/releases?per_page=100&page=";
    private static final String SITE = "https://github.com/MuyueLee/mjpilot/releases/";
    private static final Pattern VERSION = Pattern.compile(
            "([0-9]{1,9})\\.([0-9]{1,9})\\.([0-9]{1,9})-android\\.([0-9]{1,9})");

    static final class Release {
        final String version, url, digest;
        final long size;

        Release(String version, String url, long size, String digest) {
            this.version = version;
            this.url = url;
            this.size = size;
            this.digest = digest;
        }

        String key() { return version + ":" + size + ":" + digest; }
    }

    static boolean newer(String candidate, String installed) {
        Matcher a = VERSION.matcher(candidate), b = VERSION.matcher(installed);
        if (!a.matches() || !b.matches()) return false;
        for (int i = 1; i <= 4; i++) {
            int x = Integer.parseInt(a.group(i)), y = Integer.parseInt(b.group(i));
            if (x != y) return x > y;
        }
        return false;
    }

    static Release latest(JSONArray releases, String installed) {
        String best = installed;
        Release result = null;
        for (int i = 0; i < releases.length(); i++) {
            JSONObject release = releases.optJSONObject(i);
            if (release == null || release.optBoolean("draft") || release.optBoolean("prerelease")) continue;
            String tag = release.optString("tag_name");
            if (!tag.startsWith("v") || !newer(tag.substring(1), best)) continue;
            String version = tag.substring(1);
            JSONArray assets = release.optJSONArray("assets");
            String apk = "mjpilot-android-" + version + "-release.apk";
            for (int j = 0; assets != null && j < assets.length(); j++) {
                JSONObject asset = assets.optJSONObject(j);
                if (asset != null && apk.equals(asset.optString("name"))
                        && "uploaded".equals(asset.optString("state")) && asset.optLong("size") > 0
                        && (SITE + "download/" + tag + "/" + apk).equals(asset.optString("browser_download_url"))) {
                    String digest = asset.optString("digest", "");
                    if (asset.optLong("size") > 256L * 1024 * 1024
                            || !digest.matches("sha256:[a-fA-F0-9]{64}")) continue;
                    result = new Release(version, asset.optString("browser_download_url"),
                            asset.optLong("size"), digest.substring(7));
                    best = version;
                    break;
                }
            }
        }
        return result;
    }

    private static JSONArray fetch(int page) throws IOException, JSONException {
        HttpsURLConnection connection = (HttpsURLConnection) new URL(API + page).openConnection();
        try {
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(5000);
            connection.setReadTimeout(6000);
            connection.setRequestProperty("Accept", "application/vnd.github+json");
            connection.setRequestProperty("User-Agent", "MJPilot-Android/" + BuildConfig.VERSION_NAME);
            int status = connection.getResponseCode();
            if (status != 200) throw new IOException("HTTP " + status);
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    connection.getInputStream(), StandardCharsets.UTF_8))) {
                StringBuilder data = new StringBuilder();
                char[] buf = new char[8192];
                int n;
                while ((n = reader.read(buf)) != -1) {
                    if (data.length() + n > 4 * 1024 * 1024) throw new IOException("Release list too large");
                    data.append(buf, 0, n);
                }
                return new JSONArray(data.toString());
            }
        } finally {
            connection.disconnect();
        }
    }

    static Release check() {
        Release best = null;
        try {
            for (int page = 1; !Thread.currentThread().isInterrupted(); page++) {
                JSONArray releases = fetch(page);
                Release found = latest(releases, best == null ? BuildConfig.VERSION_NAME : best.version);
                if (found != null) best = found;
                if (releases.length() < 100) break;
            }
            Log.d("MJPilotUpdate", "installed=" + BuildConfig.VERSION_NAME + " update=" + (best == null ? "none" : best.version));
        } catch (IOException | JSONException e) {
            Log.d("MJPilotUpdate", "Check unavailable: " + e.getMessage());
        } catch (RuntimeException e) {
            Log.d("MJPilotUpdate", "Check unavailable: " + e.getMessage());
        }
        return best;
    }
}
