/*
 * mjpilot_embed.c — mjpilot 的 CPython 3.12 嵌入层实现（C11 / POSIX）。
 *
 * 结构：
 *   mjpilot_embed_init()
 *     PyPreConfig_InitIsolatedConfig + PyConfig_InitIsolatedConfig
 *       preconfig.utf8_mode = 1; preconfig.configure_locale = 1
 *       config.home = <python_home>; config.executable = <executable>
 *       config.site_import = 0; config.write_bytecode = 0;
 *       config.install_signal_handlers = 0; config.module_search_paths_set = 1;
 *     Py_PreInitialize → set home/executable → PyConfig_Read → 追加
 *       <python_home>/lib/python3.12
 *       <python_home>/lib/python3.12/lib-dynload
 *       <app_dir>
 *     → PyConfig_SetBytesArgv([exe]) → Py_InitializeFromConfig
 *     → 导入 mjpilot_embed_runtime + mjpilot（fail-fast）
 *     → PyEval_SaveThread()：init 返回后 GIL 空闲，UI 主线程/后台线程都可进入。
 *
 *   每次 mjpilot_embed_* 调用：按线程身份拿 GIL（主线程用 PyEval_RestoreThread/
 *   PyEval_SaveThread 复用 init 线程的 tstate；后台线程用 PyGILState_Ensure/Release），
 *   调用 Python，转换 UTF-8，释放 GIL。
 *
 * 纯 C；不依赖 Foundation/UIKit，macOS 主机与 iOS 设备/模拟器共用同一份源码。
 */
#include "mjpilot_embed.h"

#include <Python.h>

#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MJPILOT_ERR_MAX 8192
#define MJPILOT_PATH_MAX 4096

/* 每个线程独立的 last_error；init 失败时由 out_error 返回给调用方。 */
static _Thread_local char g_last_error[MJPILOT_ERR_MAX];

static PyThreadState *g_main_tstate = NULL;
/* 串行化整个 C→Python 调用：GIL 只保证字节码级互斥，CPython 会在长 Python 调用中途切换线程；
 * mjpilot.bridge 有模块级单桌状态且 auto_step 由多步组成，必须让一次 API 调用整体原子。 */
static pthread_mutex_t g_call_mutex = PTHREAD_MUTEX_INITIALIZER;
static PyObject *g_runtime = NULL;      /* mjpilot_embed_runtime module (owned) */
static pthread_t g_owner_thread;
static int g_initialized = 0;
static int g_owner_gil_held = 0;        /* 仅 owner 线程使用 */
static int g_owner_gil_depth = 0;

/* ------------------------------------------------------------------ 错误处理 */
static void clear_error(void) {
    g_last_error[0] = '\0';
}

static void set_error(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(g_last_error, sizeof(g_last_error), fmt, ap);
    va_end(ap);
    g_last_error[sizeof(g_last_error) - 1] = '\0';
}

/*
 * 在持有 GIL 时调用：把当前 Python 异常格格式化为
 *   "<ExcType>: <str(exc)>\n<traceback.format_exception(exc) 的拼接>"
 * 写入 g_last_error，并清除 Python 错误状态。任何格式化失败都不会留下悬挂异常。
 */
static void capture_python_error(void) {
    PyObject *exc = PyErr_GetRaisedException(); /* 3.12+；同时清除错误状态 */
    if (exc == NULL) {
        set_error("unknown Python error (no exception set)");
        return;
    }

    char msg[2048];
    msg[0] = '\0';
    PyObject *exc_str = PyObject_Str(exc);
    if (exc_str != NULL) {
        const char *s = PyUnicode_AsUTF8(exc_str);
        if (s != NULL) {
            snprintf(msg, sizeof(msg), "%s", s);
        }
        Py_DECREF(exc_str);
    }
    PyErr_Clear();

    char tb[MJPILOT_ERR_MAX];
    tb[0] = '\0';
    PyObject *tbmod = PyImport_ImportModule("traceback");
    if (tbmod != NULL) {
        PyObject *fmt = PyObject_GetAttrString(tbmod, "format_exception");
        if (fmt != NULL && PyCallable_Check(fmt)) {
            /* 3.12 支持 format_exception(exc) 单参数形式 */
            PyObject *lines = PyObject_CallFunctionObjArgs(fmt, exc, NULL);
            if (lines != NULL && PyList_Check(lines)) {
                PyObject *empty = PyUnicode_FromString("");
                PyObject *text = empty ? PyUnicode_Join(empty, lines) : NULL;
                if (text != NULL) {
                    const char *s = PyUnicode_AsUTF8(text);
                    if (s != NULL) {
                        snprintf(tb, sizeof(tb), "%s", s);
                    }
                    Py_DECREF(text);
                }
                Py_XDECREF(empty);
            }
            Py_XDECREF(lines);
        }
        Py_XDECREF(fmt);
        Py_DECREF(tbmod);
    }
    PyErr_Clear();

    const char *type_name = Py_TYPE(exc)->tp_name;
    if (tb[0] != '\0') {
        snprintf(g_last_error, sizeof(g_last_error), "%s: %s\n%s", type_name, msg, tb);
    } else {
        snprintf(g_last_error, sizeof(g_last_error), "%s: %s", type_name, msg);
    }
    g_last_error[sizeof(g_last_error) - 1] = '\0';
    Py_DECREF(exc);
    PyErr_Clear();
}

