package com.mjpilot.android;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.MotionEvent;
import android.view.View;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 自绘牌桌（参考腾讯麻将式布局：绿呢桌面、上下左右四位玩家、中央牌河与牌墙、
 * 底部大号手牌、碰/杠/胡/过 弹出按钮、定缺与结算浮层）。
 *
 * 图像素材全部为自绘（see tools/gen_assets.py），不含任何第三方版权素材。
 */
public class GameView extends View {
    // ------------------------------------------------------------ 对外回调
    public interface Listener {
        void onStartGame();
        void onAction(String kind, int tile, int suit);
        void onAutoStep();
        void onNextRound();
        void onPickLevel();
        void onShowRules();
        void onEditOpponents();
        void onQuoteSettings();
        void onLeaveTable();
        void onExitDialog();
        void onToast(String message);
        void onManagedChanged(boolean on);
        void onOnlineOpenConnect();
        void onOnlineCreate();
        void onOnlineJoinInput();
        void onOnlineJoin(String room);
        void onOnlineReady();
        void onOnlineStart();
        void onOnlineLeave();
        void onOnlineRefresh();
        void onOnlineAgain();
        void onOnlineDisconnect();
        void onExchange(int[] tiles);
        void onToggleExchangeThree();
        void onToggleNoPingHu();
        void onWinAcknowledged();
    }

    private static final int SCR_HOME = 0;
    private static final int SCR_GAME = 1;
    private static final int SCR_LOBBY = 2;

    private static final int H_START = 1;
    private static final int H_LEVEL = 2;
    private static final int H_RULES = 3;
    private static final int H_LOBBY = 4;
    private static final int H_TRUST = 5;
    private static final int H_ACTION = 6;
    private static final int H_HAND = 7;
    private static final int H_MISS = 8;
    private static final int H_KONG = 9;
    private static final int H_NEXT = 10;
    private static final int H_SETTLE_HOME = 11;
    private static final int H_ONLINE = 12;
    private static final int H_ONLINE_LEAVE = 13;
    private static final int H_LOBBY_CREATE = 14;
    private static final int H_LOBBY_JOIN = 15;
    private static final int H_LOBBY_REFRESH = 16;
    private static final int H_LOBBY_ROOM = 17;
    private static final int H_ROOM_READY = 18;
    private static final int H_ROOM_START = 19;
    private static final int H_ROOM_LEAVE = 20;
    private static final int H_BACK_HOME = 21;
    private static final int H_ONLINE_RECONNECT = 22;
    private static final int H_SETTLE_DETAIL = 23;
    private static final int H_SETTLE_BACK = 24;
    private static final int H_EXCHANGE = 25;
    private static final int H_EXCHANGE_OK = 26;
    private static final int H_SETTLE_TABLE = 27;
    private static final int H_SETTLE_RETURN = 28;
    private static final int H_WIN_NOTICE = 29;
    private static final int H_OPPONENTS = 30;
    private static final int H_QUOTES = 31;
    private static final int H_NO_PING_HU = 32;

    private static final String[] SUIT_CN = {"条", "筒", "万"};
    private static final String[] SEAT_CN = {"东", "南", "西", "北"};
    private static final int[] SUIT_COLORS = {0xFF3FA36B, 0xFF4E8FD0, 0xFFD0574B};

    private static final int C_GOLD = 0xFFE8C477;
    private static final int C_GOLD_D = 0xFFAA7A28;
    private static final int C_TEXT = 0xFFFFF4D8;
    private static final int C_MUTED = 0xFFB7D1BE;
    private static final int C_GREEN = 0xFF2F9D66;
    private static final int C_RED = 0xFFC5433A;
    private static final int C_BLUE = 0xFF3E76B8;

    // 牌张与座位布局统一常量（设计坐标；参见 design/17-android-seat-layout.md）
    private static final float TILE_W = 25f;
    private static final float TILE_H = TILE_W * 4f / 3f;
    private static final float TILE_GAP = 1.6f;
    private static final float GROUP_GAP = 3.5f;
    private static final float MELD_GAP = 4f;
    private static final float LINE_GAP = 2f;
    private static final float DRAWN_GAP = 6.4f;
    private static final float WIN_GAP = 4f;
    // 补杠第四张的不透明牌底色（接近牌桌/结算行底色）与实色描边
    private static final int KONG_ADD_BACKING = 0xFF0E4733;
    private static final int KONG_ADD_BACKING_SETTLE = 0xFF0C3626;
    private static final int KONG_ADD_OUTLINE_DARK = 0xFF3A2716;
    private static final float SIDE_TOP = 188f;
    private static final float TOP_HAND_Y = 130f;
    private static final float TOP_SPAN = 260f;
    // 自己视角的牌面单独放大（其他三家仍用标准 TILE_W/TILE_H）
    private static final float OWN_TILE_W = 27.2f;
    private static final float OWN_TILE_H = OWN_TILE_W * 4f / 3f;
    private static final float OWN_HAND_GAP = 0.8f;
    private static final float OWN_SPAN = 400f;

    private Listener listener;
    private final Bitmap tilesBmp;
    private final Bitmap backBmp;

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint textP = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Typeface tfBold = Typeface.create("sans-serif", Typeface.BOLD);
    private final Typeface tfSans = Typeface.create("sans-serif", Typeface.NORMAL);
    private final Typeface tfSerif = Typeface.create("serif", Typeface.BOLD);
    private final Rect srcRect = new Rect();
    private final RectF dstRect = new RectF();

    private Shader bgGrad;
    private Shader bgGlow;
    private float U = 1f;
    private float DH = 800f;
    private int Wpx, Hpx;

    private int screen = SCR_HOME;
    private JSONObject state;             // 对局状态
    private JSONObject lobby;             // 联网大厅/房间状态
    private boolean online = false;       // 当前是联网对局
    private String handSig = "";          // 手牌签名：轮询刷新时据此保留选牌状态
    private boolean managed = false;      // 托管
    private boolean busy = false;
    private String busyText = null;
    private String aiLevelName = "普通";
    private String flashMsg = null;
    private long flashUntil = 0;

    // 交互
    private final List<Hit> hits = new ArrayList<>();
    private int selected = -1;            // 手牌下标
    private boolean kongChooser = false;
    private boolean missOverlay = false;
    private boolean exchangeOverlay = false;
    private boolean exchangeThree = false;
    private boolean noPingHu = false;
    private final List<Integer> exchangePicks = new ArrayList<>();
    private boolean settleShown = false;
    private boolean settleDetail = false;   // 结算详情页（可返回结算摘要）
    private boolean settleTableView = false; // 结算时临时查看终局牌桌
    private String settleKey = "";          // 当前结算的签名，避免轮询刷新把详情页关掉
    private float settleScroll = 0f;        // 结算详情页滚动偏移（设计坐标）
    private float settleMaxScroll = 0f;
    private float settleDownY = 0f;
    private float settleScrollStart = 0f;
    private boolean settleMoved = false;
    private long windowStamp = 0;
    private int windowLeft = 0;
    private boolean passSent = true;

    // 胡牌播报：只做视觉提示，不加入声音或触感。
    private static final long WIN_NOTICE_MS = 5000;
    private static final long WIN_NOTICE_ENTER_MS = 160;
    private final ArrayDeque<WinNotice> winNoticeQueue = new ArrayDeque<>();
    private WinNotice winNotice;
    private long winNoticeStart = 0;
    private long winNoticeUntil = 0;
    private int winRound = -1;
    private final boolean[] winSeen = new boolean[4];

    // 底部布局（设计坐标）
    private float handTop, meldTop, actionTop, actionBottom, statusY, matBottom;
    private float matTop = 240f;
    private float sideBottom = 560f;

    private static class Hit {
        int type;
        RectF r;
        String kind;
        int tile;
        int suit;
        int index;
        Hit(int type, RectF r) { this.type = type; this.r = r; }
    }

    /** 一行手牌里的一个槽位：普通牌 / 牌背 / 刚摸的牌 / 胡牌张。 */
    private static class TileSlot {
        int tile;
        int index;       // 自己手牌的下标（用于点击），非自己手牌为 -1
        boolean face;    // true=牌面，false=牌背
        boolean win;     // 胡牌张
        boolean drawn;   // 刚摸的牌（只影响与上一张的间距）
        TileSlot(int tile, int index, boolean face, boolean win, boolean drawn) {
            this.tile = tile;
            this.index = index;
            this.face = face;
            this.win = win;
            this.drawn = drawn;
        }
    }

    /** 结算详情页的一条得分往来（已按"对方 + 原因 + 收/付"合并）。 */
    private static class DetailEntry {
        boolean in;          // true: 我收到；false: 我付出
        int points;          // 正数
        String otherName;
        String reason;
    }

    /** 一次胡牌播报；同一张弃牌的一炮多响合并在一个对象里。 */
    private static class WinNotice {
        final List<String> names = new ArrayList<>();
        final int tile;
        final int from;
        final boolean selfdraw;
        final String fromName;

        WinNotice(int tile, int from, boolean selfdraw, String fromName) {
            this.tile = tile;
            this.from = from;
            this.selfdraw = selfdraw;
            this.fromName = fromName == null ? "" : fromName;
        }
    }

    public GameView(Context ctx) {
        super(ctx);
        setFocusable(true);
        tilesBmp = BitmapFactory.decodeResource(getResources(), R.drawable.tiles);
        backBmp = BitmapFactory.decodeResource(getResources(), R.drawable.tile_back);
    }

    public void setListener(Listener l) { listener = l; }
    public void setAiLevelName(String s) { aiLevelName = s; invalidate(); }
    public void setExchangeThree(boolean on) { exchangeThree = on; invalidate(); }
    public void setNoPingHu(boolean on) { noPingHu = on; invalidate(); }
    public boolean isHome() { return screen == SCR_HOME; }
    public boolean isSettled() { return settleShown; }
    public boolean isWinBlocking() { return winNotice != null; }
    public boolean isManaged() { return managed; }
    public boolean isAiOnly() {
        return state != null && !settleShown && state.optBoolean("ai_only", false);
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        Wpx = w; Hpx = h;
        U = w / 400f;
        DH = h / U;
        bgGrad = new LinearGradient(0, 0, 0, h,
                new int[]{0xFF15553C, 0xFF0C3F2E, 0xFF06261B}, null, Shader.TileMode.CLAMP);
        bgGlow = new RadialGradient(w * 0.5f, h * 0.42f, Math.max(w, h) * 0.62f,
                0x331F8A60, 0x00000000, Shader.TileMode.CLAMP);
    }

    // ------------------------------------------------------------ 状态入口
    public void setOnlineTable(JSONObject table) {
        online = true;
        lobby = null;
        setState(table);
    }

    public void setLobby(JSONObject st) {
        lobby = st;
        online = true;
        screen = SCR_LOBBY;
        state = null;
        resetWinAnnouncements();
        selected = -1;
        kongChooser = false;
        exchangeOverlay = false;
        exchangePicks.clear();
        settleShown = false;
        settleDetail = false;
        settleTableView = false;
        settleKey = "";
        invalidate();
    }

    public boolean isLobby() { return screen == SCR_LOBBY; }

    private String handSignature(JSONObject st) {
        if (st == null) return "";
        JSONArray h = st.optJSONArray("hand");
        StringBuilder sb = new StringBuilder();
        if (h != null) for (int i = 0; i < h.length(); i++) sb.append(h.optInt(i, 0)).append(',');
        sb.append('|').append(st.optInt("drawn", -1));
        return sb.toString();
    }

    public void setState(JSONObject st) {
        JSONObject prevState = state;
        boolean onlineNew = st.optBoolean("online", false);
        String sig = handSignature(st);
        boolean keep = onlineNew && sig.equals(handSig);
        boolean phaseExchange = "exchange".equals(st.optString("phase", ""));
        state = st;
        online = onlineNew;
        handSig = sig;
        screen = SCR_GAME;
        if (!keep) {
            selected = -1;
            kongChooser = false;
        }
        if (!keep || !phaseExchange) exchangePicks.clear();
        boolean nowSettled = st.optBoolean("settled", false) && st.has("settle");
        if (nowSettled) {
            JSONObject sObj = st.optJSONObject("settle");
            String sk = st.optInt("round", 1) + "|" + (sObj == null ? "" : sObj.toString());
            if (!settleShown || !sk.equals(settleKey)) {
                settleDetail = false;
                settleTableView = false;
            }
            settleKey = sk;
        } else {
            settleDetail = false;
            settleTableView = false;
            settleKey = "";
        }
        settleShown = nowSettled;
        JSONObject win = st.optJSONObject("window");
        if (win != null) {
            windowLeft = Math.max(0, win.optInt("left", 8));
            windowStamp = SystemClock.uptimeMillis();
            passSent = false;
        } else {
            passSent = true;
            windowLeft = 0;
        }
        if (settleShown) managed = false;
        updateWinAnnouncements(st, prevState);
        invalidate();
    }

    public void goHome() {
        if (listener != null) listener.onLeaveTable();
        screen = SCR_HOME;
        state = null;
        resetWinAnnouncements();
        lobby = null;
        online = false;
        managed = false;
        selected = -1;
        kongChooser = false;
        missOverlay = false;
        exchangeOverlay = false;
        exchangePicks.clear();
        settleShown = false;
        settleDetail = false;
        settleTableView = false;
        settleKey = "";
        invalidate();
        if (listener != null) listener.onManagedChanged(false);
    }

    private void resetWinAnnouncements() {
        winNoticeQueue.clear();
        winNotice = null;
        winNoticeStart = 0;
        winNoticeUntil = 0;
        winRound = -1;
        for (int i = 0; i < winSeen.length; i++) winSeen[i] = false;
    }

    private String nameOfSeat(int seat) {
        if (seat == 0) return "你";
        if (seat < 0 || seat > 3) return "?";
        JSONObject p = player(seat);
        String nick = p.optString("nick", "");
        return nick.isEmpty() ? SEAT_CN[seat % 4] : nick;
    }

    /**
     * 检测其他玩家（以及自己）的新胡牌事件。
     *
     * 首次进入牌桌/重连时只建立胜者基线，不重播历史；换局时清空并重新检测。
     * win_from < 0 为自摸，否则为该座位放炮。
     */
    private void updateWinAnnouncements(JSONObject st, JSONObject prevState) {
        if (st == null) return;
        int round = st.optInt("round", 1);
        boolean firstState = prevState == null;
        boolean newRound = round != winRound;
        if (firstState || newRound) {
            winNoticeQueue.clear();
            winNotice = null;
            winNoticeStart = 0;
            winNoticeUntil = 0;
            for (int i = 0; i < winSeen.length; i++) winSeen[i] = false;
            winRound = round;
        }

        List<WinNotice> fresh = new ArrayList<>();
        JSONArray players = st.optJSONArray("players");
        if (players != null) {
            for (int seat = 0; seat < 4 && seat < players.length(); seat++) {
                JSONObject p = players.optJSONObject(seat);
                if (p == null || !p.optBoolean("won", false) || winSeen[seat]) continue;
                winSeen[seat] = true;
                if (firstState) continue;              // 不重播进入牌桌前的历史胡牌

                int from = p.optInt("win_from", -1);
                boolean selfdraw = from < 0;
                int tile = p.optInt("win_tile", -1);
                String name = nameOfSeat(seat);
                WinNotice group = null;
                if (!selfdraw) {
                    for (WinNotice n : fresh) {
                        if (!n.selfdraw && n.from == from && n.tile == tile) {
                            group = n;
                            break;
                        }
                    }
                }
                if (group == null) {
                    group = new WinNotice(tile, from, selfdraw,
                            selfdraw ? "" : nameOfSeat(from));
                    fresh.add(group);
                }
                group.names.add(name);
            }
        }

        for (WinNotice n : fresh) winNoticeQueue.addLast(n);
        if (!fresh.isEmpty() || winNotice == null) {
            startNextWinNotice(SystemClock.uptimeMillis());
        }
    }

    private void startNextWinNotice(long now) {
        if (winNotice != null) return;
        WinNotice next = winNoticeQueue.pollFirst();
        if (next == null) return;
        winNotice = next;
        winNoticeStart = now;
        winNoticeUntil = now + (state != null && state.optBoolean("_preview_win_hold", false)
                ? 15000 : WIN_NOTICE_MS);
        if (isAttachedToWindow()) announceForAccessibility(winNoticeSpeech(next));
        postInvalidateOnAnimation();
    }

