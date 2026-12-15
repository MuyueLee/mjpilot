"""联网层：NDJSON 帧、房间服务端、客户端。

口径：design/03-协议与联网.md、design/11-模块接口.md 的 net.proto / net.server / net.client。
"""

from .proto import (ALL_KINDS, CODES, DOWNLINK, MAX_FRAME, UPLINK, decode,
                    encode, make, msg_for, valid)
from .server import (MAX_ROOMS, SEATS, QueueFull, Room, Seat, Server, trim)
from .client import Client

__all__ = [
    'ALL_KINDS', 'CODES', 'DOWNLINK', 'MAX_FRAME', 'UPLINK',
    'decode', 'encode', 'make', 'msg_for', 'valid',
    'MAX_ROOMS', 'SEATS', 'QueueFull', 'Room', 'Seat', 'Server', 'trim',
    'Client',
]
