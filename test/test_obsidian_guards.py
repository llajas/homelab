import os
from pathlib import Path
import subprocess as sp
import tempfile
import unittest

ATTACH = Path('charts/obsidian/hosted/attach.sh').resolve()


class Guards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.peer, self.vault, self.remote = (root / p for p in ('peer', 'vault', 'remote'))
        self.peer.mkdir()
        self.vault.mkdir()
        config = root / 'global'
        config.write_text('[core]\n hooksPath = /dev/null\n[user]\n name = Test\n email = test@example.invalid\n')
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(config))
        self.git(self.peer, 'init', '-b', 'main')
        (self.peer / '.gitignore').write_text('ignored.md\n!/.obsidian-hosted/\n!/.obsidian-hosted/**\n')
        (self.peer / '.obsidian').mkdir()
        (self.peer / '.obsidian/settings.json').write_text('inactive')
        self.git(self.peer, 'add', '.')
        self.git(self.peer, 'commit', '-m', 'base')
        self.git(self.peer, 'clone', '--bare', '.', self.remote)
        self.git(self.peer, 'remote', 'add', 'origin', self.remote)
        sp.run(['sh', ATTACH, self.remote], cwd=self.vault, env=self.env, check=True)

    def git(self, cwd, *args, reject=False):
        p = sp.run(['git', *args], cwd=cwd, env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, not reject, (args, p.stderr))
        return p.stdout.strip()

    def publish(self, path):
        target = self.peer / path
        target.parent.mkdir(exist_ok=True)
        target.write_text('remote')
        self.git(self.peer, 'add', '-f', path)
        self.git(self.peer, 'commit', '-m', 'incoming')
        self.git(self.peer, 'push', 'origin', 'main')

    def test_late_ignored(self):
        self.late_collision('ignored.md')

    def test_late_untracked(self):
        self.late_collision('ordinary.md')

    def late_collision(self, name):
        v = self.vault
        base = self.git(v, 'rev-parse', 'HEAD')
        self.publish(name)
        self.git(v, 'fetch')
        (v / name).write_bytes(b'local')
        for restart in (False, True):
            if restart:
                self.git(v, 'fetch')  # unchanged tracking ref
            self.git(v, 'merge', 'origin/main', reject=True)
            self.assertEqual((v / name).read_bytes(), b'local')
            self.assertEqual(self.git(v, 'rev-parse', 'HEAD'), base)
            self.assertEqual(self.git(v, 'ls-files', '--', name), '')
        self.git(v, 'add', '-A')
        if name == 'ignored.md':
            self.assertEqual(self.git(v, 'diff', '--cached', '--name-only'), '')
        self.git(v, 'commit', '-m', 'commit all', reject=True)
        self.git(v, 'push', reject=True)
        self.assertEqual(self.git(self.remote, 'show', 'main:' + name), 'remote')
        self.assertEqual((v / name).read_bytes(), b'local')

    def test_settings_change(self):
        self.publish('.obsidian/new-plugin.js')
        self.git(self.vault, 'fetch', reject=True)
        self.assertFalse((self.vault / '.obsidian/new-plugin.js').exists())

    def test_ignored_collision(self):
        note = self.vault / 'ignored.md'
        note.write_text('local')
        self.publish(note.name)
        self.git(self.vault, 'fetch', reject=True)
        self.git(self.vault, 'merge', 'origin/main')
        self.assertEqual(note.read_text(), 'local')
        note.unlink()
        self.git(self.vault, 'fetch')
        self.git(self.vault, 'merge', 'origin/main')
        self.assertEqual(note.read_text(), 'remote')
        self.assertFalse((self.vault / '.obsidian/settings.json').exists())
        self.git(self.vault, 'add', '-A')
        self.assertEqual(self.git(self.vault, 'diff', '--cached', '--name-only'), '')

    def test_hosted_collision(self):
        secret = self.vault / '.obsidian-hosted/data.json'
        secret.parent.mkdir()
        secret.write_text('private')
        self.git(self.vault, 'add', '-A', reject=True)
        self.publish('.obsidian-hosted/data.json')
        self.git(self.vault, 'fetch', reject=True)
        self.assertEqual(self.git(self.vault, 'rev-parse', 'origin/main'), self.git(self.vault, 'rev-parse', 'HEAD'))
        self.assertEqual(secret.read_text(), 'private')

    def test_publication(self):
        v = self.vault
        base = self.git(v, 'rev-parse', 'HEAD')
        blob = self.git(v, 'rev-parse', 'HEAD:.gitignore')
        for path, mode in [('link', '120000'), ('sub', '160000'), ('.trash/x', '100644'),
                           ('.obsidian/x', '100644'), ('.obsidian-hosted/x', '100644'), ('Hermes Test.md', '100644')]:
            with self.subTest(path=path):
                oid = base if mode == '160000' else blob
                self.git(v, 'update-index', '--add', '--cacheinfo', mode, oid, path)
                self.git(v, 'commit', '-m', 'unsafe', reject=True)
                self.git(v, 'commit', '--no-verify', '-m', 'unsafe')
                self.git(v, 'read-tree', base)
                self.git(v, 'commit', '--no-verify', '-m', 'clean tip')
                self.git(v, 'push', reject=True)
                self.assertEqual(self.git(self.remote, 'rev-parse', 'main'), base)
                self.git(v, 'reset', '--soft', base)
        (v / 'ok.md').write_text('ok')
        self.git(v, 'add', 'ok.md')
        self.git(v, 'commit', '-m', 'safe')
        self.git(v, 'push')
        self.assertEqual(self.git(self.remote, 'show', 'main:ok.md'), 'ok')
        self.assertFalse((v / '.obsidian/settings.json').exists())
        self.assertEqual(self.git(self.remote, 'show', 'main:.obsidian/settings.json'), 'inactive')


