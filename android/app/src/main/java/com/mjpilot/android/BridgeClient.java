package com.mjpilot.android;

import android.os.Handler;
import android.os.Looper;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;

import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 与 Python 内核（mjpilot.android_bridge）通信的薄客户端。
 * 所有调用在单线程执行器里串行执行，结果回投到主线程。
 */
public final class BridgeClient {
    public interface Callback {
        void onState(JSONObject state);
        void onError(String message);
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService exec = Executors.newSingleThreadExecutor();
    private final PyObject module;
    private PyObject onlineModule;

    public BridgeClient() {
        module = Python.getInstance().getModule("mjpilot.android_bridge");
    }

    public void call(final String method, final Callback cb, final Object... args) {
        exec.execute(() -> {
            try {
                PyObject target = module;
                String name = method;
                if (method.startsWith("online_")) {
                    if (onlineModule == null) {
                        onlineModule = Python.getInstance().getModule("mjpilot.android_online");
                    }
                    target = onlineModule;
                    name = method.substring("online_".length());
                }
                String raw = target.callAttr(name, args).toString();
                final JSONObject parsed = new JSONObject(raw);
                main.post(() -> cb.onState(parsed));
            } catch (Throwable t) {
                final String msg = String.valueOf(t.getMessage() == null ? t : t.getMessage());
                main.post(() -> cb.onError(msg));
            }
        });
    }

    public void shutdown() {
        exec.shutdownNow();
    }
}
