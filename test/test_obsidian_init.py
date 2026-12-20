import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

INIT = Path('/opt/hosted/init.py')

@unittest.skipUnless(INIT.is_file(), 'run inside the pinned desktop image')
class Setup(unittest.TestCase):
    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            config = root/'config'
            runtime = root/'runtime'
            runtime.mkdir()
            local = root/'settings'
            local.mkdir()
            def start(enabled):
                sp.run([sys.executable, '-B', INIT, config, local, runtime, enabled, enabled, 'false'],check=True)
            start('false')
            self.assertEqual(json.loads((local/'community-plugins.json').read_text()),[])
            note = config/'Vault'/'Example.md'
            note.write_text('fixture')
            start('true')
            self.assertEqual(json.loads((local/'community-plugins.json').read_text()),
                             ['obsidian-local-rest-api', 'obsidian-git'])
            git = json.loads((local/'plugins/obsidian-git/data.json').read_text())
            self.assertEqual((git['autoPullInterval'], git['autoSaveInterval']), (5, 5))
            self.assertFalse(git['differentIntervalCommitAndPush'] or git['disablePush'])
            key = (runtime/'key').read_text()
            data = local/'plugins/obsidian-local-rest-api/data.json'
            opts = json.loads(data.read_text())
            self.assertEqual(opts['bindingHost'],'127.0.0.1')
            self.assertFalse(opts['enableSignedUrls'])
            self.assertEqual(key,opts['apiKey'])
            self.assertFalse((note.parent/'.obsidian/plugins').exists())
            start('true')
            self.assertNotEqual(key,(runtime/'key').read_text())
            self.assertEqual(note.read_text(),'fixture')

if __name__ == '__main__':
    unittest.main()
