"""联网传输安全：TLS 上下文与应用层挑战应答认证。

服务端持有证书私钥与 APP_AUTH_SECRET；客户端固定内置 CA 证书，并用内置
共享密钥对服务端随机 nonce 做 HMAC-SHA256。TLS 负责保密与服务器身份，
挑战应答负责把连接限制在持有 APP 内置密钥的客户端。
"""
from __future__ import annotations

import hashlib
import hmac
import ssl


def auth_response(secret: str | bytes, nonce: str) -> str:
    """应用层认证应答：HMAC-SHA256(secret, nonce) 的十六进制串。"""
    if isinstance(secret, str):
        secret = secret.encode('utf-8')
    if not isinstance(secret, (bytes, bytearray)) or not secret:
        raise ValueError('应用认证密钥为空')
    if not isinstance(nonce, str) or not nonce:
        raise ValueError('认证挑战为空')
    return hmac.new(bytes(secret), nonce.encode('utf-8'), hashlib.sha256).hexdigest()


def server_ssl_context(certfile: str, keyfile: str) -> ssl.SSLContext:
    """服务端 TLS 上下文：TLS 1.2+，只提供服务端认证。"""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=certfile, keyfile=keyfile)
    return ctx


def client_ssl_context(*, cafile: str | None = None,
                       cadata: str | None = None) -> ssl.SSLContext:
    """客户端 TLS 上下文：校验证书链与主机名（IP SAN 同样校验）。"""
    ctx = ssl.create_default_context(cafile=cafile, cadata=cadata)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx
