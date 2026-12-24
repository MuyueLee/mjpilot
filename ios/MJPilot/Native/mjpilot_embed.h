/*
 * mjpilot_embed.h — mjpilot 的 CPython 3.12 嵌入层（C API，供 Swift / Objective-C 调用）。
 *
 * 这是 Gate 探针的可复用形态：主工程可以直接把
 *   embed/mjpilot_embed.h + embed/mjpilot_embed.c   （加入 native target）
 *   embed/mjpilot_embed_runtime.py                  （复制到 App 的 app/ 目录）
 * 吸收进 iOS 工程。C 层只负责：PyConfig 初始化、模块搜索路径、GIL/线程、UTF-8 编解码、
 * 异常捕获；所有规则/番型/计分/AI 仍然只走 mjpilot.bridge 与 mjpilot.contract。
 *
 * 线程模型（见 docs/ios/gate-spike.md §5）：
 *   - mjpilot_embed_init() 必须在主线程调用；它在返回前释放 GIL（PyEval_SaveThread）。
 *   - 任意线程（主线程或后台线程）都可以调用 mjpilot_embed_*；内部按线程身份
 *     自动获取/释放 GIL，并用一个 C 互斥锁把**整次调用**串行化。
 *     注意：仅靠 GIL 不够——CPython 会在长 Python 调用中途切换线程，而 mjpilot.bridge
 *     是模块级单桌状态（auto_step 又由多步组成）；探针实测不加互斥锁时并发 auto_step
 *     会互相踩坏对局状态（E_BAD_TILE / E_NOT_YOUR_TURN）。加了 C 互斥锁后并发调用
 *     安全地排队执行。不要从 Python 回调里再进 C API（会自锁）。
 *   - mjpilot_embed_finalize() 只能在调用 init 的同一线程（主线程）执行。
 *   - 每个线程有独立的 last_error；mjpilot_embed_last_error() 返回的指针在下次
 *     mjpilot_embed_* 调用前有效。mjpilot_embed_call() 不依赖 last_error。
 *
 * 返回字符串的所有权：全部由 malloc 分配，调用方用 mjpilot_embed_free() 释放。
 */
#ifndef MJPILOT_EMBED_H
#define MJPILOT_EMBED_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef MJPILOT_EMBED_API
#define MJPILOT_EMBED_API __attribute__((visibility("default")))
#endif

typedef struct mjpilot_embed_config {
    /* 必填。Python home：
     *   iOS      = <App.app>/python       （其下有 lib/python3.12 与 lib/python3.12/lib-dynload）
     *   macOS 主机 = <...>/Python.framework/Versions/3.12 */
    const char *python_home;
    /* 必填。应用代码目录：包含 mjpilot/ 包与 mjpilot_embed_runtime.py。
     *   iOS      = <App.app>/app
     *   macOS 主机 = <resources>/app */
    const char *app_dir;
    /* 建议填写。写入 sys.executable；iOS 上必须指向 <App.app>/<App 可执行文件>，
     * 因为 CPython 的 AppleFrameworkLoader 用 dirname(sys.executable) 解析
     * Frameworks/<mod>.framework/<mod> 与 python/lib/python3.12/lib-dynload 下的 .fwork 占位。
     * 传 NULL 时退回 CPython 默认推导（探针在 macOS 上可工作，但 iOS 不依赖该默认值）。 */
    const char *executable;
    /* 可选。写入 TMPDIR；selftest 里的 tempfile.mkdtemp() 与任何临时文件都会用它。
     * iOS 传 NSTemporaryDirectory() 的 UTF-8 路径；NULL 表示不改环境。 */
    const char *temp_dir;
    /* 可选。LANG（如 "zh_CN.UTF-8" / "en_US.UTF-8"）；NULL 且环境无 LANG 时用 "en_US.UTF-8"。
     * 无论如何 preconfig.utf8_mode=1，文件系统/stdio/argv 均为 UTF-8。 */
    const char *locale;
} mjpilot_embed_config;

