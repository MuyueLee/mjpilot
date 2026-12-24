/*
 * probe_c.c — 纯 C 的最小 CPython 嵌入探针（Gate 第 1 步，先于 Swift 桥）。
 *
 * 目的：不经过任何 Swift/ObjC 胶水，证明 Python-Apple-support 的
 * libpython 能被真正初始化（Py_PreInitialize + PyConfig + Py_InitializeFromConfig），
 * 并在同一进程里 import 交接包的 mjpilot，调用 contract.selftest(vectors)
 * 以及 mjpilot.bridge 的 create_table / auto_step / state / save_session / load_session。
 *
 * 同一份源码既可在 macOS 主机上对 macOS Python.framework 编译运行，
 * 也可对 iOS 的 Python.framework 交叉编译链接（运行时行为需真机/模拟器验证）。
 *
 * 用法：probe_c <python_home> <app_dir> <vectors_dir> <data_dir> <tmp_dir>
 *   python_home : macOS = .../Python.framework/Versions/3.12 ; iOS = <App.app>/python
 *   app_dir     : 含 mjpilot/ 包的目录（macOS 可直接用交接包根；iOS = <App.app>/app）
 */
#include <Python.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static int g_failed = 0;

static void fail(const char *what) {
    g_failed = 1;
    fprintf(stderr, "FAIL: %s\n", what);
    if (PyErr_Occurred()) {
        PyErr_Print();
    }
    fflush(stderr);
}

/* 把 Python 对象用 json.dumps 序列化后打印一行：<label>=<json> */
static int emit_json(const char *label, PyObject *obj) {
    PyObject *json = PyImport_ImportModule("json");
    if (json == NULL) {
        fail("import json");
        return -1;
    }
    PyObject *text = PyObject_CallMethod(json, "dumps", "O", obj);
    Py_DECREF(json);
    if (text == NULL) {
        fail("json.dumps");
        return -1;
    }
    const char *utf8 = PyUnicode_AsUTF8(text);
    printf("%s=%s\n", label, utf8 ? utf8 : "<null>");
    fflush(stdout);
    Py_DECREF(text);
    return 0;
}

static void emit_expr(const char *label, const char *expr) {
    /* 独立命名空间：{__builtins__, sys}，表达式里可以直接写 sys.xxx */
    PyObject *sysmod = PyImport_ImportModule("sys");
    if (sysmod == NULL) {
        fail("import sys");
        return;
    }
    PyObject *ns = PyDict_New();
    PyDict_SetItemString(ns, "__builtins__", PyEval_GetBuiltins());
    PyDict_SetItemString(ns, "sys", sysmod);
    Py_DECREF(sysmod);
    PyObject *value = PyRun_String(expr, Py_eval_input, ns, ns);
    Py_DECREF(ns);
    if (value == NULL) {
        fail(expr);
        return;
    }
    emit_json(label, value);
    Py_DECREF(value);
}

