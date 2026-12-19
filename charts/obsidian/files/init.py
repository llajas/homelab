"""Set up the hosted vault. Never populate settings from a synced repository."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import time
import urllib.request

os.umask(0o077)
config, local, runtime = map(Path, sys.argv[1:4])
enabled = sys.argv[4] == 'true'
vault = config / 'Vault'
vault.mkdir(exist_ok=True, parents=True)
app = config / '.config' / 'obsidian'
app.mkdir(parents=True, exist_ok=True)
registry = app / 'obsidian.json'
if not registry.exists():
    registry.write_text(json.dumps({'vaults': {secrets.token_hex(8): {
        'path': '/config/Vault', 'ts': int(time.time() * 1000), 'open': True}}}))

plugin = 'obsidian-local-rest-api'
if enabled:
    dest = local / 'plugins' / plugin
    dest.mkdir(parents=True, exist_ok=True)
    release = f'https://github.com/coddingtonbear/{plugin}/releases/download/5.6.0/'
    for filename, expected in {
        'main.js': 'fbc84c28c35f16f531bfe89c8994e440613bf498bfc96fa747acd32cd653e67e',
        'manifest.json': '0686ebfc418b54ac271ef4f1149079eddd405947614474d5c5dfb3e730b27d6a',
        'styles.css': '86fc3abdee5de4a1b3f2b9b533a0c5483c0fd6c5dbbde244b679a63a7c679e59',
    }.items():
        with urllib.request.urlopen(release + filename, timeout=30) as response:
            content = response.read(16 * 1024 * 1024)
        if hashlib.sha256(content).hexdigest() != expected:
            raise SystemExit('Unexpected plugin checksum: ' + filename)
        (dest / filename).write_bytes(content)
    key = secrets.token_hex(32)
    (runtime / 'key').write_text(key)
    (dest / 'data.json').write_text(json.dumps({
        'apiKey': key, 'bindingHost': '127.0.0.1', 'enableInsecureServer': True,
        'insecurePort': 27123, 'enableSecureServer': False, 'enableSignedUrls': False}))
(local / 'community-plugins.json').write_text(json.dumps([plugin] if enabled else []))
