"""人类胡牌后：电脑玩家按顺序逐张出牌（ai_step），不再一步跳到结算。"""
import json
import tempfile
import unittest

from mjpilot.android_bridge import Table


class PostWinPlayTest(unittest.TestCase):
    def test_human_win_does_not_finish_instantly(self):
        # seed=2：自动托管到人类（座位 0）胡牌，此时牌局还没结束（墙未摸完）。
        t = Table(tempfile.mkdtemp(), level='normal', seed=2, allow_pinghu=True)
        st = None
        for _ in range(200):
            st = json.loads(t.state())
            if st.get('ai_only') or st.get('settled'):
                break
            st = json.loads(t.auto_step())
        self.assertIsNotNone(st)
        self.assertTrue(st.get('ai_only'), '人类胡牌后应进入 ai_only 逐张阶段')
        self.assertFalse(st.get('settled'))
        self.assertGreater(st.get('wall_left', 0), 0)

        # _advance 不再一口气把剩余牌局打完
        wall0 = st['wall_left']
        t._advance()
        st2 = json.loads(t.state())
        self.assertEqual(st2['wall_left'], wall0)
        self.assertFalse(st2.get('settled'))
        self.assertTrue(st2.get('ai_only'))

        # 逐次 ai_step：每次最多一个可见动作（墙数最多减 1），分多步才到结算
        walls = [wall0]
        steps = 0
        while True:
            st = json.loads(t.ai_step())
            steps += 1
            self.assertLess(steps, 300, 'ai_step 没有走到结算')
            if st.get('settled'):
                break
            self.assertTrue(st.get('ai_only'))
            self.assertFalse(st.get('settled'))
            walls.append(int(st.get('wall_left', 0)))
            self.assertGreaterEqual(walls[-1], walls[-2] - 1,
                                    '一次 ai_step 不应跨过多次摸牌')
        self.assertGreater(steps, 1, '人类胡牌后应逐步展示，而不是一步到结算')
        self.assertIn('settle', st)
        self.assertEqual(sum(int(v) for v in st['settle']['delta'].values()), 0)

    def test_ai_step_requires_human_win(self):
        t = Table(tempfile.mkdtemp(), level='normal', seed=1, allow_pinghu=True)
        st = json.loads(t.state())
        self.assertFalse(st.get('ai_only'))
        # 人类还没胡：ai_step 不动
        before = st.get('wall_left')
        st2 = json.loads(t.ai_step())
        self.assertEqual(st2.get('wall_left'), before)
        self.assertFalse(st2.get('settled'))


if __name__ == '__main__':
    unittest.main()
