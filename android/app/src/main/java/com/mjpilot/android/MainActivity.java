package com.mjpilot.android;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;

import com.chaquo.python.android.PyApplication;

import org.json.JSONObject;

/** 单 Activity：主页 / 牌桌 / 结算都在 GameView 里自绘。 */
public class MainActivity extends Activity implements GameView.Listener {
    private static final String[] LEVELS = {"easy", "normal", "hard"};
    private static final String[] LEVEL_NAMES = {"简单", "普通", "困难"};

    private GameView view;
    private BridgeClient bridge;
    private SharedPreferences prefs;
    private int aiLevel = 1;
    private boolean busy = false;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private final Runnable autoTick = new Runnable() {
        @Override public void run() {
            if (busy || view == null) return;
            if (!view.isManaged() || view.isSettled() || view.isHome()) return;
            onAutoStep();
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

        view = new GameView(this);
        view.setListener(this);
        view.setAiLevelName(LEVEL_NAMES[aiLevel]);
        setContentView(view);
        bridge = new BridgeClient();
        if (BuildConfig.DEBUG && getIntent().getBooleanExtra("preview", false)) {
            bridge.call("debug_preview", new BridgeClient.Callback() {
                @Override public void onState(JSONObject st) { done(st); }
                @Override public void onError(String msg) { failed(msg); }
            });
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        uiHandler.removeCallbacks(autoTick);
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
        view.showBusy(true, "正在发牌…");
        bridge.call("create_table", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        }, getFilesDir().getAbsolutePath(), LEVELS[aiLevel], -1);
    }

    @Override
    public void onAction(String kind, int tile, int suit) {
        if (busy) return;
        busy = true;
        view.showBusy(true, null);
        bridge.call("act", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        }, kind, tile, suit);
    }

    @Override
    public void onAutoStep() {
        if (busy) return;
        busy = true;
        bridge.call("auto_step", new BridgeClient.Callback() {
            @Override public void onState(JSONObject st) { done(st); }
            @Override public void onError(String msg) { failed(msg); }
        });
    }

    @Override
    public void onNextRound() {
        if (busy) return;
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
                    prefs.edit().putInt("ai_level", which).apply();
                    view.setAiLevelName(LEVEL_NAMES[which]);
                    dialog.dismiss();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    @Override
    public void onShowRules() {
        String text = "【血战到底】\n" +
                "· 四人各自为战，胡牌后继续打到三家胡牌或牌墙摸完。\n" +
                "· 开局先定缺：缺哪一门，缺门牌不能碰、杠；摸到缺门牌可暂留，但通常优先打出。\n" +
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
        if (on) uiHandler.postDelayed(autoTick, 260);
    }

    private void scheduleAuto() {
        uiHandler.removeCallbacks(autoTick);
        if (view.isManaged() && !view.isSettled() && !view.isHome()) {
            uiHandler.postDelayed(autoTick, 420);
        }
    }

    private void done(JSONObject st) {
        busy = false;
        view.setBusy(false);
        view.setState(st);
        scheduleAuto();
    }

    private void failed(String msg) {
        busy = false;
        view.setBusy(false);
        view.flash("出错了：" + msg);
        scheduleAuto();
    }
}
