"""帧编解码测试：往返、非法帧、seq 校验、超长帧。

口径：design/03-协议与联网.md §2、design/11-模块接口.md net.proto。
"""

import json
import sys
import unittest

sys.path.insert(0, '.')

from mjpilot.core.errors import Err
from mjpilot.net.proto import (ALL_KINDS, CODES, DOWNLINK, MAX_FRAME, UPLINK,
                               decode, encode, make, msg_for, valid)


class TestEncodeDecode(unittest.TestCase):
    def test_roundtrip_uplink_act(self):
        frame = {'seq': 12, 't': 'act', 'p': {'kind': 'discard', 'tile': 13}}
        self.assertEqual(decode(encode(frame)), frame)

    def test_roundtrip_downlink_evt_nested(self):
        frame = {'seq': 13, 't': 'evt',
                 'p': {'e': 'win', 'seat': 2, 'fan': 3,
                       'payers': [0, 1, 3], 'detail': {'roots': 2, 'self': True}}}
        self.assertEqual(decode(encode(frame)), frame)

    def test_one_line_utf8_unescaped(self):
        frame = make('ack', 7, ok=True, msg='还没轮到你')
        data = encode(frame)
        self.assertEqual(data.count(b'\n'), 1)
        self.assertTrue(data.endswith(b'\n'))
        self.assertNotIn(b'\\u', data)          # 不做 ASCII 转义，抓包可读
        self.assertEqual(decode(data)['p']['msg'], '还没轮到你')

    def test_decode_accepts_str_and_crlf(self):
        frame = {'t': 'pong', 'p': {'ts': 1.5}}
        self.assertEqual(decode(json.dumps(frame)), frame)
        self.assertEqual(decode(json.dumps(frame) + '\r\n'), frame)
        self.assertEqual(decode(json.dumps(frame).encode() + b'\r\n'), frame)

    def test_seq_kept_as_int(self):
        frame = decode(encode({'seq': 5, 't': 'ping', 'p': {'ts': 2}}))
        self.assertIsInstance(frame['seq'], int)
        self.assertNotIsInstance(frame['seq'], bool)


class TestDecodeRejects(unittest.TestCase):
    def _bad(self, raw, code='E_BAD_FRAME'):
        with self.assertRaises(Err) as ctx:
            decode(raw)
        self.assertEqual(ctx.exception.code, code)

    def test_bad_json(self):
        self._bad(b'{not json\n')

    def test_not_object(self):
        self._bad(b'[1,2,3]\n')
        self._bad(b'"act"\n')

    def test_unknown_kind(self):
        self._bad(b'{"t":"nope","p":{}}\n')
        self._bad(b'{"p":{}}\n')

    def test_payload_not_object(self):
        self._bad(b'{"t":"ack","p":1}\n')

    def test_nan_rejected(self):
        self._bad(b'{"t":"ack","p":{"x":NaN}}\n')
        self._bad(b'{"t":"ack","p":{"x":Infinity}}\n')

    def test_duplicate_keys_rejected(self):
        self._bad(b'{"t":"ack","p":{"x":1,"x":2}}\n')

    def test_embedded_newline_rejected(self):
        self._bad(b'{"t":"ack","p":{}}\n{"t":"ack","p":{}}\n')

    def test_negative_or_bool_seq(self):
        self._bad(b'{"seq":-1,"t":"act","p":{"kind":"discard"}}\n')
        self._bad(b'{"seq":true,"t":"act","p":{"kind":"discard"}}\n')

    def test_bad_utf8(self):
        self._bad(b'{"t":"ack","p":{"msg":"\xff\xfe"}}\n')


class TestOversize(unittest.TestCase):
    def _pad_frame(self, extra: int) -> dict:
        frame = {'t': 'ack', 'p': {'msg': ''}}
        text = json.dumps(frame, ensure_ascii=False, separators=(',', ':'))
        pad = MAX_FRAME - len(text.encode('utf-8')) + extra
        frame['p']['msg'] = 'x' * pad
        return frame

    def test_exact_max_frame_allowed(self):
        frame = self._pad_frame(0)
        data = encode(frame)
        self.assertEqual(len(data), MAX_FRAME + 1)   # + 换行
        self.assertEqual(decode(data), frame)

    def test_encode_over_max_frame_raises(self):
        with self.assertRaises(Err) as ctx:
            encode(self._pad_frame(1))
        self.assertEqual(ctx.exception.code, 'E_TOO_LONG')

    def test_decode_over_max_frame_rejected(self):
        line = b'x' * (MAX_FRAME + 1)
        with self.assertRaises(Err) as ctx:
            decode(line)
        self.assertEqual(ctx.exception.code, 'E_BAD_FRAME')


class TestValid(unittest.TestCase):
    def test_seq_monotonic(self):
        frame = make('act', 5, kind='discard', tile=1)
        self.assertTrue(valid(frame, 4))
        self.assertFalse(valid(frame, 5))
        self.assertFalse(valid(frame, 6))

    def test_seq_required_and_int(self):
        self.assertFalse(valid({'t': 'act', 'p': {'kind': 'discard'}}, 0))
        self.assertFalse(valid(make('act', 1, kind='x'), 1))
        self.assertFalse(valid(make('act', True, kind='x'), 0))
        self.assertFalse(valid(make('act', '9', kind='x'), 0))

    def test_downlink_is_not_valid_uplink(self):
        for kind in DOWNLINK:
            self.assertFalse(valid(make(kind, 9), 0), kind)

    def test_act_requires_kind(self):
        self.assertFalse(valid(make('act', 1), 0))
        self.assertFalse(valid(make('act', 1, kind='  '), 0))
        self.assertTrue(valid(make('act', 1, kind='discard', tile=3), 0))

    def test_resume_requires_token(self):
        self.assertTrue(valid(make('resume', 1, token='abc'), 0))
        self.assertFalse(valid(make('resume', 1), 0))
        self.assertFalse(valid(make('resume', 1, token=''), 0))

    def test_hello_requires_nick(self):
        self.assertTrue(valid(make('hello', 1, nick='阿蒙'), 0))
        self.assertFalse(valid(make('hello', 1, nick='   '), 0))

    def test_ping_ts_optional_and_finite(self):
        self.assertTrue(valid(make('ping', 1), 0))
        self.assertTrue(valid(make('ping', 1, ts=1.25), 0))
        self.assertFalse(valid(make('ping', 1, ts=float('nan')), 0))
        self.assertFalse(valid(make('ping', 1, ts='now'), 0))

    def test_garbage_input(self):
        self.assertFalse(valid('act', 0))
        self.assertFalse(valid(None, 0))


class TestConstants(unittest.TestCase):
    def test_kind_sets(self):
        self.assertEqual(UPLINK, {'act', 'resume', 'ping', 'hello'})
        self.assertEqual(DOWNLINK, {'evt', 'snap', 'ack', 'err', 'pong', 'auth'})
        self.assertEqual(UPLINK | DOWNLINK, set(ALL_KINDS))
        self.assertEqual(MAX_FRAME, 8192)

    def test_error_code_table(self):
        self.assertIn('E_BAD_FRAME', CODES)
        self.assertEqual(msg_for('E_NOT_YOUR_TURN'), '还没轮到你')
        self.assertEqual(msg_for('E_UNKNOWN_XYZ'), 'E_UNKNOWN_XYZ')


if __name__ == '__main__':
    unittest.main()