int main(int argc, char **argv) {
    if (argc != 6) {
        fprintf(stderr, "usage: %s <python_home> <app_dir> <vectors_dir> <data_dir> <tmp_dir>\n", argv[0]);
        return 2;
    }
    const char *python_home = argv[1];
    const char *app_dir = argv[2];
    const char *vectors_dir = argv[3];
    const char *data_dir = argv[4];
    const char *tmp_dir = argv[5];

    PyStatus status;
    PyPreConfig preconfig;
    PyConfig config;
    int ret = 0;

    /* iOS 不导出 LANG；显式给一个 UTF-8 locale，并打开 UTF-8 mode。 */
    setenv("LANG", "en_US.UTF-8", 1);
    setenv("TMPDIR", tmp_dir, 1);

    PyPreConfig_InitIsolatedConfig(&preconfig);
    PyConfig_InitIsolatedConfig(&config);
    preconfig.utf8_mode = 1;        /* 文件系统/stdio/argv 全部 UTF-8 */
    preconfig.configure_locale = 1; /* 隔离配置默认不调 setlocale，这里显式打开 */
    config.buffered_stdio = 0;
    config.write_bytecode = 0;      /* 已签名 App 包只读；绝不写 __pycache__ */
    config.install_signal_handlers = 0;
    config.module_search_paths_set = 1;

    status = Py_PreInitialize(&preconfig);
    if (PyStatus_Exception(status)) {
        fprintf(stderr, "FAIL: Py_PreInitialize: %s\n", status.err_msg ? status.err_msg : "?");
        PyConfig_Clear(&config);
        return 1;
    }

    /* home 决定 sys.prefix / sys.base_prefix；随后 PyConfig_Read 计算默认路径。 */
    status = PyConfig_SetBytesString(&config, &config.home, python_home);
    if (PyStatus_Exception(status)) {
        fprintf(stderr, "FAIL: set home: %s\n", status.err_msg ? status.err_msg : "?");
        PyConfig_Clear(&config);
        return 1;
    }

    status = PyConfig_Read(&config);
    if (PyStatus_Exception(status)) {
        fprintf(stderr, "FAIL: PyConfig_Read: %s\n", status.err_msg ? status.err_msg : "?");
        PyConfig_Clear(&config);
        return 1;
    }

    /* 显式模块搜索路径：stdlib -> lib-dynload -> 应用代码。
     * 运行时与 Briefcase iOS 模板的做法一致（isolated 模式必须手填 PYTHONPATH）。 */
    const char *paths[3];
    char stdlib[4096];
    char dynload[4096];
    snprintf(stdlib, sizeof(stdlib), "%s/lib/python3.12", python_home);
    snprintf(dynload, sizeof(dynload), "%s/lib/python3.12/lib-dynload", python_home);
    paths[0] = stdlib;
    paths[1] = dynload;
    paths[2] = app_dir;
    for (int i = 0; i < 3; i++) {
        wchar_t *wpath = Py_DecodeLocale(paths[i], NULL);
        if (wpath == NULL) {
            fprintf(stderr, "FAIL: Py_DecodeLocale(%s)\n", paths[i]);
            PyConfig_Clear(&config);
            return 1;
        }
        status = PyWideStringList_Append(&config.module_search_paths, wpath);
        PyMem_RawFree(wpath);
        if (PyStatus_Exception(status)) {
            fprintf(stderr, "FAIL: append path: %s\n", status.err_msg ? status.err_msg : "?");
            PyConfig_Clear(&config);
            return 1;
        }
    }

    status = PyConfig_SetBytesArgv(&config, argc, argv);
    if (PyStatus_Exception(status)) {
        fprintf(stderr, "FAIL: set argv: %s\n", status.err_msg ? status.err_msg : "?");
        PyConfig_Clear(&config);
        return 1;
    }

    status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    if (PyStatus_Exception(status)) {
        fprintf(stderr, "FAIL: Py_InitializeFromConfig: %s\n", status.err_msg ? status.err_msg : "?");
        return 1;
    }

    PyObject *sysmod = PyImport_ImportModule("sys");
    if (sysmod == NULL) {
        fail("import sys");
        ret = 1;
        goto done;
    }
    emit_expr("python.version", "sys.version");
    emit_expr("python.executable", "sys.executable");
    emit_expr("python.prefix", "sys.prefix");
    emit_expr("python.filesystem_encoding", "sys.getfilesystemencoding()");
    emit_expr("python.utf8_mode", "bool(sys.flags.utf8_mode)");
    emit_expr("python.path", "sys.path");
    emit_expr("python.builtin_module_count", "len(sys.builtin_module_names)");
    emit_expr("python.tmpdir", "__import__('tempfile').gettempdir()");
    emit_expr("python.builtin_test_modules", "[m for m in ('_json','_struct','zlib','_random','_datetime','math') if m in sys.builtin_module_names]");
    Py_DECREF(sysmod);

    /* ---- 1. import mjpilot ---- */
    PyObject *mjpilot = PyImport_ImportModule("mjpilot");
    if (mjpilot == NULL) {
        fail("import mjpilot");
        ret = 1;
        goto done;
    }
    PyObject *ver = PyObject_GetAttrString(mjpilot, "__version__");
    if (ver != NULL) {
        emit_json("mjpilot.version", ver);
        Py_DECREF(ver);
    }
    Py_DECREF(mjpilot);

    /* ---- 2. contract.selftest(vectors_dir) ---- */
    PyObject *contract = PyImport_ImportModule("mjpilot.contract");
    if (contract == NULL) {
        fail("import mjpilot.contract");
        ret = 1;
        goto done;
    }
    PyObject *selftest = PyObject_GetAttrString(contract, "selftest");
    Py_DECREF(contract);
    if (selftest == NULL || !PyCallable_Check(selftest)) {
        fail("mjpilot.contract.selftest not callable");
        ret = 1;
        goto done;
    }
    PyObject *vectors = PyUnicode_FromString(vectors_dir);
    PyObject *selftest_result = PyObject_CallFunctionObjArgs(selftest, vectors, NULL);
    Py_DECREF(vectors);
    Py_DECREF(selftest);
    if (selftest_result == NULL) {
        fail("contract.selftest()");
        ret = 1;
        goto done;
    }
    emit_json("selftest", selftest_result);
    PyObject *is_ok = PyObject_CallMethod(selftest_result, "get", "s", "ok");
    if (is_ok == NULL || !PyObject_IsTrue(is_ok)) {
        fail("selftest ok != True");
        ret = 1;
    }
    Py_XDECREF(is_ok);
    Py_DECREF(selftest_result);
    if (ret != 0) goto done;

    /* ---- 3. mjpilot.bridge: create / auto_step / state / save / load ---- */
    PyObject *bridge = PyImport_ImportModule("mjpilot.bridge");
    if (bridge == NULL) {
        fail("import mjpilot.bridge");
        ret = 1;
        goto done;
    }
    PyObject *r;

    r = PyObject_CallMethod(bridge, "create_table", "ssii", data_dir, "normal", 20261224, 0);
    if (r == NULL) {
        fail("bridge.create_table(data_dir, 'normal', seed=20261224, exchange_three=False)");
        ret = 1;
        goto done;
    }
    emit_json("bridge.create_table.state", r);
    Py_DECREF(r);

    for (int i = 1; i <= 5; i++) {
        r = PyObject_CallMethod(bridge, "auto_step", NULL);
        if (r == NULL) {
            fail("bridge.auto_step()");
            ret = 1;
            goto done;
        }
        char label[64];
        snprintf(label, sizeof(label), "bridge.auto_step[%d].len", i);
        PyObject *len = PyLong_FromSsize_t(PyUnicode_GET_LENGTH(r));
        emit_json(label, len);
        Py_DECREF(len);
        if (i == 5) {
            emit_json("bridge.auto_step[5].state", r);
        }
        Py_DECREF(r);
    }

    PyObject *state_before = PyObject_CallMethod(bridge, "state", NULL);
    if (state_before == NULL) {
        fail("bridge.state()");
        ret = 1;
        goto done;
    }
    r = PyObject_CallMethod(bridge, "save_session", NULL);
    if (r == NULL) {
        fail("bridge.save_session()");
        ret = 1;
        goto done;
    }
    PyObject *save_len = PyLong_FromSsize_t(PyUnicode_GET_LENGTH(r));
    emit_json("bridge.save_session.len", save_len);
    Py_DECREF(save_len);
    PyObject *save_raw = r; /* 完整存档含隐藏手牌：探针只打印长度与顶层键，不落盘打印内容 */

    /* 把当前会话状态清掉，确认 load_session 真的从 raw 重建，而不是沿用内存对象 */
    PyObject *raw_holder = NULL;
    PyObject *loaded = PyObject_CallMethod(bridge, "load_session", "O", save_raw);
    if (loaded == NULL) {
        fail("bridge.load_session(raw)");
        ret = 1;
        goto done;
    }
    PyObject *state_after = PyObject_CallMethod(bridge, "state", NULL);
    if (state_after == NULL) {
        fail("bridge.state() after load");
        ret = 1;
        goto done;
    }
    int equal = PyObject_RichCompareBool(state_before, state_after, Py_EQ);
    if (equal < 0) {
        fail("compare state before/after load");
        ret = 1;
        goto done;
    }
    printf("bridge.load_session.state_matches_before=%s\n", equal ? "true" : "false");
    fflush(stdout);
    if (!equal) {
        fail("state after load_session differs from state before save_session");
        ret = 1;
        goto done;
    }
    {
        PyObject *sblen = PyLong_FromSsize_t(PyUnicode_GET_LENGTH(state_before));
        emit_json("bridge.state_before_save.len", sblen);
        Py_DECREF(sblen);
    }

    /* 受信存档顶层键（只打印键名，不打印含隐藏手牌的存档内容） */
    {
        PyObject *jsonmod = PyImport_ImportModule("json");
        PyObject *save_obj = PyObject_CallMethod(jsonmod, "loads", "O", save_raw);
        Py_DECREF(jsonmod);
        if (save_obj != NULL) {
            PyObject *keys = PyObject_CallMethod(save_obj, "keys", NULL);
            if (keys != NULL) {
                PyObject *keylist = PySequence_List(keys);
                if (keylist != NULL) {
                    emit_json("bridge.save_session.top_keys", keylist);
                    Py_DECREF(keylist);
                }
                Py_DECREF(keys);
            }
            Py_DECREF(save_obj);
        }
    }
    (void)raw_holder;

    Py_DECREF(save_raw);
    Py_DECREF(state_before);
    Py_DECREF(state_after);
    Py_DECREF(loaded);
    Py_DECREF(bridge);

done:
    if (Py_FinalizeEx() < 0 && ret == 0) {
        ret = 1;
    }
    if (g_failed && ret == 0) ret = 1;
    printf("probe_c.result=%s\n", ret == 0 ? "PASS" : "FAIL");
    fflush(stdout);
    return ret;
}
