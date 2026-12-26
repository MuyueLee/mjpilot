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

    def test_rules_require_mapping(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'rules.yaml')
            for content in ('- cap_fan: 2', '[]', 'false', '0', 'solo'):
                with self.subTest(content=content):
                    with open(path, 'w', encoding='utf-8') as f:
                        f.write(content)
                    with self.assertRaisesRegex(SystemExit, '规则文件格式有误') as error:
                        load_rules(path)
                    self.assertIn(path, str(error.exception))

    def test_empty_rules_keep_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, 'rules.yaml')
            with open(path, 'w', encoding='utf-8') as f:
                f.write('# defaults only')
            self.assertEqual(load_rules(path), DEFAULT_RULES)

    def test_as_dict(self):
        self.assertEqual(set(DEFAULT_RULES.as_dict()), set(Rules.__dataclass_fields__))

if __name__ == '__main__':
    unittest.main()
