"""联网 + 电脑补齐：一人开局，托管 AI 把对局推完并结算。"""
import asyncio, sys, unittest
sys.path.insert(0, '.')
from mjpilot.net.server import Server
from mjpilot.net.client import Client
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.agents.rule_ai import make_agent


async def _run():
    srv = Server(DEFAULT_RULES, auto_start=False, fill_ai=True,
                 heartbeat=0.05, ai_level='normal')
    task = asyncio.create_task(srv.serve('127.0.0.1', 0))
    await asyncio.sleep(0.1)
    c = Client()
    await c.connect('127.0.0.1', srv.port, 'HUMAN')
    room = await c.create()
    await c.send('ready')
    await c.send('start')
    await asyncio.sleep(0.2)
    st = {'snap': None, 'settle': None}
    c.on_frame(lambda k, p: st.__setitem__('snap', p) if k == 'snap'
               else (st.__setitem__('settle', p)
                     if k == 'evt' and p.get('e') == 'settle' else None))
    if c.snapshot:
        st['snap'] = c.snapshot
    agent = make_agent('normal')
    steps = 0
    while steps < 3000 and st['settle'] is None:
        steps += 1
        snap = st['snap']
        g = (snap or {}).get('game') or {}
        acts = g.get('actions') or []
        if acts:
            st['snap'] = None
            if g.get('phase') == 'miss':
                kind, payload = 'miss', {'suit': 0}
            else:
                a = agent.decide(g)
                kind = a['kind']
                payload = {k: v for k, v in a.items() if k != 'kind'}
            try:
                await c.send(kind, **payload)
            except Exception:
                pass
        await asyncio.sleep(0.01)
    out = {'settle': st['settle'], 'steps': steps,
           'exceptions': list(srv.exceptions), 'room': room}
    await c.close()
    await srv.close()
    task.cancel()
    return out


class TestFillAI(unittest.TestCase):
    def test_one_human_three_ai_finishes(self):
        r = asyncio.run(_run())
        self.assertIsNotNone(r['settle'], f"未结算 steps={r['steps']}")
        self.assertEqual(sum(r['settle']['delta'].values()), 0)
        self.assertFalse(r['exceptions'], r['exceptions'][:1])


if __name__ == '__main__':
    unittest.main()
