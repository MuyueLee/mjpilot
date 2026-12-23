"""安装包自检：打包清单必须覆盖运行期 import，缺一个文件就地失败。"""
import os, subprocess, sys, tarfile, tempfile, unittest
sys.path.insert(0, '.')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from mjpilot import __version__ as VER          # 版本号单一来源

SERVER_PKG = os.path.join(ROOT, 'dist', f'mjpilot-server-{VER}.tar.gz')
CLIENT_PKG = os.path.join(ROOT, 'dist', f'mjpilot-client-{VER}.tar.gz')


def _have(path):
    return os.path.exists(path)


@unittest.skipUnless(_have(SERVER_PKG), '尚未打包 dist/')
class TestServerPackage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with tarfile.open(SERVER_PKG) as tf:
            tf.extractall(self.tmp)
        self.root = os.path.join(self.tmp, f'mjpilot-server-{VER}')

    def test_cli_module_present(self):
        """serve 入口会 import cli.tty / cli.color，缺了就会 No module named。"""
        for name in ('__init__', 'app', 'tty', 'color'):
            self.assertTrue(os.path.exists(
                os.path.join(self.root, 'mjpilot', 'cli', f'{name}.py')), name)

    def test_serve_runs(self):
        env = dict(os.environ, PYTHONPATH=os.path.join(self.root))
        r = subprocess.run([sys.executable, '-m', 'mjpilot', 'serve', '--help'],
                           capture_output=True, env=env, timeout=40, cwd=self.root)
        self.assertEqual(r.returncode, 0, r.stderr.decode()[-500:])

    def test_no_render_modules(self):
        """服务端包不该带 solo/online/render。"""
        cli = os.path.join(self.root, 'mjpilot', 'cli')
        names = {f for f in os.listdir(cli) if f.endswith('.py')}
        self.assertEqual(names, {'__init__.py', 'app.py', 'tty.py', 'color.py'})

    def test_unit_template_or_mode_variants(self):
        unit = os.path.join(self.root, 'systemd', 'mjpilot.service.in')
        self.assertTrue(os.path.exists(unit))
        text = open(unit, encoding='utf-8').read()
        for key in ('@USER@', '@PREFIX@', '@DATA@', '@PORT@'):
            self.assertIn(key, text)

    def test_install_sh_handles_user_units(self):
        sh = open(os.path.join(self.root, 'install.sh'), encoding='utf-8').read()
        self.assertIn('MJPILOT_UNIT_DIR', sh)
        self.assertIn('default.target', sh, '用户级 systemd 需要 default.target')
        self.assertIn('/^User=/d', sh, '用户单元必须剔除 User=')


@unittest.skipUnless(_have(CLIENT_PKG), '尚未打包 dist/')
class TestClientPackage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        with tarfile.open(CLIENT_PKG) as tf:
            tf.extractall(self.tmp)
        self.root = os.path.join(self.tmp, f'mjpilot-client-{VER}')

    def test_all_cli_modules(self):
        cli = os.path.join(self.root, 'mjpilot', 'cli')
        names = {f for f in os.listdir(cli) if f.endswith('.py')}
        for need in ('solo.py', 'online.py', 'render.py', 'color.py', 'tty.py',
                     'input.py', 'width.py', 'replay.py', 'screen_reader.py'):
            self.assertIn(need, names)

    def test_solo_runs(self):
        env = dict(os.environ, PYTHONPATH=os.path.join(self.root),
                   NO_COLOR='1')
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '1',
                            'solo'],
                           input=b't\nq\n', capture_output=True, env=env,
                           timeout=40, cwd=self.root)
        self.assertEqual(r.returncode, 0, r.stderr.decode()[-500:])


if __name__ == '__main__':
    unittest.main()


class TestInstallScriptsPortable(unittest.TestCase):
    """安装脚本的两条关键约定，静态守住（真跑在 129 上验过）。"""

    def _script(self, name):
        return open(os.path.join(ROOT, 'deploy', name), encoding='utf-8').read()

    def test_server_install_fixes_permissions(self):
        sh = self._script('server-install.sh')
        self.assertIn('chmod -R a+rX', sh, '源文件可能是 0600，必须放开读权限')
        self.assertIn('chown -R "$RUNUSER', sh, '数据目录要归服务账号')

    def test_client_install_fixes_permissions(self):
        self.assertIn('chmod -R a+rX', self._script('client-install.sh'))

    def test_ctl_avoids_sigpipe_trap(self):
        sh = self._script('build_packages.sh')
        ctl = sh[sh.index("cat > \"$S/bin/mjpilot-ctl\""):]
        ctl = ctl[:ctl.index("EOF", ctl.index("EOF") + 3)]
        self.assertIn('UNITS="$($CTL list-unit-files', ctl,
                      'pipefail 下不能直接 grep -q，会因 SIGPIPE 误判未注册')
        self.assertNotIn('list-unit-files 2>/dev/null | grep -q', ctl)

    def test_user_mode_strips_system_only_directives(self):
        sh = self._script('server-install.sh')
        for pat in ('/^User=/d', '/^Group=/d', 'WantedBy=default.target'):
            self.assertIn(pat, sh)


