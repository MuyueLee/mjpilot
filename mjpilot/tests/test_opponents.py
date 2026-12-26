import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mjpilot.bridge.session import Table
from mjpilot.store.opponents import load_opponents


class TestOpponents(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = temp.name
        self.path = Path(temp.name) / 'opponents.json'

    def test_mobile_round_and_restore(self):
        initial = Table(self.directory, seed=42)
        rows = [{'name': n, 'avatar': a} for n, a in zip(('小李', '小陈', '小周'), '🐼🐯🐱')]
        self.path.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf8')
        table = Table(self.directory, seed=42)
        self.assertEqual(initial.seats_pid, table.seats_pid)
        self.assertEqual(initial.pool, table.pool)
        self.path.unlink()
        table = Table.from_state(json.loads(json.dumps(table.save_state())))
        for _ in range(500):
            if table.settled:
                break
            if table.game.actions(0):
                table.auto_step()
            else:
                table.ai_step()
        self.assertTrue(table.settled)
        for payload in (table.state(), table.next_round()):
            players = json.loads(payload)['players']
            self.assertEqual(players[0]['nick'], '你')
            self.assertNotIn('avatar', players[0])
            self.assertEqual([(p['nick'], p['avatar']) for p in players[1:]],
                             [('小李', '🐼'), ('小陈', '🐯'), ('小周', '🐱')])

    def test_old_save_and_invalid_config(self):
        self.path.write_text('bad json', encoding='utf8')
        table = Table(self.directory, seed=25)
        snapshot = table.save_state()
        snapshot.pop('avatars')
        restored = Table.from_state(snapshot)
        self.assertEqual(restored.nicks, table.nicks)
        self.assertEqual(restored.avatars, [''] * 4)
        self.path.write_text('[null, {"name": "A\\nB", "avatar": 5}]', encoding='utf8')
        self.assertEqual(load_opponents(self.directory)[1], {'name': 'AB', 'avatar': ''})

    def test_cli_edit_reuse_and_reset(self):
        def play(*args, keys):
            result = subprocess.run(
                [sys.executable, '-m', 'mjpilot', 'solo', '--seed', '12', '--no-log',
                 '--ai-profiles', str(self.path.with_name('ai_profiles.json')), *args],
                input=keys, capture_output=True, encoding='utf8', timeout=30,
                env=dict(os.environ, PYTHONUTF8='1', LOCALAPPDATA=self.directory,
                         XDG_STATE_HOME=self.directory, MJPILOT_DB=str(self.path.with_name('test.db'))))
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        names = '🐼小李/🐯小陈/🐱小周'
        self.assertIn(names, play('--edit-opponents', keys='小李\n1\n小陈\n2\n小周\n3\nq\n'))
        self.assertIn(names, play(keys='q\n'))
        self.assertNotIn(names, play('--edit-opponents', keys='-\n0\n' * 3 + 'q\n'))
        self.assertEqual(load_opponents(self.directory), [{'name': '', 'avatar': ''}] * 3)
