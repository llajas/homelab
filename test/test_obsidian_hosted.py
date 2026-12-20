import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

HOSTED = Path('charts/obsidian/hosted').resolve()


class Hosted(unittest.TestCase):
    def test_plugin(self):
        with tempfile.TemporaryDirectory() as d:
            settings = Path(d)
            plugins = settings / 'community-plugins.json'
            plugins.write_text('["obsidian-local-rest-api"]')
            self.assertTrue((HOSTED / 'plugin.py').is_file())
            sp.run([sys.executable, HOSTED / 'plugin.py', settings], check=True)
            self.assertEqual(json.loads(plugins.read_text()), ['obsidian-local-rest-api', 'obsidian-git'])
            plugin = settings / 'plugins/obsidian-git'
            self.assertEqual(json.loads((plugin / 'manifest.json').read_text())['version'], '2.45.0')
            opts = json.loads((plugin / 'data.json').read_text())
            self.assertEqual((opts['autoPullInterval'], opts['autoSaveInterval']), (5, 5))
            self.assertFalse(opts['differentIntervalCommitAndPush'] or opts['disablePush'])

    def test_checkout(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            vault, peer, bare = (root / p for p in ('Vault', 'peer', 'remote.git'))

            def git(path, *args, reject=False):
                result = sp.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                                 *args], cwd=path, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, not reject, result.stderr)
                return result.stdout.strip()

            git(root, 'init', '-b', 'main', 'peer')
            (peer / '.obsidian').mkdir()
            (peer / '.obsidian/community-plugins.json').write_text('["other"]')
            (peer / 'A note.md').write_text('first')
            git(peer, 'add', '.')
            git(peer, 'commit', '-m', 'initial')
            git(root, 'clone', '--bare', 'peer', 'remote.git')
            git(peer, 'remote', 'add', 'origin', str(bare))
            vault.mkdir()
            (vault / '.obsidian').mkdir()
            (vault / '.obsidian-hosted').mkdir()
            (vault / '.obsidian-hosted/data.json').write_text('private')
            pilot = vault / 'Hermes Test.md'
            pilot.write_text('local')
            self.assertTrue((HOSTED / 'attach.sh').is_file())
            sp.run(['sh', HOSTED / 'attach.sh', str(bare)], cwd=vault, check=True)
            self.assertFalse((vault / '.obsidian/community-plugins.json').exists())
            self.assertEqual(git(vault, 'status', '--porcelain'), '')
            (vault / 'A note.md').write_text('out')
            git(vault, 'add', '-A')
            git(vault, 'commit', '-m', 'out')
            git(vault, 'push')
            self.assertEqual(git(bare, 'show', 'main:A note.md'), 'out')
            self.assertEqual(git(bare, 'show', 'main:.obsidian/community-plugins.json'), '["other"]')
            git(peer, 'pull', 'origin', 'main')
            (peer / 'A note.md').write_text('in')
            git(peer, 'commit', '-am', 'in')
            git(peer, 'push', 'origin', 'main')
            git(vault, 'fetch')
            git(vault, 'merge', 'origin/main')
            self.assertEqual((vault / 'A note.md').read_text(), 'in')
            git(vault, 'add', '-f', '.obsidian-hosted/data.json', reject=True)
            self.assertEqual(git(vault, 'diff', '--cached', '--name-only'), '')
            git(vault, 'add', '-f', pilot.name)
            git(vault, 'commit', '-m', 'private', reject=True)
            (peer / pilot.name).write_text('collision')
            git(peer, 'add', '.')
            git(peer, 'commit', '-m', 'collision')
            git(peer, 'push', 'origin', 'main')
            git(vault, 'fetch', reject=True)
            self.assertEqual(pilot.read_text(), 'local')

    def test_opt_in(self):
        cmd = ['helm', 'template', 'obsidian', 'charts/obsidian']
        self.assertNotIn('vault-sync', sp.check_output(cmd, text=True))
        cmd += ['--set', 'sync.enabled=true']
        rendered = sp.check_output(cmd, text=True)
        self.assertIn('/config/Vault/.obsidian-hosted', rendered)
        self.assertIn('/items/homelab-obsidian-vault-sync', rendered)
        self.assertIn("port: '2222'", rendered)
        result = sp.run(cmd + ['--set', 'git.enabled=true'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('cannot combine', result.stderr)
