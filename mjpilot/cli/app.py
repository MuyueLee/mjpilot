"""CLI 入口：启动菜单、单机房、联网入口。"""
import argparse, asyncio, os, sys, time
from dataclasses import replace
from ..core.rules import DEFAULT_RULES, Rules

MENU = [
    ('1', '单机   本地开房，其他三家电脑托管'),
    ('2', '联网   登录后进大厅'),
    ('3', '设置'),
    ('Q', '退出'),
]

def banner():
    from .. import __version__
    width = 92
    head = f'+-- mjpilot {__version__} · 四川麻将 · 血战到底 '
    print(head + '-' * max(0, width + 2 - len(head)))
    for k, text in MENU:
        print('|  [%s] %s' % (k, text.ljust(width - 8)))
    print('+' + '-' * width + '+')

def _global_options(p, suppress=False):
    """全局选项：主命令与子命令共用同一套定义，前置或后置都能解析。

    子命令那份必须用 ``SUPPRESS`` 默认值，否则 argparse 会用子命令的默认值
    覆盖主命令已经解析出来的结果（例如 ``--log`` 前置时被清空）。
    """
    def dflt(v):
        return argparse.SUPPRESS if suppress else v
    if suppress:
        p.set_defaults(**{})
    p.add_argument('--seed', type=int, default=dflt(None), help='固定随机种子，便于复盘')
    p.add_argument('--ai-level', choices=['auto', 'easy', 'normal', 'hard'], default=dflt('auto'),
                   help='电脑档位：auto=用档案里的档位（默认），其余为临场覆盖')
    p.add_argument('--ai-style', default=dflt('mixed'),
                   help='电脑风格：mixed=按档案（默认）/ rational 理性型 / efficiency 效率型 / '
                        'random 每局现抽模板；也可写任意已注册模板 key')
    p.add_argument('--ai-profiles', default=dflt(None), metavar='FILE',
                   help='电脑档案文件（默认用户状态目录下的 ai_profiles.json）')
    p.add_argument('--ai-roster', action='store_true', default=dflt(False),
                   help='打印电脑档案池后退出')
    p.add_argument('--no-replay-report', action='store_true', default=dflt(False),
                   help='本局结束不自动生成 Markdown 复盘')
    p.add_argument('--ai-show-style', action='store_true', default=dflt(False),
                   help='在电脑名字后显示风格（默认不显示，只写日志）')
    p.add_argument('--width', type=int, default=dflt(120))
    p.add_argument('--screen-reader', action='store_true', default=dflt(False))
    p.add_argument('--no-color', action='store_true', default=dflt(False))
    p.add_argument('--rules', default=dflt(None), help='rules.yaml 路径（可选）')
    p.add_argument('--exchange-three', action='store_true', default=dflt(False),
                   help='开启换三张：每局发牌后先换三张，再定缺')
    p.add_argument('--allow-pinghu', action='store_true', default=dflt(False),
                   help='允许平胡（默认关闭：只能以有番牌型胡牌）')
    p.add_argument('--log', default=dflt(None), metavar='FILE',
                   help='把整局画面与动作追加写入日志文件')
    p.add_argument('--auto-log', nargs='?', const='', default=dflt(None), metavar='DIR',
                   help='自动写日志到 DIR（默认用户状态目录），文件名带时间戳')
    p.add_argument('--no-log', action='store_true', default=dflt(False),
                   help='不写日志（默认会自动写一份到用户状态目录）')
    p.add_argument('--no-clear', action='store_true', default=dflt(False),
                   help='不清屏，保留滚动历史（管道/重定向时自动开启）')
    p.add_argument('--diag', action='store_true', default=dflt(False), help='打印终端能力（编码/尺寸/VT）后继续')
    return p


def build_parser():
    p = argparse.ArgumentParser(prog='mjpilot', description='命令行四川麻将（单机 / 联网）')
    _global_options(p)
    common = argparse.ArgumentParser(add_help=False)
    _global_options(common, suppress=True)
    sub = p.add_subparsers(dest='cmd')
    solo = sub.add_parser('solo', parents=[common], help='单机：本地开房，三家托管')
    solo.add_argument('--edit-opponents', action='store_true', help='设置三家电脑的名字和头像后开局')
    s = sub.add_parser('serve', parents=[common], help='启动服务端')
    s.add_argument('--host', default='0.0.0.0'); s.add_argument('--port', type=int, default=9700)
    s.add_argument('--fill-ai', action='store_true', help='空位由电脑补齐，一人也能开局')
    s.add_argument('--srv-ai', dest='srv_ai', default='normal',
                   help='服务端托管 AI 难度')
    s.add_argument('--tls-cert', default=None, help='TLS 证书文件（默认读取 MJPILOT_TLS_CERT）')
    s.add_argument('--tls-key', default=None, help='TLS 私钥文件（默认读取 MJPILOT_TLS_KEY）')
    s.add_argument('--app-secret-file', default=None,
                   help='APP 认证共享密钥文件（默认读取 MJPILOT_APP_SECRET）')
    c = sub.add_parser('join', parents=[common], help='连接服务端')
    c.add_argument('--host', default='127.0.0.1'); c.add_argument('--port', type=int, default=9700)
    c.add_argument('--nick', default=None)
    c.add_argument('--plain', action='store_true',
                   help='明文连接本地服务端（默认 TLS + APP 内置认证）')
    c.add_argument('--ca-file', default=None, help='自定义 TLS CA 证书（默认用 APP 内置 CA）')
    c.add_argument('--app-secret-file', default=None, help='自定义 APP 认证密钥文件')
    r = sub.add_parser('replay', parents=[common], help='回放对局')
    r.add_argument('game_id')
    v = sub.add_parser('vectors', parents=[common], help='运行跨平台契约测试向量')
    v.add_argument('--vectors-dir', default=None, help='向量目录（默认 tests/vectors）')
    v.add_argument('--filter', default='', help='只跑 id 含该子串的向量')
    return p

