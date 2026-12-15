import unittest, sys, tempfile, os
sys.path.insert(0, '.')
from mjpilot.core.rules import Rules, DEFAULT_RULES
from mjpilot.cli.app import load_rules

class TestRules(unittest.TestCase):
    def test_defaults_match_v7(self):
        self.assertEqual(DEFAULT_RULES.cap_fan, 3)
        self.assertEqual(DEFAULT_RULES.pig_points, 8)
        self.assertTrue(DEFAULT_RULES.multi_ron)
        self.assertEqual(DEFAULT_RULES.kong_an, 2)
        self.assertEqual(DEFAULT_RULES.kong_add, 1)
        self.assertEqual(DEFAULT_RULES.kong_direct, 2)
        self.assertEqual(DEFAULT_RULES.selfdraw_bonus, 1)

    def test_repo_yaml_loads(self):
        r = load_rules('mjpilot/rules.yaml')
        self.assertEqual(r, DEFAULT_RULES)

    def test_unknown_key_ignored(self):
        with tempfile.NamedTemporaryFile('w', suffix='.yaml', delete=False) as f:
            f.write('cap_fan: 2\nbogus: 1\n')
            path = f.name
        try:
            r = load_rules(path)
            self.assertEqual(r.cap_fan, 2)
        finally:
            os.unlink(path)

    def test_as_dict(self):
        self.assertEqual(set(DEFAULT_RULES.as_dict()), set(Rules.__dataclass_fields__))

if __name__ == '__main__':
    unittest.main()
