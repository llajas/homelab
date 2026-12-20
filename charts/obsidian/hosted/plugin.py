"""Install Git alongside the chart-managed plugins in memory, never from the vault."""
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

settings = Path(sys.argv[1])
plugins = settings / 'community-plugins.json'
dest = settings / 'plugins/obsidian-git'
dest.mkdir(parents=True, exist_ok=True)
release = 'https://github.com/Vinzent03/obsidian-git/releases/download/2.45.0/'
for asset, digest in {
    'main.js': '5254eb00e0340bc51040ec35d90bdbb56b0a838d32d107bd259ca9d6a89cefd7',
    'manifest.json': '7b2ad18cbd77e197b983e643a1d85052ed831e672259805a65d646f35748e2e3',
    'styles.css': 'fba5d58915b034f9a16662c75ebea8ee1df1ba1d4441af0b022981d59827bb36',
}.items():
    with urllib.request.urlopen(release + asset, timeout=30) as response:
        data = response.read(16 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit('Unexpected Obsidian Git checksum: ' + asset)
    (dest / asset).write_bytes(data)
(dest / 'data.json').write_text(json.dumps({
    'autoSaveInterval': 5, 'autoPullInterval': 5, 'differentIntervalCommitAndPush': False,
    'disablePush': False, 'pullBeforePush': True, 'importShellEnvironment': False,
}))
plugins.write_text(json.dumps(json.loads(plugins.read_text()) + ['obsidian-git']))
