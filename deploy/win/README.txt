mjpilot 客户端（Windows cmd / PowerShell）
==========================================

要求
  Windows 10/11，Python 3.10+
  安装 Python 时勾选 "Add python.exe to PATH"
  https://www.python.org/downloads/windows/

两种用法
--------
A. 免安装（推荐先试这个）
   把压缩包解压到任意目录，在 cmd 里：
       mjpilot.bat --diag solo
       mjpilot.bat solo
       mjpilot.bat join --host 192.168.110.129 --port 9700 --nick 老李

   PowerShell 里也可以：
       .\mjpilot.bat solo
       .\mjpilot-run.ps1 solo          # 若被策略拦住，见下面「常见问题」

B. 安装到系统
   双击 win\install.bat
   或 PowerShell: powershell -ExecutionPolicy Bypass -File win\install.bat

   装到 %LOCALAPPDATA%\mjpilot，把 bin 目录加进用户 PATH，
   在桌面与开始菜单建「mjpilot 四川麻将」快捷方式，并跑一次 --help 自检。
   装完请**新开一个终端**，然后任意目录直接：
       mjpilot solo

键盘
  1-14 出牌 · p 碰 · k 杠 · h 胡 · 空格 过 · t/g/w 定缺条筒万

常见问题
--------
1) 提示「无法加载文件 mjpilot.ps1，因为在此系统上禁止运行脚本」
   Windows 默认禁止运行 .ps1。任选其一：
     - 改用 mjpilot.bat（推荐，不受该策略限制）
     - 临时放开：powershell -ExecutionPolicy Bypass -File .\mjpilot-run.ps1 solo
     - 永久放开（当前用户）：Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

2) 输入 .\mjpilot 提示找不到
   PowerShell 会优先匹配 .ps1。请显式写 .\mjpilot.bat。

3) 中文显示成问号或乱码
   mjpilot.bat 会自动 chcp 65001；若你手工 python -m mjpilot 运行，
   先执行 chcp 65001，或设 set PYTHONUTF8=1。

4) 提示找不到 Python
   重装 Python 并勾选 Add to PATH；或用 py -3 验证：py -3 -V

5) 牌面换行、错位
   控制台太窄。调大到 120x30 以上，或加 --compact：
       mjpilot.bat --compact solo

6) 想看终端能力
       mjpilot.bat --diag solo
   输出形如：平台 win32 · 120x30 · UTF-8 on · VT on · TTY on
