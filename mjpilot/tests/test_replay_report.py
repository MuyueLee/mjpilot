"""tests.test_replay_report — 日志复盘生成器的契约。

用真实日志当夹具：`analysis/replay/129-latest.log` 是 129 上 2026-12-15 14:14
那一局的原始渲染日志（种子 809592992），配套档案快照 `129-ai_profiles.json`。

钉住的四件事：
1. 解析不崩、能认出四家昵称/定缺/净分；
2. 逐巡时间线能把「碰→打」串起来；
3. 统计口径（暗杠从结算明细里数、点炮支出按付款行数）；
4. `run_solo` 的收尾钩子真的会写文件，且 `--no-replay-report` 能关掉。
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

from mjpilot.replay_report import (build_markdown, load_profiles, parse,
                                   write_report)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
#: 夹具随包发布（`tests/fixtures/`），老路径也认，方便在只有 analysis 的环境里跑。
FIX = os.path.join(HERE, 'fixtures')
LOG = os.path.join(FIX, '129-game.log')
PROFILES = os.path.join(FIX, '129-ai_profiles.json')
if not os.path.exists(LOG):                       # 兼容旧布局
    LOG = os.path.join(ROOT, 'analysis', 'replay', '129-latest.log')
    PROFILES = os.path.join(ROOT, 'analysis', 'replay', '129-ai_profiles.json')


def _read(path):
    with open(path, encoding='utf-8', errors='replace') as fh:
        return fh.read()


@unittest.skipUnless(os.path.exists(LOG), '缺少复盘夹具（analysis/replay/129-latest.log）')
class TestParse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = _read(LOG)
        cls.rep = parse(cls.text)
        cls.md = build_markdown(cls.text, profiles_path=PROFILES, log_path=LOG)

    def test_seed_and_wall(self):
        self.assertEqual(self.rep.seed, '809592992')
        self.assertEqual(self.rep.wall_start, 55)
        self.assertEqual(self.rep.wall_end, 7)

    def test_four_players_and_names(self):
        nicks = {seat: p.nick for seat, p in self.rep.players.items()}
        self.assertEqual(nicks['东'], '你')
        self.assertEqual(nicks['南'], '何叔')
        self.assertEqual(nicks['西'], '张姐')
        self.assertEqual(nicks['北'], '老李')

    def test_voids_parsed(self):
        self.assertEqual(self.rep.players['东'].missing, '筒')
        self.assertEqual(self.rep.players['南'].missing, '万')
        self.assertEqual(self.rep.players['西'].missing, '筒')
        self.assertEqual(self.rep.players['北'].missing, '条')

    def test_profile_ids(self):
        self.assertEqual(self.rep.players['南'].pid, 'p10')
        self.assertEqual(self.rep.players['西'].pid, 'p07')
        self.assertEqual(self.rep.players['北'].pid, 'p01')

    def test_rounds_and_claims(self):
        self.assertGreaterEqual(len(self.rep.rounds), 18)
        claims = [c for rnd in self.rep.rounds for c in rnd.claims]
        self.assertIn('北 碰 4G', claims)
        self.assertIn('西 碰 9W', claims)
        self.assertTrue(any('胡' in c and '北' in c for c in claims))

    def test_pung_then_discard_in_one_cell(self):
        first = self.rep.rounds[0]
        self.assertIn('碰 4G', first.cell('北'))
        self.assertIn('打 6T', first.cell('北'))

    def test_scores_and_zero_sum(self):
        self.assertEqual(self.rep.scores['东'], 7)
        self.assertEqual(self.rep.scores['南'], -4)
        self.assertEqual(self.rep.scores['西'], -4)
        self.assertEqual(self.rep.scores['北'], 1)
        self.assertEqual(sum(self.rep.scores.values()), 0)

    def test_kong_details_parsed(self):
        kong_lines = [d for d in self.rep.details if '暗杠' in d]
        self.assertEqual(len(kong_lines), 4)          # 两个暗杠 × 两个付款人
        self.assertTrue(all('你' in d for d in kong_lines))

    def test_markdown_sections(self):
        for head in ('## 1 座位与角色', '## 2 逐巡时间线', '## 3 逐人统计与风格对照',
                     '## 4 结算拆解', '## 5 附录'):
            self.assertIn(head, self.md)

    def test_markdown_has_styles_and_weights(self):
        self.assertIn('理性型', self.md)
        self.assertIn('效率型', self.md)
        self.assertIn('p07', self.md)
        self.assertIn('1.509', self.md)               # 张姐的多赢权重

    def test_markdown_kong_income(self):
        self.assertIn('| 东 | 你 | 19 | 0 | 2 | 0 | 8 | 1 | +7 |', self.md)

    def test_markdown_zero_sum_note(self):
        self.assertIn('零和校验：合计 **+0**（通过）', self.md)

    def test_tables_are_well_formed(self):
        blocks, cur = [], []
        for line in self.md.splitlines():
            if line.startswith('|'):
                cur.append(line)
            elif cur:
                blocks.append(cur)
                cur = []
        if cur:
            blocks.append(cur)
        self.assertTrue(blocks)
        for block in blocks:
            widths = {len(line.strip().strip('|').split('|')) for line in block}
            self.assertEqual(len(widths), 1, f'表格列数不一致：{block[0][:50]}')


@unittest.skipUnless(os.path.exists(LOG), '缺少复盘夹具')
class TestWriteAndHook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = os.path.join(self.tmp, 'game.log')
        shutil.copyfile(LOG, self.log)
        self.profiles = os.path.join(self.tmp, 'ai_profiles.json')
        shutil.copyfile(PROFILES, self.profiles)

    def test_write_report_default_path(self):
        path = write_report(self.log, profiles_path=self.profiles)
        self.assertTrue(path.endswith('-复盘.md'))
        self.assertTrue(os.path.exists(path))
        body = _read(path)
        self.assertIn('种子 809592992', body)
        self.assertIn('张姐', body)

    def test_write_report_custom_path(self):
        out = os.path.join(self.tmp, 'sub', 'r.md')
        path = write_report(self.log, out_path=out, profiles_path=self.profiles)
        self.assertEqual(os.path.abspath(path), os.path.abspath(out))
        self.assertTrue(os.path.exists(out))

    def test_missing_profiles_is_not_fatal(self):
        md = build_markdown(_read(self.log), profiles_path=os.path.join(self.tmp, 'nope.json'),
                            log_path=self.log)
        self.assertIn('档案文件不存在', md)
        self.assertIn('## 1 座位与角色', md)

    def test_solo_hook_writes_report(self):
        from mjpilot.cli.solo import write_replay_report

        class Args:
            ai_profiles = None
            no_replay_report = False

        path = write_replay_report(Args(), self.log)
        self.assertIsNotNone(path)
        self.assertTrue(os.path.exists(path))

    def test_solo_hook_can_be_disabled(self):
        from mjpilot.cli.solo import write_replay_report

        class Args:
            ai_profiles = None
            no_replay_report = True

        self.assertIsNone(write_replay_report(Args(), self.log))

    def test_solo_hook_without_log(self):
        from mjpilot.cli.solo import write_replay_report

        class Args:
            ai_profiles = None
            no_replay_report = False

        self.assertIsNone(write_replay_report(Args(), None))


class TestProfiles(unittest.TestCase):
    def test_load_profiles_reads_weights(self):
        if not os.path.exists(PROFILES):
            self.skipTest('缺少档案夹具')
        prof = load_profiles(PROFILES)
        self.assertIn('p07', prof)
        self.assertEqual(prof['p07']['style_name'], '理性型')
        self.assertAlmostEqual(prof['p07']['w_g'], 1.509, places=3)


if __name__ == '__main__':
    unittest.main()