class Mounts(unittest.TestCase):
    def test_defaults_and_opt_in(self):
        import yaml
        spec = yaml.safe_load(Path('bootstrap/obsidian-appset/applicationset.yaml').read_text())['spec']
        source = spec['template']['spec']['source']
        row = next(r for r in spec['generators'][0]['list']['elements'] if r['instance'] == 'obsidian')
        self.assertEqual(set(source['helm']), {'releaseName', 'parameters'})
        cmd = ['helm', 'template', row['instance'], source['path'], '-n', row['instance']]
        for param in source['helm']['parameters']:
            if param['name'] in ('sync.enabled', 'appearance.enabled'):
                continue  # Exercise the chart default without the instance override.
            value = param['value']
            for key, item in row.items():
                value = value.replace('{{.' + key + '}}', str(item))
            cmd += ['--set', param['name'] + '=' + value]
        defaults = sp.check_output(cmd, text=True)
        for token in ('vault-sync', '.obsidian-hosted', 'guard.sh', "port: '2222'"):
            self.assertNotIn(token, defaults)
        docs = yaml.safe_load_all(sp.check_output(cmd + ['--set', 'sync.enabled=' + row['sync']]))
        pod = next(x for x in docs if x['kind'] == 'Deployment' and x['metadata']['name'] == 'desktop')['spec']['template']['spec']
        self.assertEqual(pod['initContainers'][0]['command'][-3:], ['true', 'true', 'false'])
        volumes = {v['name']: v for v in pod['volumes']}
        mounts = {c['name']: {m['name']: m for m in c['volumeMounts']} for c in pod['containers'] + pod['initContainers']}
        self.assertEqual(set(mounts), {'obsidian', 'initialize', 'mcp'})
        self.assertEqual(volumes['identity']['secret']['secretName'], 'vault-sync')
        self.assertEqual(mounts['obsidian']['identity'], {'name': 'identity', 'mountPath': '/identity', 'readOnly': True})
        self.assertNotIn('identity', mounts['initialize'])
        self.assertFalse({'identity', 'profile', 'settings', 'fallback'} & mounts['mcp'].keys())
        for name, folder in [('settings', '.obsidian-hosted'), ('fallback', '.obsidian')]:
            self.assertEqual(volumes[name]['emptyDir']['medium'], 'Memory')
            self.assertEqual(mounts['obsidian'][name]['mountPath'], '/config/Vault/' + folder)