    private String winNoticeSpeech(WinNotice n) {
        StringBuilder sb = new StringBuilder(namesText(n.names));
        sb.append(n.selfdraw ? "自摸" : "点炮胡").append(tileName(n.tile));
        if (!n.selfdraw) sb.append("，").append(n.fromName).append("放炮");
        if (n.names.size() > 1) {
            sb.append("，一炮").append(n.names.size() == 2 ? "双响"
                    : (n.names.size() == 3 ? "三响" : "多响"));
        }
        return sb.toString();
    }

    private void advanceWinNotice(long now) {
        winNotice = null;
        winNoticeStart = 0;
        winNoticeUntil = 0;
        if (!winNoticeQueue.isEmpty()) {
            startNextWinNotice(now);
        } else if (listener != null) {
            listener.onWinAcknowledged();
        }
        invalidate();
    }

    public boolean handleBack() {
        if (winNotice != null) return true;       // 胡牌确认必须先点“继续”
        if (screen == SCR_HOME) return false;
        if (screen == SCR_LOBBY) {
            if (listener != null) listener.onOnlineDisconnect();
            return true;
        }
        if (settleShown) {
            if (settleTableView) {
                settleTableView = false;
                invalidate();
                return true;
            }
            if (settleDetail) {
                settleDetail = false;
                settleScroll = 0f;
                invalidate();
                return true;
            }
            goHome();
            return true;
        }
        if (listener != null) listener.onExitDialog();
        return true;
    }

    public void showBusy(boolean b, String msg) {
        busy = b;
        busyText = msg;
        invalidate();
    }

    public void setBusy(boolean b) {
        busy = b;
        if (!b) busyText = null;
        invalidate();
    }

    public void flash(String msg) {
        flashMsg = msg;
        flashUntil = SystemClock.uptimeMillis() + 3200;
        invalidate();
        postInvalidateDelayed(3300);
    }

    // ------------------------------------------------------------ 尺寸工具
    private float px(float v) { return v * U; }

    private void text(float size, int color, boolean bold, boolean serif) {
        textP.setColor(color);
        textP.setTextSize(px(size));
        textP.setTextAlign(Paint.Align.LEFT);
        textP.setTypeface(serif ? tfSerif : (bold ? tfBold : tfSans));
    }

    private void drawTextC(Canvas c, String s, float cx, float cy) {
        Paint.FontMetrics fm = textP.getFontMetrics();
        c.drawText(s, px(cx) - textP.measureText(s) / 2f,
                px(cy) - (fm.ascent + fm.descent) / 2f, textP);
    }

    private void drawTextL(Canvas c, String s, float x, float cy) {
        Paint.FontMetrics fm = textP.getFontMetrics();
        c.drawText(s, px(x), px(cy) - (fm.ascent + fm.descent) / 2f, textP);
    }

    private void drawTextR(Canvas c, String s, float xRight, float cy) {
        Paint.FontMetrics fm = textP.getFontMetrics();
        c.drawText(s, px(xRight) - textP.measureText(s), px(cy) - (fm.ascent + fm.descent) / 2f, textP);
    }

    private String fitText(String s, float maxW) {
        if (textP.measureText(s) <= px(maxW)) return s;
        String ell = "…";
        for (int n = s.length() - 1; n > 0; n--) {
            String t = s.substring(0, n) + ell;
            if (textP.measureText(t) <= px(maxW)) return t;
        }
        return ell;
    }

    private void rrect(Canvas c, float l, float t, float r, float b, float rad, Paint p) {
        c.drawRoundRect(new RectF(px(l), px(t), px(r), px(b)), px(rad), px(rad), p);
    }

    private void fillRRect(Canvas c, float l, float t, float r, float b, float rad, int color) {
        fill.setStyle(Paint.Style.FILL);
        fill.setShader(null);
        fill.setColor(color);
        rrect(c, l, t, r, b, rad, fill);
    }

    private void strokeRRect(Canvas c, float l, float t, float r, float b, float rad,
                             int color, float width) {
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setShader(null);
        stroke.setColor(color);
        stroke.setStrokeWidth(px(width));
        rrect(c, l, t, r, b, rad, stroke);
    }

    private void pill(Canvas c, float l, float t, float r, float b, int bg, int border) {
        fillRRect(c, l, t, r, b, Math.min((b - t) / 2f, (r - l) / 2f), bg);
        if (border != 0) strokeRRect(c, l, t, r, b, Math.min((b - t) / 2f, (r - l) / 2f), border, 1.1f);
    }

    private void drawTile(Canvas c, int id, float x, float y, float w, float h, boolean shadow) {
        if (shadow) {
            fill.setShader(null);
            fill.setColor(0x44000000);
            rrect(c, x + 1.2f, y + 2.2f, x + w + 1.2f, y + h + 2.2f, 5, fill);
        }
        srcRect.set((id % 9) * 180, (id / 9) * 240, (id % 9 + 1) * 180, (id / 9 + 1) * 240);
        dstRect.set(px(x), px(y), px(x + w), px(y + h));
        c.drawBitmap(tilesBmp, srcRect, dstRect, null);
    }

    private void drawTileRot(Canvas c, int id, float cx, float cy, float w, float h, float deg) {
        c.save();
        c.translate(px(cx), px(cy));
        c.rotate(deg);
        srcRect.set((id % 9) * 180, (id / 9) * 240, (id % 9 + 1) * 180, (id / 9 + 1) * 240);
        dstRect.set(-px(w) / 2f, -px(h) / 2f, px(w) / 2f, px(h) / 2f);
        c.drawBitmap(tilesBmp, srcRect, dstRect, null);
        c.restore();
    }

    private void drawBack(Canvas c, float x, float y, float w, float h) {
        dstRect.set(px(x), px(y), px(x + w), px(y + h));
        c.drawBitmap(backBmp, null, dstRect, null);
    }

    private void strokeTile(Canvas c, float x, float y, float w, float h, int color, float width) {
        strokeRRect(c, x, y, x + w, y + h, 5, color, width);
    }

    // ------------------------------------------------------------ 绘制入口
    @Override
    protected void onDraw(Canvas c) {
        super.onDraw(c);
        if (U <= 0) return;
        hits.clear();
        if (screen == SCR_LOBBY) {
            drawLobby(c);
            drawBusy(c);
            drawFlash(c);
            return;
        }
        if (screen == SCR_HOME || state == null) {
            drawHome(c);
            drawBusy(c);
            drawFlash(c);
            return;
        }
        boolean settled = state.optBoolean("settled", false) && state.has("settle");
        settleShown = settled;
        JSONObject win = state.optJSONObject("window");
        boolean window = !settled && win != null;
        List<String> actions = actionsList();
        exchangeOverlay = !settled && "exchange".equals(state.optString("phase"))
                && actions.contains("exchange");
        missOverlay = !settled && "miss".equals(state.optString("phase")) && actions.contains("miss");

        drawTableBg(c);
        drawHeader(c, settled);

        // 底部锚点：自己的手牌与副露使用放大尺寸；其他三家仍用标准尺寸
        handTop = DH - 118f;
        float ownHandDepth = OWN_TILE_H;
        float ownMeldBlock = meldDepth(
                packMelds(ownMelds(), OWN_SPAN, OWN_TILE_W, OWN_TILE_H, TILE_GAP), OWN_TILE_H);
        float ownInnerTop = handTop + OWN_TILE_H - ownHandDepth;
        meldTop = ownInnerTop - (ownMeldBlock > 0f ? MELD_GAP : 0f) - ownMeldBlock;
        actionBottom = meldTop - 8f;
        actionTop = actionBottom - 40f;
        statusY = actionTop - 18f;
        sideBottom = statusY - 18f;
        matBottom = Math.min(DH * 0.68f, statusY - 26f);
        if (matBottom < 360f) matBottom = Math.max(330f, statusY - 20f);
        matTop = Math.max(240f, topBlockBottom() + 4f);

        for (int s : new int[]{2, 3, 1}) drawSeat(c, s, window ? win : null);
        drawCenter(c, window ? win : null);
        drawOwnArea(c, actions, window ? win : null, settled);

        if (window) {
            drawWindowCountdown(c, win, actions);
            long elapsed = SystemClock.uptimeMillis() - windowStamp;
            long remaining = windowLeft * 1000L - elapsed;
            if (!busy && remaining <= 0 && !passSent && actions.contains("pass")) {
                passSent = true;
                final Listener l = listener;
                post(() -> { if (l != null) l.onAction("pass", -1, -1); });
            }
            postInvalidateDelayed(200);
        }
        if (!settled && !window && actions.contains("win") && animationsEnabled()) {
            postInvalidateDelayed(140);             // 自摸按钮的轻微呼吸动效
        }

        if (exchangeOverlay) drawExchangeOverlay(c);
        else if (missOverlay) drawMissOverlay(c);
        else if (kongChooser) drawKongChooser(c);
        else if (settled) {
            if (settleTableView) drawSettleTableView(c);
            else if (settleDetail) drawSettleDetail(c);
            else drawSettle(c);
        }

        drawBusy(c);
        drawFlash(c);
        drawWinNotice(c);
    }

    private List<String> actionsList() {
        List<String> out = new ArrayList<>();
        JSONArray a = state == null ? null : state.optJSONArray("actions");
        if (a != null) {
            for (int i = 0; i < a.length(); i++) {
                String s = a.optString(i, "");
                if (!s.isEmpty()) out.add(s);
            }
        }
        return out;
    }

    // ------------------------------------------------------------ 背景
    private void drawTableBg(Canvas c) {
        fill.setShader(bgGrad);
        fill.setStyle(Paint.Style.FILL);
        c.drawRect(0, 0, Wpx, Hpx, fill);
        fill.setShader(bgGlow);
        c.drawRect(0, 0, Wpx, Hpx, fill);
        fill.setShader(null);

        // 菱形暗纹
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeWidth(px(0.6f));
        stroke.setColor(0x12E8C477);
        for (int i = -8; i < 26; i++) {
            float x = i * 44f;
            c.drawLine(px(x), 0, px(x + DH * 0.7f), Hpx, stroke);
            c.drawLine(px(x), 0, px(x - DH * 0.7f), Hpx, stroke);
        }
        // 四角金线
        stroke.setColor(0x55D9B470);
        stroke.setStrokeWidth(px(1.3f));
        float m = 7, L = 26;
        float[][] corners = {{m, m, 1, 1}, {400 - m, m, -1, 1}, {m, DH - m, 1, -1}, {400 - m, DH - m, -1, -1}};
        for (float[] co : corners) {
            c.drawLine(px(co[0]), px(co[1]), px(co[0] + co[2] * L), px(co[1]), stroke);
            c.drawLine(px(co[0]), px(co[1]), px(co[0]), px(co[1] + co[3] * L), stroke);
        }
    }

    private void drawHeader(Canvas c, boolean settled) {
        fill.setShader(null);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(0xDD061F17);
        rrect(c, 0, 0, 400, 34, 0, fill);
        fill.setColor(0x33E8C477);
        c.drawRect(0, px(33.4f), Wpx, px(34.2f), fill);

        String roomCode = state.optString("room_code", "");
        if (online) {
            pill(c, 8, 5, 62, 29, 0x99204435, 0x66E8C477);
            text(11f, C_GOLD, true, false);
            drawTextC(c, "离开", 35, 17);
            if (!settled) hits.add(new Hit(H_ONLINE_LEAVE, new RectF(8, 5, 62, 29)));
            if (!roomCode.isEmpty()) {
                pill(c, 326, 5, 392, 29, 0x99204435, 0x66E8C477);
                text(11f, C_GOLD, true, false);
                drawTextC(c, "房间 " + roomCode, 359, 17);
            }
        } else {
            pill(c, 8, 5, 62, 29, 0x99204435, 0x66E8C477);
            text(11f, C_GOLD, true, false);
            drawTextC(c, "大厅", 35, 17);
            boolean on = managed;
            pill(c, 326, 5, 392, 29, on ? 0xFFE8C477 : 0x99204435, on ? 0xFFFFE7A8 : 0x66E8C477);
            text(11f, on ? 0xFF173526 : C_GOLD, true, false);
            drawTextC(c, on ? "托管中" : "托管", 359, 17);
            if (!settled) {
                hits.add(new Hit(H_LOBBY, new RectF(8, 5, 62, 29)));
                hits.add(new Hit(H_TRUST, new RectF(326, 5, 392, 29)));
            }
        }

        String mid = "第 " + state.optInt("round", 1) + " 局 · 剩 "
                + state.optInt("wall_left", 0) + " 张";
        text(12.5f, 0xFFFFE9B8, true, false);
        drawTextC(c, mid, 200, 17);
    }

    // ------------------------------------------------------------ 头像/玩家
    private void drawAvatar(Canvas c, int seat, float cx, float cy, float r, boolean active, boolean dealer) {
        LinearGradient lg = new LinearGradient(px(cx - r), px(cy - r), px(cx + r), px(cy + r),
                seat == 0 ? 0xFFE2B35A : (seat == 1 ? 0xFF6D9BD8 : (seat == 2 ? 0xFFB56CC7 : 0xFF55AD83)),
                seat == 0 ? 0xFF94621A : (seat == 1 ? 0xFF2E5A92 : (seat == 2 ? 0xFF6D3B82 : 0xFF1F6847)),
                Shader.TileMode.CLAMP);
        fill.setShader(lg);
        fill.setStyle(Paint.Style.FILL);
        c.drawCircle(px(cx), px(cy), px(r), fill);
        fill.setShader(null);

        Path clip = new Path();
        clip.addCircle(px(cx), px(cy), px(r), Path.Direction.CW);
        c.save();
        c.clipPath(clip);
        String avatar = seat == 0 ? "" : player(seat).optString("avatar", "");
        if (!avatar.isEmpty()) {
            text(r * 1.44f, 0xFFFFFFFF, false, false);
            drawTextC(c, avatar, cx, cy);
        } else {
            fill.setColor(0xE8FFF4DA);
            c.drawCircle(px(cx), px(cy - r * 0.22f), px(r * 0.30f), fill);
            c.drawOval(new RectF(px(cx - r * 0.72f), px(cy + r * 0.18f),
                    px(cx + r * 0.72f), px(cy + r * 1.45f)), fill);
        }
        c.restore();

        stroke.setStyle(Paint.Style.STROKE);
        stroke.setShader(null);
        if (active) {
            stroke.setColor(0x55FFE08A);
            stroke.setStrokeWidth(px(5.5f));
            c.drawCircle(px(cx), px(cy), px(r + 1.5f), stroke);
        }
        stroke.setColor(active ? 0xFFF2CB78 : 0xCCB48A4B);
        stroke.setStrokeWidth(px(active ? 2.4f : 1.6f));
        c.drawCircle(px(cx), px(cy), px(r), stroke);

        if (dealer) {
            float bx = cx - r * 0.78f, by = cy - r * 0.72f;
            fill.setColor(0xFFE8C477);
            c.drawCircle(px(bx), px(by), px(8.4f), fill);
            text(10.5f, 0xFF1C2C1C, true, false);
            drawTextC(c, "庄", bx, by + 0.3f);
        }
    }

    private JSONObject player(int seat) {
        try {
            JSONArray ps = state.optJSONArray("players");
            if (ps != null && seat < ps.length()) return ps.optJSONObject(seat);
        } catch (Exception ignored) {}
        return new JSONObject();
    }

    private void drawScore(Canvas c, float cx, float cy, int score) {
        String s = (score > 0 ? "+" : "") + score;
        text(10.5f, score > 0 ? C_GOLD : (score < 0 ? 0xFFFF9C8E : C_MUTED), true, false);
        float w = textP.measureText(s) / U + 12;
        fillRRect(c, cx - w / 2f, cy - 8, cx + w / 2f, cy + 8, 8, 0x66000000);
        drawTextC(c, s, cx, cy);
    }

