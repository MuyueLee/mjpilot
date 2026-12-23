"""移动 bridge 的版本化契约最小断言。"""
import json
import tempfile
import unittest

from mjpilot.bridge import CONTRACT_VERSION, create_table


class TestBridgeContract(unittest.TestCase):
    def test_state_has_contract_and_core_version(self):
        state = json.loads(create_table(tempfile.mkdtemp(), seed=1))
        self.assertEqual(state['contract_version'], CONTRACT_VERSION)
        self.assertIn('core_version', state)
        self.assertIn('version', state)
        self.assertIn('actions', state)


if __name__ == '__main__':
    unittest.main()


class TestSessionSaveRestore(unittest.TestCase):
    def test_table_roundtrip_and_continue(self):
        import json
        from mjpilot.bridge import Table
        data_dir = tempfile.mkdtemp()
        t = Table(data_dir, level='normal', seed=42)
        for _ in range(3):
            t.auto_step()
        raw = json.dumps(t.save_state(), ensure_ascii=False)
        h = Table.from_state(json.loads(raw))
        self.assertEqual(json.loads(t.state()), json.loads(h.state()))
        for _ in range(3):
            t.auto_step()
            h.auto_step()
        self.assertEqual(json.loads(t.state()), json.loads(h.state()))
