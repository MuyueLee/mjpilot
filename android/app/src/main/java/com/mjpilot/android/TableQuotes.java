package com.mjpilot.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.res.AssetFileDescriptor;
import android.media.MediaPlayer;
import android.speech.tts.Voice;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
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
        ANY("通用", 0, "不在乎工作环境，专心致志。\n牌好牌坏都努力往更好的方向整。\n静音模式，观棋不语，不乱说话干扰出牌。"),
        START("定缺完成", 45, "随叫随到，从不拖拖拉拉。\n最最主要的是始终抱着赢的心态。"),
        PLAY("摸牌出牌", 12, ""),
        MELD("碰牌或杠牌", 40, "手不乱动，不乱摸牌、不偷看、不乱碰吃！\n放下个人素质，享受缺德人生。"),
        WIN("自己胡牌", 85, "欧皇附体！\nHigh Light!"),
        LOSS("自己点炮", 85, "不抱怨，经常反省自己，唉，又错了！\n情绪稳定 MAX，输赢心态平稳，绝不迁怒他人。"),
        OTHER("对手胡牌", 45, "公平公正，规则统一，绝不占便宜！\n永不言败，推倒再来。"),
        LATE("牌墙剩 12 张以内", 65, "最主要是从不嫌弃工作时间太长。\n人生又何尝不是如此呢？"),
        END("本局结束", 80, "人生不能重来，但麻将可以。\n牌品如人品，输赢皆坦诚。\n大气老板，输了全买单，赢了不刁难！");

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
    private static final String LIBRARY_VERSION = "quotes_library_version";
    private static final String TAG = "MJPilotQuotes";
    private final Activity activity;
    private final SharedPreferences prefs;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Random random = new Random();
    private TextToSpeech engine;
    private MediaPlayer clip;
    private boolean active, ready, closed, warned;
    private String pending, pendingId, lastLine;
    private long nextTime;
    private JSONObject previous;

    TableQuotes(Activity activity, SharedPreferences prefs) {
        this.activity = activity;
        this.prefs = prefs;
        // 旧版点保存会把默认值和空场景一起写入。仅迁移整套未修改的旧默认值。
        if (!prefs.contains(LIBRARY_VERSION)) {
            SharedPreferences.Editor changes = prefs.edit();
            if (isLegacyDefault(prefs.getAll())) {
                for (Scene scene : Scene.values()) changes.remove(scene.key());
            }
            changes.putInt(LIBRARY_VERSION, 2).apply();
        }
    }

    static boolean isLegacyDefault(java.util.Map<String, ?> saved) {
        for (Scene scene : Scene.values()) {
            String old = scene == Scene.ANY ? "人生不可以重来，麻将可以。" : "";
            if (saved.containsKey(scene.key()) && !old.equals(saved.get(scene.key()))) return false;
        }
        return true;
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
        releaseClip();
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

    static String clipPath(String line) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(line.getBytes(StandardCharsets.UTF_8));
            StringBuilder path = new StringBuilder("male_quotes/");
            for (byte b : digest) {
                path.append(Character.forDigit((b & 255) >>> 4, 16));
                path.append(Character.forDigit(b & 15, 16));
            }
            return path.append(".ogg").toString();
        } catch (NoSuchAlgorithmException e) {
            throw new AssertionError(e);
        }
    }

    private void releaseClip() {
        if (clip != null) {
            clip.release();
            clip = null;
        }
    }

    private void speak(String line, String id) {
        if (!active || closed) return;
        stop();
        // Match by full text so edited lines never play a stale recording.
        try (AssetFileDescriptor fd = activity.getAssets().openFd(clipPath(line))) {
            clip = new MediaPlayer();
            clip.setDataSource(fd.getFileDescriptor(), fd.getStartOffset(), fd.getLength());
            clip.setOnPreparedListener(player -> {
                if (clip != player || !active || closed) return;
                player.start();
                Log.d(TAG, "start Kangkang " + id);
            });
            clip.setOnCompletionListener(player -> {
                if (clip != player) return;
                Log.d(TAG, "done Kangkang " + id);
                releaseClip();
            });
            clip.setOnErrorListener((player, what, extra) -> {
                if (clip == player) {
                    releaseClip();
                    speakCustom(line, id);
                }
                return true;
            });
            clip.prepareAsync();
        } catch (IOException | IllegalArgumentException | IllegalStateException e) {
            releaseClip();
            speakCustom(line, id);
        }
    }

    static boolean maleName(String name) {
        String lower = name.toLowerCase(Locale.ROOT);
        return !lower.contains("female") && !lower.contains("女")
                && (lower.contains("男") || lower.contains("kangkang")
                    || lower.matches(".*(^|[^a-z])(male|man|m[0-9]*)([^a-z]|$).*"));
    }

    private void selectMaleVoice() {
        java.util.Set<Voice> voices = engine.getVoices();
        if (voices == null) return;
        Voice best = null;
        for (Voice voice : voices) {
            Locale locale = voice.getLocale();
            if (!"zh".equals(locale.getLanguage()) || (!locale.getCountry().isEmpty()
                    && !"CN".equals(locale.getCountry())) || !maleName(voice.getName())) continue;
            if (best == null || (best.isNetworkConnectionRequired() && !voice.isNetworkConnectionRequired())
                    || (best.isNetworkConnectionRequired() == voice.isNetworkConnectionRequired()
                        && voice.getQuality() > best.getQuality())) best = voice;
        }
        if (best != null) engine.setVoice(best);
    }

    private void speakCustom(String line, String id) {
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
                selectMaleVoice();
                engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override public void onStart(String key) { Log.d(TAG, "start " + key); }
                    @Override public void onDone(String key) { Log.d(TAG, "done " + key); }
                    @Override public void onError(String key) {
                        Log.w(TAG, "speech failed " + key);
                        main.post(() -> unavailable("preview".equals(key)));
                    }
                });
                if (text != null) speakCustom(text, pendingId);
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

    static String choose(String specific, String general, String last, Random rng) {
        ArrayList<String> pool = lines(specific);
        if (pool.isEmpty()) pool = lines(general);
        if (pool.isEmpty()) return null;
        if (pool.size() > 1) pool.remove(last);
        return pool.get(rng.nextInt(pool.size()));
    }

    void update(JSONObject state) {
        Scene scene = event(previous, state);
        previous = state;
        long now = SystemClock.elapsedRealtime();
        if (scene == null || !active || !prefs.getBoolean(ENABLED, true) || now < nextTime
                || clip != null || random.nextInt(100) >= scene.chance || (ready && engine.isSpeaking())) return;
        String selected = choose(read(scene), read(Scene.ANY), lastLine, random);
        if (selected == null) return;
        lastLine = selected;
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
        help.setText("内置语录使用普通话男声，自定义语录优先使用系统男声。每行一句，场景留空使用通用语录。播放间隔至少 25 秒。");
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
                .setNeutralButton("恢复默认", null)
                .setPositiveButton("保存", null).create();
        dialog.setOnDismissListener(d -> stop());
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v -> {
            for (Scene s : Scene.values()) fields[s.ordinal()].setText(s.initial);
            scroll.fullScroll(ScrollView.FOCUS_UP);
        });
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
                if (value.equals(s.initial)) changes.remove(s.key());
                else changes.putString(s.key(), value);
            }
            changes.apply();
            dialog.dismiss();
        });
    }
}
