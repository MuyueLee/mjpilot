#!/usr/bin/env ruby
# 生成 ios/MJPilot.xcodeproj（供在已接受 Xcode 许可的 Mac 上 xcodebuild / Xcode 打开构建）。
#
# 工程由 Ruby xcodeproj gem 生成；生成后的 .xcodeproj 已随交接包提供，无需重复运行本脚本（除非改了源文件清单）。
#
# 依赖：gem install --user-install xcodeproj -v 1.25.1
# 用法：ruby ios/scripts/gen_xcodeproj.rb
# 团队：默认写入 89AFM7927F（本机 Personal Team）；可用 MJPILOT_DEVELOPMENT_TEAM=<TEAM_ID> 覆盖，或生成后在 Xcode Signing 改。

require 'xcodeproj'
require 'fileutils'

ROOT = File.expand_path('..', __dir__)
PROJECT_PATH = File.join(ROOT, 'MJPilot.xcodeproj')
TEAM_ID = ENV.fetch('MJPILOT_DEVELOPMENT_TEAM', '89AFM7927F')
SOURCES_ROOT = File.join(ROOT, 'MJPilot')

FileUtils.rm_rf(PROJECT_PATH)
project = Xcodeproj::Project.new(PROJECT_PATH)
project.root_object.attributes['LastSwiftUpdateCheck'] = '2730'
project.root_object.attributes['LastUpgradeCheck'] = '2730'

target = project.new_target(:application, 'MJPilot', :ios, '16.0')
target.product_reference.name = 'MJPilot.app'

# xcodeproj 的 new_target 会默认加一个指向旧 SDK 的 Foundation.framework 引用；
# Swift 自动链接 Foundation，这里移除它，只保留 Python.xcframework（系统框架由 Swift/SDK 自动链接）。
target.frameworks_build_phase.files.dup.each do |bf|
  if bf.file_ref && bf.file_ref.path.to_s.end_with?('Foundation.framework')
    ref = bf.file_ref
    target.frameworks_build_phase.remove_build_file(bf)
    ref.remove_from_project
  end
end

# ---- 源码（全部 App Swift 源 + C 嵌入层） ----
app_group = project.main_group.new_group('MJPilot', 'MJPilot')
source_refs = []
Dir.glob(File.join(SOURCES_ROOT, '**', '*.swift')).sort.each do |abs|
  rel = abs.sub("#{SOURCES_ROOT}/", '')
  source_refs << app_group.new_file(rel)
end
source_refs << app_group.new_file('Native/mjpilot_embed.c')
target.add_file_references(source_refs)

# ---- 资源：仅 Assets.xcassets；Python runtime / mjpilot / vectors / Tiles 由构建脚本安装 ----
resources_group = app_group.new_group('Resources', 'Resources')
assets_ref = resources_group.new_reference('Assets.xcassets')
assets_ref.last_known_file_type = 'folder.assetcatalog'
target.resources_build_phase.add_file_reference(assets_ref)

# ---- Python.xcframework：链接 + Embed & Sign（Xcode 根据 SDK 自动选设备/模拟器 slice） ----
build_group = project.main_group.new_group('Build', 'Build')
xcfw = build_group.new_reference('Python.xcframework')
xcfw.last_known_file_type = 'wrapper.xcframework'
target.frameworks_build_phase.add_file_reference(xcfw)

embed = target.new_copy_files_build_phase('Embed Frameworks')
embed.dst_subfolder_spec = '10' # Frameworks
embed.dst_path = ''
embed_file = embed.add_file_reference(xcfw)
embed_file.settings = { 'ATTRIBUTES' => ['CodeSignOnCopy', 'RemoveHeadersOnCopy'] }

# ---- 末阶段脚本：stdlib / 扩展框架 / mjpilot / vectors / Tiles（在 Embed Frameworks 之后） ----
script_dir = File.join(ROOT, 'scripts')
scripts_group = project.main_group.new_group('scripts', 'scripts')
[['xcode_process_python.sh', 'xcode_process_python.sh'],
 ['build_ios_app.sh', 'build_ios_app.sh'],
 ['build_host_preview.sh', 'build_host_preview.sh'],
 ['verify_ios_app.py', 'verify_ios_app.py']].each do |name, path|
  scripts_group.new_reference(path) if File.exist?(File.join(script_dir, name))
end

phase = target.new_shell_script_build_phase('Process Python runtime')
phase.shell_path = '/bin/bash'
phase.shell_script = "\"${SRCROOT}/scripts/xcode_process_python.sh\"\n"
phase.always_out_of_date = '1'
phase.show_env_vars_in_log = '0'

