package com.mjpilot.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.widget.EditText;
import android.widget.ArrayAdapter;
import android.widget.Spinner;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import android.util.AtomicFile;
import org.json.JSONArray;
import org.json.JSONException;
import java.nio.charset.StandardCharsets;
import android.widget.LinearLayout;

import com.chaquo.python.android.PyApplication;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** 单 Activity：主页 / 牌桌 / 结算都在 GameView 里自绘。 */
public class MainActivity extends Activity implements GameView.Listener {
    private static final String[] LEVELS = {"easy", "normal", "hard"};
    private static final String[] LEVEL_NAMES = {"简单", "普通", "困难"};

    private GameView view;
    private Thread updateThread;
    private ApkUpdate pendingUpdate;
    private ApkUpdate awaitingPermission;
    private boolean resumed;
    private TableQuotes quotes;
    private BridgeClient bridge;
    private DailyGameLog gameLog;
    private SharedPreferences prefs;
    private int aiLevel = 1;
    private boolean exchangeThree = false;
    private boolean noPingHu;
    private boolean busy = false;
    private boolean onlineMode = false;
    private boolean previewMode = false;
    private boolean pollScheduled = false;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private final Runnable pollTick = new Runnable() {
        @Override public void run() {
            pollScheduled = false;
            if (!onlineMode || bridge == null) return;
            bridge.call("online_state", new BridgeClient.Callback() {
                @Override public void onState(JSONObject st) {
                    handleOnlineState(st);
                    schedulePoll();
                }
                @Override public void onError(String msg) {
                    if (gameLog != null) gameLog.log("ERROR", "poll: " + msg);
                    if (view != null) view.flash("连接状态异常：" + msg);
                    schedulePoll();
                }
            });
        }
    };
    private final Runnable autoTick = new Runnable() {
        @Override public void run() {
            if (busy || view == null) return;
            if (view.isWinBlocking()) return;            // 胡牌确认期间冻结电脑推进
            if (!view.isManaged() || view.isSettled() || view.isHome()) return;
            if (view.isAiOnly()) return;                 // 人类已胡：交给 aiTick 逐张推进
            onAutoStep();
        }
    };
    /** 人类胡牌后，让其他玩家按顺序出牌：每 200ms 推进一步（约 2 倍速）。 */
    private final Runnable aiTick = new Runnable() {
        @Override public void run() {
            if (busy || view == null) return;
            if (view.isWinBlocking()) return;            // 胡牌确认期间不推进剩余牌局
            if (onlineMode || view.isSettled() || view.isHome() || view.isLobby()) return;
            if (!view.isAiOnly()) return;
            busy = true;
            bridge.call("ai_step", new BridgeClient.Callback() {
                @Override public void onState(JSONObject st) { done(st); }
                @Override public void onError(String msg) {
                    busy = false;
                    view.setBusy(false);
                    view.flash("出错了：" + msg);
                }
            });
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.parseColor("#0A3324"));
        getWindow().setNavigationBarColor(Color.parseColor("#0A3324"));
        prefs = getSharedPreferences("mjpilot", MODE_PRIVATE);
        aiLevel = prefs.getInt("ai_level", 1);
        if (aiLevel < 0 || aiLevel > 2) aiLevel = 1;
        noPingHu = prefs.getBoolean("no_ping_hu", false);
        exchangeThree = prefs.getBoolean("exchange_three", false);
        gameLog = new DailyGameLog(this);
        gameLog.log("APP_START", "version=" + BuildConfig.VERSION_NAME
                + " level=" + LEVEL_NAMES[aiLevel] + " exchange=" + exchangeThree
                + " path=" + gameLog.getPath());

        quotes = new TableQuotes(this, prefs);
        view = new GameView(this);
        view.setListener(this);
        view.setAiLevelName(LEVEL_NAMES[aiLevel]);
        view.setExchangeThree(exchangeThree);
        view.setNoPingHu(noPingHu);
        setContentView(view);
        previewMode = BuildConfig.DEBUG && getIntent().getBooleanExtra("preview", false);
        bridge = new BridgeClient();
        if (!previewMode) {
            updateThread = new Thread(() -> {
                ReleaseCheck.Release release = ReleaseCheck.check();
                if (release == null || Thread.currentThread().isInterrupted()) return;
                ApkUpdate update = new ApkUpdate(getApplicationContext(), release);
                if (!update.prepare() || Thread.currentThread().isInterrupted()) return;
                runOnUiThread(() -> {
                    if (isDestroyed() || isFinishing()) return;
                    pendingUpdate = update;
                    showUpdateIfHome();
                });
            }, "mjpilot-release-check");
            updateThread.start();
        }
        if (previewMode) {
            String pkind = getIntent().getStringExtra("pkind");
            if (pkind == null || pkind.isEmpty()) pkind = "window";
            if ("win".equals(pkind)) {
                // 先用普通牌桌建立“已胡”基线，再注入一炮双响，验证播报/队列。
                loadPreview("table", new Runnable() {
                    @Override public void run() { loadPreview("win", null); }
                });
            } else {
                loadPreview(pkind, null);
            }
        }
        if (BuildConfig.DEBUG && getIntent().getBooleanExtra("selftest", false)) {
            String vectorsDir = getIntent().getStringExtra("vectors_dir");
            if (vectorsDir == null || vectorsDir.isEmpty()) {
                File dir = new File(getFilesDir(), "vectors");
                copyAssetTree("vectors", dir);
                vectorsDir = dir.getAbsolutePath();
            }
            final String vd = vectorsDir;
            bridge.call("selftest", new BridgeClient.Callback() {
                @Override public void onState(JSONObject st) {
                    busy = false;
                    view.setBusy(false);
                    showUpdateIfHome();
                    if (gameLog != null) gameLog.log("SELFTEST", st.toString());
                    boolean ok = st.optBoolean("ok", false);
                    view.flash(ok ? "契约自检通过：" + st.optInt("passed")
                            : "契约自检失败：" + st.optInt("failed"));
                }
                @Override public void onError(String msg) {
                    busy = false;
                    view.setBusy(false);
                    showUpdateIfHome();
                    if (gameLog != null) gameLog.log("SELFTEST_ERROR", "dir=" + vd + " " + msg);
                    view.flash("契约自检异常：" + msg);
                }
            }, vd);
        }
    }