    private void drawMissingBadge(Canvas c, float cx, float cy, int missing, boolean won,
                                  int winFrom,
                                  float size) {
        String s;
        int bg, fg;
        if (won) {
            boolean selfdraw = winFrom < 0;
            s = "已胡·" + (selfdraw ? "自摸" : "点炮");
            bg = selfdraw ? 0xCC1F6B46 : 0xCC8A3E1F;
            fg = 0xFFFFE8A3;
        } else if (missing >= 0) {
            s = "缺" + SUIT_CN[missing]; bg = 0xCC1D4265; fg = 0xFFCBE6FF;
        } else {
            return;
        }
        text(size, fg, true, false);
        float w = textP.measureText(s) / U + size * 1.1f;
        float hh = size * 0.86f;
        fillRRect(c, cx - w / 2f, cy - hh, cx + w / 2f, cy + hh, hh, bg);
        if (size >= 13f) {
            strokeRRect(c, cx - w / 2f, cy - hh, cx + w / 2f, cy + hh, hh, 0xCCE8C477, 1.2f);
        }
        drawTextC(c, s, cx, cy);
    }

    /** 只画昵称；缺门/已胡徽章由 drawSeatBadge 统一画在头像旁。 */
    private void drawNameRow(Canvas c, float cx, float y, JSONObject pl, boolean highlight) {
        String nick = pl.optString("nick", "?");
        text(12f, highlight ? C_GOLD : C_TEXT, true, false);
        drawTextC(c, nick, cx, y);
    }

    /** 四家统一 14 号徽章，紧贴头像、朝桌心一侧。 */
    private void drawSeatBadge(Canvas c, int seat, JSONObject pl) {
        if (pl == null) return;
        boolean won = pl.optBoolean("won", false);
        int missing = pl.optInt("missing", -1);
        if (!won && missing < 0) return;
        String s = won ? "已胡" : ("缺" + SUIT_CN[missing]);
        float size = 14f;
        text(size, 0xFFFFFFFF, true, false);
        float hw = (textP.measureText(s) / U + size * 1.1f) / 2f;
        float hh = size * 0.86f;
        float cx, cy;
        if (seat == 2) {
            cx = 200f + 22f + 6f + hw;
            cy = 74f;
        } else if (seat == 3) {
            cx = 44f;
            cy = 132f - 22f - 4f - hh;
        } else if (seat == 1) {
            cx = 356f;
            cy = 132f - 22f - 4f - hh;
        } else {
            cx = 24f + 13.5f + 6f + hw;
            cy = statusY;
        }
        drawMissingBadge(c, cx, cy, missing, won, pl.optInt("win_from", -1), size);
    }

    /** 当前“刚出”牌是谁打的；最新弃牌被取走后 last_discard 为空，不亮。 */
    private boolean isLastDiscarder(int seat) {
        if (state == null || state.optBoolean("settled", false)) return false;
        JSONObject ld = state.optJSONObject("last_discard");
        if (ld == null) return false;
        int tile = ld.optInt("tile", -1);
        return tile >= 0 && tile < 27 && ld.optInt("seat", -1) == seat;
    }

    /** 打出刚出牌的玩家：头像外圈金色光晕。 */
    private void drawDiscardHalo(Canvas c, float cx, float cy, float r) {
        fill.setShader(null);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(0x30FFD76A);
        c.drawCircle(px(cx), px(cy), px(r + 7f), fill);
        stroke.setShader(null);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setColor(0xFFFFD76A);
        stroke.setStrokeWidth(px(2.6f));
        c.drawCircle(px(cx), px(cy), px(r + 3.6f), stroke);
    }

    private void drawBacksRow(Canvas c, int n, float cx, float y, float tw, float th, float gap) {
        n = Math.max(0, Math.min(n, 14));
        if (n <= 0) return;
        float total = n * tw + (n - 1) * gap;
        float x = cx - total / 2f;
        for (int i = 0; i < n; i++) {
            drawBack(c, x + i * (tw + gap), y, tw, th);
        }
    }

    private void drawBacksCol(Canvas c, int n, float x, float y0, float tw, float th, float gap) {
        n = Math.max(0, Math.min(n, 14));
        for (int i = 0; i < n; i++) {
            drawBack(c, x, y0 + i * (th + gap), tw, th);
        }
    }

    private int meldTiles(String kind) { return "pung".equals(kind) ? 3 : 4; }

    private float meldsWidth(JSONArray melds, float tw, float gap, float groupGap) {
        if (melds == null) return 0;
        float w = 0;
        for (int i = 0; i < melds.length(); i++) {
            JSONObject m = melds.optJSONObject(i);
            int n = meldTiles(m == null ? "" : m.optString("kind", ""));
            w += n * tw + (n - 1) * gap;
            if (i < melds.length() - 1) w += groupGap;
        }
        return w;
    }

    private void drawMeldsCentered(Canvas c, JSONArray melds, float cx, float y,
                                   float tw, float th, float gap, float groupGap) {
        if (melds == null || melds.length() == 0) return;
        float x = cx - meldsWidth(melds, tw, gap, groupGap) / 2f;
        for (int i = 0; i < melds.length(); i++) {
            JSONObject m = melds.optJSONObject(i);
            if (m == null) continue;
            int t = m.optInt("tile", 0);
            int n = meldTiles(m.optString("kind", ""));
            for (int k = 0; k < n; k++) {
                drawTile(c, t, x, y, tw, th, false);
                x += tw + gap;
            }
            x += groupGap - gap;
        }
    }

    /** 居中画副露，超过 maxW 时按比例缩小；用于上方玩家，尽量把牌画大。 */
    private void drawMeldsCenteredFit(Canvas c, JSONArray melds, float cx, float y,
                                      float maxW, float tw, float gap, float groupGap) {
        if (melds == null || melds.length() == 0) return;
        float w = meldsWidth(melds, tw, gap, groupGap);
        if (w > maxW && w > 0) {
            float k = maxW / w;
            tw *= k;
            gap *= k;
            groupGap *= k;
        }
        drawMeldsCentered(c, melds, cx, y, tw, tw * 4f / 3f, gap, groupGap);
    }

    private float drawMeldsLeft(Canvas c, JSONArray melds, float x0, float y,
                                float tw, float th, float gap, float groupGap, int ownerSeat) {
        if (melds == null || melds.length() == 0) return 0f;
        float x = x0;
        for (int i = 0; i < melds.length(); i++) {
            JSONObject m = melds.optJSONObject(i);
            if (m == null) continue;
            drawMeldGroup(c, m, x, y, tw, th, gap, ownerSeat, KONG_ADD_BACKING_SETTLE);
            x += meldGroupWidth(m.optString("kind", ""), tw, th, gap);
            if (i < melds.length() - 1) x += groupGap;
        }
        return x - x0;
    }

    private float settlementMeldsWidth(JSONArray melds, float tw, float th,
                                       float gap, float groupGap) {
        if (melds == null || melds.length() == 0) return 0f;
        float w = 0f;
        int count = 0;
        for (int i = 0; i < melds.length(); i++) {
            JSONObject m = melds.optJSONObject(i);
            if (m == null) continue;
            if (count > 0) w += groupGap;
            w += meldGroupWidth(m.optString("kind", ""), tw, th, gap);
            count++;
        }
        return w;
    }

    private void drawMeldsStack(Canvas c, JSONArray melds, float x0, float y0,
                                float tw, float th, float gap) {
        if (melds == null || melds.length() == 0) return;
        float y = y0;
        for (int i = 0; i < melds.length(); i++) {
            JSONObject m = melds.optJSONObject(i);
            if (m == null) continue;
            int t = m.optInt("tile", 0);
            int n = meldTiles(m.optString("kind", ""));
            float x = x0;
            for (int k = 0; k < n; k++) {
                drawTile(c, t, x, y, tw, th, false);
                x += tw + gap;
            }
            y += th + 2f;
        }
    }

    // ------------------------------------------------------------ 统一座位布局
    private JSONArray ownMelds() {
        // 用 players[0] 的副露：它带有打杠来源座位（from），me.melds 没有
        return player(0).optJSONArray("melds");
    }

    /** 自己手牌槽位：普通手牌、刚摸的牌、已胡时的胡牌张。 */
    private List<TileSlot> ownHandSlots() {
        List<TileSlot> out = new ArrayList<>();
        if (state == null) return out;
        JSONArray hand = state.optJSONArray("hand");
        int n = hand == null ? 0 : hand.length();
        for (int i = 0; i < n; i++) {
            out.add(new TileSlot(hand.optInt(i, 0), i, true, false, false));
        }
        int drawn = state.optInt("drawn", -1);
        if (drawn >= 0) out.add(new TileSlot(drawn, n, true, false, true));
        JSONObject p0 = player(0);
        if (p0.optBoolean("won", false)) {
            int wt = p0.optInt("win_tile", -1);
            if (wt >= 0 && wt < 27) out.add(new TileSlot(wt, -1, true, true, false));
        }
        return out;
    }

    /** 其他玩家手牌槽位：只有张数（牌背），已胡时追加 1 张明牌胡牌张。 */
    private List<TileSlot> otherHandSlots(JSONObject pl) {
        List<TileSlot> out = new ArrayList<>();
        if (pl == null) return out;
        int n = Math.max(0, pl.optInt("hand_count", 0));
        for (int i = 0; i < n; i++) out.add(new TileSlot(0, -1, false, false, false));
        if (pl.optBoolean("won", false)) {
            int wt = pl.optInt("win_tile", -1);
            if (wt >= 0 && wt < 27) out.add(new TileSlot(wt, -1, true, true, false));
        }
        return out;
    }

    private float baseGapBefore(TileSlot s) {
        return TILE_GAP + (s.drawn ? DRAWN_GAP : 0f) + (s.win ? WIN_GAP : 0f);
    }

    private float slotsWidth(List<TileSlot> slots, int from, int to) {
        if (to <= from) return 0f;
        float w = TILE_W;
        for (int i = from + 1; i < to; i++) {
            w += baseGapBefore(slots.get(i)) + TILE_W;
        }
        return w;
    }

    /** 自动换行：尽量少行，行内均衡；摸牌/胡牌张的额外间距也计入宽度。 */
    private List<List<TileSlot>> layoutSlots(List<TileSlot> slots, float span) {
        List<List<TileSlot>> lines = new ArrayList<>();
        int total = slots.size();
        if (total == 0) return lines;
        int per = total;
        for (int nLines = 1; nLines <= total; nLines++) {
            int candidate = (total + nLines - 1) / nLines;
            boolean ok = true;
            for (int li = 0; li < nLines; li++) {
                int from = li * candidate;
                int to = Math.min(total, from + candidate);
                if (from < to && slotsWidth(slots, from, to) > span + 0.001f) {
                    ok = false;
                    break;
                }
            }
            if (ok) {
                per = candidate;
                break;
            }
        }
        for (int from = 0; from < total; from += per) {
            int to = Math.min(total, from + per);
            lines.add(new ArrayList<>(slots.subList(from, to)));
        }
        return lines;
    }

    private float handDepth(List<List<TileSlot>> lines) {
        if (lines == null || lines.isEmpty()) return 0f;
        return lines.size() * TILE_H + (lines.size() - 1) * LINE_GAP;
    }

    private List<List<JSONObject>> packMelds(JSONArray melds, float span) {
        return packMelds(melds, span, TILE_W, TILE_H, TILE_GAP);
    }

    private List<List<JSONObject>> packMelds(JSONArray melds, float span,
                                             float tw, float th, float gap) {
        List<List<JSONObject>> lines = new ArrayList<>();
        if (melds == null) return lines;
        List<JSONObject> cur = new ArrayList<>();
        float w = 0f;
        for (int i = 0; i < melds.length(); i++) {
            JSONObject m = melds.optJSONObject(i);
            if (m == null) continue;
            float gw = meldGroupWidth(m.optString("kind", ""), tw, th, gap);
            float add = cur.isEmpty() ? gw : GROUP_GAP + gw;
            if (!cur.isEmpty() && w + add > span + 0.001f) {
                lines.add(cur);
                cur = new ArrayList<>();
                w = gw;
            } else {
                w += add;
            }
            cur.add(m);
        }
        if (!cur.isEmpty()) lines.add(cur);
        return lines;
    }

    private float meldLinesWidth(List<JSONObject> line) {
        return meldLinesWidth(line, TILE_W, TILE_H, TILE_GAP);
    }

    private float meldLinesWidth(List<JSONObject> line, float tw, float th, float gap) {
        if (line == null || line.isEmpty()) return 0f;
        float w = 0f;
        for (int i = 0; i < line.size(); i++) {
            JSONObject m = line.get(i);
            w += meldGroupWidth(m.optString("kind", ""), tw, th, gap);
            if (i < line.size() - 1) w += GROUP_GAP;
        }
        return w;
    }

    /** 副露一组的占用宽度：暗杠四张竖放，补杠第四张叠在第二、三张接缝上，打杠含一张横放牌。 */
    private float meldGroupWidth(String kind, float tw, float th, float gap) {
        if ("pung".equals(kind)) return 3f * tw + 2f * gap;
        if ("kong_add".equals(kind)) return 3f * tw + 2f * gap;
        if ("kong_direct".equals(kind)) return 3f * tw + th + 3f * gap;
        return 4f * tw + 3f * gap;
    }

    private float meldGroupWidth(String kind) {
        return meldGroupWidth(kind, TILE_W, TILE_H, TILE_GAP);
    }

    private float meldDepth(List<List<JSONObject>> lines) {
        return meldDepth(lines, TILE_H);
    }

    private float meldDepth(List<List<JSONObject>> lines, float th) {
        if (lines == null || lines.isEmpty()) return 0f;
        return lines.size() * th + (lines.size() - 1) * LINE_GAP;
    }

    private float topBlockBottom() {
        JSONObject pl = player(2);
        float hd = handDepth(layoutSlots(otherHandSlots(pl), TOP_SPAN));
        float md = meldDepth(packMelds(pl.optJSONArray("melds"), TOP_SPAN));
        return TOP_HAND_Y + hd + (md > 0f ? MELD_GAP + md : 0f);
    }

    /** 胡牌张标记：金框 + 小号“胡”角标（在任意已旋转局部坐标中可用）。 */
    private void markWinningTile(Canvas c, float x, float y, float w, float h) {
        strokeRRect(c, x - 1.2f, y - 1.2f, x + w + 1.2f, y + h + 1.2f,
                4.5f, 0xFFFFDD8C, 2.1f);
        float ms = Math.max(4.8f, Math.min(9f, w * 0.30f));
        float bw = ms * 1.7f, bh = ms * 1.35f;
        float bx = x + w - bw - 1.6f;
        float by = y + 1.6f;
        fillRRect(c, bx, by, bx + bw, by + bh, 3f, 0xE6B07A25);
        text(ms, 0xFFFFF6D8, true, false);
        drawTextC(c, "胡", bx + bw / 2f, by + bh / 2f);
    }

    private void drawSlotLocal(Canvas c, TileSlot s, float x, float y) {
        if (s.win) {
            drawTile(c, s.tile, x, y, TILE_W, TILE_H, true);
            markWinningTile(c, x, y, TILE_W, TILE_H);
        } else if (s.face) {
            drawTile(c, s.tile, x, y, TILE_W, TILE_H, true);
        } else {
            drawBack(c, x, y, TILE_W, TILE_H);
        }
    }

    /** 在局部坐标画手牌；+y 朝本家屏幕边（外），-y 朝桌心（内）。 */
    private void drawHandLocal(Canvas c, List<List<TileSlot>> lines) {
        if (lines == null) return;
        for (int li = 0; li < lines.size(); li++) {
            List<TileSlot> line = lines.get(li);
            float w = slotsWidth(line, 0, line.size());
            float x = -w / 2f;
            float y = -TILE_H - li * (TILE_H + LINE_GAP);
            for (int k = 0; k < line.size(); k++) {
                TileSlot s = line.get(k);
                if (k > 0) x += baseGapBefore(s);
                drawSlotLocal(c, s, x, y);
                x += TILE_W;
            }
        }
    }

