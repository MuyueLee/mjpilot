//
//  AppMain.swift — mjpilot CPython 嵌入 Gate 的最小 UIKit App（MjpilotGate.app）。
//
//  这个 App 不做任何规则/界面逻辑：启动后在主线程初始化 CPython 3.12，运行与 macOS 主机探针
//  完全相同的 GateRunner（selftest 53 向量 / bridge create→act→auto_step→save→load→结算→下一局 /
//  线程 / 负向用例），把结果写入沙盒 Documents/gate-result.json，并在屏幕上显示 PASS/FAIL。
//
//  它是"去 Xcode 化"的直接 swiftc/clang 构建产物；主工程落地时建议把同样的
//  MjpilotRuntime + GateRunner（或正式业务调用）放进 Xcode target，资源布局照
//  ios/spike/scripts/build_ios_bundle.py 复制即可。本文件未在真机/模拟器上实际运行
//  （本机无 CoreSimulator runtime、无签名身份），只验证了编译、链接与 Mach-O。
//

import UIKit
import Foundation

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {

    var window: UIWindow?
    private var statusLabel: UILabel?

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let window = UIWindow(frame: UIScreen.main.bounds)
        let controller = UIViewController()
        controller.view.backgroundColor = UIColor(red: 0.04, green: 0.22, blue: 0.16, alpha: 1.0)
        let label = UILabel()
        label.translatesAutoresizingMaskIntoConstraints = false
        label.numberOfLines = 0
        label.textAlignment = .center
        label.textColor = .white
        label.font = UIFont.monospacedSystemFont(ofSize: 14, weight: .regular)
        label.text = "mjpilot gate\n启动中…"
        controller.view.addSubview(label)
        NSLayoutConstraint.activate([
            label.leadingAnchor.constraint(equalTo: controller.view.leadingAnchor, constant: 20),
            label.trailingAnchor.constraint(equalTo: controller.view.trailingAnchor, constant: -20),
            label.centerYAnchor.constraint(equalTo: controller.view.centerYAnchor),
        ])
        window.rootViewController = controller
        window.makeKeyAndVisible()
        self.window = window
        self.statusLabel = label

        // 等 UIApplicationMain 进入 run loop 后，在主线程同步跑 Gate。
        DispatchQueue.main.async { [weak self] in
            self?.runGate()
        }
        return true
    }

    private func runGate() {
        let fm = FileManager.default
        let started = Date()
        do {
            let docs = try fm.url(for: .documentDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            let support = try fm.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            let dataDir = support.appendingPathComponent("mjpilot", isDirectory: true)
            let tmpDir = URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)
            let runDir = docs.appendingPathComponent("gate-run", isDirectory: true)

            // 标准 App 资源布局：<App.app>/{python,app,Frameworks,MjpilotGate}。
            let config = MjpilotRuntime.Config.forIOSBundle(tempDir: tmpDir)
            let runtime = try MjpilotRuntime(config: config)
            let summary = try GateRunner.run(
                runtime: runtime,
                vectorsDir: (config.appDir as NSString).appendingPathComponent("mjpilot/vectors"),
                dataDir: dataDir.path,
                tmpDir: tmpDir.path,
                runDir: runDir.path,
                artifactsDir: docs.path
            )
            runtime.shutdown()

            let elapsed = Date().timeIntervalSince(started)
            let ok = (summary["ok"] as? Bool) == true
            let st = (summary["selftest_explicit"] as? [String: Any])
                ?? (summary["selftest_default"] as? [String: Any]) ?? [:]
            let passed = (st["passed"] as? Int) ?? 0
            let py = ((summary["runtime"] as? [String: Any])?["python_version"] as? String) ?? "?"
            let text = "mjpilot gate: \(ok ? "PASS" : "FAIL")\nCPython \(py) · mjpilot 0.7.0\n"
                + "selftest \(passed)/\(GateRunner.expectedVectors)\n"
                + String(format: "%.2fs\n", elapsed)
                + "结果: Documents/gate-result.json"
            statusLabel?.text = text
            NSLog("MJPILOT_GATE %@", text.replacingOccurrences(of: "\n", with: " | "))
        } catch {
            let message = "\(error)"
            NSLog("MJPILOT_GATE FAIL: %@", message.replacingOccurrences(of: "\n", with: " | "))
            statusLabel?.text = "mjpilot gate: FAIL\n\(error)"
            if let docs = try? fm.url(for: .documentDirectory, in: .userDomainMask,
                                      appropriateFor: nil, create: true) {
                try? (message + "\n").write(to: docs.appendingPathComponent("gate-error.txt"),
                                            atomically: true, encoding: .utf8)
            }
        }
    }
}
