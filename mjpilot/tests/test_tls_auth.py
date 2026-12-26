"""TLS + APP 内置挑战应答认证：只有持有内置密钥的客户端能完成握手。"""
import asyncio
import os
import shutil
import subprocess
import tempfile
import unittest

from mjpilot.core.errors import Err
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.net.client import Client
from mjpilot.net.security import auth_response, client_ssl_context, server_ssl_context
from mjpilot.net.server import Server


def _openssl(*args, cwd):
    subprocess.run(['openssl', *args], cwd=cwd, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_certificates(dirpath):
    """生成测试用 CA 与 localhost/IP 127.0.0.1 服务器证书。"""
    _openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes',
             '-keyout', 'ca.key', '-out', 'ca.crt', '-days', '1',
             '-subj', '/CN=MJPilot Test CA',
             '-addext', 'basicConstraints=critical,CA:TRUE',
             '-addext', 'keyUsage=critical,keyCertSign,cRLSign', cwd=dirpath)
    _openssl('req', '-newkey', 'rsa:2048', '-nodes',
             '-keyout', 'server.key', '-out', 'server.csr', '-subj',
             '/CN=localhost', cwd=dirpath)
    with open(os.path.join(dirpath, 'server.ext'), 'w', encoding='utf-8') as f:
        f.write('basicConstraints=CA:FALSE\n'
                'extendedKeyUsage=serverAuth\n'
                'subjectAltName=IP:127.0.0.1,DNS:localhost\n')
    _openssl('x509', '-req', '-in', 'server.csr', '-CA', 'ca.crt',
             '-CAkey', 'ca.key', '-CAcreateserial', '-out', 'server.crt',
             '-days', '1', '-extfile', 'server.ext', cwd=dirpath)
    return (os.path.join(dirpath, 'ca.crt'),
            os.path.join(dirpath, 'server.crt'),
            os.path.join(dirpath, 'server.key'))


class TestTlsAuth(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if shutil.which('openssl') is None:
            self.skipTest('openssl 不可用')
        self.tmp = tempfile.mkdtemp(prefix='mjpilot-tls-')
        try:
            self.ca, self.cert, self.key = make_certificates(self.tmp)
        except (OSError, subprocess.CalledProcessError) as exc:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.skipTest(f'生成测试证书失败: {exc}')
        self.secret = 'test-app-secret'
        ctx = server_ssl_context(self.cert, self.key)
        self.server = Server(DEFAULT_RULES, app_secret=self.secret,
                             ssl_context=ctx)
        self.task = asyncio.create_task(self.server.serve('127.0.0.1', 0))
        await asyncio.wait_for(self.server._started.wait(), 3)
        self.port = self.server.port

    async def asyncTearDown(self):
        await self.server.close()
        self.task.cancel()
        try:
            await self.task
        except (asyncio.CancelledError, Exception):
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _client(self, secret):
        return Client(ssl_context=client_ssl_context(cafile=self.ca),
                      auth_secret=secret)

    async def test_secure_client_connects_and_creates_room(self):
        c = self._client(self.secret)
        await c.connect('127.0.0.1', self.port, 'TLS玩家')
        room = await c.create()
        self.assertTrue(c.connected)
        self.assertEqual(c.seat, 0)
        self.assertEqual(len(room), 4)
        await c.close()

    async def test_wrong_secret_is_rejected(self):
        c = self._client('wrong-secret')
        with self.assertRaises(Err) as ctx:
            await c.connect('127.0.0.1', self.port, '错误密钥')
        self.assertEqual(ctx.exception.code, 'E_AUTH')

    async def test_missing_auth_is_rejected(self):
        c = Client(ssl_context=client_ssl_context(cafile=self.ca))
        with self.assertRaises(Err) as ctx:
            await c.connect('127.0.0.1', self.port, '没有密钥')
        self.assertEqual(ctx.exception.code, 'E_AUTH')

    async def test_secure_auto_reconnect_reauths_and_keeps_seat(self):
        c = self._client(self.secret)
        await c.connect('127.0.0.1', self.port, '重连玩家')
        await c.create()
        seat = c.seat
        await c.drop()
        await c.auto_reconnect()
        self.assertTrue(c.connected)
        self.assertEqual(c.seat, seat)
        await c.close()

    def test_auth_response_is_hmac_sha256(self):
        import hashlib
        import hmac
        got = auth_response('k', 'nonce')
        want = hmac.new(b'k', b'nonce', hashlib.sha256).hexdigest()
        self.assertEqual(got, want)
        self.assertEqual(len(got), 64)
        with self.assertRaises(ValueError):
            auth_response('', 'nonce')


if __name__ == '__main__':
    unittest.main()
