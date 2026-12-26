package com.mjpilot.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.util.Log;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Locale;
import java.util.Random;

/** Single-player commentary. Only public table changes can trigger speech. */
final class TableQuotes {
    enum Scene {
        ANY("通用", 0, "人生不可以重来，麻将可以。"),
        START("定缺完成", 45, ""),
        PLAY("摸牌出牌", 12, ""),
        MELD("碰牌或杠牌", 40, ""),
        WIN("自己胡牌", 85, ""),
        LOSS("自己点炮", 85, ""),
        OTHER("对手胡牌", 45, ""),
        LATE("牌墙剩 12 张以内", 65, ""),
        END("本局结束", 80, "");

        final String label, initial;
        final int chance;
        Scene(String label, int chance, String initial) {
            this.label = label;
            this.chance = chance;
            this.initial = initial;
        }
        String key() { return "quotes_" + name(); }
    }

    private static final String ENABLED = "quotes_enabled";
    private static final String TAG = "MJPilotQuotes";
    private final Activity activity;
    private final SharedPreferences prefs;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Random random = new Random();
    private TextToSpeech engine;
    private boolean active, ready, closed, warned;
    private String pending, pendingId, lastLine;
    private long nextTime;
    private JSONObject previous;

    TableQuotes(Activity activity, SharedPreferences prefs) {
        this.activity = activity;
        this.prefs = prefs;
    }

    void resume() { active = true; }
    void pause() {
        active = false;
        stop();
    }
    void reset() {
        previous = null;
        nextTime = 0;
        stop();
    }
    private void stop() {
        pending = null;
        if (engine != null && ready) engine.stop();
    }
    void close() {
        closed = true;
        stop();
        if (engine != null) engine.shutdown();
        main.removeCallbacksAndMessages(null);
    }

    private void unavailable(boolean preview) {
        if (!active || closed || (warned && !preview)) return;
        warned = true;
        Toast.makeText(activity, "无法朗读，请检查系统中文语音引擎和语音包", Toast.LENGTH_LONG).show();
    }

