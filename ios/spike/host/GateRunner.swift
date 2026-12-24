//
//  GateRunner.swift
//  mjpilot CPython 嵌入 Gate 的公共 Swift 流程：macOS 主机探针（MjpilotHost）与 iOS App
//  （AppMain.swift / MjpilotGate）执行的是同一份代码、同一组种子与断言。
//
//  流程（全部通过 Swift → C 嵌入层 → CPython 3.12 → mjpilot）：
//    1. info / version：确认 mjpilot 0.7.0 与 CPython 3.12.x 真正跑起来
//    2. contract.selftest(vectors)：53 条契约向量 + bridge_smoke（显式路径 + 包内默认路径）
//    3. bridge.create_table(seed=20261224) → 人类动作 act("miss", suit=最少的一门)
//    4. auto_step × 5 → state / save_session
//    5. load_session(raw) → state 与 save 前逐字节 + 语义一致
//    6. 继续 auto_step 到结算 → next_round → 第 2 局
//    7. 后台线程并发 auto_step + 主线程 state()：验证 GIL/线程模型不挂死
//    8. 负向用例：非法 act（类型化 / 通用分发）、未知方法、坏存档、坏 vectors 目录
//
//  仅使用 Foundation（macOS 10.15+ / iOS 13+），不依赖 UIKit/AppKit。
//

import Foundation

public struct GateError: Error, LocalizedError, CustomStringConvertible {
    public let message: String
    public init(_ message: String) { self.message = message }
    public var errorDescription: String? { message }
    public var description: String { message }
}

/// 后台线程结果收集器（NSLock 保护）。
final class GateCollector: @unchecked Sendable {
    private let lock = NSLock()
    private var phases: [String] = []
    private var failures: [String] = []

    func record(phase: String?, failure: String?) {
        lock.lock()
        if let phase = phase { phases.append(phase) }
        if let failure = failure { failures.append(failure) }
        lock.unlock()
    }

    func snapshot() -> (phases: [String], failures: [String]) {
        lock.lock()
        defer { lock.unlock() }
        return (phases, failures)
    }
}

public enum GateRunner {

    public static let expectedVectors = 53
    public static let gateSeed = 20261224

    // MARK: - 小工具