/* ------------------------------------------------------------------ GIL 令牌 */
typedef struct {
    int owner;
    PyGILState_STATE gil;
} gil_token;

static int gil_acquire(gil_token *tok) {
    tok->owner = pthread_equal(pthread_self(), g_owner_thread) ? 1 : 0;
    if (tok->owner) {
        if (g_owner_gil_depth == 0) {
            if (g_main_tstate == NULL) {
                return -1;
            }
            PyEval_RestoreThread(g_main_tstate);
            g_owner_gil_held = 1;
        }
        g_owner_gil_depth++;
    } else {
        tok->gil = PyGILState_Ensure();
    }
    return 0;
}

static void gil_release(gil_token *tok) {
    if (tok->owner) {
        g_owner_gil_depth--;
        if (g_owner_gil_depth == 0) {
            g_main_tstate = PyEval_SaveThread();
            g_owner_gil_held = 0;
        }
    } else {
        PyGILState_Release(tok->gil);
    }
}

/* 在持有 GIL 时调用：把 Python str 结果复制成 malloc 的 UTF-8 C 字符串。
 * result 的所有权被接管（无论成功失败都会 DECREF）。失败返回 NULL 并设置 last_error。 */
static char *finish_text(PyObject *result, const char *what) {
    if (result == NULL) {
        capture_python_error();
        return NULL;
    }
    if (!PyUnicode_Check(result)) {
        Py_DECREF(result);
        set_error("%s: runtime returned a non-string result", what);
        return NULL;
    }
    Py_ssize_t len = 0;
    const char *utf8 = PyUnicode_AsUTF8AndSize(result, &len);
    if (utf8 == NULL) {
        Py_DECREF(result);
        capture_python_error();
        return NULL;
    }
    char *out = (char *)malloc((size_t)len + 1);
    if (out == NULL) {
        Py_DECREF(result);
        set_error("out of memory (allocating %zd bytes)", len + 1);
        return NULL;
    }
    memcpy(out, utf8, (size_t)len);
    out[len] = '\0';
    Py_DECREF(result);
    return out;
}

static char *dup_string(const char *s) {
    if (s == NULL) {
        return NULL;
    }
    size_t n = strlen(s);
    char *out = (char *)malloc(n + 1);
    if (out != NULL) {
        memcpy(out, s, n + 1);
    }
    return out;
}

/* 把一个 C 字符串转义为 JSON 字符串内容（不含两侧引号），用于 C 侧兜底错误信封。 */
static char *json_escape_dup(const char *s) {
    size_t n = s ? strlen(s) : 0;
    char *out = (char *)malloc(n * 6 + 1);
    if (out == NULL) {
        return NULL;
    }
    char *p = out;
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        switch (c) {
            case '"': *p++ = '\\'; *p++ = '"'; break;
            case '\\': *p++ = '\\'; *p++ = '\\'; break;
            case '\n': *p++ = '\\'; *p++ = 'n'; break;
            case '\r': *p++ = '\\'; *p++ = 'r'; break;
            case '\t': *p++ = '\\'; *p++ = 't'; break;
            default:
                if (c < 0x20) {
                    p += sprintf(p, "\\u%04x", (unsigned)c);
                } else {
                    *p++ = (char)c;
                }
        }
    }
    *p = '\0';
    return out;
}

/* 兜底错误信封：{"ok":false,"error":"..."}（malloc） */
static char *error_envelope(const char *message) {
    const char *msg = (message && message[0]) ? message : "unknown error";
    char *escaped = json_escape_dup(msg);
    if (escaped == NULL) {
        return dup_string("{\"ok\":false,\"error\":\"out of memory\"}");
    }
    size_t size = strlen(escaped) + 64;
    char *out = (char *)malloc(size);
    if (out != NULL) {
        snprintf(out, size, "{\"ok\":false,\"error\":\"%s\"}", escaped);
    }
    free(escaped);
    return out;
}

