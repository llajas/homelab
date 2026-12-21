from pathlib import Path
import sys, tempfile, subprocess as sp, unittest

class Import(unittest.TestCase):
    def test_private_checkout(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/'repo'
            dst = Path(d)/'profile'
            dst.mkdir()
            def git(*args):
                sp.run(['git','-C',src,*args],check=True)
            sp.run(['git','init','-q','-b','main',src],check=True)
            (src/'A note.md').write_text('fixture')
            (src/'.obsidian').mkdir()
            (src/'.obsidian/plugins.json').write_text('untrusted')
            (src/'a-link').symlink_to('A note.md')
            git('add','.')
            git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture')
            cmd = ['sh','charts/obsidian/files/import.sh',str(src),str(dst)]
            self.assertNotEqual(sp.run(cmd).returncode,0)
            self.assertFalse((dst/'Vault').exists())
            git('rm','-q','a-link')
            git('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','safe')
            sp.run(cmd,check=True)
            note = dst/'Vault/A note.md'
            self.assertEqual(note.read_text(),'fixture')
            self.assertFalse((note.parent/'.obsidian').exists())
            self.assertFalse((note.parent/'.git').exists())
            note.write_text('local')
            sp.run(cmd,check=True)
            self.assertEqual(note.read_text(),'local')

if __name__ == '__main__':
    unittest.main()
