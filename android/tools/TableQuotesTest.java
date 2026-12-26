package com.mjpilot.android;

import org.json.JSONArray;
import org.json.JSONObject;
import com.mjpilot.android.TableQuotes.Scene;

/** Host smoke test. Run with app debug classes, org.json and android.jar on the classpath. */
public final class TableQuotesTest {
    private static JSONObject state(int wall) throws Exception {
        JSONArray players = new JSONArray();
        for (int i = 0; i < 4; i++) players.put(new JSONObject().put("melds", new JSONArray()));
        return new JSONObject().put("round", 1).put("phase", "play")
                .put("wall_left", wall).put("players", players);
    }

    private static void check(Scene expected, JSONObject before, JSONObject now) throws Exception {
        Scene actual = TableQuotes.event(before, now);
        if (expected != actual) throw new AssertionError(expected + " != " + actual);
    }

    public static void main(String[] args) throws Exception {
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
        System.out.println("15 checks passed");
    }
}