    static func object(_ json: String, _ what: String) throws -> [String: Any] {
        guard let data = json.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw GateError("\(what): 返回的不是 JSON 对象: \(json.prefix(200))")
        }
        return obj
    }

    static func require(_ condition: Bool, _ message: String) throws {
        if !condition { throw GateError(message) }
    }

    static func writeText(_ text: String, to path: String) throws {
        try text.write(toFile: path, atomically: true, encoding: .utf8)
    }

    static func writeJSON(_ object: Any, to path: String) throws {
        let data = try JSONSerialization.data(withJSONObject: object,
                                              options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
        try data.write(to: URL(fileURLWithPath: path), options: .atomic)
    }

    /// 状态摘要（证据里只放可见字段；不落盘 save_session / 隐藏手牌）。
    static func brief(_ state: [String: Any]) -> [String: Any] {
        var out: [String: Any] = [:]
        for key in ["ok", "round", "phase", "dealer", "turn", "wall_left", "over", "settled", "ai_only", "last_discard"] {
            if let v = state[key] { out[key] = v }
        }
        out["actions"] = state["actions"] ?? []
        out["hand_count"] = (state["hand"] as? [Any])?.count ?? 0
        out["totals"] = state["totals"] ?? []
        if let me = state["me"] as? [String: Any] {
            out["me_missing"] = me["missing"] ?? NSNull()
            out["me_suit_counts"] = me["suit_counts"] ?? []
        }
        if let settle = state["settle"] {
            out["settle_present"] = !(settle is NSNull)
        }
        return out
    }

    // MARK: - Gate 主流程

    /// 运行完整 Gate；runtime 必须已初始化。返回结果摘要并写入 artifactsDir/gate-result.json。
    /// - Parameters:
    ///   - vectorsDir: 显式 vectors 目录（iOS/主机均为 `<app>/mjpilot/vectors`）；nil 时仅测默认路径。
    ///   - dataDir: 可写数据目录（Application Support 下的 mjpilot 子目录）；会写 ai_profiles.json。
    ///   - tmpDir: 可写临时目录（NSTemporaryDirectory / 主机 run/tmp）。
    ///   - runDir: 运行期私有目录；写 trusted-save.json 供跨进程恢复测试（含隐藏手牌，不提交）。
    ///   - artifactsDir: 证据/结果输出目录。
    public static func run(runtime: MjpilotRuntime,
                           vectorsDir: String?,
                           dataDir: String,
                           tmpDir: String,
                           runDir: String,
                           artifactsDir: String) throws -> [String: Any] {
        let fm = FileManager.default
        for dir in [dataDir, tmpDir, runDir, artifactsDir] {
            try fm.createDirectory(atPath: dir, withIntermediateDirectories: true)
        }
        let startedAt = ISO8601DateFormatter().string(from: Date())
        var summary: [String: Any] = [
            "gate": "mjpilot-ios-cpython-embed",
            "started_at": startedAt,
            "expected_vectors": expectedVectors,
            "seed": gateSeed,
            "data_dir": dataDir,
            "tmp_dir": tmpDir,
        ]

        // ---------- 1. info / version ----------
        guard let info = try runtime.call("info") as? [String: Any] else {
            throw GateError("info 未返回对象")
        }
        let version = try runtime.version()
        try require(version == "0.7.0", "mjpilot version 应为 0.7.0，实际 \(version)")
        try require((info["mjpilot_version"] as? String) == "0.7.0", "info.mjpilot_version 不是 0.7.0")
        let pyVersion = (info["python_version"] as? String) ?? ""
        try require(pyVersion.hasPrefix("3.12."), "CPython 版本应为 3.12.x，实际 \(pyVersion)")
        try require((info["utf8_mode"] as? Bool) == true, "UTF-8 mode 未开启")
        try require((info["filesystem_encoding"] as? String)?.lowercased() == "utf-8", "文件系统编码不是 utf-8")
        summary["runtime"] = info
        summary["mjpilot_version"] = version

        // ---------- 2. selftest（显式 vectors 路径 + 包内默认路径） ----------
        var selftestExplicit: [String: Any]? = nil
        if let vectorsDir = vectorsDir {
            selftestExplicit = try runtime.selftest(vectorsDir: vectorsDir)
            try verifySelftest(selftestExplicit!, label: "selftest(explicit)")
            summary["selftest_explicit"] = selftestExplicit
        }
        let selftestDefault = try runtime.selftest(vectorsDir: nil)
        try verifySelftest(selftestDefault, label: "selftest(default)")
        summary["selftest_default"] = selftestDefault

        // ---------- 3. bridge.create_table → act("miss") ----------
        let state0 = try runtime.createTable(dataDir: dataDir, level: "normal",
                                             seed: gateSeed, exchangeThree: false)
        try require((state0["ok"] as? Bool) == true, "create_table ok != true")
        try require((state0["contract_version"] as? String) == "mobile-view/v1", "contract_version 不是 mobile-view/v1")
        try require((state0["core_version"] as? String) == "0.7.0", "core_version 不是 0.7.0")
        try require((state0["round"] as? Int) == 1, "create_table 后 round 应为 1")
        try require((state0["phase"] as? String) == "miss", "create_table 后 phase 应为 miss")
        try require((state0["actions"] as? [String]) == ["miss"], "create_table 后 actions 应为 [miss]")
        try require(((state0["hand"] as? [Any])?.count ?? 0) == 14, "开局手牌应为 14 张")
        try writeJSON(state0, to: "\(artifactsDir)/state-01-create.json")

        guard let me = state0["me"] as? [String: Any],
              let suitCounts = me["suit_counts"] as? [Int], suitCounts.count == 3 else {
            throw GateError("create_table 状态缺少 me.suit_counts")
        }
        let missSuit = suitCounts.enumerated().min { $0.element < $1.element }?.offset ?? 0
        let state1 = try runtime.act(kind: "miss", suit: missSuit)
        try require((state1["ok"] as? Bool) == true, "act(miss) ok != true")
        try require((state1["phase"] as? String) == "play", "act(miss) 后 phase 应为 play，实际 \(state1["phase"] ?? "nil")")
        try require((state1["actions"] as? [String])?.contains("discard") == true, "act(miss) 后 actions 应含 discard")
        try writeJSON(state1, to: "\(artifactsDir)/state-02-after-miss.json")
        summary["bridge"] = [
            "create": brief(state0),
            "miss_suit": missSuit,
            "after_miss": brief(state1),
        ]

        // ---------- 4. auto_step × 5 → state / save_session ----------
        var stepBriefs: [[String: Any]] = []
        var lastStep: [String: Any] = state1
        for i in 1...5 {
            lastStep = try runtime.autoStep()
            try require((lastStep["ok"] as? Bool) == true, "auto_step[\(i)] ok != true")
            try require((lastStep["contract_version"] as? String) == "mobile-view/v1", "auto_step[\(i)] 契约版本缺失")
            var b = brief(lastStep)
            b["step"] = i
            stepBriefs.append(b)
        }
        try require((lastStep["over"] as? Bool) == false, "5 步 auto_step 后不应已结束")
        try writeJSON(lastStep, to: "\(artifactsDir)/state-03-after-5-auto-steps.json")

        let stateBefore = try runtime.stateJSON()
        let stateBeforeObj = try object(stateBefore, "state(before save)")
        try require(NSDictionary(dictionary: stateBeforeObj).isEqual(NSDictionary(dictionary: lastStep)),
                    "state() 与最后一次 auto_step 的状态不一致")

        let saveRaw = try runtime.saveSession()
        try require(saveRaw.count > 10000, "save_session 长度异常: \(saveRaw.count)")
        let saveObj = try object(saveRaw, "save_session")
        let saveKeys = saveObj.keys.sorted()
        for requiredKey in ["session_version", "game", "agents", "pool", "profiles", "totals", "round_no", "data_dir"] {
            try require(saveKeys.contains(requiredKey), "save_session 缺少顶层键 \(requiredKey)")
        }
        try require((saveObj["session_version"] as? Int) == 1, "save_session.session_version != 1")
        try require((saveObj["data_dir"] as? String) == dataDir, "save_session.data_dir 与传入 dataDir 不一致")
        // 受信存档（含隐藏手牌）只写 runDir，不进证据目录。
        try writeText(saveRaw, to: "\(runDir)/trusted-save.json")
        try writeText(stateBefore, to: "\(runDir)/state-before-save.json")
        summary["bridge"] = [
            "create": brief(state0),
            "miss_suit": missSuit,
            "after_miss": brief(state1),
            "auto_steps_before_save": 5,
            "steps_before_save": stepBriefs,
            "state_before_save": brief(stateBeforeObj),
            "save_session_length": saveRaw.count,
            "save_session_top_keys": saveKeys,
            "trusted_save_written_to_run_dir_only": true,
        ]

        // ---------- 5. load_session(raw) → state 必须一致 ----------
        let loaded = try runtime.loadSession(raw: saveRaw)
        try require((loaded["ok"] as? Bool) == true, "load_session ok != true")
        let stateAfter = try runtime.stateJSON()
        let stateAfterObj = try object(stateAfter, "state(after load)")
        let stringEqual = (stateBefore == stateAfter)
        let semanticEqual = NSDictionary(dictionary: stateBeforeObj).isEqual(NSDictionary(dictionary: stateAfterObj))
        try require(stringEqual, "load_session 后 state 字符串与 save 前不一致")
        try require(semanticEqual, "load_session 后 state 语义与 save 前不一致")
        try require((stateAfterObj["contract_version"] as? String) == "mobile-view/v1", "load_session 后契约版本缺失")
        try writeJSON(stateAfterObj, to: "\(artifactsDir)/state-04-after-load-session.json")
        if var bridge = summary["bridge"] as? [String: Any] {
            bridge["load_session_state_string_equal"] = stringEqual
            bridge["load_session_state_semantic_equal"] = semanticEqual
            summary["bridge"] = bridge
        }

        // ---------- 6. auto_step 到结算 → next_round ----------
        var stepsToSettle = 0
        var settledState: [String: Any] = stateAfterObj
        for i in 1...80 {
            settledState = try runtime.autoStep()
            stepsToSettle = i
            try require((settledState["ok"] as? Bool) == true, "auto_step[\(i)] ok != true")
            if (settledState["over"] as? Bool) == true { break }
        }
        try require((settledState["over"] as? Bool) == true, "auto_step 80 次后仍未结束")
        try require((settledState["settled"] as? Bool) == true, "over=true 但 settled != true")
        try require((settledState["round"] as? Int) == 1, "结算后 round 应为 1")
        try require((settledState["contract_version"] as? String) == "mobile-view/v1", "结算状态契约版本缺失")
        try writeJSON(settledState, to: "\(artifactsDir)/state-05-settled.json")

        let round2 = try runtime.nextRound()
        try require((round2["ok"] as? Bool) == true, "next_round ok != true")
        try require((round2["round"] as? Int) == 2, "next_round 后 round 应为 2，实际 \(round2["round"] ?? "nil")")
        try require((round2["settled"] as? Bool) == false, "next_round 后 settled 应为 false")
        try require((round2["over"] as? Bool) == false, "next_round 后 over 应为 false")
        try require(((round2["actions"] as? [String])?.isEmpty ?? true) == false, "next_round 后 actions 不应为空")
        try writeJSON(round2, to: "\(artifactsDir)/state-06-round-2.json")
        if var bridge = summary["bridge"] as? [String: Any] {
            bridge["auto_steps_to_settle"] = stepsToSettle
            bridge["settled"] = brief(settledState)
            bridge["settle_summary"] = settledState["settle"] ?? NSNull()
            bridge["next_round"] = brief(round2)
            summary["bridge"] = bridge
        }

        // ---------- 7. 线程/GIL：后台 8 次 auto_step + 主线程 8 次 state() ----------
        let collector = GateCollector()
        let group = DispatchGroup()
        for _ in 0..<8 {
            group.enter()
            DispatchQueue.global(qos: .userInitiated).async {
                var phase: String? = nil
                var failure: String? = nil
                do {
                    let st = try runtime.autoStep()
                    phase = (st["phase"] as? String) ?? "?"
                } catch {
                    failure = "\(error)"
                }
                collector.record(phase: phase, failure: failure)
                group.leave()
            }
        }
        // 主线程（init 的 owner 线程）同时调用 state()：与后台线程争用 GIL，验证不会死锁。
        var mainThreadStateCalls = 0
        for _ in 0..<8 {
            let st = try runtime.state()
            try require((st["contract_version"] as? String) == "mobile-view/v1", "并发期间 state() 异常")
            mainThreadStateCalls += 1
        }
        let waitResult = group.wait(timeout: .now() + 30)
        let collected = collector.snapshot()
        try require(waitResult == .success, "后台 auto_step 30 秒内未完成（疑似 GIL 死锁）")
        try require(collected.failures.isEmpty, "后台 auto_step 失败: \(collected.failures.joined(separator: "; "))")
        try require(collected.phases.count == 8, "后台 auto_step 完成次数不是 8")
        let afterThreads = try runtime.state()
        try require((afterThreads["contract_version"] as? String) == "mobile-view/v1", "并发后 state() 契约版本缺失")
        summary["threading"] = [
            "background_auto_step_calls": collected.phases.count,
            "background_phases": collected.phases,
            "main_thread_state_calls": mainThreadStateCalls,
            "gil_wait_seconds": 30,
            "ok": true,
            "state_after_threads": brief(afterThreads),
        ]

        // ---------- 8. 负向用例 ----------
        var neg: [String: Any] = [:]
        do {
            _ = try runtime.act(kind: "bogus_action")
            throw GateError("非法 act 应抛错，但成功了")
        } catch let e as MjpilotRuntime.RuntimeError {
            let text = "\(e)"
            try require(text.contains("ValueError"), "非法 act 错误不是 ValueError: \(text.prefix(120))")
            neg["typed_act_bogus_error"] = String(text.prefix(400))
        }
        do {
            _ = try runtime.call("act", args: ["kind": "bogus_action"])
            throw GateError("通用分发非法 act 应抛错，但成功了")
        } catch let e as MjpilotRuntime.RuntimeError {
            let text = "\(e)"
            try require(text.contains("ValueError"), "通用分发非法 act 错误不是 ValueError: \(text.prefix(120))")
            neg["dispatch_act_bogus_error"] = String(text.prefix(400))
        }
        do {
            _ = try runtime.call("no_such_method")
            throw GateError("未知方法应抛错，但成功了")
        } catch let e as MjpilotRuntime.RuntimeError {
            let text = "\(e)"
            try require(text.contains("未知方法"), "未知方法错误信息不符: \(text.prefix(120))")
            neg["dispatch_unknown_method_error"] = String(text.prefix(300))
        }
        do {
            _ = try runtime.call("load_session", args: ["raw": "{not valid json"])
            throw GateError("坏存档应抛错，但成功了")
        } catch let e as MjpilotRuntime.RuntimeError {
            let text = "\(e)"
            try require(text.contains("JSONDecodeError") || text.contains("ValueError"), "坏存档错误类型不符: \(text.prefix(120))")
            neg["bad_save_error"] = String(text.prefix(300))
        }
        let afterErrors = try runtime.state()
        try require((afterErrors["contract_version"] as? String) == "mobile-view/v1", "负向用例后 state() 不可用")
        neg["state_still_ok_after_errors"] = true
        let badVectors = try runtime.selftest(vectorsDir: "/nonexistent/mjpilot-vectors-\(UUID().uuidString)")
        try require((badVectors["ok"] as? Bool) == false, "坏 vectors 目录应返回 ok=false")
        try require((badVectors["passed"] as? Int) == 0, "坏 vectors 目录 passed 应为 0")
        neg["bad_vectors_selftest_ok"] = badVectors["ok"] ?? NSNull()
        neg["bad_vectors_selftest_error"] = badVectors["error"] ?? NSNull()
        summary["negative_tests"] = neg

        summary["ok"] = true
        summary["finished_at"] = ISO8601DateFormatter().string(from: Date())
        try writeJSON(summary, to: "\(artifactsDir)/gate-result.json")
        return summary
    }

    static func verifySelftest(_ result: [String: Any], label: String) throws {
        try require((result["ok"] as? Bool) == true, "\(label): ok != true → \(result)")
        try require((result["passed"] as? Int) == expectedVectors, "\(label): passed 应为 \(expectedVectors)，实际 \(result["passed"] ?? "nil")")
        try require((result["failed"] as? Int) == 0, "\(label): failed 应为 0")
        try require((result["failures"] as? [Any])?.isEmpty == true, "\(label): failures 非空")
        guard let bridge = result["bridge"] as? [String: Any] else {
            throw GateError("\(label): 缺少 bridge smoke 结果")
        }
        try require((bridge["ok"] as? Bool) == true, "\(label): bridge_smoke ok != true")
    }

    // MARK: - 跨进程恢复（仅主机探针；iOS App 内由 in-process save/load 覆盖）

    /// 在全新进程（全新解释器）里从 runDir/trusted-save.json 恢复，并与 state-before-save.json 对比。
    public static func restore(runtime: MjpilotRuntime, runDir: String, artifactsDir: String) throws -> [String: Any] {
        let fm = FileManager.default
        try fm.createDirectory(atPath: artifactsDir, withIntermediateDirectories: true)
        let saveRaw = try String(contentsOfFile: "\(runDir)/trusted-save.json", encoding: .utf8)
        let expected = try String(contentsOfFile: "\(runDir)/state-before-save.json", encoding: .utf8)
        let expectedObj = try object(expected, "state-before-save")
        let rawLen = saveRaw.count
        let loaded = try runtime.loadSession(raw: saveRaw)
        try require((loaded["ok"] as? Bool) == true, "restore: load_session ok != true")
        let actual = try runtime.stateJSON()
        let stringEqual = (actual == expected)
        let actualObj = try object(actual, "state-after-restore")
        let semanticEqual = NSDictionary(dictionary: expectedObj).isEqual(NSDictionary(dictionary: actualObj))
        try require(stringEqual, "restore: 跨进程恢复后的 state 字符串与保存前不一致")
        try require(semanticEqual, "restore: 跨进程恢复后的 state 语义与保存前不一致")
        try require((actualObj["contract_version"] as? String) == "mobile-view/v1", "restore: 契约版本缺失")
        // 恢复后还能继续推进：再 auto_step 一步，状态仍合法。
        let advanced = try runtime.autoStep()
        try require((advanced["ok"] as? Bool) == true, "restore: auto_step ok != true")
        try require((advanced["contract_version"] as? String) == "mobile-view/v1", "restore: auto_step 后契约版本缺失")
        let result: [String: Any] = [
            "gate": "mjpilot-ios-cpython-embed/restore",
            "ok": true,
            "fresh_process": true,
            "save_session_length": rawLen,
            "state_string_equal": stringEqual,
            "state_semantic_equal": semanticEqual,
            "restored_state": brief(actualObj),
            "advanced_after_restore": brief(advanced),
            "finished_at": ISO8601DateFormatter().string(from: Date()),
        ]
        try writeJSON(result, to: "\(artifactsDir)/restore-result.json")
        return result
    }
}