/* ------------------------------------------------------------------ 生命周期 */
static void format_status(char *buf, size_t n, const char *step, PyStatus st) {
    snprintf(buf, n, "%s: %s%s%s", step,
             st.err_msg ? st.err_msg : "unknown error",
             st.func ? " [in " : "", st.func ? st.func : "");
    if (st.func != NULL) {
        size_t len = strlen(buf);
        if (len + 2 < n) {
            snprintf(buf + len, n - len, "]");
        }
    }
}

static void report_init_failure(char **out_error, const char *message) {
    if (out_error != NULL) {
        *out_error = dup_string(message);
    }
}

int mjpilot_embed_init(const mjpilot_embed_config *cfg, char **out_error) {
    if (out_error != NULL) {
        *out_error = NULL;
    }
    clear_error();

    if (g_initialized) {
        set_error("mjpilot_embed_init(): already initialized; call mjpilot_embed_finalize() first");
        report_init_failure(out_error, g_last_error);
        return -1;
    }
    if (cfg == NULL || cfg->python_home == NULL || cfg->python_home[0] == '\0'
        || cfg->app_dir == NULL || cfg->app_dir[0] == '\0') {
        set_error("mjpilot_embed_init(): config.python_home and config.app_dir are required");
        report_init_failure(out_error, g_last_error);
        return -1;
    }

    /* iOS 不导出 LANG；显式给一个 UTF-8 locale（并配合 utf8_mode=1 / configure_locale=1）。 */
    if (cfg->locale != NULL && cfg->locale[0] != '\0') {
        setenv("LANG", cfg->locale, 1);
    } else if (getenv("LANG") == NULL) {
        setenv("LANG", "en_US.UTF-8", 1);
    }
    /* tempfile.mkdtemp() / tempfile.gettempdir() 读 TMPDIR；iOS 沙盒里传 NSTemporaryDirectory()。 */
    if (cfg->temp_dir != NULL && cfg->temp_dir[0] != '\0') {
        setenv("TMPDIR", cfg->temp_dir, 1);
    }

    PyStatus status;
    PyPreConfig preconfig;
    PyConfig config;
    char errbuf[2048];
    char stdlib[MJPILOT_PATH_MAX];
    char dynload[MJPILOT_PATH_MAX];

    PyPreConfig_InitIsolatedConfig(&preconfig);
    PyConfig_InitIsolatedConfig(&config);

    preconfig.utf8_mode = 1;        /* PEP 540：文件系统/stdio/argv/os.environ 全 UTF-8 */
    preconfig.configure_locale = 1; /* 隔离配置默认不调 setlocale，这里显式打开 */

    config.buffered_stdio = 0;      /* 日志立即可见（真机上 3.12 的 stdout/stderr 走系统日志） */
    config.write_bytecode = 0;      /* 已签名 App 包只读，绝不写 __pycache__ / .pyc */
    config.install_signal_handlers = 0; /* 作为 App 内嵌库，不改宿主进程的信号处置 */
    config.site_import = 0;         /* 不需要 site/site-packages/.pth；模块路径完全由下面显式给出 */
    config.module_search_paths_set = 1;

    status = Py_PreInitialize(&preconfig);
    if (PyStatus_Exception(status)) {
        format_status(errbuf, sizeof(errbuf), "Py_PreInitialize", status);
        set_error("mjpilot_embed_init(): %s", errbuf);
        PyConfig_Clear(&config);
        report_init_failure(out_error, g_last_error);
        return -1;
    }

    /* home 决定 sys.prefix / sys.base_prefix，并让 getpath 知道 python 目录位置。 */
    status = PyConfig_SetBytesString(&config, &config.home, cfg->python_home);
    if (PyStatus_Exception(status)) {
        format_status(errbuf, sizeof(errbuf), "set config.home", status);
        set_error("mjpilot_embed_init(): %s", errbuf);
        PyConfig_Clear(&config);
        report_init_failure(out_error, g_last_error);
        return -1;
    }
    /* 显式 executable：写入 sys.executable；iOS 的 .fwork 加载器依赖它的目录部分。 */
    if (cfg->executable != NULL && cfg->executable[0] != '\0') {
        status = PyConfig_SetBytesString(&config, &config.executable, cfg->executable);
        if (PyStatus_Exception(status)) {
            format_status(errbuf, sizeof(errbuf), "set config.executable", status);
            set_error("mjpilot_embed_init(): %s", errbuf);
            PyConfig_Clear(&config);
            report_init_failure(out_error, g_last_error);
            return -1;
        }
    }

    status = PyConfig_Read(&config);
    if (PyStatus_Exception(status)) {
        format_status(errbuf, sizeof(errbuf), "PyConfig_Read", status);
        set_error("mjpilot_embed_init(): %s", errbuf);
        PyConfig_Clear(&config);
        report_init_failure(out_error, g_last_error);
        return -1;
    }

    /* 与 Briefcase iOS 模板一致的顺序：stdlib → lib-dynload → 应用代码。
     * 隔离模式下必须手填完整搜索路径；不读取 PYTHONPATH / site-packages。 */
    snprintf(stdlib, sizeof(stdlib), "%s/lib/python3.12", cfg->python_home);
    snprintf(dynload, sizeof(dynload), "%s/lib/python3.12/lib-dynload", cfg->python_home);
    const char *paths[3] = { stdlib, dynload, cfg->app_dir };
    for (int i = 0; i < 3; i++) {
        wchar_t *wpath = Py_DecodeLocale(paths[i], NULL);
        if (wpath == NULL) {
            set_error("mjpilot_embed_init(): Py_DecodeLocale failed for %s", paths[i]);
            PyConfig_Clear(&config);
            report_init_failure(out_error, g_last_error);
            return -1;
        }
        status = PyWideStringList_Append(&config.module_search_paths, wpath);
        PyMem_RawFree(wpath);
        if (PyStatus_Exception(status)) {
            format_status(errbuf, sizeof(errbuf), "append module_search_paths", status);
            set_error("mjpilot_embed_init(): %s", errbuf);
            PyConfig_Clear(&config);
            report_init_failure(out_error, g_last_error);
            return -1;
        }
    }

    /* argv 只给程序名；不解析宿主 App 的启动参数（parse_argv=0 是 isolated 配置的默认值）。 */
    char *argv0 = (char *)((cfg->executable != NULL && cfg->executable[0] != '\0')
                               ? cfg->executable
                               : "mjpilot");
    status = PyConfig_SetBytesArgv(&config, 1, &argv0);
    if (PyStatus_Exception(status)) {
        format_status(errbuf, sizeof(errbuf), "PyConfig_SetBytesArgv", status);
        set_error("mjpilot_embed_init(): %s", errbuf);
        PyConfig_Clear(&config);
        report_init_failure(out_error, g_last_error);
        return -1;
    }

    status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        format_status(errbuf, sizeof(errbuf), "Py_InitializeFromConfig", status);
        set_error("mjpilot_embed_init(): %s", errbuf);
        report_init_failure(out_error, g_last_error);
        return -1;
    }

    /* 从这里开始解释器已就绪，当前线程持有 GIL。fail-fast 导入运行时分发层与 mjpilot。 */
    g_runtime = PyImport_ImportModule("mjpilot_embed_runtime");
    if (g_runtime == NULL) {
        capture_python_error();
        Py_FinalizeEx();
        g_initialized = 0;
        report_init_failure(out_error, g_last_error);
        return -1;
    }
    PyObject *mjpilot = PyImport_ImportModule("mjpilot");
    if (mjpilot == NULL) {
        capture_python_error();
        Py_CLEAR(g_runtime);
        Py_FinalizeEx();
        g_initialized = 0;
        report_init_failure(out_error, g_last_error);
        return -1;
    }
    Py_DECREF(mjpilot);

    /* 记录 owner 线程并释放 GIL：init 返回后主线程可以进 UI 事件循环，
     * 任何线程（含主线程自己）通过 mjpilot_embed_* 重新获取 GIL 才能进 Python。 */
    g_owner_thread = pthread_self();
    g_initialized = 1;
    g_owner_gil_held = 1;
    g_owner_gil_depth = 1;
    g_main_tstate = PyEval_SaveThread();
    g_owner_gil_held = 0;
    g_owner_gil_depth = 0;
    return 0;
}