# ---- 构建设置 ----
COMMON = {
  'IPHONEOS_DEPLOYMENT_TARGET' => '16.0',
  'SDKROOT' => 'iphoneos',
  'SWIFT_VERSION' => '5.0',
  'TARGETED_DEVICE_FAMILY' => '1',
  'SUPPORTS_MACCATALYST' => 'NO',
  'ENABLE_USER_SCRIPT_SANDBOXING' => 'NO',
  'CLANG_ENABLE_MODULES' => 'YES',
  'CLANG_ENABLE_OBJC_ARC' => 'YES',
  'SWIFT_OBJC_BRIDGING_HEADER' => 'MJPilot/Native/MJPilot-Bridging-Header.h',
  'HEADER_SEARCH_PATHS[sdk=iphoneos*]' => '$(SRCROOT)/Build/Python.xcframework/ios-arm64/Python.framework/Headers',
  'HEADER_SEARCH_PATHS[sdk=iphonesimulator*]' => '$(SRCROOT)/Build/Python.xcframework/ios-arm64_x86_64-simulator/Python.framework/Headers',
  'LD_RUNPATH_SEARCH_PATHS' => ['$(inherited)', '@executable_path/Frameworks'],
  'PRODUCT_BUNDLE_IDENTIFIER' => 'com.mjpilot.ios',
  'PRODUCT_NAME' => 'MJPilot',
  'PRODUCT_MODULE_NAME' => 'MJPilot',
  'INFOPLIST_FILE' => 'MJPilot/Resources/Info.plist',
  'GENERATE_INFOPLIST_FILE' => 'NO',
  'ASSETCATALOG_COMPILER_APPICON_NAME' => 'AppIcon',
  # 没有 AccentColor 颜色集（界面色都由代码控制）；显式置空避免 actool 找不到命名颜色。
  'ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME' => '',
  'MARKETING_VERSION' => '0.7.0',
  'CURRENT_PROJECT_VERSION' => '2',
  'CODE_SIGN_STYLE' => 'Automatic',
  'DEVELOPMENT_TEAM' => TEAM_ID,
  'CODE_SIGN_IDENTITY' => 'Apple Development',
  'ENABLE_BITCODE' => 'NO',
  'CLANG_C_LANGUAGE_STANDARD' => 'gnu11',
  'OTHER_LDFLAGS' => ['$(inherited)'],
  'SWIFT_EMIT_LOC_STRINGS' => 'NO',
}

project.build_configurations.each do |config|
  config.build_settings.merge!(COMMON)
  config.build_settings['SWIFT_OPTIMIZATION_LEVEL'] = config.name == 'Debug' ? '-Onone' : '-O'
  config.build_settings['GCC_OPTIMIZATION_LEVEL'] = config.name == 'Debug' ? '0' : 's'
  config.build_settings['DEBUG_INFORMATION_FORMAT'] = config.name == 'Debug' ? 'dwarf' : 'dwarf-with-dsym'
  config.build_settings['ONLY_ACTIVE_ARCH'] = config.name == 'Debug' ? 'YES' : 'NO'
end
target.build_configurations.each do |config|
  config.build_settings.merge!(COMMON)
  config.build_settings['SWIFT_OPTIMIZATION_LEVEL'] = config.name == 'Debug' ? '-Onone' : '-O'
  config.build_settings['GCC_OPTIMIZATION_LEVEL'] = config.name == 'Debug' ? '0' : 's'
  config.build_settings['DEBUG_INFORMATION_FORMAT'] = config.name == 'Debug' ? 'dwarf' : 'dwarf-with-dsym'
  config.build_settings['ONLY_ACTIVE_ARCH'] = config.name == 'Debug' ? 'YES' : 'NO'
  config.build_settings['SWIFT_ACTIVE_COMPILATION_CONDITIONS'] = config.name == 'Debug' ? 'DEBUG' : ''
end

# ---- UI 测试 target（真实模拟器触摸冒烟：首页→开局→定缺→出牌→响应/过→恢复） ----
ui_target = project.new_target(:ui_test_bundle, 'MJPilotUITests', :ios, '16.0')
ui_group = project.main_group.new_group('MJPilotUITests', 'MJPilotUITests')
ui_refs = []
Dir.glob(File.join(ROOT, 'MJPilotUITests', '*.swift')).sort.each do |abs|
  ui_refs << ui_group.new_file(File.basename(abs))
end
ui_target.add_file_references(ui_refs)
ui_target.add_dependency(target)
ui_target.build_configurations.each do |config|
  config.build_settings.merge!({
    'PRODUCT_BUNDLE_IDENTIFIER' => 'com.mjpilot.ios.uitests',
    'PRODUCT_NAME' => 'MJPilotUITests',
    'PRODUCT_MODULE_NAME' => 'MJPilotUITests',
    'TEST_TARGET_NAME' => 'MJPilot',
    'IPHONEOS_DEPLOYMENT_TARGET' => '16.0',
    'SWIFT_VERSION' => '5.0',
    'TARGETED_DEVICE_FAMILY' => '1',
    'SDKROOT' => 'iphoneos',
    'GENERATE_INFOPLIST_FILE' => 'YES',
    'CODE_SIGN_STYLE' => 'Automatic',
    'DEVELOPMENT_TEAM' => TEAM_ID,
    # 不继承 App target 的 Info.plist / bridging header / 图标设置（项目级 COMMON 里有）。
    'INFOPLIST_FILE' => '',
    'SWIFT_OBJC_BRIDGING_HEADER' => '',
    'ASSETCATALOG_COMPILER_APPICON_NAME' => '',
    'ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME' => '',
    'MARKETING_VERSION' => '1.0',
    'CURRENT_PROJECT_VERSION' => '2',
    'ENABLE_USER_SCRIPT_SANDBOXING' => 'NO',
    'SWIFT_ACTIVE_COMPILATION_CONDITIONS' => config.name == 'Debug' ? 'DEBUG' : '',
  })
end

project.save

# ---- 共享 Scheme ----
scheme = Xcodeproj::XCScheme.new
scheme.add_build_target(target)
scheme.set_launch_target(target)
scheme.add_test_target(ui_target)
scheme.save_as(PROJECT_PATH, 'MJPilot', true)

puts "generated #{PROJECT_PATH}"
puts "build phases: #{target.build_phases.map { |p| p.display_name }.join(' -> ')}"
puts "sources: #{source_refs.size} files"
puts "UI test target: #{ui_target.name} (#{ui_refs.size} test files)"
