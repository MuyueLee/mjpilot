"""store.db 单测：建库幂等、写读往返、事件序、JSONL 导出、保留期清理、
昵称唯一冲突、并发写不锁死。全部用临时目录，不污染仓库。
"""

import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest

from mjpilot.store import db


def ev(seq, seat, kind, **kw):
    item = {'seq': seq, 't': 1_700_000_000 + seq, 'seat': seat, 'kind': kind}
    item.update(kw)
    return item


class DbTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='mjpilot-db-')
        self.path = os.path.join(self.tmp, 'test.db')
        db.init_db(self.path)
        self.assertEqual(db.current_path(), self.path)

    def tearDown(self):
        db.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestInit(DbTestBase):
    def test_init_db_idempotent(self):
        first = db.init_db(self.path)
        second = db.init_db(self.path)
        self.assertIs(first, second)
        names = {
            r[0]
            for r in first.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        self.assertTrue({'player', 'game', 'event', 'delta'} <= names)
        self.assertEqual(db.current_path(), self.path)
        # 二次建库不动已有数据
        db.save_player('u-keep', 'keep', {'games': 1})
        db.init_db(self.path)
        self.assertEqual(db.get_player('u-keep')['nick'], 'keep')

    def test_pragmas_wal_and_fk(self):
        conn = db.init_db(self.path)
        self.assertEqual(
            str(conn.execute('PRAGMA journal_mode').fetchone()[0]).lower(), 'wal'
        )
        self.assertEqual(conn.execute('PRAGMA foreign_keys').fetchone()[0], 1)
        self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0],
                         db.SCHEMA_VERSION)

    def test_db_path_resolution(self):
        explicit = os.path.join(self.tmp, 'x.db')
        self.assertEqual(db.db_path(explicit), explicit)
        self.assertEqual(db.db_path(':memory:'), ':memory:')
        if 'MJPILOT_DB' not in os.environ:
            self.assertEqual(db.DB_PATH, os.path.join(os.getcwd(), 'mjpilot.db'))

    def test_db_path_env_override(self):
        env_path = os.path.join(self.tmp, 'env.db')
        old = os.environ.get('MJPILOT_DB')
        db.close()                          # 先断开，模拟进程启动时解析环境变量
        os.environ['MJPILOT_DB'] = env_path
        try:
            db.init_db()
            self.assertEqual(db.current_path(), env_path)
            self.assertTrue(os.path.exists(env_path))
            db.save_player('u-env', 'env-nick', {'games': 1})
            self.assertEqual(db.get_player('u-env')['nick'], 'env-nick')
        finally:
            if old is None:
                os.environ.pop('MJPILOT_DB', None)
            else:
                os.environ['MJPILOT_DB'] = old
            db.close()
            db.init_db(self.path)      # 切回本用例的库

    def test_missing_game_raises(self):
        with self.assertRaises(KeyError):
            db.load_game('no-such-game')

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            db.append_event('g-x', 0, {'kind': 'deal'})
        with self.assertRaises(ValueError):
            db.save_player('u-x', '   ', {})
        with self.assertRaises(ValueError):
            db.prune(-1)


