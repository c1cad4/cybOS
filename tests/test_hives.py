import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cyb


class HivePilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.core = {'name': 'CybCore', 'commit': 'a' * 40}
        self.zero = {'name': 'ROBOTCYB-ZERO', 'commit': 'b' * 64}
        self.lock([self.core, self.zero])

    def lock(self, pins):
        (self.home / 'ecosystem.lock.json').write_text(json.dumps({'pilots': {'hives': pins}}))

    def test_rejects_incomplete_unexpected_and_duplicate_repositories_before_fetch(self):
        with patch('cyb.bootstrap') as fetch:
            for pins in (None, [], [self.core], [self.zero, self.core, self.core],
                         [self.core, None], [self.core, dict(self.zero, name='other')],
                         [self.core, dict(self.zero, commit='a' * 63)],
                         [self.zero, dict(self.core, commit='b' * 41)]):
                with self.subTest(pins=pins), self.assertRaises(ValueError):
                    self.lock(pins)
                    cyb.check_hives(self.home)
            fetch.assert_not_called()

    def test_missing_or_old_node_fails_before_fetch(self):
        for node in (None, 'node'):
            with patch('cyb.shutil.which', return_value=node), patch('cyb.bootstrap') as fetch, \
                    patch('cyb.subprocess.check_output', return_value='22\n'):
                with self.assertRaisesRegex(cyb.SetupError, 'Node.js 24'):
                    cyb.check_hives(self.home)
                fetch.assert_not_called()

    @patch('cyb.shutil.which', return_value='node')
    @patch('cyb.subprocess.check_output', return_value='24\n')
    def test_published_lock_verifies_both_revisions_before_running_in_disposable_tree(self, *_):
        calls = []
        def boot(root, pins, verify=False):
            self.assertTrue(root.is_dir())
            self.assertEqual({p['name']: len(p['commit']) for p in pins},
                             {'CybCore': 40, 'ROBOTCYB-ZERO': 64})
            calls.append(('verify' if verify else 'fetch', root))

        def run(command, target, env):
            self.assertNotIn('TELEGRAM_BOT_TOKEN', env)
            calls.append((target.name, target.parent))
            return 0

        with patch('cyb.bootstrap', side_effect=boot), patch('cyb.run_command', side_effect=run), \
                patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': 'fixture'}):
            self.assertEqual(cyb.main(['--root', str(self.home), 'check-hives']), 0)
        self.assertEqual([name for name, _ in calls],
                         ['fetch', 'verify', 'CybCore', 'ROBOTCYB-ZERO', 'ROBOTCYB-ZERO'])
        root = calls[0][1]
        self.assertTrue(all(path == root for _, path in calls))
        self.assertNotEqual(root, self.home)
        self.assertFalse(root.exists())

    @patch('cyb.shutil.which', return_value='node')
    @patch('cyb.subprocess.check_output', return_value='24\n')
    def test_pin_mismatch_runs_nothing_and_cleans_up(self, *_):
        with patch('cyb.bootstrap', side_effect=[None, ValueError('wrong revision')]) as boot, \
                patch('cyb.run_command') as run:
            with self.assertRaisesRegex(ValueError, 'wrong revision'):
                cyb.check_hives(self.home)
            run.assert_not_called()
            self.assertFalse(boot.call_args.args[0].exists())

    @patch('cyb.shutil.which', return_value='node')
    @patch('cyb.subprocess.check_output', return_value='24\n')
    def test_nonzero_exit_stops_checks_and_preserves_local_checkout(self, *_):
        local = self.home / 'CybCore'
        local.mkdir()
        marker = local / 'uncommitted'
        marker.write_text('my change')
        with patch('cyb.bootstrap') as boot, patch('cyb.run_command', side_effect=[0, 7]) as run:
            self.assertEqual(cyb.check_hives(self.home), 7)
            self.assertEqual(run.call_count, 2)
            self.assertFalse(boot.call_args.args[0].exists())
            self.assertEqual(marker.read_text(), 'my change')

    def test_no_fallback_from_missing_farm_lock_to_earlier_hives(self):
        with patch('cyb.bootstrap') as fetch, self.assertRaisesRegex(cyb.SetupError, 'farm pilot'):
            cyb.check_farm(self.home)
        fetch.assert_not_called()

    def test_valid_length_with_wrong_repository_format_stops_before_fetch(self):
        bad = [dict(self.core, commit=self.zero['commit']), dict(self.zero, commit=self.core['commit'])]
        self.lock(bad)
        with patch('cyb.bootstrap') as fetch, self.assertRaisesRegex(cyb.SetupError, 'SHA-256'):
            cyb.check_hives(self.home)
        fetch.assert_not_called()

    @patch('cyb.shutil.which', return_value='node')
    @patch('cyb.subprocess.check_output', return_value='24\n')
    def test_current_farm_runs_both_workers_and_handover_checks_without_service_keys(self, *_):
        with patch('cyb.bootstrap') as boot, patch('cyb.run_command', return_value=0) as run, \
                patch.dict(os.environ, {'TELEGRAM_BOT_TOKEN': 'test', 'GUARD_TOKEN': 'test',
                                        'CLOUDFLARE_API_TOKEN': 'test', 'NODE_OPTIONS': 'test'}):
            self.assertEqual(cyb.main(['--root', str(self.home), 'check-farm']), 0)
        root, pins = boot.call_args.args
        self.assertTrue(boot.call_args.kwargs['verify'])
        lock = json.loads((cyb.REPO_DIR / 'ecosystem.lock.json').read_text())
        self.assertEqual(pins, lock['pilots']['farm'])
        self.assertEqual(run.call_count, 6)
        commands = []
        for call in run.call_args_list:
            command, folder = call.args
            commands.extend(command)
            self.assertEqual(folder.parent, root)
            for key in ['TELEGRAM_BOT_TOKEN', 'GUARD_TOKEN', 'CLOUDFLARE_API_TOKEN', 'NODE_OPTIONS']:
                self.assertNotIn(key, call.kwargs['env'])
            if command[0] == 'node':
                self.assertIn('--permission', command)
                self.assertIn('--allow-fs-read=.', command)
        for required in ['test/agent-room.test.js', 'test/guard.test.js', 'tests.test_farm_orders', 'test/staging-pilot.test.js', 'test/project-quotes.test.js',
                         'test/farm-orders.test.js', 'scripts/check-hive-mission.py', 'scripts/check-farm-orders.py']:
            self.assertIn(required, commands)
        self.assertFalse(root.exists())

    @patch('cyb.shutil.which', return_value='node')
    @patch('cyb.subprocess.check_output', return_value='24\n')
    def test_sunday_failure_stops_farm_pilot_and_cleans_up(self, *_):
        with patch('cyb.bootstrap') as boot, patch('cyb.run_command', side_effect=[0, 0, 0, 5]) as run:
            self.assertEqual(cyb.main(['check-farm']), 5)
            self.assertIn('test/staging-pilot.test.js', run.call_args.args[0])
            self.assertFalse(boot.call_args.args[0].exists())

    @patch('cyb.shutil.which', return_value='node')
    @patch('cyb.subprocess.check_output', return_value='24\n')
    def test_failed_guard_preflight_stops_before_orders_and_cleans_up(self, *_):
        with patch('cyb.bootstrap'), patch('cyb.run_command', side_effect=[0, 0, 0, 0, 7]) as run:
            self.assertEqual(cyb.main(['check-farm']), 7)
            self.assertIn('--test-name-pattern=readiness', run.call_args.args[0])
            self.assertIn('test/guard.test.js', run.call_args.args[0])
            self.assertFalse(run.call_args.args[1].parent.exists())
