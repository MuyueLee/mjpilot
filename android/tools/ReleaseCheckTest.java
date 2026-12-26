package com.mjpilot.android;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Objects;
import org.json.JSONArray;
import org.json.JSONObject;

/** Host tests. Optional argument: a GitHub releases API response file. */
public final class ReleaseCheckTest {
    private static final String CURRENT = "0.7.0-android.3";

    private static JSONObject release(String version) {
        String apk = "mjpilot-android-" + version + "-release.apk";
        JSONObject asset = new JSONObject().put("name", apk).put("state", "uploaded").put("size", 100)
                .put("digest", "sha256:" + "a".repeat(64))
                .put("browser_download_url", "https://github.com/MuyueLee/mjpilot/releases/download/v"
                        + version + "/" + apk);
        return new JSONObject().put("tag_name", "v" + version).put("assets", new JSONArray().put(asset));
    }

    private static void check(String expected, JSONObject... items) {
        JSONArray releases = new JSONArray();
        for (JSONObject item : items) releases.put(item);
        ReleaseCheck.Release found = ReleaseCheck.latest(releases, CURRENT);
        String result = found == null ? null : found.version;
        if (!Objects.equals(expected, result)) throw new AssertionError(expected + " != " + result);
    }

    public static void main(String[] args) throws Exception {
        String next = "0.7.0-android.4";
        check(null);
        check(null, release(CURRENT), release("0.6.9-android.99"));
        check(null, release("1.0.0-ios.9"), release("0.7.0-android.4-beta"), release("999999999999.0.0-android.1"));
        check(null, release(next).put("draft", true), release(next).put("prerelease", true));
        check(null, release(next).put("assets", new JSONArray()), new JSONObject());
        JSONObject unsafe = release(next);
        unsafe.getJSONArray("assets").getJSONObject(0).put("browser_download_url", "https://example.org/test.apk");
        check(null, unsafe);
        JSONObject partial = release(next);
        partial.getJSONArray("assets").getJSONObject(0).put("state", "starter");
        check(null, partial);
        check(next, release("0.7.0-ios.4"), release(next));
        check("0.7.0-android.10", release(next), release("0.7.0-android.10"), release("0.7.0-android.9"));
        check("0.10.0-android.1", release("0.10.0-android.1"), release("0.9.8-android.99"));
        check("1.0.0-android.1", release("1.0.0-android.1"), release("0.7.1-android.4"));
        JSONObject invalid = release(next);
        JSONObject file = invalid.getJSONArray("assets").getJSONObject(0);
        file.put("digest", "sha256:invalid");
        check(null, invalid);
        file.remove("digest");
        check(null, invalid);
        file.put("digest", "sha256:" + "a".repeat(64)).put("size", Long.MAX_VALUE);
        check(null, invalid);
        System.out.println("14 release checks passed");
        if (args.length > 0) {
            JSONArray real = new JSONArray(Files.readString(Paths.get(args[0])).replace("\uFEFF", ""));
            ReleaseCheck.Release found = ReleaseCheck.latest(real, CURRENT);
            String best = found == null ? null : found.version;
            System.out.println("GitHub response: " + best);
            if (best != null && ReleaseCheck.latest(real, best) != null) throw new AssertionError("repeat");
        }
    }
}
