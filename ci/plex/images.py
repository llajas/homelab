"""Resolve immutable inputs once, then unpack the selected linux/amd64 images."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

import yaml


def digest(ref):
    raw = sp.check_output(['skopeo', 'inspect', '--retry-times', '3', '--raw', 'docker://' + ref])
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def require(ok, detail):
    if not ok:
        raise SystemExit(detail)


candidate, chart, work = map(Path, sys.argv[1:])
ref = candidate.read_text().strip()
pattern = r'linuxserver/plex:((\d+\.\d+\.\d+)\.\d+-[0-9a-f]+)-ls\d+@(sha256:[a-f0-9]{64})'
match = re.fullmatch(pattern, ref)
require(match, 'Expected one complete LinuxServer release with index digest')
version, short, pin = match.groups()
values = yaml.safe_load(chart.read_text())['global']
fork = values['clusterplexVersion']
require(re.fullmatch(r'\d+\.\d+\.\d+', fork), 'Invalid fork release')
require(values['plexImage']['repository'] == 'linuxserver/plex', 'Unexpected Plex repository')
# Floating aliases can advance while the immutable build remains deployed.
files = json.loads(os.environ.get('CI_PIPELINE_FILES') or '[]')
tooling = isinstance(files, list) and '.woodpecker/plex.yaml' in files and all(
    path.startswith('.woodpecker/') or path == 'ci/plex/images.py' for path in files)
tags = [ref.split('@')[0]]
if not tooling:
    tags.extend(['linuxserver/plex:' + short, 'linuxserver/plex:version-' + version])
for tag in tags:
    require(digest('docker.io/' + tag) == pin, 'Stale or mismatched alias: ' + tag)
print('PMS and worker:', ref, 'promotion:', short + '@' + pin, 'fork:', fork, flush=True)
images = {'plex': 'docker.io/linuxserver/plex@' + pin}
for role in ['orchestrator', 'pms', 'worker']:
    repo = 'registry.lajas.tech/clusterplex-' + role
    if role != 'orchestrator':
        repo += '-dockermod'
        require(values['clusterplexImages'][role + 'DockerMod'] == repo, 'Unexpected mod')
    images[role] = repo + '@' + digest(repo + ':' + fork)
render = list(yaml.safe_load_all(Path('.plex-render').read_text()))
containers = [c['image'] for obj in render if obj and obj['kind'] in ('Deployment', 'StatefulSet')
              for c in obj['spec']['template']['spec']['containers']]
require(containers.count('linuxserver/plex:' + short + '@' + pin) == 2, 'PMS/worker pin drift')
require('registry.lajas.tech/clusterplex-orchestrator:' + fork in containers, 'Orchestrator drift')
mods = [obj['data']['DOCKER_MODS'] for obj in render if obj and 'DOCKER_MODS' in (obj.get('data') or {})]
for role in ('pms', 'worker'):
    require(images[role].split('@')[0] + ':' + fork in mods, 'Mod drift: ' + role)
for role, image in images.items():
    print(role, image, flush=True)
    layout = 'oci:' + str(work / (role + '.oci')) + ':ci'
    sp.run(['skopeo', '--override-arch', 'amd64', 'copy', '--quiet', '--retry-times', '3',
            'docker://' + image, layout], check=True)
    sp.run(['umoci', 'unpack', '--rootless', '--image', layout[4:], work / role], check=True)
config = json.loads((work / 'plex/config.json').read_text())
require(config['annotations']['org.opencontainers.image.version'] == ref.split('@')[0].split(':')[1], 'OCI version mismatch')
(work / 'version').write_text(version + '\n')
(work / 'images').write_text('\n'.join(images.values()) + '\n')
