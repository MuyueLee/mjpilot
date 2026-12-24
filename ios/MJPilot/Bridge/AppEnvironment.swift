//
//  AppEnvironment.swift — 运行目录、沙盒路径与嵌入配置。
//
//  iOS：使用 App 沙盒 Application Support/MJPilot；Python 资源在 <App.app>/python 与 <App.app>/app。
//  macOS 主机预览/测试：通过 MJPILOT_PYTHON_HOME、MJPILOT_APP_DIR、MJPILOT_DATA_DIR 等环境变量注入，
//  与 iOS 共用同一份 SwiftUI 视图与 bridge 代码。
//
import Foundation

enum AppEnvironment {
    static let previewFlag = "MJPILOT_PREVIEW"
    static let dataDirKey = "MJPILOT_DATA_DIR"
    static let pythonHomeKey = "MJPILOT_PYTHON_HOME"
    static let appDirKey = "MJPILOT_APP_DIR"
    static let tmpDirKey = "MJPILOT_TMP_DIR"
    static let resourceRootKey = "MJPILOT_RESOURCE_ROOT"

    static var environment: [String: String] { ProcessInfo.processInfo.environment }

    static var isHostPreview: Bool {
        environment[previewFlag] == "1" || environment[pythonHomeKey] != nil
    }

    /// 用户可见的沙盒根目录（同时作为 mjpilot bridge 的 data_dir，存放 ai_profiles.json）。
    static func supportDirectory() -> URL {
        let fm = FileManager.default
        if let override = environment[dataDirKey], !override.isEmpty {
            return URL(fileURLWithPath: override, isDirectory: true)
        }
        let base = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true)
        return base.appendingPathComponent("MJPilot", isDirectory: true)
    }

    /// 把 sandbox 根目录准备好。返回是否成功。
    @discardableResult
    static func ensureDirectory(_ url: URL) -> Bool {
        do {
            try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
            return true
        } catch {
            return false
        }
    }

    /// 资源根目录：iOS 为 App bundle；macOS 预览由 MJPILOT_RESOURCE_ROOT 指定（内含 Tiles/ 与 app/）。
    static func resourceRoot() -> URL? {
        if let override = environment[resourceRootKey], !override.isEmpty {
            return URL(fileURLWithPath: override, isDirectory: true)
        }
        return Bundle.main.resourceURL
    }

    static func tilesDirectory() -> URL? {
        guard let root = resourceRoot() else { return nil }
        let direct = root.appendingPathComponent("Tiles", isDirectory: true)
        if FileManager.default.fileExists(atPath: direct.path) { return direct }
        let nested = root.appendingPathComponent("Resources/Tiles", isDirectory: true)
        if FileManager.default.fileExists(atPath: nested.path) { return nested }
        return nil
    }

    static func bridgeConfig() -> MjpilotRuntime.Config? {
        let env = environment
        if let home = env[pythonHomeKey], !home.isEmpty,
           let appDir = env[appDirKey], !appDir.isEmpty {
            let exe = URL(fileURLWithPath: CommandLine.arguments[0]).standardizedFileURL.path
            let tmp = env[tmpDirKey].flatMap { $0.isEmpty ? nil : $0 } ?? NSTemporaryDirectory()
            return MjpilotRuntime.Config(
                pythonHome: home,
                appDir: appDir,
                executable: exe,
                tempDir: tmp,
                locale: "zh_CN.UTF-8"
            )
        }
        return .forIOSBundle(.main,
                             tempDir: URL(fileURLWithPath: NSTemporaryDirectory(), isDirectory: true),
                             locale: "zh_CN.UTF-8")
    }

    /// 调试/证据文件目录（与受信存档分开，绝不写入隐藏手牌）。
    static func evidenceDirectory(supportDir: URL) -> URL {
        supportDir.appendingPathComponent("evidence", isDirectory: true)
    }
}
