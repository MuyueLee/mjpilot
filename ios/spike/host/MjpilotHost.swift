//
//  MjpilotHost.swift — macOS 主机 Gate 探针（Swift → C 嵌入层 → CPython 3.12 → mjpilot）。
//
//  用 Python-Apple-support 的 **macOS** Python.framework 在主机上真实运行与 iOS App
//  完全相同的 Swift GateRunner / MjpilotRuntime / mjpilot_embed.c 代码路径。
//
//  用法：
//    MjpilotHost gate    --home <Python.framework/Versions/3.12> --resources <resources 目录> \
//                        --run-dir <可写运行目录> --artifacts <证据输出目录>
//    MjpilotHost restore --home <...> --resources <...> --run-dir <...> --artifacts <...>
//
//  restore 在全新进程/全新解释器里读取 runDir/trusted-save.json 并恢复，证明存档跨进程可续。
//

import Foundation
import Darwin

@main
struct MjpilotHost {

    static func usage() -> Never {
        let text = """
        usage:
          MjpilotHost gate    --home <python_home> --resources <resources_dir> --run-dir <dir> --artifacts <dir>
          MjpilotHost restore --home <python_home> --resources <resources_dir> --run-dir <dir> --artifacts <dir>
        """
        FileHandle.standardError.write(Data((text + "\n").utf8))
        exit(2)
    }

    static func main() {
        var args = Array(CommandLine.arguments.dropFirst())
        guard let mode = args.first, mode == "gate" || mode == "restore" else { usage() }
        args.removeFirst()
        var options: [String: String] = [:]
        var i = 0
        while i < args.count {
            let key = args[i]
            guard key.hasPrefix("--"), i + 1 < args.count else { usage() }
            options[String(key.dropFirst(2))] = args[i + 1]
            i += 2
        }
        guard let home = options["home"], let resources = options["resources"],
              let runDir = options["run-dir"], let artifacts = options["artifacts"] else {
            usage()
        }

        let fm = FileManager.default
        let exePath = URL(fileURLWithPath: CommandLine.arguments[0]).standardizedFileURL.path
        let dataDir = (runDir as NSString).appendingPathComponent("data")
        let tmpDir = (runDir as NSString).appendingPathComponent("tmp")
        let vectorsDir = (resources as NSString).appendingPathComponent("app/mjpilot/vectors")
        do {
            try fm.createDirectory(atPath: dataDir, withIntermediateDirectories: true)
            try fm.createDirectory(atPath: tmpDir, withIntermediateDirectories: true)
            try fm.createDirectory(atPath: artifacts, withIntermediateDirectories: true)
        } catch {
            FileHandle.standardError.write(Data("无法创建运行目录: \(error)\n".utf8))
            exit(1)
        }

        let config = MjpilotRuntime.Config(
            pythonHome: home,
            appDir: (resources as NSString).appendingPathComponent("app"),
            executable: exePath,
            tempDir: tmpDir,
            locale: "en_US.UTF-8"
        )

        var exitCode: Int32 = 0
        do {
            let runtime = try MjpilotRuntime(config: config)
            let result: [String: Any]
            if mode == "gate" {
                result = try GateRunner.run(runtime: runtime, vectorsDir: vectorsDir,
                                            dataDir: dataDir, tmpDir: tmpDir,
                                            runDir: runDir, artifactsDir: artifacts)
            } else {
                result = try GateRunner.restore(runtime: runtime, runDir: runDir, artifactsDir: artifacts)
            }
            runtime.shutdown()
            if mjpilot_embed_is_initialized() != 0 {
                throw GateError("shutdown 后 mjpilot_embed_is_initialized() 仍非 0")
            }
            let data = try JSONSerialization.data(withJSONObject: result,
                                                  options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
            if let text = String(data: data, encoding: .utf8) {
                print(text)
            }
            print("HOST_\(mode.uppercased())=PASS")
        } catch {
            exitCode = 1
            FileHandle.standardError.write(Data("HOST_\(mode.uppercased())=FAIL\n\(error)\n".utf8))
        }
        fflush(stdout)
        fflush(stderr)
        exit(exitCode)
    }
}
