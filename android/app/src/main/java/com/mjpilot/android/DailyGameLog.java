package com.mjpilot.android;

import android.content.Context;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 调试用牌局日志：固定写入一个文件，每天首次使用（或跨天后的第一条日志）时整体覆盖。
 * 不提供界面入口；文件位于应用专属外部目录 logs/mjpilot-game.log，取不到外部目录时退回内部目录。
 */
public final class DailyGameLog {
    private final File file;
    private final ExecutorService exec = Executors.newSingleThreadExecutor();
    private final SimpleDateFormat dayFmt = new SimpleDateFormat("yyyy-MM-dd", Locale.US);
    private final SimpleDateFormat timeFmt = new SimpleDateFormat("HH:mm:ss.SSS", Locale.US);
    private String currentDay = "";
    private BufferedWriter writer;
    private String lastState = "";

    public DailyGameLog(Context ctx) {
        File dir = ctx.getExternalFilesDir("logs");
        if (dir == null) dir = new File(ctx.getFilesDir(), "logs");
        if (!dir.exists()) {
            //noinspection ResultOfMethodCallIgnored
            dir.mkdirs();
        }
        file = new File(dir, "mjpilot-game.log");
    }

    public String getPath() {
        return file.getAbsolutePath();
    }

    /** 让日志在跨天后尽快换新；由 Activity 在 onCreate/onResume 调用。 */
    public void ensureToday() {
        exec.execute(() -> {
            try {
                ensureDayInternal();
            } catch (IOException ignored) {
            }
        });
    }

    /** 写一条普通调试日志。 */
    public void log(String tag, String content) {
        final String body = content == null ? "" : content;
        exec.execute(() -> {
            try {
                ensureDayInternal();
                writeLine(tag, body);
            } catch (IOException ignored) {
            }
        });
    }

    /** 写一条状态快照；完全相同的连续状态不重复写。 */
    public void logState(String tag, JSONObject st) {
        if (st == null) return;
        final String json = st.toString();
        exec.execute(() -> {
            if (json.equals(lastState)) return;
            lastState = json;
            try {
                ensureDayInternal();
                writeLine(tag, json);
            } catch (IOException ignored) {
            }
        });
    }

    public void close() {
        exec.execute(this::closeWriter);
        exec.shutdown();
    }

    private void ensureDayInternal() throws IOException {
        String today = dayFmt.format(new Date());
        if (today.equals(currentDay) && writer != null) return;
        if (!today.equals(currentDay)) lastState = "";
        closeWriter();

        boolean append = false;
        if (file.exists()) {
            try (BufferedReader r = new BufferedReader(new InputStreamReader(
                    new FileInputStream(file), StandardCharsets.UTF_8))) {
                append = ("# date=" + today).equals(r.readLine());
            } catch (IOException ignored) {
                append = false;
            }
        }
        if (!append) {
            try (OutputStreamWriter w = new OutputStreamWriter(
                    new FileOutputStream(file, false), StandardCharsets.UTF_8)) {
                w.write("# date=" + today + "\n");
                w.write("# mjpilot android game log (debug only, no UI)\n");
                w.write("# 每天首次打开/恢复或跨天后第一条日志时覆盖\n");
            }
        }
        writer = new BufferedWriter(new OutputStreamWriter(
                new FileOutputStream(file, true), StandardCharsets.UTF_8));
        currentDay = today;
    }

    private void writeLine(String tag, String body) throws IOException {
        if (writer == null) return;
        writer.write(timeFmt.format(new Date()));
        writer.write(' ');
        writer.write(tag);
        writer.write(' ');
        writer.write(body);
        writer.newLine();
        writer.flush();
    }

    private void closeWriter() {
        if (writer != null) {
            try {
                writer.close();
            } catch (IOException ignored) {
            }
            writer = null;
        }
    }
}