class TestGame(DbTestBase):
    def test_save_load_roundtrip(self):
        events = [
            ev(1, 0, 'deal', hand_count=13),
            ev(2, 0, 'discard', tile=5),
            ev(3, 1, 'claim', kind2='pung', tile=5),
        ]
        meta = {
            'game_id': 'g-1', 'seed': 42, 'rules_ver': 'v7',
            'started_at': 1_700_000_000, 'ended_at': 1_700_000_600,
            'reason': 'win',
            'delta': {0: 14, 1: -8, 2: -3, 3: -3},
        }
        gid = db.save_game(meta, events)
        self.assertEqual(gid, 'g-1')

        got_meta, got_events = db.load_game(gid)
        for key in ('game_id', 'seed', 'rules_ver', 'started_at', 'ended_at', 'reason'):
            self.assertEqual(got_meta[key], meta[key], key)
        self.assertEqual(
            got_meta['delta'],
            [{'seat': 0, 'delta': 14}, {'seat': 1, 'delta': -8},
             {'seat': 2, 'delta': -3}, {'seat': 3, 'delta': -3}],
        )
        self.assertEqual(got_events, events)

        # 重存同一局是幂等的：不产生重复事件，delta 不叠加
        db.save_game(meta, events)
        again_meta, again_events = db.load_game(gid)
        self.assertEqual(len(again_events), 3)
        self.assertEqual(again_events, events)
        self.assertEqual(len(again_meta['delta']), 4)

    def test_auto_game_id_and_reason_inference(self):
        gid = db.save_game({'seed': 7},
                           [ev(1, 0, 'gameover', reason='draw')])
        self.assertTrue(gid)
        meta, events = db.load_game(gid)
        self.assertEqual(meta['reason'], 'draw')
        self.assertIsNotNone(meta['ended_at'])
        self.assertEqual(len(events), 1)

    def test_event_order(self):
        gid = db.save_game({'game_id': 'g-order', 'started_at': 1_700_000_000}, [
            ev(3, 2, 'discard', tile=9),
            ev(1, 0, 'discard', tile=1),
            ev(2, 1, 'discard', tile=4),
        ])
        _, events = db.load_game(gid)
        self.assertEqual([e['seq'] for e in events], [1, 2, 3])
        self.assertEqual([e['tile'] for e in events], [1, 4, 9])

        db.append_event(gid, 4, {'kind': 'draw', 'seat': 3, 'tile': 11, 't': 1_700_000_004})
        _, events = db.load_game(gid)
        self.assertEqual([e['seq'] for e in events], [1, 2, 3, 4])
        self.assertEqual(events[-1]['tile'], 11)
        self.assertEqual(events[-1]['t'], 1_700_000_004)

        # 重写同一 seq 是覆盖，不追加
        db.append_event(gid, 4, {'kind': 'draw', 'seat': 3, 'tile': 12})
        _, events = db.load_game(gid)
        self.assertEqual(len(events), 4)
        self.assertEqual(events[-1]['tile'], 12)

    def test_append_event_autocreates_game(self):
        db.append_event('g-live', 1, {'kind': 'deal', 'seat': 0})
        meta, events = db.load_game('g-live')
        self.assertEqual(meta['game_id'], 'g-live')
        self.assertEqual(len(events), 1)

    def test_delta_from_settle_event(self):
        gid = db.save_game({'game_id': 'g-settle'}, [
            {'seq': 1, 'kind': 'settle', 'delta': {0: 5, 1: -5, 2: 0, 3: 0}},
        ])
        meta, _ = db.load_game(gid)
        self.assertEqual(meta['delta'][0], {'seat': 0, 'delta': 5})
        self.assertEqual(meta['delta'][1], {'seat': 1, 'delta': -5})


class TestExport(DbTestBase):
    def test_export_jsonl(self):
        events = [ev(1, 0, 'deal', hand_count=13),
                  ev(2, 0, 'discard', tile=3),
                  ev(3, 1, 'draw', tile=7)]
        db.save_game({'game_id': 'g-exp', 'seed': 9, 'reason': 'win',
                      'started_at': 1_700_000_000, 'ended_at': 1_700_000_100,
                      'delta': {0: 3, 1: -3}}, events)
        out = os.path.join(self.tmp, 'replay.jsonl')
        lines_written = db.export_jsonl('g-exp', out)
        self.assertEqual(lines_written, len(events) + 1)

        with open(out, encoding='utf-8') as fh:
            raw = fh.read().splitlines()
        self.assertEqual(len(raw), lines_written)
        self.assertTrue(all(line.strip() for line in raw))
        records = [json.loads(line) for line in raw]
        self.assertEqual(records[0]['record'], 'game')
        self.assertEqual(records[0]['game_id'], 'g-exp')
        self.assertEqual(records[0]['seed'], 9)
        self.assertEqual(len(records[0]['delta']), 2)
        self.assertTrue(all(r['record'] == 'event' for r in records[1:]))
        self.assertEqual([r['seq'] for r in records[1:]], [1, 2, 3])
        self.assertEqual([r.get('tile') for r in records[1:]], [None, 3, 7])
        self.assertEqual(records[1]['game_id'], 'g-exp')

    def test_export_missing_game(self):
        with self.assertRaises(KeyError):
            db.export_jsonl('nope', os.path.join(self.tmp, 'x.jsonl'))


class TestPrune(DbTestBase):
    def test_prune_only_expired(self):
        now = int(time.time())
        day = 86400
        old = db.save_game({'game_id': 'g-old', 'started_at': now - 40 * day,
                            'ended_at': now - 40 * day, 'reason': 'win'}, [
            ev(1, 0, 'discard', tile=1)])
        recent = db.save_game({'game_id': 'g-new', 'started_at': now - day,
                               'ended_at': now - day, 'reason': 'win'}, [
            ev(1, 0, 'discard', tile=2)])
        live = db.save_game({'game_id': 'g-live', 'started_at': now}, [
            ev(1, 0, 'discard', tile=3)])

        removed = db.prune(30)
        self.assertEqual(removed, 1)
        with self.assertRaises(KeyError):
            db.load_game(old)
        self.assertEqual(db.load_game(recent)[0]['game_id'], recent)
        self.assertEqual(db.load_game(live)[0]['game_id'], live)

        conn = db.init_db(self.path)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM event WHERE game_id=?", (old,)).fetchone()[0], 0)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM delta WHERE game_id=?", (old,)).fetchone()[0], 0)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM event WHERE game_id=?", (recent,)).fetchone()[0], 1)

    def test_prune_default_keeps_recent(self):
        now = int(time.time())
        gid = db.save_game({'game_id': 'g-now', 'started_at': now, 'ended_at': now}, [
            ev(1, 0, 'discard')])
        self.assertEqual(db.prune(), 0)
        self.assertEqual(db.load_game(gid)[0]['game_id'], 'g-now')