    private void speak(String line, String id) {
        if (!active || closed) return;
        if (engine == null) {
            pending = line;
            pendingId = id;
            engine = new TextToSpeech(activity, status -> main.post(() -> {
                if (closed) return;
                ready = status == TextToSpeech.SUCCESS && engine.setLanguage(Locale.SIMPLIFIED_CHINESE) >= 0;
                String text = pending;
                pending = null;
                if (!ready) {
                    engine.shutdown();
                    engine = null;
                    if (text != null) unavailable(pendingId.equals("preview"));
                    return;
                }
                engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String key) { Log.d(TAG, "start " + key); }
                    @Override public void onDone(String key) { Log.d(TAG, "done " + key); }
                    @Override public void onError(String key) {
                        Log.w(TAG, "speech failed " + key);
                        main.post(() -> unavailable("preview".equals(key)));
                    }
                });
                if (text != null) speak(text, pendingId);
            }));
        } else if (!ready) {
            pending = line;
            pendingId = id;
        } else if (engine.speak(line, TextToSpeech.QUEUE_FLUSH, null, id) == TextToSpeech.ERROR) {
            unavailable("preview".equals(id));
        }
    }

    private static int meldWeight(JSONObject player) {
        JSONArray melds = player.optJSONArray("melds");
        int weight = 0;
        for (int i = 0; melds != null && i < melds.length(); i++) {
            JSONObject meld = melds.optJSONObject(i);
            if (meld != null) weight += meld.optString("kind_cn").contains("杠") ? 2 : 1;
        }
        return weight;
    }

    static Scene event(JSONObject before, JSONObject now) {
        if (before == null || before.optInt("round") != now.optInt("round")
                || before.optBoolean("settled")) return null;
        JSONArray old = before.optJSONArray("players"), players = now.optJSONArray("players");
        if (old == null || players == null || old.length() != 4 || players.length() != 4) return null;
        boolean other = false, meld = false;
        for (int i = 0; i < 4; i++) {
            JSONObject p = players.optJSONObject(i), prev = old.optJSONObject(i);
            if (p == null || prev == null) return null;
            if (p.optBoolean("won") && !prev.optBoolean("won")) {
                if (i == 0) return Scene.WIN;
                if (p.optInt("win_from", -1) == 0) return Scene.LOSS;
                other = true;
            }
            if (meldWeight(p) > meldWeight(prev)) meld = true;
        }
        if (now.optBoolean("settled")) return Scene.END;
        if (other) return Scene.OTHER;
        if (meld) return Scene.MELD;
        if ("miss".equals(before.optString("phase")) && !"miss".equals(now.optString("phase")))
            return Scene.START;
        int wall = now.optInt("wall_left", -1);
        if (wall < 0 || wall >= before.optInt("wall_left")) return null;
        return wall <= 12 && before.optInt("wall_left") > 12 ? Scene.LATE : Scene.PLAY;
    }

    private static ArrayList<String> lines(String input) {
        ArrayList<String> list = new ArrayList<>();
        for (String line : input.split("\n")) {
            line = line.trim();
            if (!line.isEmpty() && !list.contains(line)) list.add(line);
        }
        return list;
    }
    private String read(Scene s) { return prefs.getString(s.key(), s.initial); }

    void update(JSONObject state) {
        Scene scene = event(previous, state);
        previous = state;
        long now = SystemClock.elapsedRealtime();
        if (scene == null || !active || !prefs.getBoolean(ENABLED, true) || now < nextTime
                || random.nextInt(100) >= scene.chance || (ready && engine.isSpeaking())) return;
        ArrayList<String> pool = lines(read(scene));
        if (pool.isEmpty()) pool = lines(read(Scene.ANY));
        if (pool.isEmpty()) return;
        if (pool.size() > 1) pool.remove(lastLine);
        lastLine = pool.get(random.nextInt(pool.size()));
        nextTime = now + 25000;
        speak(lastLine, scene.name());
    }

    void edit() {
        ScrollView scroll = new ScrollView(activity);
        LinearLayout form = new LinearLayout(activity);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(18 * activity.getResources().getDisplayMetrics().density);
        form.setPadding(pad, pad / 2, pad, pad);
        scroll.addView(form);
        Switch enabled = new Switch(activity);
        enabled.setText("牌局中随机播放");
        enabled.setChecked(prefs.getBoolean(ENABLED, true));
        form.addView(enabled);
        TextView help = new TextView(activity);
        help.setText("每行一句，点击试听随机朗读一条。场景留空时使用通用语录。自动播放间隔至少 25 秒。");
        help.setPadding(0, pad / 2, 0, pad / 2);
        form.addView(help);
        EditText[] fields = new EditText[Scene.values().length];
        for (Scene s : Scene.values()) {
            LinearLayout row = new LinearLayout(activity);
            TextView label = new TextView(activity);
            label.setText(s.label);
            label.setTextSize(16);
            row.addView(label, new LinearLayout.LayoutParams(0, -2, 1));
            Button preview = new Button(activity);
            preview.setText("试听");
            preview.setContentDescription("试听" + s.label);
            row.addView(preview);
            form.addView(row);
            EditText field = fields[s.ordinal()] = new EditText(activity);
            field.setHint(s == Scene.ANY ? "输入通用语录" : "留空使用通用语录");
            field.setContentDescription(s.label + "语录");
            field.setTextSize(15);
            field.setSingleLine(false);
            field.setText(read(s));
            form.addView(field);
            preview.setOnClickListener(v -> {
                ArrayList<String> choices = lines(field.getText().toString());
                if (choices.isEmpty()) choices = lines(fields[0].getText().toString());
                if (choices.isEmpty()) {
                    field.setError("请先输入语录");
                    return;
                }
                String line = choices.get(random.nextInt(choices.size()));
                if (line.length() > 100) field.setError("每句最多 100 字");
                else speak(line, "preview");
            });
        }
        AlertDialog dialog = new AlertDialog.Builder(activity).setTitle("罗老师语录")
                .setView(scroll).setNegativeButton("取消", null)
                .setPositiveButton("保存", null).create();
        dialog.setOnDismissListener(d -> stop());
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            SharedPreferences.Editor changes = prefs.edit().putBoolean(ENABLED, enabled.isChecked());
            for (Scene s : Scene.values()) {
                EditText field = fields[s.ordinal()];
                String value = field.getText().toString().trim();
                for (String line : lines(value)) {
                    if (line.length() > 100) {
                        field.setError("每句最多 100 字");
                        field.requestFocus();
                        return;
                    }
                }
                changes.putString(s.key(), value);
            }
            changes.apply();
            dialog.dismiss();
        });
    }
}
