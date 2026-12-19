import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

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
                sp.run([sys.executable, 'charts/obsidian/files/init.py',str(config),str(local),str(runtime),enabled],check=True)
            start('false')
            self.assertEqual(json.loads((local/'community-plugins.json').read_text()),[])
            note = config/'Vault'/'Example.md'
            note.write_text('fixture')
            start('true')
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