    private void drawMeldGroup(Canvas c, JSONObject m, float x, float y,
                               float tw, float th, float gap, int ownerSeat, int backing) {
        String kind = m.optString("kind", "");
        int tile = m.optInt("tile", 0);
        if ("pung".equals(kind)) {
            for (int k = 0; k < 3; k++) {
                drawTile(c, tile, x + k * (tw + gap), y, tw, th, false);
            }
        } else if ("kong_add".equals(kind)) {
            for (int k = 0; k < 3; k++) {
                drawTile(c, tile, x + k * (tw + gap), y, tw, th, false);
            }
            // 第四张正面朝上，中心压在第二、三张的接缝上；先铺不透明牌底再画牌面，
            // 不使用阴影/半透明遮罩，避免透出底下两张。
            float ox = x + 1.5f * tw + 1.5f * gap;
            float rad = tw * 0.10f;
            fillRRect(c, ox, y, ox + tw, y + th, rad, backing);
            drawTile(c, tile, ox, y, tw, th, false);
            float scale = tw / TILE_W;
            float darkW = 0.8f * scale;
            float goldW = 1.4f * scale;
            strokeRRect(c, ox - darkW, y - darkW, ox + tw + darkW, y + th + darkW,
                    rad + darkW, KONG_ADD_OUTLINE_DARK, darkW);
            strokeRRect(c, ox - goldW * 0.2f, y - goldW * 0.2f,
                    ox + tw + goldW * 0.2f, y + th + goldW * 0.2f,
                    rad, C_GOLD, goldW);
        } else if ("kong_direct".equals(kind)) {
            int from = m.optInt("from", -1);
            int sideways = 0;
            if (from >= 0 && from != ownerSeat) {
                int rel = ((from - ownerSeat) % 4 + 4) % 4;
                if (rel == 1) sideways = 3;        // 下家 → 最右
                else if (rel == 2) sideways = 1;   // 对家 → 中间
                else if (rel == 3) sideways = 0;   // 上家 → 最左
            }
            float cx = x;
            for (int s = 0; s < 4; s++) {
                if (s == sideways) {
                    // 横放：底边与竖牌对齐，横向占 TH
                    drawTileRot(c, tile, cx + th / 2f, y + th - tw / 2f, tw, th, 90f);
                    cx += th + gap;
                } else {
                    drawTile(c, tile, cx, y, tw, th, false);
                    cx += tw + gap;
                }
            }
        } else if ("kong_an".equals(kind)) {
            // 三张牌背 + 一张明牌
            for (int k = 0; k < 3; k++) {
                drawBack(c, x + k * (tw + gap), y, tw, th);
            }
            drawTile(c, tile, x + 3f * (tw + gap), y, tw, th, false);
        } else {
            for (int k = 0; k < 4; k++) {
                drawTile(c, tile, x + k * (tw + gap), y, tw, th, false);
            }
        }
    }

    private void drawMeldsLocal(Canvas c, List<List<JSONObject>> lines, float handDepth, int ownerSeat) {
        drawMeldsLocal(c, lines, handDepth, ownerSeat, TILE_W, TILE_H, TILE_GAP);
    }

    private void drawMeldsLocal(Canvas c, List<List<JSONObject>> lines, float handDepth,
                                int ownerSeat, float tw, float th, float gap) {
        if (lines == null) return;
        for (int li = 0; li < lines.size(); li++) {
            List<JSONObject> line = lines.get(li);
            float w = meldLinesWidth(line, tw, th, gap);
            float x = -w / 2f;
            float y = -(handDepth + MELD_GAP + th) - li * (th + LINE_GAP);
            for (int gi = 0; gi < line.size(); gi++) {
                JSONObject m = line.get(gi);
                if (gi > 0) x += GROUP_GAP;
                drawMeldGroup(c, m, x, y, tw, th, gap, ownerSeat,
                        KONG_ADD_BACKING);
                x += meldGroupWidth(m.optString("kind", ""), tw, th, gap);
            }
        }
    }

    private void drawSeat(Canvas c, int seat, JSONObject win) {
        JSONObject pl = player(seat);
        if (pl == null || pl.length() == 0) return;
        boolean over = state.optBoolean("over", false);
        boolean active = !over && state.optInt("turn", -1) == seat;
        if (win != null && win.optInt("from", -1) == seat) active = true;
        boolean dealer = state.optInt("dealer", -1) == seat;
        float ax = seat == 2 ? 200f : (seat == 3 ? 44f : 356f);
        float ay = seat == 2 ? 74f : 132f;
        boolean lastDiscarder = isLastDiscarder(seat);
        if (lastDiscarder) drawDiscardHalo(c, ax, ay, 22f);
        drawAvatar(c, seat, ax, ay, 22f, active, dealer);
        drawSeatBadge(c, seat, pl);
        drawNameRow(c, ax, seat == 2 ? 103f : 161f, pl, lastDiscarder);
        drawScore(c, ax, seat == 2 ? 119f : 177f, pl.optInt("score", 0));

        JSONArray melds = pl.optJSONArray("melds");
        float span = seat == 2 ? TOP_SPAN : Math.max(60f, sideBottom - SIDE_TOP);
        List<List<TileSlot>> handLines = layoutSlots(otherHandSlots(pl), span);
        float hd = handDepth(handLines);
        List<List<JSONObject>> meldLines = packMelds(melds, span);

        float anchorX, anchorY, deg;
        if (seat == 2) {
            anchorX = 200f;
            anchorY = TOP_HAND_Y;
            deg = 180f;
        } else if (seat == 3) {
            anchorX = 4f;
            anchorY = (SIDE_TOP + sideBottom) / 2f;
            deg = 90f;
        } else {
            anchorX = 396f;
            anchorY = (SIDE_TOP + sideBottom) / 2f;
            deg = -90f;
        }
        c.save();
        c.translate(px(anchorX), px(anchorY));
        c.rotate(deg);
        drawHandLocal(c, handLines);
        drawMeldsLocal(c, meldLines, hd, seat);
        c.restore();
    }

    // ------------------------------------------------------------ 中央区域
    private float centerY() {
        return (matTop + matBottom) / 2f;
    }

    private void drawCenter(Canvas c, JSONObject win) {
        // 牌桌中央毛毡
        fill.setShader(null);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(0x990A2C21);
        rrect(c, 80, matTop, 320, matBottom, 18, fill);
        strokeRRect(c, 80, matTop, 320, matBottom, 18, 0x55E8C477, 1.3f);

        float cy = centerY();
        float plaqueR = 36;
        fill.setShader(new RadialGradient(px(200), px(cy), px(plaqueR),
                0xFF4A3119, 0xFF1C1209, Shader.TileMode.CLAMP));
        fill.setStyle(Paint.Style.FILL);
        c.drawCircle(px(200), px(cy), px(plaqueR), fill);
        fill.setShader(null);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setColor(C_GOLD);
        stroke.setStrokeWidth(px(2f));
        c.drawCircle(px(200), px(cy), px(plaqueR), stroke);
        stroke.setColor(0x66E8C477);
        stroke.setStrokeWidth(px(1f));
        c.drawCircle(px(200), px(cy), px(plaqueR - 5), stroke);
        text(9.5f, C_GOLD, false, false);
        drawTextC(c, "牌墙", 200, cy - 15);
        text(20f, 0xFFFFE9B8, true, true);
        drawTextC(c, String.valueOf(state.optInt("wall_left", 0)), 200, cy + 4);
        text(8.5f, C_MUTED, false, false);
        drawTextC(c, "张", 200, cy + 21);

        // 四家的牌河
        JSONArray river = state.optJSONArray("river");
        if (river != null) {
            int from = win == null ? -1 : win.optInt("from", -1);
            drawRiverZone(c, river.optJSONArray(2), 134, matTop + 4, 266, cy - 42, false, -1);
            drawRiverZone(c, river.optJSONArray(0), 134, cy + 42, 266, matBottom - 6, false, -1);
            drawRiverZone(c, river.optJSONArray(3), 84, cy - 70, 130, cy + 80, true, -1);
            drawRiverZone(c, river.optJSONArray(1), 270, cy - 70, 316, cy + 80, true,
                    from == 1 ? 1 : -1);
            // 高亮被响应窗口指向的那张（该家最后一张牌）
            if (win != null && from >= 0 && from < 4) {
                highlightLastRiver(c, river.optJSONArray(from), from, cy, matBottom);
            }
        }
        drawLastDiscard(c);
    }

    private void highlightLastRiver(Canvas c, JSONArray tiles, int seat, float cy, float mb) {
        if (tiles == null || tiles.length() == 0) return;
        if (seat == 0 || seat == 2) {
            // 标注最后一张即可（简化：不重算区域，只画一圈提示）
        }
    }

    /** 在毛毡左上角放大展示当前弃牌；不写文字，最新弃牌被取走后隐藏。 */
    private void drawLastDiscard(Canvas c) {
        if (state == null) return;
        JSONObject ld = state.optJSONObject("last_discard");
        if (ld == null) return;
        int tile = ld.optInt("tile", -1);
        if (tile < 0 || tile >= 27) return;
        float cy = centerY();
        float y = matTop + 4f;
        float h = Math.min(58f, Math.max(24f, (cy - 74f) - y - 5f));
        float w = h * 0.75f;
        float x = 84f;
        fillRRect(c, x - 5f, y - 5f, x + w + 5f, y + h + 5f, 9f, 0xB80A2C21);
        strokeRRect(c, x - 5f, y - 5f, x + w + 5f, y + h + 5f, 9f, 0x99E8C477, 1.2f);
        drawTile(c, tile, x, y, w, h, true);
    }

    /**
     * 在给定区域内画若干张牌。rowMajor=false 横向从左到右排；
     * rowMajor=true 先纵后横（侧家牌河）。超量时只显示最新的一批。
     */
    private void drawRiverZone(Canvas c, JSONArray tiles, float x0, float y0, float x1, float y1,
                               boolean rowMajor, int unused) {
        if (tiles == null || tiles.length() == 0) return;
        int n = tiles.length();
        float w = x1 - x0, h = y1 - y0;
        if (w <= 2 || h <= 2) return;
        float gap = 1.15f;
        float tw = 22f, th = 29f;
        int cols = 1, rows = 1;
        boolean ok = false;
        for (tw = 22f; tw >= 9.5f; tw -= 0.5f) {
            th = tw * 4f / 3f;
            cols = Math.max(1, (int) Math.floor((w + gap) / (tw + gap)));
            rows = Math.max(1, (int) Math.floor((h + gap) / (th + gap)));
            if (cols * rows >= n) { ok = true; break; }
        }
        if (!ok) { /* 仍按最小尺寸尽量画，截断到容量 */ }
        int cap = cols * rows;
        int start = Math.max(0, n - cap);
        int count = n - start;
        int perRow = rowMajor ? rows : cols;
        int lines = (int) Math.ceil(count / (float) perRow);
        float usedW = rowMajor ? lines * (tw + gap) - gap : Math.min(cols, count) * (tw + gap) - gap;
        float usedH = rowMajor ? Math.min(rows, count) * (th + gap) - gap
                : Math.min(lines, rows) * (th + gap) - gap;
        float ox = x0 + Math.max(0, (w - usedW) / 2f);
        float oy = y0 + Math.max(0, (h - usedH) / 2f);

        for (int k = 0; k < count; k++) {
            int idx = start + k;
            int col, row;
            if (rowMajor) {
                row = k % rows;
                col = k / rows;
            } else {
                col = k % cols;
                row = k / cols;
            }
            float x = ox + (rowMajor ? col : col) * (tw + gap);
            float y = oy + (rowMajor ? row : row) * (th + gap);
            int t = tiles.optInt(idx, 0);
            drawTile(c, t, x, y, tw, th, false);
        }
    }

    // ------------------------------------------------------------ 自己区域
    private void drawOwnArea(Canvas c, List<String> actions, JSONObject win, boolean settled) {
        JSONObject me = state.optJSONObject("me");
        if (me == null) return;
        boolean over = state.optBoolean("over", false);
        boolean active = !over && !settled && !actions.isEmpty();
        boolean dealer = state.optInt("dealer", -1) == 0;

        // 自己的头像与累计分
        boolean lastDiscarder = isLastDiscarder(0);
        if (lastDiscarder) drawDiscardHalo(c, 24, statusY, 13.5f);
        drawAvatar(c, 0, 24, statusY, 13.5f, active, dealer);
        text(12f, lastDiscarder ? C_GOLD : C_TEXT, true, false);
        drawTextL(c, "你", 92, statusY - 8);
        int myScore = player(0).optInt("score", 0);
        text(9.5f, C_GOLD, false, false);
        drawTextL(c, "累计 " + (myScore >= 0 ? "+" : "") + myScore, 92, statusY + 8);
        drawSeatBadge(c, 0, player(0));

        // 中央提示 / 轮次状态
        boolean canWin = actions.contains("win");
        String msg;
        if (settled && settleTableView) {
            msg = "终局牌桌 · 可复盘";
        } else if (settled) {
            msg = "本局已结束";
        } else if (win != null) {
            String from = win.optInt("from", -1) >= 0 && win.optInt("from", -1) < 4
                    ? player(win.optInt("from", 0)).optString("nick", "?") : "?";
            msg = from + " 打出 " + tileName(win.optInt("tile", 0))
                    + (canWin ? " · 可以胡（点炮）" : " · 可以碰/杠");
        } else if (canWin) {
            msg = "可以自摸！";
        } else if (actions.contains("discard")) {
            msg = "轮到你出牌";
        } else if (actions.contains("miss")) {
            msg = "请选择缺门";
        } else if (state.optBoolean("ai_only", false)) {
            msg = "你已胡牌 · 其他玩家出牌中…";
        } else {
            msg = "等待其他玩家…";
        }
        text(11.5f, 0xFFFFE9B8, true, false);
        msg = fitText(msg, 210);
        drawTextC(c, msg, 240, statusY);

        if (!settled) {
            // 出牌/响应按钮
            if (win != null || actions.contains("win")
                    || actions.contains("kong_an") || actions.contains("kong_add")) {
                drawActionButtons(c, actions, win);
            }
        }

        // 自己的副露与手牌：和三家共用同一套牌张尺寸与排布规则
        drawOwnMelds(c);
        JSONArray handArr = state.optJSONArray("hand");
        int n = handArr == null ? 0 : handArr.length();
        int drawn = state.optInt("drawn", -1);
        int total = n + (drawn >= 0 ? 1 : 0);
        if (missOverlay || exchangeOverlay) {
            // 定缺/换三张时整屏压暗，但手牌要看清：保留两行放大显示。
            if (total > 0) drawMissHand(c, handArr, drawn, total);
        } else {
            drawOwnHand(c, actions, settled);
        }

        // 底部提示
        String hint;
        if (exchangeOverlay) {
            hint = "点选手牌选3张同花色 · 再点确定";
            text(10.5f, 0xFFFFD76A, true, false);
        } else if (missOverlay) {
            hint = "对照花色张数 · 选一门作缺门";
            text(10.5f, 0xFFFFD76A, true, false);
        } else if (selected >= 0 && n >= 0 && !settled) {
            int id = selected < n ? (handArr == null ? -1 : handArr.optInt(selected, -1))
                    : drawn;
            hint = "再点一次打出 " + (id >= 0 ? tileName(id) : "");
            text(10.5f, 0xFFFFD76A, true, false);
        } else if (settled && settleTableView) {
            hint = "终局牌桌 · 点击下方返回结算";
            text(10f, 0x99D7E8DA, false, false);
        } else if (settled) {
            hint = "";
        } else {
            hint = "点牌选择 · 再点一次打出";
            text(10f, 0x99D7E8DA, false, false);
        }
        if (!hint.isEmpty()) drawTextC(c, hint, 200, DH - 24);
    }

    /** 自己正常行牌时的手牌：单独放大为 27.2×36.27，仍为单行，点击命中区由同一布局产生。 */
    private void drawOwnHand(Canvas c, List<String> actions, boolean settled) {
        List<TileSlot> slots = ownHandSlots();
        if (slots.isEmpty()) return;
        float total = OWN_TILE_W;
        for (int i = 1; i < slots.size(); i++) {
            total += ownSlotGap(slots.get(i)) + OWN_TILE_W;
        }
        float x = 200f - total / 2f;
        float y = handTop;
        for (int k = 0; k < slots.size(); k++) {
            TileSlot s = slots.get(k);
            if (k > 0) x += ownSlotGap(s);
            float tx = x;
            float ty = y;
            boolean sel = !settled && s.index >= 0 && s.index == selected;
            if (sel) ty -= 8f;
            if (s.win) {
                drawTile(c, s.tile, tx, ty, OWN_TILE_W, OWN_TILE_H, true);
                markWinningTile(c, tx, ty, OWN_TILE_W, OWN_TILE_H);
            } else {
                drawTile(c, s.tile, tx, ty, OWN_TILE_W, OWN_TILE_H, true);
                if (sel) strokeTile(c, tx - 1.2f, ty - 1.2f,
                        OWN_TILE_W + 2.4f, OWN_TILE_H + 2.4f, 0xFFFFD76A, 2f);
                if (s.drawn) strokeTile(c, tx - 0.8f, ty - 0.8f,
                        OWN_TILE_W + 1.6f, OWN_TILE_H + 1.6f, 0xAAFFE08A, 1.3f);
            }
            if (!settled && !missOverlay && !exchangeOverlay && !kongChooser
                    && actions.contains("discard") && s.index >= 0) {
                Hit h = new Hit(H_HAND, new RectF(tx, ty, tx + OWN_TILE_W, ty + OWN_TILE_H));
                h.index = s.index;
                h.tile = s.tile;
                hits.add(h);
            }
            x += OWN_TILE_W;
        }
    }