    private void loadPreview(String kind, final Runnable after) {
        bridge.call("debug_preview", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) {
                done(st);
                if (after != null) uiHandler.postDelayed(after, 3000);
            }
            @Override public void onError(String msg) { failed(msg); }
        }, kind);
    }

    /** 把 APK assets 里的契约向量复制到内部可读目录（debug selftest 用）。 */
    private void copyAssetTree(String assetPath, File dest) {
        AssetManager am = getAssets();
        try {
            String[] names = am.list(assetPath);
            if (names == null) return;
            if (!dest.exists()) dest.mkdirs();
            for (String name : names) {
                String childPath = assetPath + "/" + name;
                File out = new File(dest, name);
                try (InputStream in = am.open(childPath)) {
                    File parent = out.getParentFile();
                    if (parent != null) parent.mkdirs();
                    try (FileOutputStream fos = new FileOutputStream(out)) {
                        byte[] buf = new byte[8192];
                        int n;
                        while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
                    }
                } catch (IOException maybeDir) {
                    copyAssetTree(childPath, out);
                }
            }
        } catch (IOException ignored) {
        }
    }

    private void showUpdateIfHome() {
        if (pendingUpdate == null || !resumed || !hasWindowFocus() || isFinishing()
                || isDestroyed() || busy || onlineMode || view == null || !view.isHome()) return;
        ApkUpdate update = pendingUpdate;
        pendingUpdate = null;
        if (update.problem != null) {
            new AlertDialog.Builder(this).setTitle("更新未完成").setMessage(update.problem)
                    .setPositiveButton("知道了", null).show();
            return;
        }
        new AlertDialog.Builder(this)
                .setTitle("更新已下载")
                .setMessage("当前版本  " + BuildConfig.VERSION_NAME + "\n新版本  " + update.release.version
                        + "\n\n安装包已校验。现在交给系统安装吗？")
                .setNegativeButton("稍后再说", null)
                .setPositiveButton("立即安装", (dialog, which) -> installUpdate(update)).show();
    }

    private void installUpdate(ApkUpdate update) {
        try {
            if (android.os.Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
                awaitingPermission = update;
                startActivityForResult(new android.content.Intent(
                        android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        android.net.Uri.parse("package:" + getPackageName())), 401);
                return;
            }
            startActivity(update.installIntent());
        } catch (android.content.ActivityNotFoundException | SecurityException e) {
            awaitingPermission = null;
            Toast.makeText(this, "系统无法打开安装器，请检查安装权限。", Toast.LENGTH_LONG).show();
        }
    }

    @Override protected void onActivityResult(int request, int result, android.content.Intent data) {
        super.onActivityResult(request, result, data);
        if (request != 401 || awaitingPermission == null) return;
        ApkUpdate update = awaitingPermission;
        awaitingPermission = null;
        if (android.os.Build.VERSION.SDK_INT >= 26 && getPackageManager().canRequestPackageInstalls()) {
            installUpdate(update);
        } else {
            Toast.makeText(this, "未允许安装，已保留当前版本。", Toast.LENGTH_SHORT).show();
        }
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) showUpdateIfHome();
    }

    @Override
    protected void onResume() {
        super.onResume();
        quotes.resume();
        resumed = true;
        showUpdateIfHome();
        if (gameLog != null) gameLog.ensureToday();
    }

    @Override
    protected void onPause() {
        resumed = false;
        quotes.pause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (updateThread != null) updateThread.interrupt();
        quotes.close();
        super.onDestroy();
        uiHandler.removeCallbacks(autoTick);
        uiHandler.removeCallbacks(aiTick);
        uiHandler.removeCallbacks(pollTick);
        if (onlineMode && bridge != null) {
            try { bridge.call("online_close", new BridgeClient.Callback() {
                @Override public void onState(JSONObject st) {}
                @Override public void onError(String msg) {}
            }); } catch (Throwable ignored) {}
        }
        if (gameLog != null) {
            gameLog.log("APP_STOP", "");
            gameLog.close();
        }
        if (bridge != null) bridge.shutdown();
    }

    @Override
    public void onBackPressed() {
        if (view == null || !view.handleBack()) super.onBackPressed();
    }

    // ------------------------------------------------------------ View -> Activity
    @Override
    public void onStartGame() {
        if (busy) return;
        busy = true;
        quotes.reset();
        view.showBusy(true, "正在发牌…");
        // 调试构建支持 --el seed N 固定种子（仅用于复现/验证，正式包恒为随机）
        long seedArg = -1;
        if (BuildConfig.DEBUG) {
            long s = getIntent().getLongExtra("seed", -1);
            if (s >= 0 && s < (1L << 31)) seedArg = s;
        }
        if (gameLog != null) {
            gameLog.log("START_GAME", "level=" + LEVELS[aiLevel] + " exchange=" + exchangeThree
                    + " seed=" + seedArg);
        }
        bridge.call("create_table", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        }, getFilesDir().getAbsolutePath(), LEVELS[aiLevel], seedArg, exchangeThree, noPingHu);
    }

    @Override
    public void onAction(String kind, int tile, int suit) {
        if (busy) return;
        if (previewMode && "pass".equals(kind)) return;  // 预览倒计时没有真实牌桌，不发送 pass
        if (gameLog != null) {
            gameLog.log("ACTION", "name=" + kind + " tile=" + tile + " suit=" + suit
                    + " online=" + onlineMode);
        }
        busy = true;
        view.showBusy(true, null);
        if (onlineMode) {
            onlineCall("act", kind, tile, suit);
            return;
        }
        bridge.call("act", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        }, kind, tile, suit);
    }

    @Override
    public void onExchange(int[] tiles) {
        if (busy) return;
        if (gameLog != null) {
            gameLog.log("ACTION", "name=exchange tiles=" + tilesCsv(tiles)
                    + " online=" + onlineMode);
        }
        busy = true;
        view.showBusy(true, null);
        String csv = tilesCsv(tiles);
        if (onlineMode) {
            onlineCall("act", "exchange", -1, -1, csv);
            return;
        }
        bridge.call("act", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        }, "exchange", -1, -1, csv);
    }

    @Override
    public void onToggleExchangeThree() {
        exchangeThree = !exchangeThree;
        if (gameLog != null) gameLog.log("TOGGLE_EXCHANGE", "on=" + exchangeThree);
        prefs.edit().putBoolean("exchange_three", exchangeThree).apply();
        view.setExchangeThree(exchangeThree);
    }

    @Override
    public void onToggleNoPingHu() {
        noPingHu = !noPingHu;
        prefs.edit().putBoolean("no_ping_hu", noPingHu).apply();
        view.setNoPingHu(noPingHu);
        Toast.makeText(this, noPingHu ? "零番不能接炮，自摸正常收分" : "单机允许零番胡牌",
                Toast.LENGTH_SHORT).show();
    }

    private static String tilesCsv(int[] tiles) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < tiles.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(tiles[i]);
        }
        return sb.toString();
    }

    @Override
    public void onAutoStep() {
        if (busy) return;
        if (view != null && view.isWinBlocking()) return;
        if (gameLog != null) gameLog.log("AUTO_STEP", "");
        busy = true;
        bridge.call("auto_step", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        });
    }

    @Override
    public void onNextRound() {
        if (busy) return;
        if (gameLog != null) gameLog.log("NEXT_ROUND", "online=" + onlineMode);
        if (onlineMode) { onOnlineAgain(); return; }
        busy = true;
        view.showBusy(true, "正在洗牌…");
        bridge.call("next_round", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        });
    }

    @Override
    public void onPickLevel() {
        new AlertDialog.Builder(this)
                .setTitle("电脑难度")
                .setSingleChoiceItems(LEVEL_NAMES, aiLevel, (dialog, which) -> {
                    aiLevel = which;
                    if (gameLog != null) gameLog.log("PICK_LEVEL", LEVELS[which]);
                    prefs.edit().putInt("ai_level", which).apply();
                    view.setAiLevelName(LEVEL_NAMES[which]);
                    dialog.dismiss();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    @Override
    public void onQuoteSettings() { quotes.edit(); }

    @Override
    public void onLeaveTable() {
        quotes.reset();
        uiHandler.post(this::showUpdateIfHome);
    }

    @Override
    public void onEditOpponents() {
        AtomicFile file = new AtomicFile(new File(getFilesDir(), "opponents.json"));
        JSONArray saved;
        try {
            saved = new JSONArray(new String(file.readFully(), StandardCharsets.UTF_8));
        } catch (IOException | JSONException e) {
            saved = new JSONArray();
        }
        String[] seats = {"右手（南）", "对家（西）", "左手（北）"};
        String[] icons = {"默认", "🐼", "🐯", "🐱", "🐶", "🐵", "🐰", "🐸", "🐧"};
        ScrollView scroll = new ScrollView(this);
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (20 * getResources().getDisplayMetrics().density);
        form.setPadding(pad, pad / 2, pad, pad / 2);
        scroll.addView(form);
        EditText[] names = new EditText[3];
        Spinner[] avatars = new Spinner[3];
        for (int i = 0; i < 3; i++) {
            JSONObject old = saved.optJSONObject(i);
            TextView title = new TextView(this);
            title.setText(seats[i]);
            form.addView(title);
            LinearLayout row = new LinearLayout(this);
            names[i] = new EditText(this);
            names[i].setSingleLine();
            names[i].setHint("留空随机，最多4字");
            names[i].setText(old == null ? "" : old.optString("name"));
            names[i].setContentDescription(seats[i] + "名字");
            row.addView(names[i], new LinearLayout.LayoutParams(0, -2, 1));
            Spinner picker = avatars[i] = new Spinner(this);
            picker.setContentDescription(seats[i] + "头像");
            ArrayAdapter<String> adapter = new ArrayAdapter<>(this,
                    android.R.layout.simple_spinner_item, icons);
            adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
            picker.setAdapter(adapter);
            if (old != null) picker.setSelection(Math.max(0, adapter.getPosition(old.optString("avatar"))));
            row.addView(picker);
            form.addView(row);
        }
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("单机对手 · 新开桌生效")
                .setView(scroll).setNegativeButton("取消", null)
                .setNeutralButton("恢复默认", null).setPositiveButton("保存", null).create();
        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v -> {
            for (int i = 0; i < 3; i++) {
                names[i].setText("");
                avatars[i].setSelection(0);
            }
        });
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            JSONArray rows = new JSONArray();
            FileOutputStream out = null;
            try {
                for (int i = 0; i < 3; i++) {
                    String name = names[i].getText().toString().trim();
                    if (name.codePointCount(0, name.length()) > 4) {
                        names[i].setError("名字最多4字");
                        names[i].requestFocus();
                        return;
                    }
                    int index = avatars[i].getSelectedItemPosition();
                    rows.put(new JSONObject().put("name", name).put("avatar", index > 0 ? icons[index] : ""));
                }
                out = file.startWrite();
                out.write(rows.toString().getBytes(StandardCharsets.UTF_8));
                file.finishWrite(out);
                dialog.dismiss();
            } catch (IOException | JSONException e) {
                if (out != null) file.failWrite(out);
                Toast.makeText(this, "无法保存对手设置", Toast.LENGTH_SHORT).show();
            }
        });
    }

    @Override
    public void onShowRules() {
        String text = "【血战到底】\n" +
                "· 四人各自为战，胡牌后继续打到三家胡牌或牌墙摸完。\n" +
                "· 开局先定缺：缺哪一门，缺门牌不能碰、杠；摸到缺门牌可暂留，但通常优先打出。\n" +
                "· 换三张（主页可开）：每局发牌后先各选3张同花色牌，四家按逆时针同时交换（交给下家），再进入定缺；换到的牌会影响定缺决策。\n" +
                "· 番型：平胡0番、大对子1番、清一色2番、七对2番、根+1番，封顶3番；自摸+1分。\n" +
                "· 杠：暗杠 2分/家，贴杠 1分/家，直杠 2分（点杠者付）；贴杠可被抢杠胡。\n" +
                "· 一炮多响：同一张弃牌可同时点炮给 2~3 家；点炮者分别赔付。\n" +
                "· 流局：先查花猪（缺门牌未打完，8分/家），再查叫（未听者按听牌者理论最大番赔付，并退回本局开杠所得）。\n" +
                "· 听牌但没胡（荒庄）的玩家保留杠分；没胡且没上听才退杠分。\n" +
                "· 持续游戏：上一局最先胡牌者做庄；若出现一炮双响/三响，则由点炮者做庄；流局连庄。\n" +
                "· 操作：点牌选中，再点一次打出；碰/杠/胡/过 用弹出按钮；不喜欢可点右上角「托管」。";
        new AlertDialog.Builder(this)
                .setTitle("玩法说明")
                .setMessage(text)
                .setPositiveButton("知道了", null)
                .show();
    }

    @Override
    public void onExitDialog() {
        new AlertDialog.Builder(this)
                .setTitle("离开牌桌")
                .setMessage("当前牌局不会保留，确定返回大厅吗？")
                .setPositiveButton("返回大厅", (d, w) -> view.goHome())
                .setNegativeButton("继续打牌", null)
                .show();
    }

    @Override
    public void onToast(String message) {
        view.flash(message);
    }

    @Override
    public void onManagedChanged(boolean on) {
        uiHandler.removeCallbacks(autoTick);
        if (on && view != null && !view.isWinBlocking()) uiHandler.postDelayed(autoTick, 260);
    }

    @Override
    public void onWinAcknowledged() {
        scheduleAuto();
        scheduleAi();
    }

    private void scheduleAuto() {
        uiHandler.removeCallbacks(autoTick);
        if (onlineMode) return;
        if (view == null || view.isWinBlocking()) return;
        if (view.isManaged() && !view.isSettled() && !view.isHome() && !view.isLobby()
                && !view.isAiOnly()) {
            uiHandler.postDelayed(autoTick, 420);
        }
    }

    private void scheduleAi() {
        uiHandler.removeCallbacks(aiTick);
        if (onlineMode || view == null) return;
        if (view.isWinBlocking()) return;
        if (view.isAiOnly() && !view.isSettled()) {
            uiHandler.postDelayed(aiTick, 200);
        }
    }

    private void done(JSONObject st) {
        busy = false;
        if (gameLog != null) gameLog.logState("STATE", st);
        view.setBusy(false);
        view.setState(st);
        if (!onlineMode && !previewMode) quotes.update(st);
        scheduleAuto();
        scheduleAi();
    }

    // ------------------------------------------------------------ 联网
    private void schedulePoll() {
        if (!onlineMode || pollScheduled) return;
        pollScheduled = true;
        uiHandler.postDelayed(pollTick, 420);
    }

    private void handleOnlineState(JSONObject st) {
        if (st == null || view == null) return;
        if (gameLog != null) gameLog.logState("ONLINE", st);
        JSONObject table = st.optJSONObject("table");
        if (table != null) {
            view.setOnlineTable(table);
        } else {
            view.setLobby(st);
        }
    }

    private void onlineCall(String method, Object... args) {
        busy = true;
        if (gameLog != null) gameLog.log("ONLINE_CALL", method);
        bridge.call("online_" + method, new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) {
                busy = false;
                view.setBusy(false);
                handleOnlineState(st);
                schedulePoll();
            }
            @Override public void onError(String msg) {
                busy = false;
                view.setBusy(false);
                if (gameLog != null) gameLog.log("ERROR", "online: " + msg);
                view.flash("出错了：" + msg);
                schedulePoll();
            }
        }, args);
    }

    private void connectOnline(String host, String port, String nick) {
        busy = true;
        if (gameLog != null) gameLog.log("ONLINE_CONNECT", host + ":" + port + " nick=" + nick);
        view.showBusy(true, "正在连接…");
        bridge.call("online_connect", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) {
                busy = false;
                view.setBusy(false);
                onlineMode = true;
                handleOnlineState(st);
                schedulePoll();
                JSONObject err = null;
                String e = st.optString("error", "");
                if (!st.optBoolean("connected", false) && !e.isEmpty()) view.flash("连接失败：" + e);
            }
            @Override public void onError(String msg) {
                busy = false;
                view.setBusy(false);
                if (gameLog != null) gameLog.log("ERROR", "connect: " + msg);
                view.flash("连接失败：" + msg);
            }
        }, host, port, nick);
    }

    private void showConnectDialog() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        box.setPadding(pad, pad, pad, pad);
        EditText host = new EditText(this);
        host.setHint("服务器地址");
        host.setText(prefs.getString("online_host", "192.168.110.129"));
        EditText port = new EditText(this);
        port.setHint("端口");
        port.setInputType(InputType.TYPE_CLASS_NUMBER);
        port.setText(prefs.getString("online_port", "19872"));
        EditText nick = new EditText(this);
        nick.setHint("昵称");
        nick.setText(prefs.getString("online_nick", "玩家"));
        box.addView(host);
        box.addView(port);
        box.addView(nick);
        new AlertDialog.Builder(this)
                .setTitle("联网对战")
                .setView(box)
                .setPositiveButton("连接", (d, w) -> {
                    String h = host.getText().toString().trim();
                    onlineMode = false;              // 连接新地址前先停轮询
                    String pt = port.getText().toString().trim();
                    String nk = nick.getText().toString().trim();
                    if (h.isEmpty() || pt.isEmpty() || nk.isEmpty()) {
                        view.flash("地址、端口、昵称都要填");
                        return;
                    }
                    prefs.edit().putString("online_host", h)
                            .putString("online_port", pt).putString("online_nick", nk).apply();
                    connectOnline(h, pt, nk);
                })
                .setNegativeButton("取消", null)
                .show();
    }

    @Override public void onOnlineOpenConnect() { showConnectDialog(); }
    @Override public void onOnlineCreate() {
        if (!view.isLobby()) return;
        onlineCall("create", exchangeThree);
    }
    @Override public void onOnlineJoinInput() {
        EditText et = new EditText(this);
        et.setHint("房间号");
        et.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        et.setPadding(pad, pad, pad, pad);
        new AlertDialog.Builder(this).setTitle("加入房间").setView(et)
                .setPositiveButton("加入", (d, w) -> onOnlineJoin(et.getText().toString().trim()))
                .setNegativeButton("取消", null).show();
    }
    @Override public void onOnlineJoin(String room) {
        if (room == null || room.trim().isEmpty()) return;
        onlineCall("join", room.trim().toUpperCase());
    }
    @Override public void onOnlineReady() { onlineCall("ready"); }
    @Override public void onOnlineStart() { onlineCall("start"); }
    @Override public void onOnlineRefresh() { onlineCall("rooms"); }
    @Override public void onOnlineAgain() { onlineCall("again"); }

    @Override public void onOnlineLeave() {
        new AlertDialog.Builder(this).setTitle("离开房间")
                .setMessage("确定离开当前房间？")
                .setPositiveButton("离开", (d, w) -> onlineCall("leave"))
                .setNegativeButton("取消", null).show();
    }

    @Override public void onOnlineDisconnect() {
        uiHandler.removeCallbacks(pollTick);
        pollScheduled = false;
        onlineMode = false;
        if (gameLog != null) gameLog.log("ONLINE_DISCONNECT", "");
        bridge.call("online_close", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { if (view != null) view.goHome(); }
            @Override public void onError(String msg) { if (view != null) view.goHome(); }
        });
    }

    private void failed(String msg) {
        busy = false;
        if (gameLog != null) gameLog.log("ERROR", msg);
        view.setBusy(false);
        view.flash("出错了：" + msg);
        scheduleAuto();
    }
}