/* 初始化 CPython 并导入 mjpilot_embed_runtime + mjpilot。
 * 成功返回 0；失败返回 -1，*out_error（若 out_error != NULL）被赋值为 malloc 的错误详情，
 * 调用方用 mjpilot_embed_free() 释放。重复调用返回 -1。 */
MJPILOT_EMBED_API int mjpilot_embed_init(const mjpilot_embed_config *config, char **out_error);

/* 结束解释器（主线程、幂等）。释放 GIL 后 Py_FinalizeEx()；之后可再次 init。 */
MJPILOT_EMBED_API void mjpilot_embed_finalize(void);

/* 是否已初始化（1/0）。 */
MJPILOT_EMBED_API int mjpilot_embed_is_initialized(void);

/* 释放本库返回的所有字符串 / out_error。NULL 安全。 */
MJPILOT_EMBED_API void mjpilot_embed_free(void *ptr);

/* 当前线程最近一次类型化调用的错误详情（空串表示无错误）。不要释放返回值。 */
MJPILOT_EMBED_API const char *mjpilot_embed_last_error(void);

/* ---------- 通用 JSON 分发（永远返回 malloc 的 JSON 信封，不返回 NULL） ----------
 * method: "version" | "info" | "selftest" | "create_table" | "new_session" | "act" |
 *         "auto_step" | "ai_step" | "next_round" | "state" | "save_session" | "load_session"
 * args_json: JSON 对象字符串；NULL/"" 等价于 {}。各方法参数见 mjpilot_embed_runtime.py。
 * 成功: {"ok":true,"result":...}
 * 失败: {"ok":false,"error":"类型: 消息","traceback":"..."}
 * 注意：save_session 的 result 是原始存档字符串（含隐藏手牌），只能写入沙盒。 */
MJPILOT_EMBED_API char *mjpilot_embed_call(const char *method, const char *args_json);

/* ---------- 类型化包装（失败返回 NULL，详情见 mjpilot_embed_last_error） ---------- */
/* 返回 "0.7.0"（mjpilot.__version__）。 */
MJPILOT_EMBED_API char *mjpilot_embed_version(void);
/* 运行 contract.selftest(vectors_dir) + bridge smoke；返回摘要 JSON：
 * {"ok":true,"passed":53,"failed":0,"failures":[],"bridge":{"ok":true}}。
 * vectors_dir 传 NULL 时使用包内默认路径 <app_dir>/mjpilot/vectors。 */
MJPILOT_EMBED_API char *mjpilot_embed_selftest(const char *vectors_dir);
/* 新建一桌；data_dir 为沙盒可写目录（放 ai_profiles.json）；seed<0 表示随机。
 * 返回 mobile-view/v1 状态 JSON 字符串。 */
MJPILOT_EMBED_API char *mjpilot_embed_create_table(const char *data_dir, const char *level,
                                                   int seed, int exchange_three);
/* 人类动作；tiles 为 "0,0,9" 形式的 CSV（非换三张时传 ""）。返回状态 JSON。 */
MJPILOT_EMBED_API char *mjpilot_embed_act(const char *kind, int tile, int suit, const char *tiles);
/* 托管一步 / 人类已胡后的逐张推进 / 下一局 / 当前状态；返回状态 JSON。 */
MJPILOT_EMBED_API char *mjpilot_embed_auto_step(void);
MJPILOT_EMBED_API char *mjpilot_embed_ai_step(void);
MJPILOT_EMBED_API char *mjpilot_embed_next_round(void);
MJPILOT_EMBED_API char *mjpilot_embed_state(void);
/* 受信完整存档 JSON 字符串（含隐藏手牌与 AI RNG）：只写 App 沙盒，不要日志/UI。 */
MJPILOT_EMBED_API char *mjpilot_embed_save_session(void);
/* 从受信存档恢复；返回恢复后的状态 JSON。 */
MJPILOT_EMBED_API char *mjpilot_embed_load_session(const char *raw_json);

#ifdef __cplusplus
}
#endif

#endif /* MJPILOT_EMBED_H */