    private float ownSlotGap(TileSlot s) {
        return OWN_HAND_GAP + (s.drawn ? DRAWN_GAP : 0f) + (s.win ? WIN_GAP : 0f);
    }

    /** 自己的副露：与自己手牌同尺寸，靠桌心一侧（上方）并排/换行。 */
    private void drawOwnMelds(Canvas c) {
        List<List<JSONObject>> lines = packMelds(ownMelds(), OWN_SPAN,
                OWN_TILE_W, OWN_TILE_H, TILE_GAP);
        if (lines.isEmpty()) return;
        c.save();
        c.translate(px(200f), px(handTop + OWN_TILE_H));
        drawMeldsLocal(c, lines, OWN_TILE_H, 0, OWN_TILE_W, OWN_TILE_H, TILE_GAP);
        c.restore();
    }

    private void drawActionButtons(Canvas c, List<String> actions, JSONObject win) {
        // 响应窗口：胡 / 杠 / 碰 / 过
        if (win != null) {
            List<String> opts = new ArrayList<>();
            if (actions.contains("win")) opts.add("win");
            if (actions.contains("kong_direct")) opts.add("kong_direct");
            if (actions.contains("pung")) opts.add("pung");
            if (actions.contains("pass")) opts.add("pass");
            float bw = 62, winBw = 78, bh = 38, gap = 10;
            float total = 0;
            for (String k : opts) total += "win".equals(k) ? winBw : bw;
            total += Math.max(0, opts.size() - 1) * gap;
            float x = 200 - total / 2f;
            for (String k : opts) {
                float w = "win".equals(k) ? winBw : bw;
                drawButton(c, x, actionTop, x + w, actionTop + bh,
                        "win".equals(k) ? "胡·点炮" : labelFor(k), k);
                if (!kongChooser && !missOverlay) {
                    Hit h = new Hit(H_ACTION, new RectF(x, actionTop, x + w, actionTop + bh));
                    h.kind = k;
                    hits.add(h);
                }
                x += w + gap;
            }
            return;
        }
        // 自己回合：自摸胡 / 杠
        List<String> opts = new ArrayList<>();
        if (actions.contains("win")) opts.add("win");
        if (actions.contains("kong_an") || actions.contains("kong_add")) opts.add("__kong__");
        if (opts.isEmpty()) return;
        float bw = 62, winBw = 78, bh = 38, gap = 10;
        float total = 0;
        for (String k : opts) total += "win".equals(k) ? winBw : bw;
        total += Math.max(0, opts.size() - 1) * gap;
        float x = 200 - total / 2f;
        for (String k : opts) {
            float w = "win".equals(k) ? winBw : bw;
            drawButton(c, x, actionTop, x + w, actionTop + bh,
                    "__kong__".equals(k) ? "杠" : "胡·自摸", k);
            if (!kongChooser && !missOverlay) {
                Hit h = new Hit(H_ACTION, new RectF(x, actionTop, x + w, actionTop + bh));
                h.kind = k;
                hits.add(h);
            }
            x += w + gap;
        }
    }

    private String labelFor(String kind) {
        switch (kind) {
            case "win": return "胡";
            case "pung": return "碰";
            case "kong_direct": return "杠";
            case "pass": return "过";
            default: return kind;
        }
    }

    private void drawButton(Canvas c, float l, float t, float r, float b, String label, String kind) {
        int top, bottom, border;
        switch (kind) {
            case "win": top = 0xFFD75A4A; bottom = 0xFF9E2D24; border = 0xFFFFD98A; break;
            case "pung": top = 0xFF3EA36B; bottom = 0xFF1F6B47; border = 0xFFB9EBC9; break;
            case "kong": case "kong_direct": case "__kong__":
                top = 0xFF4B88C8; bottom = 0xFF2A5B93; border = 0xFFCBE6FF; break;
            default: top = 0xFF6C8173; bottom = 0xFF42574A; border = 0xFFC9D8CD; break;
        }
        LinearGradient lg = new LinearGradient(px(l), px(t), px(l), px(b), top, bottom, Shader.TileMode.CLAMP);
        fill.setShader(lg);
        fill.setStyle(Paint.Style.FILL);
        rrect(c, l, t, r, b, 10, fill);
        fill.setShader(null);
        if ("win".equals(kind)) {
            float pulse = animationsEnabled()
                    ? (float) (0.5 + 0.5 * Math.sin(SystemClock.uptimeMillis() / 220.0)) : 0.5f;
            int glow = Color.argb((int) (45 + 55 * pulse), 255, 215, 120);
            strokeRRect(c, l - 2.2f, t - 2.2f, r + 2.2f, b + 2.2f, 12, glow, 3.2f);
        }
        strokeRRect(c, l, t, r, b, 10, border, 1.6f);
        // 高光
        fill.setColor(0x22FFFFFF);
        rrect(c, l + 3, t + 2, r - 3, t + 10, 6, fill);
        text(label.indexOf('·') >= 0 ? 13.5f : 17f, 0xFFFFFFFF, true, false);
        drawTextC(c, label, (l + r) / 2f, (t + b) / 2f);
    }

    private void drawWindowCountdown(Canvas c, JSONObject win, List<String> actions) {
        if (win == null) return;
        long elapsed = SystemClock.uptimeMillis() - windowStamp;
        float remain = Math.max(0f, windowLeft - elapsed / 1000f);
        float frac = Math.max(0f, Math.min(1f, remain / 8f));
        fillRRect(c, 180, actionTop - 8, 280, actionTop - 4, 2, 0x55000000);
        fillRRect(c, 180, actionTop - 8, 180 + 100 * frac, actionTop - 4, 2, C_GOLD);
        text(9.5f, C_GOLD, false, false);
        drawTextR(c, "剩 " + Math.round(remain) + "s", 168, actionTop - 6);
        // 被响应的大牌
        if (win.optInt("tile", -1) >= 0) {
            drawTile(c, win.optInt("tile"), 14, actionTop, 30, 40, true);
            strokeTile(c, 13, actionTop - 1, 32, 42, 0xFFFFD76A, 1.6f);
        }
    }

    private String tileName(int id) {
        if (id < 0 || id >= 27) return "?";
        return (id % 9 + 1) + SUIT_CN[id / 9];
    }

    // ------------------------------------------------------------ 定缺/杠选择
    /** 定缺时放大手牌的牌宽：13/14 张分两行，每行最多 7 张。 */
    private float missHandTileW(int total) {
        int rows = total <= 7 ? 1 : 2;
        int perRow = (total + rows - 1) / rows;
        float gap = 2f;
        return Math.min(40f, (380f - gap * (perRow - 1)) / perRow);
    }

    /** 定缺放大手牌区块顶边（设计坐标）；底边固定在提示文字上方，不被压暗层覆盖。 */
    private float missHandTopY(int total) {
        int rows = total <= 7 ? 1 : 2;
        float th = missHandTileW(total) * 4f / 3f;
        float blockH = rows * th + (rows - 1) * 3f;
        return DH - 38f - blockH;
    }

    private void drawMissHand(Canvas c, JSONArray handArr, int drawn, int total) {
        if (handArr == null && drawn < 0) return;
        float gap = 2f;
        float tw = missHandTileW(total);
        float th = tw * 4f / 3f;
        float rowGap = 3f;
        int rows = total <= 7 ? 1 : 2;
        int perRow = (total + rows - 1) / rows;
        float top = missHandTopY(total);
        for (int r = 0; r < rows; r++) {
            int from = r * perRow;
            int count = Math.min(perRow, total - from);
            if (count <= 0) continue;
            float rowW = count * tw + (count - 1) * gap;
            float x = (400f - rowW) / 2f;
            float y = top + r * (th + rowGap);
            for (int k = 0; k < count; k++) {
                int i = from + k;
                boolean isDrawn = drawn >= 0 && i == total - 1;
                int id = isDrawn ? drawn : handArr.optInt(i, 0);
                boolean sel = exchangeOverlay && exchangePicks.contains(i);
                float ty = y - (sel ? 6f : 0f);
                drawTile(c, id, x, ty, tw, th, true);
                if (sel) strokeTile(c, x - 1.2f, ty - 1.2f, tw + 2.4f, th + 2.4f,
                        0xFFFFD76A, 2f);
                else if (isDrawn) strokeTile(c, x - 0.8f, ty - 0.8f, tw + 1.6f, th + 1.6f,
                        0xAAFFE08A, 1.5f);
                if (exchangeOverlay) {
                    Hit h = new Hit(H_HAND, new RectF(x, ty, x + tw, ty + th));
                    h.index = i;
                    h.tile = id;
                    hits.add(h);
                }
                x += tw + gap;
            }
        }
    }

    private int handTileAt(int index) {
        if (state == null) return -1;
        JSONArray h = state.optJSONArray("hand");
        int n = h == null ? 0 : h.length();
        int drawn = state.optInt("drawn", -1);
        int total = n + (drawn >= 0 ? 1 : 0);
        if (index < 0 || index >= total) return -1;
        if (drawn >= 0 && index == total - 1) return drawn;
        return h == null ? -1 : h.optInt(index, -1);
    }

    /** 压暗层下沿：停在大号手牌区上方，保证选中上浮的牌和描边不被盖住。 */
    private float handCutY() {
        JSONArray handArr = state == null ? null : state.optJSONArray("hand");
        int total = (handArr == null ? 0 : handArr.length())
                + (state != null && state.optInt("drawn", -1) >= 0 ? 1 : 0);
        float cutY = handTop - 6f;
        if (total > 0) cutY = Math.min(cutY, missHandTopY(total) - 9f);
        return cutY;
    }

    private void drawExchangeOverlay(Canvas c) {
        fill.setShader(null);
        fill.setColor(0xB0000000);
        fill.setStyle(Paint.Style.FILL);
        c.drawRect(0, 0, Wpx, px(Math.max(0f, handCutY())), fill);

        float top = Math.max(120, (DH - 206) / 2f);
        float bottom = top + 206;
        fillRRect(c, 34, top, 366, bottom, 18, 0xF20D3728);
        strokeRRect(c, 34, top, 366, bottom, 18, C_GOLD, 1.8f);
        text(21f, C_GOLD, true, true);
        drawTextC(c, "换三张", 200, top + 32);
        text(10.5f, C_MUTED, false, false);
        drawTextC(c, "选3张同花色的牌，四家按逆时针同时交换", 200, top + 58);

        int picked = exchangePicks.size();
        int suit = -1;
        boolean sameSuit = true;
        for (int idx : exchangePicks) {
            int id = handTileAt(idx);
            if (id < 0) continue;
            if (suit < 0) suit = id / 9;
            else if (suit != id / 9) sameSuit = false;
        }
        String status;
        if (picked == 0) status = "已选 0/3 · 需同一花色";
        else if (!sameSuit) status = "花色不一致";
        else status = "已选 " + picked + "/3 · " + SUIT_CN[suit];
        text(13f, picked == 3 && sameSuit ? C_GOLD : C_TEXT, true, false);
        drawTextC(c, status, 200, top + 90);

        boolean ready = picked == 3 && sameSuit;
        float bx0 = 128, bx1 = 272, by0 = top + 112, by1 = by0 + 42;
        int topColor = ready ? 0xFF3EA36B : 0xFF4A6155;
        int bottomColor = ready ? 0xFF1F6B47 : 0xFF30453A;
        fill.setShader(new LinearGradient(px(bx0), px(by0), px(bx0), px(by1),
                topColor, bottomColor, Shader.TileMode.CLAMP));
        fill.setStyle(Paint.Style.FILL);
        rrect(c, bx0, by0, bx1, by1, 12, fill);
        fill.setShader(null);
        strokeRRect(c, bx0, by0, bx1, by1, 12, ready ? C_GOLD : 0xFF6C8173, 1.6f);
        text(15f, ready ? 0xFFEFFFF2 : 0xFFB7C9BD, true, false);
        drawTextC(c, ready ? "确认换三张" : "选满3张同花色牌", (bx0 + bx1) / 2f, (by0 + by1) / 2f);
        if (ready) hits.add(new Hit(H_EXCHANGE_OK, new RectF(bx0, by0, bx1, by1)));

        text(9f, C_MUTED, false, false);
        drawTextC(c, "你的3张交给下家 · 收到上家的3张", 200, bottom - 18);
    }

    private void toggleExchangePick(int index, int tile) {
        int pos = exchangePicks.indexOf(index);
        if (pos >= 0) {
            exchangePicks.remove(pos);
            invalidate();
            return;
        }
        if (exchangePicks.size() >= 3) {
            flash("最多只能选3张");
            return;
        }
        if (!exchangePicks.isEmpty()) {
            int first = handTileAt(exchangePicks.get(0));
            if (first >= 0 && tile >= 0 && first / 9 != tile / 9) {
                flash("三张牌必须同一花色");
                return;
            }
        }
        exchangePicks.add(index);
        invalidate();
    }

    private void submitExchange() {
        if (exchangePicks.size() != 3) {
            flash("请选择3张同花色牌");
            return;
        }
        int[] tiles = new int[3];
        int suit = -1;
        for (int i = 0; i < 3; i++) {
            int id = handTileAt(exchangePicks.get(i));
            if (id < 0) {
                flash("手牌状态已变化，请重新选择");
                return;
            }
            if (suit < 0) suit = id / 9;
            else if (suit != id / 9) {
                flash("三张牌必须同一花色");
                return;
            }
            tiles[i] = id;
        }
        if (listener != null) listener.onExchange(tiles);
    }

    private void drawMissOverlay(Canvas c) {
        fill.setShader(null);
        fill.setColor(0xB0000000);
        fill.setStyle(Paint.Style.FILL);
        // 只压暗手牌区上方；底部放大后的手牌保持原亮度。
        c.drawRect(0, 0, Wpx, px(Math.max(0f, handCutY())), fill);
        float top = Math.max(120, (DH - 250) / 2f);
        float bottom = top + 250;
        fillRRect(c, 34, top, 366, bottom, 18, 0xF20D3728);
        strokeRRect(c, 34, top, 366, bottom, 18, C_GOLD, 1.8f);
        text(21f, C_GOLD, true, true);
        drawTextC(c, "定缺", 200, top + 34);
        text(10.5f, C_MUTED, false, false);
        drawTextC(c, "选择一门作缺门：缺门牌不能碰、杠", 200, top + 58);
        JSONObject me = state.optJSONObject("me");
        JSONArray sc = me == null ? null : me.optJSONArray("suit_counts");
        float bw = 94, bh = 98, gap = 8;
        float x = 200 - (bw * 3 + gap * 2) / 2f;
        float y = top + 78;
        for (int s = 0; s < 3; s++) {
            int cnt = sc == null ? 0 : sc.optInt(s, 0);
            fillRRect(c, x, y, x + bw, y + bh, 12, 0xFF164C37);
            strokeRRect(c, x, y, x + bw, y + bh, 12, SUIT_COLORS[s] | 0xFF000000, 1.8f);
            text(26f, SUIT_COLORS[s], true, true);
            drawTextC(c, SUIT_CN[s], x + bw / 2, y + 34);
            text(11f, C_TEXT, false, false);
            drawTextC(c, cnt + " 张", x + bw / 2, y + 68);
            Hit h = new Hit(H_MISS, new RectF(x, y, x + bw, y + bh));
            h.suit = s;
            hits.add(h);
            x += bw + gap;
        }
        text(9.5f, 0x99D7E8DA, false, false);
        drawTextC(c, "提示：一般选张数最少的那门", 200, bottom - 18);
    }

