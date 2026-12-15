"""联网多真人：两个真人客户端 + 两个电脑，经服务端打完并结算。"""
import asyncio, sys, unittest
sys.path.insert(0, '.')
from mjpilot.net.server import Server
from mjpilot.net.client import Client
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.agents.rule_ai import make_agent
from mjpilot.cli.online import view_from_snap
from mjpilot.cli.render import render
from mjpilot.cli.width import dwidth


async def _run(max_steps=4000):
    srv = Server(DEFAULT_RULES, auto_start=False, fill_ai=True, heartbeat=0.05)
    task = asyncio.create_task(srv.serve('127.0.0.1', 0))
    await asyncio.sleep(0.1)
    humans = [Client(), Client()]
    for i, c in enumerate(humans):
        await c.connect('127.0.0.1', srv.port, f'真人{i}')
    room = await humans[0].create()
    await humans[1].join(room)
    for c in humans:
        await c.send('ready')
    await humans[0].send('start')
    await asyncio.sleep(0.2)

    st = {i: {'snap': None, 'settle': None} for i in range(2)}
    for i, c in enumerate(humans):
        def cb(kind, p, i=i):
            if kind == 'snap':
                st[i]['snap'] = p
            elif kind == 'evt' and p.get('e') == 'settle':
                st[i]['settle'] = p
        c.on_frame(cb)
        if c.snapshot:
            st[i]['snap'] = c.snapshot

    agents = {i: make_agent('normal') for i in range(2)}
    steps = 0
    rendered = 0
    while steps < max_steps and not any(st[i]['settle'] for i in range(2)):
        steps += 1
        for i, c in enumerate(humans):
            snap = st[i]['snap']
            g = (snap or {}).get('game') or {}
            acts = g.get('actions') or []
            if not acts:
                continue
            st[i]['snap'] = None
            if g.get('phase') == 'miss':
                kind, payload = 'miss', {'suit': i % 3}
            else:
                a = agents[i].decide(g)
                kind = a['kind']
                payload = {k: v for k, v in a.items() if k != 'kind'}
                if rendered < 6:
                    v = view_from_snap(snap)
                    for line in render(v, 120):
                        assert dwidth(line) == 120, line
                    rendered += 1
            try:
                await c.send(kind, **payload)
            except Exception:
                pass
        await asyncio.sleep(0.005)
    out = {'settle': next((st[i]['settle'] for i in range(2) if st[i]['settle']), None),
           'steps': steps, 'rendered': rendered,
           'exceptions': list(srv.exceptions), 'room': room}
    for c in humans:
        await c.close()
    await srv.close()
    task.cancel()
    return out


class TestTwoHumans(unittest.TestCase):
    def test_two_humans_two_ai_finish(self):
        r = asyncio.run(_run())
        self.assertIsNotNone(r['settle'], f"未结算 steps={r['steps']}")
        self.assertEqual(sum(r['settle']['delta'].values()), 0)
        self.assertGreaterEqual(r['rendered'], 2)
        self.assertFalse(r['exceptions'], r['exceptions'][:1])


if __name__ == '__main__':
    unittest.main()