class TestPlayer(DbTestBase):
    def test_nick_unique_conflict(self):
        db.save_player('u1', 'Alice', {'games': 1})
        with self.assertRaises(db.NickTaken):
            db.save_player('u2', 'Alice', {'games': 1})
        with self.assertRaises(sqlite3.IntegrityError):
            db.save_player('u2', 'Alice', {'games': 1})
        self.assertIsNone(db.get_player('u2'))

        db.save_player('u2', 'Bob', {'games': 1})
        with self.assertRaises(db.NickTaken):
            db.save_player('u1', 'Bob', {'games': 1})
        # 自己用回自己的昵称不算冲突
        db.save_player('u1', 'Alice', {'games': 2})
        self.assertEqual(db.get_player('u1')['nick'], 'Alice')
        self.assertEqual(db.get_player('u1')['stats']['games'], 2)

    def test_player_roundtrip_and_merge(self):
        db.save_player('u1', 'Carol', {'games': 1, 'wins': 1,
                                       'fan': {'大对子': 1}, 'total_delta': 10})
        db.save_player('u1', 'Carol', {'games': 2, 'total_delta': 4})
        p = db.get_player('u1')
        self.assertEqual(p['uid'], 'u1')
        self.assertEqual(p['nick'], 'Carol')
        self.assertIsInstance(p['created_at'], int)
        self.assertEqual(p['stats']['games'], 2)
        self.assertEqual(p['stats']['wins'], 1)
        self.assertEqual(p['stats']['fan'], {'大对子': 1})
        self.assertEqual(p['stats']['total_delta'], 4)

        s = db.stats('u1')
        self.assertEqual((s['games'], s['wins']), (2, 1))
        self.assertEqual(s['win_rate'], 0.5)

    def test_stats_unknown_uid(self):
        s = db.stats('ghost')
        self.assertEqual(s['uid'], 'ghost')
        self.assertIsNone(s['nick'])
        self.assertEqual(s['games'], 0)
        self.assertEqual(s['wins'], 0)
        self.assertEqual(s['win_rate'], 0.0)
        self.assertEqual(s['fan'], {})


class TestConcurrency(DbTestBase):
    def test_concurrent_appends_no_deadlock(self):
        gid = db.save_game({'game_id': 'g-conc', 'started_at': int(time.time())}, [])
        threads_n, per_thread = 6, 20
        barrier = threading.Barrier(threads_n)
        errors = []

        def worker(k):
            try:
                barrier.wait(timeout=10)
                for i in range(per_thread):
                    seq = k * 1000 + i + 1
                    db.append_event(gid, seq, {'kind': 'discard', 'seat': k % 4, 'tile': i})
            except BaseException as exc:          # noqa: BLE001 - 收集线程异常
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(threads_n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        self.assertFalse(any(t.is_alive() for t in threads), '写线程卡死')
        self.assertEqual(errors, [])
        _, events = db.load_game(gid)
        self.assertEqual(len(events), threads_n * per_thread)
        seqs = [e['seq'] for e in events]
        self.assertEqual(seqs, sorted(seqs))

    def test_concurrent_players_no_deadlock(self):
        threads_n, per_thread = 5, 8
        barrier = threading.Barrier(threads_n)
        errors = []

        def worker(k):
            try:
                barrier.wait(timeout=10)
                for i in range(per_thread):
                    db.save_player('u-%d-%d' % (k, i), 'nick-%d-%d' % (k, i),
                                   {'games': 1, 'wins': i % 2})
            except BaseException as exc:          # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(k,)) for k in range(threads_n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)

        self.assertFalse(any(t.is_alive() for t in threads), '写线程卡死')
        self.assertEqual(errors, [])
        for k in range(threads_n):
            for i in range(per_thread):
                self.assertIsNotNone(db.get_player('u-%d-%d' % (k, i)))


if __name__ == '__main__':
    unittest.main()