    private void drawKongChooser(Canvas c) {
        fill.setShader(null);
        fill.setColor(0xB0000000);
        fill.setStyle(Paint.Style.FILL);
        c.drawRect(0, 0, Wpx, Hpx, fill);
        JSONArray ks = state.optJSONArray("kongs");
        int n = ks == null ? 0 : ks.length();
        int cols = Math.min(4, Math.max(1, n));
        int rows = (n + 3) / 4;
        float top = Math.max(100, (DH - (120 + rows * 74)) / 2f);
        float bottom = top + 100 + rows * 74;
        fillRRect(c, 40, top, 360, bottom, 18, 0xF20D3728);
        strokeRRect(c, 40, top, 360, bottom, 18, C_GOLD, 1.8f);
        text(20f, C_GOLD, true, true);
        drawTextC(c, "选择要杠的牌", 200, top + 32);
        float tw = 36, th = 48, gap = 10;
        for (int i = 0; i < n; i++) {
            JSONObject k = ks.optJSONObject(i);
            if (k == null) continue;
            int col = i % 4, row = i / 4;
            float x = 200 - (cols * tw + (cols - 1) * gap) / 2f + col * (tw + gap);
            float y = top + 64 + row * 74;
            drawTile(c, k.optInt("tile", 0), x, y, tw, th, true);
            text(9f, C_MUTED, false, false);
            String kind = k.optString("kind", "");
            drawTextC(c, "kong_an".equals(kind) ? "暗杠" : "贴杠", x + tw / 2, y + th + 12);
            Hit h = new Hit(H_KONG, new RectF(x, y, x + tw, y + th));
            h.kind = kind;
            h.tile = k.optInt("tile", 0);
            hits.add(h);
        }
    }

    // ------------------------------------------------------------ 结算
    private int winTileOf(JSONArray wins, int seat) {
        if (wins == null) return -1;
        for (int i = 0; i < wins.length(); i++) {
            JSONObject w = wins.optJSONObject(i);
            if (w != null && w.optInt("seat", -1) == seat) return w.optInt("tile", -1);
        }
        return -1;
    }

    private int meldTileCount(JSONArray melds) {
        int n = 0;
        if (melds != null) {
            for (int i = 0; i < melds.length(); i++) {
                JSONObject m = melds.optJSONObject(i);
                n += meldTiles(m == null ? "" : m.optString("kind", ""));
            }
        }
        return n;
    }

    private String seatLabel(int seat, JSONArray rows, int mySeat) {
        if (seat == mySeat) return "你";
        if (rows != null) {
            for (int i = 0; i < rows.length(); i++) {
                JSONObject r = rows.optJSONObject(i);
                if (r != null && r.optInt("seat", -1) == seat) {
                    String nm = r.optString("nick", "");
                    if (!nm.isEmpty()) return nm;
                }
            }
        }
        JSONObject p = player(seat);
        if (p != null && p.length() > 0) return p.optString("nick", SEAT_CN[seat % 4]);
        return SEAT_CN[seat % 4];
    }

    private String winSummary(JSONArray wins, JSONArray rows) {
        StringBuilder sb = new StringBuilder("本局胡牌：");
        for (int i = 0; i < wins.length(); i++) {
            JSONObject w = wins.optJSONObject(i);
            if (w == null) continue;
            if (sb.length() > "本局胡牌：".length()) sb.append("；");
            int seat = w.optInt("seat", -1);
            boolean selfdraw = w.optBoolean("selfdraw", false);
            sb.append(seatLabel(seat, rows, 0))
                    .append(selfdraw ? " 自摸 " : " 点炮胡 ")
                    .append(tileName(w.optInt("tile", -1)));
            if (!selfdraw) {
                int from = w.optInt("from", -1);
                if (from >= 0) sb.append("（").append(seatLabel(from, rows, 0)).append("放炮）");
            }
        }
        return sb.toString();
    }

    /** 按座位汇总得分往来（合并同对方同原因的多笔），供详情页使用。 */
    private List<DetailEntry> seatEntries(JSONObject settle, int seat, JSONArray rows, int mySeat) {
        List<DetailEntry> out = new ArrayList<>();
        JSONArray ledger = settle.optJSONArray("ledger");
        if (ledger == null) return out;
        Map<String, Integer> index = new LinkedHashMap<>();
        for (int i = 0; i < ledger.length(); i++) {
            JSONObject it = ledger.optJSONObject(i);
            if (it == null) continue;
            int from = it.optInt("from", -1);
            int to = it.optInt("to", -1);
            int pts = it.optInt("points", 0);
            if (pts == 0) continue;
            String reason = it.optString("reason", "");
            boolean in;
            int other;
            if (to == seat) { in = true; other = from; }
            else if (from == seat) { in = false; other = to; }
            else continue;
            String key = (in ? "I|" : "O|") + other + "|" + reason;
            Integer pos = index.get(key);
            if (pos != null) {
                out.get(pos).points += pts;
            } else {
                DetailEntry e = new DetailEntry();
                e.in = in;
                e.points = pts;
                e.otherName = seatLabel(other, rows, mySeat);
                e.reason = reason;
                index.put(key, out.size());
                out.add(e);
            }
        }
        return out;
    }

    /** 画一家的副露 + 手牌 + 胡牌张（胡牌张金框）。返回实际牌高（设计坐标）。 */
    private float drawPlayerTiles(Canvas c, JSONObject r, JSONArray wins, float x0, float y0,
                                  float maxW, float maxH) {
        if (c == null || r == null) return 0f;
        JSONArray melds = r.optJSONArray("melds");
        JSONArray hand = r.optJSONArray("hand");
        int seat = r.optInt("seat", 0);
        int winTile = winTileOf(wins, seat);
        boolean won = r.optBoolean("won", false) || winTile >= 0;
        int nWin = (won && winTile >= 0) ? 1 : 0;
        boolean hasMelds = melds != null && melds.length() > 0;
        int nHand = hand == null ? 0 : hand.length();
        boolean hidden = nHand == 0 && r.optInt("hand_count", 0) > 0;
        if (nHand + nWin == 0 && !hasMelds) {
            text(8.8f, C_MUTED, false, false);
            String s = hidden ? ("手牌 " + r.optInt("hand_count", 0) + " 张未公开") : "无手牌信息";
            drawTextL(c, s, x0, y0 + Math.min(10f, maxH / 2f));
            return Math.min(16f, maxH);
        }
        float th = Math.max(12f, Math.min(maxH, 38f));
        float tw = th * 0.75f, gap = 1.0f, groupGap = 4.0f, extra = 0f;
        float meldsW = hasMelds ? settlementMeldsWidth(melds, tw, th, gap, groupGap) : 0f;
        if (hasMelds) extra += 4f;                       // 副露底框左右各 2
        if (hasMelds && (nHand > 0 || nWin > 0)) extra += 10f; // 间隔 + 分隔线
        if (nWin > 0) extra += 4f;
        float handW = nHand * tw + Math.max(0, nHand - 1) * gap;
        float need = meldsW + handW + nWin * tw + extra;
        if (need > maxW) {
            float k = maxW / need;
            th *= k; tw *= k; gap *= k; groupGap *= k;
        }
        float x = x0;
        if (hasMelds) {
            // 碰/杠等副露：金色底框圈起来，与手牌之间留空隙和竖分隔线
            float mw = settlementMeldsWidth(melds, tw, th, gap, groupGap);
            fillRRect(c, x - 2f, y0 - 2f, x + mw + 2f, y0 + th + 2f, 3.5f, 0x26E8C477);
            strokeRRect(c, x - 2f, y0 - 2f, x + mw + 2f, y0 + th + 2f, 3.5f, 0xA6E8C477, 0.9f);
            drawMeldsLeft(c, melds, x, y0, tw, th, gap, groupGap, seat);
            x += mw + 4f;
            if (nHand > 0 || nWin > 0) {
                fillRRect(c, x + 1f, y0 + 1f, x + 2.2f, y0 + th - 1f, 0.6f, 0x99E8C477);
                x += 6f;
            }
        }
        if (hand != null) {
            for (int k = 0; k < hand.length(); k++) {
                drawTile(c, hand.optInt(k, 0), x, y0, tw, th, false);
                x += tw + gap;
            }
        }
        if (nWin > 0) {
            x += 3f;
            drawTile(c, winTile, x, y0, tw, th, false);
            markWinningTile(c, x, y0, tw, th);
        }
        if (hidden) {
            text(8.4f, C_MUTED, false, false);
            drawTextL(c, "手牌" + r.optInt("hand_count", 0) + "张",
                    Math.min(x + 2f, x0 + maxW - 44f), y0 + th / 2f);
        }
        return th;
    }

    private int settlementSeat() {
        JSONObject me = state.optJSONObject("me");
        return me == null ? -1 : me.optInt("seat", -1);
    }

    private void drawMyResultBadge(Canvas c, float x, float y) {
        fillRRect(c, x, y - 8, x + 54, y + 8, 5, 0xFFFFDB82);
        text(10.5f, 0xFF143B2B, true, false);
        drawTextC(c, "我的成绩", x + 27, y);
    }

    private void drawSettle(Canvas c) {
        JSONObject settle = state.optJSONObject("settle");
        if (settle == null) return;
        fill.setShader(null);
        fill.setColor(0xCC000000);
        fill.setStyle(Paint.Style.FILL);
        c.drawRect(0, 0, Wpx, Hpx, fill);

        float top = Math.max(24, DH * 0.09f);
        float bottom = Math.min(DH - 24, DH * 0.93f);
        fillRRect(c, 20, top, 380, bottom, 20, 0xF50D3728);
        strokeRRect(c, 20, top, 380, bottom, 20, C_GOLD, 2f);

        boolean liuju = settle.optBoolean("liuju", false);
        text(22f, C_GOLD, true, true);
        drawTextC(c, "本局结算", 200, top + 34);
        text(10f, C_MUTED, false, false);
        String sub0 = "第 " + state.optInt("round", 1) + " 局 · "
                + (liuju ? "流局 · 查叫 · " : "") + "累计记分";
        drawTextC(c, fitText(sub0, 300), 200, top + 58);

        JSONArray rowsArr = settle.optJSONArray("rows");
        JSONArray wins = settle.optJSONArray("wins");
        boolean hasWins = wins != null && wins.length() > 0;
        if (hasWins) {
            text(9.5f, C_GOLD, false, false);
            drawTextC(c, fitText(winSummary(wins, rowsArr), 340), 200, top + 74);
        }
        List<JSONObject> rows = new ArrayList<>();
        if (rowsArr != null) {
            for (int i = 0; i < rowsArr.length(); i++) {
                JSONObject r = rowsArr.optJSONObject(i);
                if (r != null) rows.add(r);
            }
        }
        Collections.sort(rows, new Comparator<JSONObject>() {
            @Override public int compare(JSONObject a, JSONObject b) {
                return Integer.compare(b.optInt("delta", 0), a.optInt("delta", 0));
            }
        });
        JSONArray tots = settle.optJSONArray("totals");
        int mySeat = settlementSeat();
        float rowsTop = top + (hasWins ? 96 : 74);
        float rowsBottom = bottom - 148;
        float rowH = (rowsBottom - rowsTop) / Math.max(1, rows.size());
        for (int i = 0; i < rows.size(); i++) {
            JSONObject r = rows.get(i);
            float rt = rowsTop + i * rowH;
            float rb = rt + rowH - 6;
            boolean mine = r.optInt("seat", -2) == mySeat;
            fillRRect(c, 34, rt + 2, 366, rb, 10, mine ? 0xFF175A43 : 0x33000000);
            if (mine) strokeRRect(c, 34, rt + 2, 366, rb, 10, 0xFFFFDB82, 1.8f);
            hits.add(new Hit(H_SETTLE_DETAIL, new RectF(34, rt + 2, 366, rb)));
            int seat = r.optInt("seat", 0);
            int delta = r.optInt("delta", 0);
            float nameY = rt + Math.min(22f, rowH * 0.24f);
            String nick = r.optString("nick", "?");
            text(13.5f, i == 0 ? C_GOLD : C_TEXT, true, false);
            drawTextL(c, String.valueOf(i + 1), 44, nameY);
            if (mine) drawMyResultBadge(c, 62, nameY);
            if (!mine || !"你".equals(nick)) {
                text(13.5f, i == 0 ? C_GOLD : C_TEXT, true, false);
                drawTextL(c, fitText(nick, mine ? 145 : 206), mine ? 123 : 62, nameY);
            }
            text(mine ? 17f : 15f, delta > 0 ? 0xFFFFE08A : (delta < 0 ? 0xFFFF9C8E : C_MUTED), true, false);
            drawTextR(c, (delta >= 0 ? "+" : "") + delta, 356, nameY);
            float descY = nameY + Math.min(19f, rowH * 0.20f);
            text(10.5f, C_MUTED, false, false);
            String desc = r.optString("desc", "");
            textP.setTextSize(px(10.5f));
            drawTextL(c, fitText(desc, 170), 44, descY);
            int total = tots == null ? 0 : tots.optInt(seat, 0);
            text(9.5f, C_GOLD, false, false);
            drawTextR(c, "累计 " + (total >= 0 ? "+" : "") + total, 356, descY);
            // 牌面（原详情页内容挪到这里，详情页只保留得分明细）
            float tileY = descY + 11f;
            float maxH = Math.max(12f, Math.min(30f, (rb - tileY) - 2f));
            drawPlayerTiles(c, r, wins, 44, tileY, 316f, maxH);
        }

        int nd = settle.optInt("next_dealer", -1);
        if (nd >= 0) {
            String ndName = seatLabel(nd, rowsArr, mySeat);
            text(10f, C_MUTED, false, false);
            drawTextC(c, "下一局庄家：" + ndName, 200, bottom - 124);
        }

        // 结算详情 / 终局牌桌（两个并列入口）
        float dw = 142, dh = 32, dgap = 14;
        float dx0 = 200 - (dw * 2 + dgap) / 2f;
        float dx1 = dx0 + dw + dgap;
        float dy0 = bottom - 110;
        fillRRect(c, dx0, dy0, dx0 + dw, dy0 + dh, 16, 0x99204435);
        strokeRRect(c, dx0, dy0, dx0 + dw, dy0 + dh, 16, 0x99E8C477, 1.3f);
        text(12.5f, C_GOLD, true, false);
        drawTextC(c, "结算详情 ›", dx0 + dw / 2, dy0 + dh / 2);
        hits.add(new Hit(H_SETTLE_DETAIL, new RectF(dx0, dy0, dx0 + dw, dy0 + dh)));
        fillRRect(c, dx1, dy0, dx1 + dw, dy0 + dh, 16, 0x99204435);
        strokeRRect(c, dx1, dy0, dx1 + dw, dy0 + dh, 16, 0x99E8C477, 1.3f);
        text(12.5f, C_GOLD, true, false);
        drawTextC(c, "终局牌桌 ›", dx1 + dw / 2, dy0 + dh / 2);
        hits.add(new Hit(H_SETTLE_TABLE, new RectF(dx1, dy0, dx1 + dw, dy0 + dh)));

        float bw = 142, bh = 42, gap = 14;
        float x0 = 200 - (bw * 2 + gap) / 2f;
        float by = bottom - 66;
        drawButton(c, x0, by, x0 + bw, by + bh, "再来一局", "__next__");
        // 自定义金色高亮按钮纹理（drawButton 默认绿色过暗；重画一次金色）
        fillRRect(c, x0, by, x0 + bw, by + bh, 10, 0xFFB8862E);
        fillRRect(c, x0 + 2, by + 2, x0 + bw - 2, by + bh - 2, 8, 0xFFE8C477);
        text(16f, 0xFF1E2A1D, true, false);
        drawTextC(c, "再来一局", x0 + bw / 2, by + bh / 2);
        strokeRRect(c, x0, by, x0 + bw, by + bh, 10, 0xFFFFE7A8, 1.4f);
        Hit h = new Hit(H_NEXT, new RectF(x0, by, x0 + bw, by + bh));
        hits.add(h);

        float x1 = x0 + bw + gap;
        fillRRect(c, x1, by, x1 + bw, by + bh, 10, 0xFF184A36);
        strokeRRect(c, x1, by, x1 + bw, by + bh, 10, 0xFFE8C477, 1.4f);
        text(15f, C_GOLD, true, false);
        drawTextC(c, "返回大厅", x1 + bw / 2, by + bh / 2);
        h = new Hit(H_SETTLE_HOME, new RectF(x1, by, x1 + bw, by + bh));
        hits.add(h);
    }