def default_log_dir() -> str:
    """跨平台的默认日志目录。"""
    if os.name == 'nt':
        base = os.environ.get('LOCALAPPDATA') or os.path.join(
            os.path.expanduser('~'), 'AppData', 'Local')
    else:
        base = os.environ.get('XDG_STATE_HOME') or os.path.join(
            os.path.expanduser('~'), '.local', 'state')
    return os.path.join(base, 'mjpilot', 'logs')


def auto_log_path(directory: str = '') -> str:
    """生成带时间戳的日志路径，并确保目录存在。"""
    d = directory or default_log_dir()
    os.makedirs(d, exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    return os.path.join(d, f'mjpilot-{stamp}-{os.getpid()}.log')


def load_rules(path):
    if not path:
        return DEFAULT_RULES
    try:
        import yaml
    except ImportError:
        raise SystemExit('[错误] 读 --rules 需要 PyYAML：pip install pyyaml')
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
    except OSError as e:
        raise SystemExit(f'[错误] 打不开规则文件 {path}: {e}')
    except Exception as e:
        raise SystemExit(f'[错误] 规则文件格式有误 {path}: {e}')
    if data is None:
        return DEFAULT_RULES
    if not isinstance(data, dict):
        raise SystemExit(f'[错误] 规则文件格式有误 {path}: 顶层应为键值对，例如 cap_fan: 3')
    return Rules(**{k: v for k, v in data.items() if k in Rules.__dataclass_fields__})


def _read_secret(path, env_name):
    """读取认证密钥：文件优先，其次环境变量；空值视为未配置。"""
    if path:
        try:
            with open(path, 'r', encoding='utf-8') as f:
                value = f.read().strip()
        except OSError as e:
            raise SystemExit(f'[错误] 打不开密钥文件 {path}: {e}')
    else:
        value = (os.environ.get(env_name) or '').strip()
    return value or None

def main(argv=None):
    args = build_parser().parse_args(argv)
    from .tty import init_console, describe
    from . import color
    caps = init_console()
    color.detect(no_color_flag=getattr(args, 'no_color', False))
    # 默认就记日志：不依赖启动器是否带参数，--log 指定文件、--no-log 关闭
    if not getattr(args, 'log', None) and not getattr(args, 'no_log', False):
        try:
            args.log = auto_log_path(getattr(args, 'auto_log', None) or '')
        except OSError as e:
            print(f'[警告] 无法创建日志目录，本次不记录：{e}')
    if getattr(args, 'diag', False):
        print(describe())
        print('能力:', caps)
        print('颜色:', 'on' if color.enabled() else 'off')
    rules = load_rules(args.rules)
    if getattr(args, 'exchange_three', False):
        rules = replace(rules, exchange_three=True)
    if getattr(args, 'allow_pinghu', False):
        rules = replace(rules, allow_pinghu=True)
    if args.cmd is None:
        # 没有子命令：服务端精简包里可能没有 solo，给出可读提示而不是 ImportError
        try:
            from .solo import run_solo
        except ImportError as e:
            print(f'[提示] 本安装不包含单机模块（{e.name}）。')
            print('       客户端安装包才有 solo/join/replay；服务端包请用：'
                  'mjpilot serve --host 0.0.0.0 --port 9700')
            return 2
        return run_solo(args, rules)
    if args.cmd == 'vectors':
        from ..contract import main as vectors_main
        argv2 = []
        if getattr(args, 'vectors_dir', None):
            argv2 += ['--dir', args.vectors_dir]
        if getattr(args, 'filter', ''):
            argv2 += ['--filter', args.filter]
        return vectors_main(argv2)
    if args.cmd == 'solo':
        from .solo import run_solo
        return run_solo(args, rules)
    if args.cmd == 'serve':
        from ..net.server import Server
        from ..net.security import server_ssl_context
        secret = _read_secret(args.app_secret_file, 'MJPILOT_APP_SECRET')
        cert = args.tls_cert or os.environ.get('MJPILOT_TLS_CERT')
        key = args.tls_key or os.environ.get('MJPILOT_TLS_KEY')
        if bool(cert) != bool(key):
            raise SystemExit('[错误] TLS 证书与私钥要同时提供')
        ssl_context = server_ssl_context(cert, key) if cert and key else None
        srv = Server(rules, fill_ai=args.fill_ai,
                     ai_level=getattr(args, 'srv_ai', 'normal'),
                     app_secret=secret, ssl_context=ssl_context)
        print(f'[serve] 监听 {args.host}:{args.port}'
              f'{"（TLS）" if ssl_context else "（明文）"}'
              f'{"（APP认证）" if secret else ""}'
              f'{"（空位由电脑补齐）" if args.fill_ai else ""}', flush=True)
        return asyncio.run(srv.serve(args.host, args.port))
    if args.cmd == 'join':
        from .online import run_online
        return asyncio.run(run_online(args, rules))
    if args.cmd == 'replay':
        from .replay import run_replay
        return run_replay(args.game_id)
    banner()
    return 0

if __name__ == '__main__':
    sys.exit(main())