class TestLauncherAutoLog(unittest.TestCase):
    """打包运行脚本必须默认带 --auto-log，且 serve 不写本地日志。"""

    def _launchers(self):
        import tarfile
        out = {}
        if _have(CLIENT_PKG):
            with tarfile.open(CLIENT_PKG) as tf:
                for m in tf.getmembers():
                    if m.name.endswith('/bin/mjpilot'):
                        out['linux'] = tf.extractfile(m).read().decode()
        bat = os.path.join(ROOT, 'deploy', 'win', 'mjpilot.bat')
        if os.path.exists(bat):
            out['win'] = open(bat, encoding='ascii').read()
        ps1 = os.path.join(ROOT, 'deploy', 'win', 'install.ps1')
        if os.path.exists(ps1):
            out['win_installed'] = open(ps1, encoding='utf-8-sig').read()
        return out

    def test_all_launchers_auto_log(self):
        ls = self._launchers()
        if not _have(CLIENT_PKG):
            self.skipTest('尚未打包 dist/')
        self.assertTrue(ls)
        for name, text in ls.items():
            self.assertIn('--auto-log', text, f'{name} 启动器没有默认日志')

    def test_serve_is_exempt(self):
        ls = self._launchers()
        if 'linux' not in ls:
            self.skipTest('尚未打包 dist/')
        self.assertIn('"$first" = "serve"', ls['linux'], 'bash 启动器要跳过 serve')
        self.assertIn('if /I "%~1"=="serve" set "MJPILOT_AUTOLOG="', ls['win'],
                      'bat 启动器要跳过 serve')
        self.assertIn('MJ_AUTOLOG', ls['win_installed'], '安装生成的 bat 也要带日志')

    def test_launcher_does_not_swallow_subcommand(self):
        ls = self._launchers()
        if 'linux' not in ls:
            self.skipTest('尚未打包 dist/')
        self.assertIn('--auto-log=', ls['linux'])
        self.assertIn('--auto-log=', ls['win'])
        self.assertIn('--auto-log=', ls['win_installed'])

    def test_server_launcher_runs_serve_without_autolog(self):
        if not _have(SERVER_PKG):
            self.skipTest('尚未打包 dist/')
        import tarfile
        with tarfile.open(SERVER_PKG) as tf:
            for m in tf.getmembers():
                if m.name.endswith('/bin/mjpilot-serve'):
                    text = tf.extractfile(m).read().decode()
                    self.assertIn('exec python3 -m mjpilot serve', text)
                    self.assertNotIn('--auto-log', text)
                    return
        self.fail('服务端包缺少 mjpilot-serve 启动器')

    def test_client_package_contains_vectors(self):
        if not _have(CLIENT_PKG):
            self.skipTest('尚未打包 dist/')
        import tarfile
        with tarfile.open(CLIENT_PKG) as tf:
            names = tf.getnames()
        self.assertTrue(any(n.endswith('/mjpilot/vectors/schema.json') for n in names))
        win = os.path.join(ROOT, 'dist', f'mjpilot-client-{VER}-win.zip')
        if os.path.exists(win):
            import zipfile
            with zipfile.ZipFile(win) as zf:
                wnames = zf.namelist()
            self.assertTrue(any(n.endswith('/mjpilot/vectors/schema.json') for n in wnames))

    def test_bat_stays_ascii_crlf(self):
        b = open(os.path.join(ROOT, 'deploy', 'win', 'mjpilot.bat'), 'rb').read()
        self.assertTrue(all(x < 128 for x in b), 'bat 必须纯 ASCII')
        self.assertEqual(b.count(b'\n'), b.count(b'\r\n'), 'bat 必须全 CRLF')


class TestAutoLogCli(unittest.TestCase):
    def test_auto_log_creates_timestamped_file(self):
        import tempfile
        from mjpilot.cli.app import auto_log_path
        d = tempfile.mkdtemp()
        p = auto_log_path(d)
        self.assertTrue(p.startswith(d))
        self.assertRegex(os.path.basename(p), r'^mjpilot-\d{8}-\d{6}-\d+\.log$')

    def test_default_dir_platform(self):
        from mjpilot.cli.app import default_log_dir
        d = default_log_dir()
        self.assertIn('mjpilot', d)

    def test_explicit_log_wins(self):
        import subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        mine = os.path.join(d, 'mine.log')
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--auto-log', d,
                            '--log', mine, '--seed', '1', 'solo'],
                           input=b't\nq\n', capture_output=True, timeout=40, cwd=ROOT)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(mine), '显式 --log 应优先')