    /** 结算时切回终局牌桌：只保留完整牌桌和「返回结算」入口，禁止出牌/操作。 */
    private void drawSettleTableView(Canvas c) {
        float bw = 120f, bh = 30f;
        float x = 200f - bw / 2f;
        float y = DH - 72f;
        fillRRect(c, x, y, x + bw, y + bh, bh / 2f, 0xCC123526);
        strokeRRect(c, x, y, x + bw, y + bh, bh / 2f, 0xCCE8C477, 1.3f);
        text(12f, C_GOLD, true, false);
        drawTextC(c, "返回结算", 200, y + bh / 2f);
        hits.add(new Hit(H_SETTLE_RETURN, new RectF(x, y, x + bw, y + bh)));
    }

    // ------------------------------------------------------------ 结算详情（得分明细）
    private void drawSettleDetail(Canvas c) {
        JSONObject settle = state.optJSONObject("settle");
        if (settle == null) return;
        fill.setShader(null);
        fill.setColor(0xCC000000);
        fill.setStyle(Paint.Style.FILL);
        c.drawRect(0, 0, Wpx, Hpx, fill);

        float top = Math.max(14, DH * 0.03f);
        float bottom = Math.min(DH - 14, DH * 0.97f);
        fillRRect(c, 14, top, 386, bottom, 20, 0xF50D3728);
        strokeRRect(c, 14, top, 386, bottom, 20, C_GOLD, 2f);

        boolean liuju = settle.optBoolean("liuju", false);
        text(19f, C_GOLD, true, true);
        drawTextC(c, "结算详情", 200, top + 27);
        text(9.5f, C_MUTED, false, false);
        String sub = "第 " + state.optInt("round", 1) + " 局 · " + (liuju ? "流局 · 查叫" : "本局结算")
                + " · 得分明细";
        drawTextC(c, fitText(sub, 220), 200, top + 48);

        pill(c, 22, top + 9, 80, top + 32, 0x99204435, 0x66E8C477);
        text(11f, C_GOLD, true, false);
        drawTextC(c, "‹ 返回", 51, top + 20.5f);
        hits.add(new Hit(H_SETTLE_BACK, new RectF(22, top + 9, 80, top + 32)));
        pill(c, 306, top + 9, 378, top + 32, 0x99204435, 0x66E8C477);
        text(11f, C_GOLD, true, false);
        drawTextC(c, "终局牌桌", 342, top + 20.5f);
        hits.add(new Hit(H_SETTLE_TABLE, new RectF(306, top + 9, 378, top + 32)));

        JSONArray rowsArr = settle.optJSONArray("rows");
        List<JSONObject> rows = new ArrayList<>();
        if (rowsArr != null) {
            for (int i = 0; i < rowsArr.length(); i++) {
                JSONObject r = rowsArr.optJSONObject(i);
                if (r != null) rows.add(r);
            }
        }
        Collections.sort(rows, new Comparator<JSONObject>() {
            @Override public int compare(JSONObject a, JSONObject b) {
                return Integer.compare(b.optInt("delta", 0), a.optInt("delta", 0));
            }
        });
        JSONArray tots = settle.optJSONArray("totals");
        int mySeat = settlementSeat();

        List<List<DetailEntry>> allEntries = new ArrayList<>();
        List<Float> heights = new ArrayList<>();
        float contentH = 4f;
        for (int i = 0; i < rows.size(); i++) {
            JSONObject r = rows.get(i);
            List<DetailEntry> entries = seatEntries(settle, r.optInt("seat", 0), rowsArr, mySeat);
            allEntries.add(entries);
            int lines = Math.max(1, entries.size());
            float h = 54f + lines * 14.5f + 6f;
            heights.add(h);
            contentH += h;
        }
        float viewTop = top + 60f;
        float viewBottom = bottom - 12f;
        float viewH = viewBottom - viewTop;
        settleMaxScroll = Math.max(0f, contentH - viewH);
        if (settleScroll > settleMaxScroll) settleScroll = settleMaxScroll;

        c.save();
        c.clipRect(px(14), px(viewTop), px(386), px(viewBottom));
        c.translate(0, -px(settleScroll));
        float cy = viewTop;
        for (int i = 0; i < rows.size(); i++) {
            JSONObject r = rows.get(i);
            List<DetailEntry> entries = allEntries.get(i);
            float h = heights.get(i);
            float ct = cy;
            float cb = cy + h - 6;
            boolean mine = r.optInt("seat", -2) == mySeat;
            fillRRect(c, 24, ct + 2, 376, cb, 12, mine ? 0xFF175A43 : 0x33000000);
            strokeRRect(c, 24, ct + 2, 376, cb, 12,
                    mine ? 0xFFFFDB82 : 0x33E8C477, mine ? 1.8f : 0.8f);

            int seat = r.optInt("seat", 0);
            int delta = r.optInt("delta", 0);
            String nm = r.optString("nick", "?");
            boolean dealer = state.optInt("dealer", -1) == seat;
            String head = SEAT_CN[seat % 4] + (mine && "你".equals(nm) ? "" : " · " + nm)
                    + (dealer ? " · 庄" : "");
            if (mine) drawMyResultBadge(c, 36, ct + 20);
            text(12.5f, i == 0 ? C_GOLD : C_TEXT, true, false);
            drawTextL(c, fitText(head, mine ? 146 : 190), mine ? 97 : 36, ct + 20);
            text(16f, delta > 0 ? 0xFFFFE08A : (delta < 0 ? 0xFFFF9C8E : C_MUTED), true, false);
            drawTextR(c, (delta >= 0 ? "+" : "") + delta, 364, ct + 20);

            text(9.6f, C_MUTED, false, false);
            drawTextL(c, fitText(r.optString("desc", ""), 185), 36, ct + 38);
            int missing = r.optInt("missing", -1);
            int total = tots == null ? 0 : tots.optInt(seat, 0);
            String meta = (missing >= 0 && missing < 3 ? ("缺" + SUIT_CN[missing] + " · ") : "")
                    + "累计 " + (total >= 0 ? "+" : "") + total;
            text(9.6f, C_GOLD, false, false);
            drawTextR(c, meta, 364, ct + 38);

            float ey = ct + 54f;
            if (entries.isEmpty()) {
                text(9.4f, C_MUTED, false, false);
                drawTextL(c, "本局无得分往来", 36, ey);
            } else {
                for (DetailEntry e : entries) {
                    int pts = e.in ? e.points : -e.points;
                    text(9.6f, pts >= 0 ? 0xFFFFE08A : 0xFFFF9C8E, true, false);
                    drawTextL(c, (pts >= 0 ? "+" : "") + pts, 36, ey);
                    text(9.2f, C_MUTED, false, false);
                    String who = e.in ? ("来自 " + e.otherName) : ("给 " + e.otherName);
                    drawTextL(c, fitText(who + " · " + e.reason, 264), 78, ey);
                    ey += 14.5f;
                }
            }
            cy += h;
        }
        c.restore();

        if (settleMaxScroll > 0.5f) {
            float frac = viewH / (viewH + settleMaxScroll);
            float barH = Math.max(18f, viewH * frac);
            float barY = viewTop + (viewH - barH) * (settleScroll / settleMaxScroll);
            fillRRect(c, 379, barY, 382.5f, barY + barH, 1.7f, 0xAAE8C477);
            pill(c, 156, bottom - 28, 244, bottom - 12, 0xEE0D3728, 0x88E8C477);
            text(8.6f, C_GOLD, false, false);
            drawTextC(c, "上下滑动查看", 200, bottom - 20);
        }
    }

    // ------------------------------------------------------------ 浮层
    private void drawBusy(Canvas c) {
        if (!busy) return;
        String s = busyText != null ? busyText : (managed ? "托管中…" : "思考中…");
        text(11f, C_GOLD, true, false);
        float w = textP.measureText(s) / U + 28;
        pill(c, 200 - w / 2, 42, 200 + w / 2, 64, 0xCC071F17, 0x88E8C477);
        drawTextC(c, s, 200, 53);
    }

    private void drawFlash(Canvas c) {
        long now = SystemClock.uptimeMillis();
        if (flashMsg == null) return;
        if (now > flashUntil) { flashMsg = null; return; }
        text(11f, 0xFFFFFFFF, false, false);
        String s = fitText(flashMsg, 320);
        float w = textP.measureText(s) / U + 28;
        pill(c, 200 - w / 2, 72, 200 + w / 2, 96, 0xEE8A2921, 0xFFE8C477);
        drawTextC(c, s, 200, 84);
        postInvalidateDelayed(350);
    }

    /** 顶部胡牌播报：只做视觉提示，不使用声音或触感。 */
    private void drawWinNotice(Canvas c) {
        long now = SystemClock.uptimeMillis();
        if (winNotice == null) startNextWinNotice(now);
        if (winNotice == null) return;
        if (now >= winNoticeUntil) {
            advanceWinNotice(now);
            if (winNotice == null) return;
        }

        WinNotice n = winNotice;
        float x = 20, y = 38, w = 360, h = 64;
        float elapsed = Math.max(0, now - winNoticeStart);
        float enter = animationsEnabled()
                ? Math.min(1f, elapsed / (float) WIN_NOTICE_ENTER_MS) : 1f;
        float dy = (1f - enter) * -14f;

        // 胡牌确认期间冻结牌桌输入与本地 AI 定时器；只保留视觉提示。
        fill.setShader(null);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(0x66000000);
        c.drawRect(0, 0, Wpx, Hpx, fill);
        c.save();
        c.translate(0, px(dy));
        fillRRect(c, x, y, x + w, y + h, 14, 0xEE061F17);
        strokeRRect(c, x, y, x + w, y + h, 14, C_GOLD, 1.5f);

        // 左侧红色「胡」印章
        fillRRect(c, x + 10, y + 14, x + 44, y + 48, 8, 0xFFC5433A);
        strokeRRect(c, x + 10, y + 14, x + 44, y + 48, 8, 0xFFFFD98A, 1.2f);
        text(18f, 0xFFFFF4D8, true, true);
        drawTextC(c, "胡", x + 27, y + 31);

        // 右上角：自摸 / 点炮
        String tag = n.selfdraw ? "自摸" : "点炮";
        int tagBg = n.selfdraw ? 0xFF1F8A5B : 0xFFB5532A;
        text(10.5f, 0xFFFFFFFF, true, false);
        float tagW = textP.measureText(tag) / U + 14;
        float tagRight = x + w - 10;
        float tagLeft = tagRight - tagW;
        fillRRect(c, tagLeft, y + 10, tagRight, y + 27, 8, tagBg);
        drawTextC(c, tag, (tagLeft + tagRight) / 2f, y + 18.5f);

        String title = namesText(n.names) + " "
                + (n.selfdraw ? "自摸" : "点炮胡") + " " + tileName(n.tile);
        float titleMax = Math.max(80, w - 54 - 10 - tagW - 8);
        text(14f, 0xFFFFF4D8, true, false);
        drawTextL(c, fitText(title, titleMax), x + 54,
                n.selfdraw ? y + 32 : y + 23);

        if (!n.selfdraw) {
            String sub = n.fromName + " 放炮";
            if (n.names.size() > 1) {
                String sounds = n.names.size() == 2 ? "一炮双响"
                        : (n.names.size() == 3 ? "一炮三响" : "一炮多响");
                sub += " · " + sounds;
            }
            sub += " · 点击继续";
            text(10.5f, C_MUTED, false, false);
            drawTextL(c, fitText(sub, w - 54 - 20), x + 54, y + 45);
        } else {
            text(10.5f, C_MUTED, false, false);
            drawTextL(c, "点击继续", x + 54, y + 45);
        }

        // 点击播报条可提前继续；5 秒后自动继续。
        hits.add(new Hit(H_WIN_NOTICE, new RectF(x, y, x + w, y + h)));
        c.restore();

        if (now + 80 < winNoticeUntil) postInvalidateDelayed(100);
    }

    private boolean animationsEnabled() {
        try {
            return Settings.Global.getFloat(getContext().getContentResolver(),
                    Settings.Global.ANIMATOR_DURATION_SCALE, 1f) > 0f;
        } catch (Exception ignored) {
            return true;
        }
    }

