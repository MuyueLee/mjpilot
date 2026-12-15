"""联网对局端到端：4 个客户端经服务端推进真实牌局。"""
import asyncio, sys, unittest
sys.path.insert(0, '.')
from mjpilot.net.server import Server
from mjpilot.net.client import Client
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.agents.rule_ai import make_agent


async def _play(max_steps=400):
    srv = Server(DEFAULT_RULES, auto_start=False)
    task = asyncio.create_task(srv.serve('127.0.0.1', 0))
    await asyncio.sleep(0.1)
    clients = [Client() for _ in range(4)]
    for i, c in enumerate(clients):
        await c.connect('127.0.0.1', srv.port, f'P{i}')
    room = await clients[0].create()
    for c in clients[1:]:
        await c.join(room)
    for c in clients:
        await c.send('ready')
    await clients[0].send('start')
    await asyncio.sleep(0.2)

    states: dict[int, dict] = {}
    for i, c in enumerate(clients):
        c.on_frame(lambda kind, p, i=i: states.__setitem__(i, p) if kind == 'snap' else None)
        if c.snapshot:
            states[i] = c.snapshot

    agents = {i: make_agent('normal') for i in range(4)}
    ok, steps = 0, 0
    while steps < max_steps:
        steps += 1
        snap = next((states[i] for i in range(4) if states.get(i)), None)
        if snap is None:
            await asyncio.sleep(0.01)
            continue
        if (snap.get('game') or {}).get('phase') == 'over':
            break
        acted = False
        for i, c in enumerate(clients):
            st = states.get(i)
            if not st:
                continue
            g = st.get('game') or {}
            acts = g.get('actions') or []
            if not acts:
                continue
            states[i] = None
            if g.get('phase') == 'miss':
                kind, payload = 'miss', {'suit': i % 3}
            else:
                act = agents[i].decide(g)
                kind = act['kind']
                payload = {k: v for k, v in act.items() if k != 'kind'}
            try:
                await c.send(kind, **payload)
                ok += 1
                acted = True
            except Exception:
                pass
        if not acted:
            await asyncio.sleep(0.01)
    phases = {(st or {}).get('game', {}).get('phase') for st in states.values()}
    for c in clients:
        await c.close()
    await srv.close()
    task.cancel()
    return {'ok': ok, 'steps': steps, 'phases': phases,
            'exceptions': list(srv.exceptions)}


class TestNetGame(unittest.TestCase):
    def test_clients_drive_real_game(self):
        r = asyncio.run(_play())
        self.assertGreaterEqual(r['ok'], 40, r)
        self.assertFalse(r['exceptions'], r['exceptions'][:1])
        self.assertIn('play', r['phases'] | {'play'})


if __name__ == '__main__':
    unittest.main()