void mjpilot_embed_finalize(void) {
    if (!g_initialized) {
        return;
    }
    if (!pthread_equal(pthread_self(), g_owner_thread)) {
        set_error("mjpilot_embed_finalize() must be called on the thread that called mjpilot_embed_init()");
        return;
    }
    /* 与所有 API 调用互斥：调用方须保证没有后台线程正在使用 runtime。 */
    pthread_mutex_lock(&g_call_mutex);
    if (!g_owner_gil_held) {
        PyEval_RestoreThread(g_main_tstate);
        g_owner_gil_held = 1;
        g_owner_gil_depth = 1;
    }
    Py_CLEAR(g_runtime);
    (void)Py_FinalizeEx();
    g_main_tstate = NULL;
    g_owner_gil_held = 0;
    g_owner_gil_depth = 0;
    g_initialized = 0;
    pthread_mutex_unlock(&g_call_mutex);
}

int mjpilot_embed_is_initialized(void) {
    return g_initialized;
}

void mjpilot_embed_free(void *ptr) {
    free(ptr);
}

const char *mjpilot_embed_last_error(void) {
    return g_last_error;
}

/* ------------------------------------------------------------------ 类型化包装 */
char *mjpilot_embed_version(void) {
    if (!g_initialized) {
        set_error("mjpilot_embed_version(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_version(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "version", NULL);
    char *out = finish_text(r, "version");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_selftest(const char *vectors_dir) {
    if (!g_initialized) {
        set_error("mjpilot_embed_selftest(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_selftest(): failed to acquire GIL");
        return NULL;
    }
    /* "z": NULL → None → 使用包内默认 vectors 目录 */
    PyObject *r = PyObject_CallMethod(g_runtime, "selftest", "z", vectors_dir);
    char *out = finish_text(r, "selftest");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_create_table(const char *data_dir, const char *level,
                                 int seed, int exchange_three) {
    if (!g_initialized) {
        set_error("mjpilot_embed_create_table(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    if (data_dir == NULL || data_dir[0] == '\0') {
        set_error("mjpilot_embed_create_table(): data_dir is required");
        return NULL;
    }
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_create_table(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "create_table", "ssii", data_dir,
                                      (level != NULL && level[0] != '\0') ? level : "normal",
                                      seed, exchange_three ? 1 : 0);
    char *out = finish_text(r, "create_table");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_act(const char *kind, int tile, int suit, const char *tiles) {
    if (!g_initialized) {
        set_error("mjpilot_embed_act(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    if (kind == NULL || kind[0] == '\0') {
        set_error("mjpilot_embed_act(): kind is required");
        return NULL;
    }
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_act(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "act", "siis", kind, tile, suit,
                                      tiles != NULL ? tiles : "");
    char *out = finish_text(r, "act");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_auto_step(void) {
    if (!g_initialized) {
        set_error("mjpilot_embed_auto_step(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_auto_step(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "auto_step", NULL);
    char *out = finish_text(r, "auto_step");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_ai_step(void) {
    if (!g_initialized) {
        set_error("mjpilot_embed_ai_step(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_ai_step(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "ai_step", NULL);
    char *out = finish_text(r, "ai_step");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_next_round(void) {
    if (!g_initialized) {
        set_error("mjpilot_embed_next_round(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_next_round(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "next_round", NULL);
    char *out = finish_text(r, "next_round");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_state(void) {
    if (!g_initialized) {
        set_error("mjpilot_embed_state(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_state(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "state", NULL);
    char *out = finish_text(r, "state");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_save_session(void) {
    if (!g_initialized) {
        set_error("mjpilot_embed_save_session(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_save_session(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "save_session", NULL);
    char *out = finish_text(r, "save_session");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

char *mjpilot_embed_load_session(const char *raw_json) {
    if (!g_initialized) {
        set_error("mjpilot_embed_load_session(): mjpilot_embed_init() has not been called");
        return NULL;
    }
    clear_error();
    if (raw_json == NULL) {
        set_error("mjpilot_embed_load_session(): raw_json is required");
        return NULL;
    }
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        set_error("mjpilot_embed_load_session(): failed to acquire GIL");
        return NULL;
    }
    PyObject *r = PyObject_CallMethod(g_runtime, "load_session", "s", raw_json);
    char *out = finish_text(r, "load_session");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    return out;
}

/* ------------------------------------------------------------------ 通用 JSON 分发 */
char *mjpilot_embed_call(const char *method, const char *args_json) {
    if (!g_initialized) {
        return error_envelope("mjpilot_embed_call(): mjpilot_embed_init() has not been called");
    }
    clear_error();
    if (method == NULL || method[0] == '\0') {
        return error_envelope("mjpilot_embed_call(): method is required");
    }
    pthread_mutex_lock(&g_call_mutex);
    gil_token tok;
    if (gil_acquire(&tok) != 0) {
        pthread_mutex_unlock(&g_call_mutex);
        return error_envelope("mjpilot_embed_call(): failed to acquire GIL");
    }
    /* dispatch() 永远返回 JSON 信封字符串；只有运行时本身坏了才会走到错误分支。 */
    PyObject *r = PyObject_CallMethod(g_runtime, "dispatch", "sz", method, args_json);
    char *out = finish_text(r, "dispatch");
    gil_release(&tok);
    pthread_mutex_unlock(&g_call_mutex);
    if (out == NULL) {
        return error_envelope(g_last_error);
    }
    return out;
}