    private String namesText(List<String> names) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < names.size(); i++) {
            if (i > 0) sb.append("、");
            sb.append(names.get(i));
        }
        return sb.toString();
    }


    // ------------------------------------------------------------ 联网大厅 / 房间
    private void drawLobby(Canvas c) {
        drawTableBg(c);
        JSONObject st = lobby == null ? new JSONObject() : lobby;
        String stage = st.optString("stage", "lobby");

        fill.setShader(null);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(0xDD061F17);
        rrect(c, 0, 0, 400, 34, 0, fill);
        fill.setColor(0x33E8C477);
        c.drawRect(0, px(33.4f), Wpx, px(34.2f), fill);

        pill(c, 8, 5, 62, 29, 0x99204435, 0x66E8C477);
        text(11f, C_GOLD, true, false);
        drawTextC(c, "返回", 35, 17);
        hits.add(new Hit(H_BACK_HOME, new RectF(8, 5, 62, 29)));

        pill(c, 328, 5, 392, 29, 0x99204435, 0x66E8C477);
        text(11f, C_GOLD, true, false);
        drawTextC(c, "刷新", 360, 17);
        hits.add(new Hit(H_LOBBY_REFRESH, new RectF(328, 5, 392, 29)));

        text(15f, C_GOLD, true, true);
        drawTextC(c, "联网对战", 200, 18);

        boolean conn = st.optBoolean("connected", false);
        String err = st.optString("error", "");
        String info = st.optString("info", "");
        text(10.5f, conn ? C_MUTED : 0xFFFF9C8E, false, false);
        String line = conn ? (info.isEmpty() ? "已连接服务器" : info) : (err.isEmpty() ? "未连接" : err);
        drawTextC(c, fitText(line, 360), 200, 50);

        if ("error".equals(stage)) {
            text(13f, 0xFFFFD9CE, true, false);
            drawTextC(c, "连接失败，请检查地址后重试", 200, DH * 0.38f);
            float bw = 150, bh = 46, x0 = 200 - bw / 2f, y0 = DH * 0.44f;
            fillRRect(c, x0, y0, x0 + bw, y0 + bh, 12, 0xFFB8862E);
            fillRRect(c, x0 + 2, y0 + 2, x0 + bw - 2, y0 + bh - 2, 10, 0xFFE8C477);
            text(16f, 0xFF1E2A1D, true, false);
            drawTextC(c, "重新连接", 200, y0 + bh / 2);
            hits.add(new Hit(H_ONLINE_RECONNECT, new RectF(x0, y0, x0 + bw, y0 + bh)));
            return;
        }

        if ("room".equals(stage)) {
            drawRoom(c, st, info);
            return;
        }

        // 大厅：建房 / 加入 / 房间列表
        float y = 74;
        drawButton(c, 24, y, 190, y + 50, "创建房间", "pung");
        hits.add(new Hit(H_LOBBY_CREATE, new RectF(24, y, 190, y + 50)));
        drawButton(c, 210, y, 376, y + 50, "加入房间", "kong");
        hits.add(new Hit(H_LOBBY_JOIN, new RectF(210, y, 376, y + 50)));

        y += 66;
        text(11.5f, C_GOLD, true, false);
        drawTextL(c, "房间列表", 24, y + 6);
        JSONArray hall = st.optJSONArray("hall");
        int n = hall == null ? 0 : hall.length();
        if (n == 0) {
            text(11f, C_MUTED, false, false);
            drawTextC(c, "暂时没有房间，先创建一个吧", 200, DH * 0.45f);
        }
        float rowTop = y + 22;
        float rowH = 48;
        for (int i = 0; i < n && i < 9; i++) {
            JSONObject r = hall.optJSONObject(i);
            if (r == null) continue;
            float top = rowTop + i * rowH;
            float bottom = top + rowH - 6;
            if (bottom > DH - 40) break;
            fillRRect(c, 20, top, 380, bottom, 10, 0x88123422);
            strokeRRect(c, 20, top, 380, bottom, 10, 0x55E8C477, 1f);
            String rid = r.optString("room", "?");
            String stt = r.optString("status", "");
            int players = r.optInt("players", 0);
            int size = r.optInt("size", 4);
            String owner = r.optString("owner", "");
            text(15f, C_GOLD, true, false);
            drawTextL(c, rid, 32, top + 16);
            text(9.5f, C_MUTED, false, false);
            drawTextL(c, statusCn(stt) + "  " + players + "/" + size + "  " + owner,
                    32, top + 32);
            text(11f, 0xFFFFE9B8, true, false);
            drawTextR(c, "加入 ›", 366, top + 21);
            Hit h = new Hit(H_LOBBY_ROOM, new RectF(20, top, 380, bottom));
            h.kind = rid;
            hits.add(h);
        }
    }

    private String statusCn(String st) {
        if ("waiting".equals(st) || "idle".equals(st)) return "等待中";
        if ("ready".equals(st)) return "已满";
        if ("playing".equals(st)) return "对局中";
        if ("settled".equals(st)) return "已结束";
        return st;
    }

    private void drawRoom(Canvas c, JSONObject st, String info) {
        JSONObject room = st.optJSONObject("room");
        if (room == null) return;
        String rid = room.optString("id", "");
        int you = st.optInt("you", room.optInt("you", 0));

        text(12f, C_MUTED, false, false);
        drawTextC(c, "房间号（分享给朋友）", 200, 78);
        text(40f, C_GOLD, true, true);
        drawTextC(c, rid, 200, 112);

        text(10.5f, C_MUTED, false, false);
        drawTextC(c, "你在 " + SEAT_CN[Math.max(0, Math.min(3, you))] + " 家", 200, 142);

        JSONArray seats = room.optJSONArray("seats");
        float top = 160;
        float rowH = 50;
        for (int s = 0; s < 4; s++) {
            float t = top + s * rowH;
            float b = t + rowH - 8;
            JSONObject seat = null;
            if (seats != null) {
                for (int i = 0; i < seats.length(); i++) {
                    JSONObject x = seats.optJSONObject(i);
                    if (x != null && x.optInt("seat", -1) == s) { seat = x; break; }
                }
            }
            fillRRect(c, 20, t, 380, b, 10, 0x88123422);
            strokeRRect(c, 20, t, 380, b, 10, s == you ? C_GOLD : 0x55E8C477, s == you ? 1.8f : 1f);
            text(14f, s == you ? C_GOLD : C_TEXT, true, true);
            drawTextL(c, SEAT_CN[s], 32, (t + b) / 2f);
            if (seat == null) {
                text(12f, 0x77D7E8DA, false, false);
                drawTextL(c, "空位", 66, (t + b) / 2f);
                continue;
            }
            text(13f, C_TEXT, true, false);
            drawTextL(c, fitText(seat.optString("nick", "?"), 110), 66, (t + b) / 2f);
            StringBuilder tags = new StringBuilder();
            if (s == 0) tags.append("房主 ");
            if (s == you) tags.append("你 ");
            if (seat.optBoolean("ready", false)) tags.append("已准备 ");
            if (seat.optBoolean("trust", false)) tags.append("托管 ");
            if (!seat.optBoolean("online", true)) tags.append("离线 ");
            if (tags.length() > 0) {
                text(10f, C_MUTED, false, false);
                drawTextR(c, tags.toString().trim(), 368, (t + b) / 2f);
            }
        }

        float by = DH - 92;
        drawButton(c, 20, by, 128, by + 46, "准备", "pung");
        hits.add(new Hit(H_ROOM_READY, new RectF(20, by, 128, by + 46)));
        drawButton(c, 144, by, 256, by + 46, "开始", "win");
        hits.add(new Hit(H_ROOM_START, new RectF(144, by, 256, by + 46)));
        fillRRect(c, 272, by, 380, by + 46, 10, 0xFF3A4C42);
        strokeRRect(c, 272, by, 380, by + 46, 10, 0xFFC9D8CD, 1.4f);
        text(15f, C_TEXT, true, false);
        drawTextC(c, "离开房间", 326, by + 23);
        hits.add(new Hit(H_ROOM_LEAVE, new RectF(272, by, 380, by + 46)));

        text(10f, C_MUTED, false, false);
        drawTextC(c, info.isEmpty() ? "人齐后点「准备」，房主点「开始」" : info, 200, by - 18);
    }

    // ------------------------------------------------------------ 首页
    private void drawHome(Canvas c) {
        drawTableBg(c);
        // 牌扇装饰
        int[] fan = {18, 19, 20, 21, 22};
        float baseY = DH * 0.205f;
        for (int i = 0; i < fan.length; i++) {
            float rx = 200 + (i - 2) * 44;
            float ry = baseY - Math.abs(i - 2) * 5f;
            drawTileRot(c, fan[i], rx, ry, 54, 72, (i - 2) * 8f);
        }
        // 标题（描边阴影）
        text(50f, 0x99000000, true, true);
        drawTextC(c, "川麻血战", 200, DH * 0.355f + 2.5f);
        text(50f, C_GOLD, true, true);
        drawTextC(c, "川麻血战", 200, DH * 0.355f);
        text(13f, 0xFFFFE9B8, false, true);
        drawTextC(c, "血战到底 · 单机 / 联网对战", 200, DH * 0.355f + 42);
        text(10f, C_MUTED, false, false);
        drawTextC(c, "三家电脑 · 累计记分 · 12 位档案对手", 200, DH * 0.355f + 62);

        // 单机按钮
        float bx0 = 92, bx1 = 308, by0 = DH * 0.50f, by1 = by0 + 58;
        LinearGradient lg = new LinearGradient(px(bx0), px(by0), px(bx0), px(by1),
                0xFFFFE08A, 0xFFC18A2E, Shader.TileMode.CLAMP);
        fill.setShader(lg);
        fill.setStyle(Paint.Style.FILL);
        rrect(c, bx0, by0, bx1, by1, 16, fill);
        fill.setShader(null);
        strokeRRect(c, bx0, by0, bx1, by1, 16, 0xFFFFF0BE, 2f);
        fill.setColor(0x22FFFFFF);
        rrect(c, bx0 + 5, by0 + 4, bx1 - 5, by0 + 16, 10, fill);
        text(22f, 0xFF1D2A1C, true, true);
        drawTextC(c, "单机对战", 200, (by0 + by1) / 2f);
        hits.add(new Hit(H_START, new RectF(bx0, by0, bx1, by1)));

        // 联网按钮
        float oy0 = by1 + 14, oy1 = oy0 + 50;
        fill.setShader(new LinearGradient(px(bx0), px(oy0), px(bx0), px(oy1),
                0xFF2E8B62, 0xFF15553C, Shader.TileMode.CLAMP));
        fill.setStyle(Paint.Style.FILL);
        rrect(c, bx0, oy0, bx1, oy1, 15, fill);
        fill.setShader(null);
        strokeRRect(c, bx0, oy0, bx1, oy1, 15, C_GOLD, 1.8f);
        text(20f, C_GOLD, true, true);
        drawTextC(c, "联网对战", 200, (oy0 + oy1) / 2f);
        hits.add(new Hit(H_ONLINE, new RectF(bx0, oy0, bx1, oy1)));

        float sy = oy1 + 16;
        drawHomePill(c, 92, sy, 196, sy + 36, "难度：" + aiLevelName, C_GOLD, 0x99204435,
                0x66E8C477, H_LEVEL, C_GOLD);

        sy += 44;
        drawHomePill(c, 204, sy - 44, 308, sy - 8, "罗老师语录", C_GOLD,
                0x99204435, 0x66E8C477, H_QUOTES, C_GOLD);
        drawHomePill(c, 92, sy, 196, sy + 36,
                "换三张：" + (exchangeThree ? "开" : "关"),
                exchangeThree ? C_GOLD : C_MUTED,
                exchangeThree ? 0x99204435 : 0x8820332A,
                exchangeThree ? C_GOLD : 0x66E8C477,
                H_EXCHANGE, exchangeThree ? C_GOLD : C_MUTED);
        drawHomePill(c, 204, sy, 308, sy + 36,
                "禁平胡：" + (noPingHu ? "开" : "关"),
                noPingHu ? C_GOLD : C_MUTED,
                noPingHu ? 0x99204435 : 0x8820332A,
                noPingHu ? C_GOLD : 0x66E8C477,
                H_NO_PING_HU, noPingHu ? C_GOLD : C_MUTED);

        sy += 44;
        drawHomePill(c, 92, sy, 196, sy + 36, "对手设置", C_GOLD, 0x99204435,
                0x66E8C477, H_OPPONENTS, C_GOLD);
        drawHomePill(c, 204, sy, 308, sy + 36, "玩法说明", C_GOLD, 0x99204435,
                0x66E8C477, H_RULES, C_GOLD);

        text(9f, 0x99CFE0D4, false, false);
        drawTextC(c, "v" + BuildConfig.VERSION_NAME + " · 牌面素材 v1 / 界面自绘", 200, DH - 18);
        text(9f, 0x99CFE0D4, false, false);
        drawTextC(c, "一桌三人不变 · 下一局按胡牌顺序轮庄", 200, DH - 36);
    }

    private void drawHomePill(Canvas c, float l, float t, float r, float b, String label,
                              int fg, int bg, int border, int hitType, int textColor) {
        pill(c, l, t, r, b, bg, border);
        text(12.5f, textColor, true, false);
        drawTextC(c, label, (l + r) / 2f, (t + b) / 2f);
        hits.add(new Hit(hitType, new RectF(l, t, r, b)));
    }

    // ------------------------------------------------------------ 输入
    @Override
    public boolean onTouchEvent(MotionEvent ev) {
        if (winNotice != null) {
            if (ev.getAction() == MotionEvent.ACTION_DOWN) {
                float bx = ev.getX() / U, by = ev.getY() / U;
                for (int i = hits.size() - 1; i >= 0; i--) {
                    Hit h = hits.get(i);
                    if (h.type == H_WIN_NOTICE && h.r.contains(bx, by)) {
                        advanceWinNotice(SystemClock.uptimeMillis());
                        return true;
                    }
                }
            }
            return true;
        }
        if (settleShown && settleDetail) {
            int act = ev.getActionMasked();
            if (act == MotionEvent.ACTION_DOWN) {
                settleDownY = ev.getY();
                settleScrollStart = settleScroll;
                settleMoved = false;
                float tx = ev.getX() / U, ty = ev.getY() / U;
                for (int i = hits.size() - 1; i >= 0; i--) {
                    Hit h = hits.get(i);
                    if ((h.type == H_SETTLE_BACK || h.type == H_SETTLE_TABLE)
                            && h.r.contains(tx, ty)) {
                        onHit(h);
                        return true;
                    }
                }
                return true;
            } else if (act == MotionEvent.ACTION_MOVE) {
                float dy = ev.getY() - settleDownY;
                if (Math.abs(dy) > px(3)) settleMoved = true;
                if (settleMoved && settleMaxScroll > 0.5f) {
                    float want = settleScrollStart - dy / U;
                    settleScroll = Math.max(0f, Math.min(settleMaxScroll, want));
                    invalidate();
                }
                return true;
            } else {
                settleMoved = false;
                return true;
            }
        }
        if (settleShown && settleTableView) {
            if (ev.getActionMasked() == MotionEvent.ACTION_DOWN) {
                float tx = ev.getX() / U, ty = ev.getY() / U;
                for (int i = hits.size() - 1; i >= 0; i--) {
                    Hit h = hits.get(i);
                    if (h.type == H_SETTLE_RETURN && h.r.contains(tx, ty)) {
                        onHit(h);
                        return true;
                    }
                }
            }
            return true;
        }
        if (ev.getAction() != MotionEvent.ACTION_DOWN) return true;
        if (busy) return true;
        float x = ev.getX() / U;
        float y = ev.getY() / U;
        for (int i = hits.size() - 1; i >= 0; i--) {
            Hit h = hits.get(i);
            if (h.r.contains(x, y)) {
                onHit(h);
                return true;
            }
        }
        return true;
    }

    private void onHit(Hit h) {
        if (listener == null) return;
        if ((missOverlay || exchangeOverlay || kongChooser)
                && h.type != H_MISS && h.type != H_HAND && h.type != H_EXCHANGE_OK
                && h.type != H_KONG
                && h.type != H_ONLINE_LEAVE) return;
        switch (h.type) {
            case H_START:
                listener.onStartGame();
                break;
            case H_LEVEL:
                listener.onPickLevel();
                break;
            case H_NO_PING_HU:
                listener.onToggleNoPingHu();
                break;
            case H_EXCHANGE:
                listener.onToggleExchangeThree();
                break;
            case H_QUOTES:
                listener.onQuoteSettings();
                break;
            case H_OPPONENTS:
                listener.onEditOpponents();
                break;
            case H_RULES:
                listener.onShowRules();
                break;
            case H_LOBBY:
                listener.onExitDialog();
                break;
            case H_TRUST:
                managed = !managed;
                invalidate();
                listener.onManagedChanged(managed);
                if (managed) selected = -1;
                break;
            case H_ACTION:
                if (managed) break;
                if ("__kong__".equals(h.kind)) {
                    JSONArray ks = state.optJSONArray("kongs");
                    if (ks != null && ks.length() == 1) {
                        JSONObject k = ks.optJSONObject(0);
                        if (k != null) listener.onAction(k.optString("kind", "kong_an"),
                                k.optInt("tile", -1), -1);
                    } else if (ks != null && ks.length() > 1) {
                        kongChooser = true;
                        invalidate();
                    }
                } else {
                    listener.onAction(h.kind, -1, -1);
                }
                break;
            case H_HAND:
                if (exchangeOverlay) {
                    toggleExchangePick(h.index, h.tile);
                    break;
                }
                if (managed || settleShown || missOverlay || kongChooser) break;
                if (!actionsList().contains("discard")) break;
                if (selected == h.index) {
                    selected = -1;
                    invalidate();
                    listener.onAction("discard", h.tile, -1);
                } else {
                    selected = h.index;
                    invalidate();
                }
                break;
            case H_MISS:
                listener.onAction("miss", -1, h.suit);
                break;
            case H_EXCHANGE_OK:
                if (exchangeOverlay) submitExchange();
                break;
            case H_KONG:
                kongChooser = false;
                listener.onAction(h.kind, h.tile, -1);
                break;
            case H_NEXT:
                if (online) listener.onOnlineAgain(); else listener.onNextRound();
                break;
            case H_SETTLE_HOME:
                if (online) listener.onOnlineLeave(); else goHome();
                break;
            case H_SETTLE_DETAIL:
                if (settleShown) {
                    settleDetail = true;
                    settleTableView = false;
                    settleScroll = 0f;
                    invalidate();
                }
                break;
            case H_SETTLE_TABLE:
                if (settleShown) {
                    settleTableView = true;
                    settleDetail = false;
                    settleScroll = 0f;
                    invalidate();
                }
                break;
            case H_SETTLE_RETURN:
                if (settleShown) {
                    settleTableView = false;
                    invalidate();
                }
                break;
            case H_SETTLE_BACK:
                settleDetail = false;
                settleScroll = 0f;
                invalidate();
                break;
            case H_ONLINE:
                listener.onOnlineOpenConnect();
                break;
            case H_ONLINE_LEAVE:
                listener.onOnlineLeave();
                break;
            case H_LOBBY_CREATE:
                listener.onOnlineCreate();
                break;
            case H_LOBBY_JOIN:
                listener.onOnlineJoinInput();
                break;
            case H_LOBBY_REFRESH:
                listener.onOnlineRefresh();
                break;
            case H_LOBBY_ROOM:
                listener.onOnlineJoin(h.kind);
                break;
            case H_ROOM_READY:
                listener.onOnlineReady();
                break;
            case H_ROOM_START:
                listener.onOnlineStart();
                break;
            case H_ROOM_LEAVE:
                listener.onOnlineLeave();
                break;
            case H_BACK_HOME:
                listener.onOnlineDisconnect();
                break;
            case H_ONLINE_RECONNECT:
                listener.onOnlineOpenConnect();
                break;
            default:
                break;
        }
    }
}
