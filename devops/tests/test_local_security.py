"""Non-destructive production architecture and mock-contract tests."""
import json
import pathlib
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]


class ProductionSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prod = yaml.safe_load((ROOT / 'compose.prod.yaml').read_text(encoding='utf-8'))
        cls.cloud = yaml.safe_load((ROOT / 'compose.cloud.yaml').read_text(encoding='utf-8'))

    def test_services_exist(self):
        self.assertTrue({'db', 'migrate', 'db-setup', 'backend', 'worker', 'frontend', 'caddy'} <= self.prod['services'].keys())

    def test_only_caddy_publishes_ports(self):
        self.assertEqual([name for name, cfg in self.prod['services'].items() if cfg.get('ports')], ['caddy'])

    def test_database_network_internal(self):
        self.assertTrue(self.prod['networks']['database_network']['internal'])
        self.assertNotIn('application_network', self.prod['services']['db']['networks'])
        self.assertNotIn('database_network', self.prod['services']['frontend']['networks'])

    def test_application_services_are_hardened(self):
        for name in ('backend', 'worker', 'frontend', 'caddy'):
            with self.subTest(service=name):
                svc = self.prod['services'][name]
                self.assertTrue(svc.get('read_only'))
                self.assertIn('ALL', svc.get('cap_drop', []))
                self.assertIn('no-new-privileges:true', svc.get('security_opt', []))
                self.assertTrue(svc.get('tmpfs'))
                self.assertGreater(float(svc.get('cpus', 0)), 0)
                self.assertTrue(svc.get('mem_limit'))
                self.assertNotIn(svc.get('user', ''), ('0', '0:0', 'root'))
                self.assertEqual(svc['logging']['options']['max-file'], '3')
        self.assertEqual(self.prod['services']['frontend']['user'], '101:101')
        self.assertEqual(self.prod['services']['caddy']['user'], '1000:1000')

    def test_separate_cloud_edge(self):
        self.assertEqual(self.cloud['services']['caddy']['profiles'], ['local-only'])
        self.assertTrue(self.cloud['networks']['edge_network']['external'])
        self.assertEqual(self.cloud['networks']['edge_network']['name'], 'docflow-edge')

    def test_database_storage_persistent(self):
        self.assertIn('postgres_data:/var/lib/postgresql/data', self.prod['services']['db']['volumes'])

    def test_local_cloud_secrets_not_in_git(self):
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertTrue('.env' in ignore)
        self.assertTrue('backups/' in ignore)


class ProviderMocks(unittest.TestCase):
    def test_offline_scenarios_are_synthetic_and_deterministic(self):
        base = ROOT / 'devops' / 'fixtures' / 'providers'
        required = {'gmail', 'graph', 'imap', 'eta'}
        fixtures = list(base.glob('*.json'))
        self.assertEqual({f.stem for f in fixtures}, required)
        for f in fixtures:
            with self.subTest(provider=f.stem):
                data = json.loads(f.read_text(encoding='utf-8'))
                self.assertEqual(data['provider'], f.stem)
                self.assertEqual(data['verification'], 'MOCK_VERIFIED')
                self.assertEqual(data['network_required'], False)
                self.assertTrue({'page_1', 'page_2', 'rate_limited', 'revoked', 'timeout', 'cursor_invalid', 'malformed', 'status_change'} <= set(data['scenarios']))
                for scenario in data['scenarios'].values():
                    self.assertIsInstance(scenario['status'], int)
                    self.assertIn('body', scenario)
                content = f.read_text(encoding='utf-8')
                self.assertNotIn('access_token', content)
                self.assertNotIn('refresh_token', content)


if __name__ == '__main__':
    unittest.main(verbosity=2)
