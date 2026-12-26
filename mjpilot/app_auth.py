"""mjpilot APP 内置联网认证材料（客户端 TLS 固定 CA + 挑战应答共享密钥）。

服务端对应密钥放在 systemd 环境变量 MJPILOT_APP_SECRET 中；客户端只持有本文件。
公开源码中的内置密钥可被逆向提取，这是“APP 内置认证”的边界；TLS 负责链路保密。
"""
from __future__ import annotations

from .net.security import auth_response, client_ssl_context

APP_AUTH_SECRET = 'iEjYhvVkUG4NlKLgUNrac5Rdd682sNqm9ru_9foi6lE'

TLS_CA_PEM = """-----BEGIN CERTIFICATE-----
MIIBxTCCAWygAwIBAgIUHyG/TOBN568I17HhGaWtxagBZCEwCgYIKoZIzj0EAwIw
LzEbMBkGA1UEAwwSTUpQaWxvdCBQcml2YXRlIENBMRAwDgYDVQQKDAdNSlBpbG90
MB4XDTI2MTIyNjE3MTA0MVoXDTM2MTIyMzE3MTA0MVowLzEbMBkGA1UEAwwSTUpQ
aWxvdCBQcml2YXRlIENBMRAwDgYDVQQKDAdNSlBpbG90MFkwEwYHKoZIzj0CAQYI
KoZIzj0DAQcDQgAEg2xtdXHlHc0K9DiQ4jbS5MHTcZ8LWBevMflbg4UnMiCF0yqT
KA4A2jRR5NGo7uvqMwlE9QqSbVFiheKnwLujbaNmMGQwHQYDVR0OBBYEFPlRm8d1
hD1pEOR8FxHw8vR5YPlOMB8GA1UdIwQYMBaAFPlRm8d1hD1pEOR8FxHw8vR5YPlO
MBIGA1UdEwEB/wQIMAYBAf8CAQAwDgYDVR0PAQH/BAQDAgEGMAoGCCqGSM49BAMC
A0cAMEQCIBEVQ15L4f9aUUIrBwJkrNv4YJp527xGubYeoK33+eHVAiA1iCcQIf+u
wlEl/3HOVL0FjVp7YdJVvABlL2tuX9ezIw==
-----END CERTIFICATE-----
"""


def app_ssl_context():
    """固定内置 CA 的客户端 TLS 上下文。"""
    return client_ssl_context(cadata=TLS_CA_PEM)


def app_auth_response(nonce: str) -> str:
    """用 APP 内置密钥回答服务端挑战。"""
    return auth_response(APP_AUTH_SECRET, nonce)
