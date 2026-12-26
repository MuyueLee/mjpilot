package com.mjpilot.android;

import org.json.JSONArray;
import org.json.JSONObject;
import com.mjpilot.android.TableQuotes.Scene;

/** Host smoke test. Run with app debug classes, org.json and android.jar on the classpath. */
public final class TableQuotesTest {
    private static JSONObject state(int wall) {
        JSONArray players = new JSONArray();
        for (int i = 0; i < 4; i++) players.put(new JSONObject().put("melds", new JSONArray()));
        return new JSONObject().put("round", 1).put("phase", "play")
                .put("wall_left", wall).put("players", players);
    }

    private static void check(Scene expected, JSONObject before, JSONObject now) {
        Scene actual = TableQuotes.event(before, now);
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }

    public static void main(String[] args) {
        JSONObject base = state(40);
        check(null, null, base);
        check(null, base, state(40));
        check(null, base, state(55).put("round", 2));
        check(Scene.START, state(55).put("phase", "miss"), state(55));
        check(Scene.PLAY, base, state(37));
        check(Scene.LATE, state(13), state(11));
        check(Scene.PLAY, state(11), state(10));
        JSONObject meld = state(40);
        meld.getJSONArray("players").getJSONObject(1).getJSONArray("melds")
                .put(new JSONObject().put("kind_cn", "碰"));
        check(Scene.MELD, base, meld);
        JSONObject kong = new JSONObject(meld.toString());
        kong.getJSONArray("players").getJSONObject(1).getJSONArray("melds")
                .getJSONObject(0).put("kind_cn", "补杠");
        check(Scene.MELD, meld, kong);
        JSONObject win = state(39);
        win.getJSONArray("players").getJSONObject(0).put("won", true);
        check(Scene.WIN, base, win);
        check(null, win, win);
        JSONObject other = state(39);
        other.getJSONArray("players").getJSONObject(3).put("won", true).put("win_from", -1);
        check(Scene.OTHER, base, other);
        other.getJSONArray("players").getJSONObject(3).put("win_from", 0);
        check(Scene.LOSS, base, other);
        JSONObject end = state(0).put("settled", true);
        check(Scene.END, base, end);
        check(null, end, end);
        java.util.Random rng = new java.util.Random(42);
        java.util.Set<String> unique = new java.util.HashSet<>();
        for (Scene scene : Scene.values()) {
            if (scene == Scene.ANY) continue;
            String pool = scene.initial.isEmpty() ? Scene.ANY.initial : scene.initial;
            java.util.Set<String> expected = new java.util.HashSet<>(java.util.Arrays.asList(pool.split("\n")));
            String last = null;
            for (int i = 0; i < 100; i++) {
                String line = TableQuotes.choose(scene.initial, Scene.ANY.initial, last, rng);
                if (line == null || line.equals(last) || !pool.contains(line)) throw new AssertionError(scene);
                expected.remove(line);
                unique.add(line);
                last = line;
            }
            if (!expected.isEmpty()) throw new AssertionError(expected);
        }
        for (String line : unique) {
            java.io.File file = new java.io.File("android/app/src/main/assets", TableQuotes.clipPath(line));
            if (file.length() == 0) throw new AssertionError(file);
        }
        if (!TableQuotes.maleName("zh-CN-male-local") || !TableQuotes.maleName("zh-cn-x-cmn-m2-local")
                || TableQuotes.maleName("female") || TableQuotes.maleName("zh-CN-default"))
            throw new AssertionError("voice selection");
        if (unique.size() != 18) throw new AssertionError(unique);
        if (TableQuotes.choose("", "", null, rng) != null) throw new AssertionError("mute");
        java.util.Map<String, String> saved = new java.util.HashMap<>();
        for (Scene s : Scene.values()) saved.put(s.key(), "");
        saved.put(Scene.ANY.key(), "人生不可以重来，麻将可以。");
        if (!TableQuotes.isLegacyDefault(saved)) throw new AssertionError("upgrade");
        saved.put(Scene.WIN.key(), "我的语录");
        if (TableQuotes.isLegacyDefault(saved)) throw new AssertionError("custom");
        saved.put(Scene.WIN.key(), "");
        saved.put(Scene.ANY.key(), "");
        if (TableQuotes.isLegacyDefault(saved)) throw new AssertionError("silent");
        System.out.println("15 events, 18 lines, 800 draws and upgrade checks passed");
    }
}
