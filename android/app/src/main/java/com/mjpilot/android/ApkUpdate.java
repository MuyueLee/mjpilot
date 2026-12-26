package com.mjpilot.android;

import android.app.DownloadManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;

/** DownloadManager owns the APK. Only a verified package may reach the installer. */
final class ApkUpdate {
    private static final String TAG = "MJPilotUpdate";
    private static final String MIME = "application/vnd.android.package-archive";
    private final Context context;
    private final SharedPreferences prefs;
    private final DownloadManager manager;
    final ReleaseCheck.Release release;
    Uri uri;
    String problem;
    boolean incompatible;

    ApkUpdate(Context app, ReleaseCheck.Release release) {
        this.context = app;
        this.release = release;
        prefs = app.getSharedPreferences("apk_update", Context.MODE_PRIVATE);
        manager = app.getSystemService(DownloadManager.class);
    }

    private long enqueue() {
        DownloadManager.Request request = new DownloadManager.Request(Uri.parse(release.url))
                .setTitle("川麻血战 " + release.version)
                .setDescription("正在下载游戏更新")
                .setMimeType(MIME)
                .setAllowedOverRoaming(false)
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE);
        long id = manager.enqueue(request);
        prefs.edit().putString("key", release.key()).putLong("download", id).apply();
        Log.d(TAG, "Downloading " + release.version);
        return id;
    }

    private int lastState, lastPct = -1;
    private int status(long id) {
        try (Cursor cursor = manager.query(new DownloadManager.Query().setFilterById(id))) {
            if (cursor == null || !cursor.moveToFirst()) return -1;
            int state = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS));
            long bytes = cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR));
            int pct = (int) (bytes * 100 / release.size);
            if (lastState != state || lastPct != pct) {
                lastState = state;
                lastPct = pct;
                Log.d(TAG, "Download " + pct + "% status=" + state + " reason="
                        + cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON)));
            }
            return state;
        }
    }

    // Keep the system job running if the Activity is closed; reconnect on next launch.
    boolean prepare() {
        long id = prefs.getLong("download", -1);
        try {
            if (release.key().equals(prefs.getString("blocked", ""))) return false;
            int previous = id == -1 ? -1 : status(id);
            if (id != -1 && (!release.key().equals(prefs.getString("key", ""))
                    || previous == DownloadManager.STATUS_FAILED || previous == -1)) {
                manager.remove(id);
                id = -1;
            }
            if (id == -1) id = enqueue();
            int delay = 1000;
            while (!Thread.currentThread().isInterrupted()) {
                int state = status(id);
                if (state == DownloadManager.STATUS_SUCCESSFUL) {
                    Uri source = manager.getUriForDownloadedFile(id);
                    if (source == null) throw new IOException("Missing APK");
                    problem = verify(source);
                    if (problem == null) {
                        uri = source;
                        Log.d(TAG, "Verified " + release.version);
                    } else {
                        Log.w(TAG, problem);
                        if (incompatible) prefs.edit().putString("blocked", release.key()).apply();
                        manager.remove(id);
                        prefs.edit().remove("download").apply();
                    }
                    return true;
                }
                if (state == DownloadManager.STATUS_FAILED || state == -1) {
                    throw new IOException("System download failed");
                }
                Thread.sleep(delay);
                delay = state == DownloadManager.STATUS_PAUSED ? 15000 : 2500;
            }
            return false;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        } catch (IOException | RuntimeException | PackageManager.NameNotFoundException e) {
            Log.w(TAG, "Update unavailable", e);
            problem = "更新下载或校验失败，请检查网络与存储空间。下次启动将自动重试。";
            return true;
        }
    }

    @SuppressWarnings("deprecation")
    private String verify(Uri source) throws IOException, PackageManager.NameNotFoundException, InterruptedException {
        File copy = File.createTempFile("release-", ".apk", context.getCacheDir());
        try {
            MessageDigest sha;
            try {
                sha = MessageDigest.getInstance("SHA-256");
            } catch (NoSuchAlgorithmException e) {
                throw new IOException(e);
            }
            long count = 0;
            try (InputStream input = context.getContentResolver().openInputStream(source);
                 FileOutputStream output = new FileOutputStream(copy)) {
                if (input == null) throw new IOException("No input");
                byte[] buffer = new byte[65536];
                int n;
                while ((n = input.read(buffer)) != -1) {
                    if (Thread.currentThread().isInterrupted()) throw new InterruptedException();
                    count += n;
                    if (count > release.size) throw new IOException("Unexpected size");
                    output.write(buffer, 0, n);
                    sha.update(buffer, 0, n);
                }
            }
            StringBuilder hex = new StringBuilder();
            for (byte b : sha.digest()) {
                hex.append(Character.forDigit((b & 255) >>> 4, 16));
                hex.append(Character.forDigit(b & 15, 16));
            }
            if (count != release.size || !release.digest.equalsIgnoreCase(hex.toString()))
                return "更新包校验失败，已丢弃文件。";
            PackageManager pm = context.getPackageManager();
            PackageInfo current = pm.getPackageInfo(context.getPackageName(), PackageManager.GET_SIGNATURES);
            PackageInfo apk = pm.getPackageArchiveInfo(copy.getPath(), PackageManager.GET_SIGNATURES);
            if (apk == null || !current.packageName.equals(apk.packageName)
                    || !release.version.equals(apk.versionName) || apk.versionCode <= current.versionCode) {
                incompatible = true;
                return "安装包与当前应用或版本不匹配，已停止更新。";
            }
            if (apk.signatures == null || apk.signatures.length == 0
                    || !Arrays.equals(current.signatures, apk.signatures)) {
                incompatible = true;
                return "新版与本机安装包签名不同，无法覆盖安装。已保留当前版本和游戏数据。";
            }
            return null;
        } finally {
            if (!copy.delete()) Log.w(TAG, "Could not clear verification cache");
        }
    }

    android.content.Intent installIntent() {
        return new android.content.Intent(android.content.Intent.ACTION_VIEW)
                .setDataAndType(uri, MIME)
                .addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
    }
}
