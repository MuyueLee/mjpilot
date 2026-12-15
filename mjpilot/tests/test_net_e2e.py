"""联网端到端：真实起服务端，两客户端连接、建房、准备、开局。"""
import asyncio, sys, unittest
sys.path.insert(0, '.')
from mjpilot.net.server import Server
from mjpilot.net.client import Client
from mjpilot.core.rules import DEFAULT_RULES


async def _scenario():
    srv = Server(DEFAULT_RULES, auto_start=True)
    task = asyncio.create_task(srv.serve('127.0.0.1', 0))
    await asyncio.sleep(0.05)
    port = srv.port if hasattr(srv, 'port') else None
    if port is None:
        ports = [w.get_extra_info('sockname') for w in srv.sessions] if hasattr(srv, 'sessions') else []
        port = ports[0][1] if ports else None
    c1 = Client(); c2 = Client()
    await c1.connect('127.0.0.1', port, 'A')
    room = await c1.create()
    await c2.connect('127.0.0.1', port, 'B')
    await c2.join(room)
    await c1.send('ready'); await c2.send('ready')
    await asyncio.sleep(0.3)
    await c1.close(); await c2.close()
    await srv.close()
    task.cancel()
    return room


class TestNetE2E(unittest.TestCase):
    def test_create_join_ready(self):
        room = asyncio.run(_scenario())
        self.assertTrue(room)

if __name__ == '__main__':
    unittest.main()
