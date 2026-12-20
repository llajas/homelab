"""Apply a trusted release receipt after independent registry checks. Does not publish."""
import argparse
import json
from pathlib import Path
import re
import tempfile

import yaml

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('receipt', type=Path)
parser.add_argument('merge')
parser.add_argument('controller_digest')
parser.add_argument('agent_digest')
a = parser.parse_args()
d = json.loads(a.receipt.read_text())
pipeline = re.fullmatch(r'https://ci\.lajas\.tech/repos/6/pipeline/([1-9][0-9]*)', d['pipeline'])
if not pipeline or not re.fullmatch('[0-9a-f]{40}', a.merge) or d['commit'] != a.merge:
    parser.error('wrong merge or pipeline')
digests = [a.controller_digest, a.agent_digest]
if len(set(digests)) != 2 or not all(re.fullmatch('sha256:[0-9a-f]{64}', x) for x in digests):
    parser.error('need two different registry digests')
if int(pipeline[1]) <= 301:
    parser.error('legacy pipeline')
version = '0.0.' + pipeline[1]
refs = [f'registry.lajas.tech/{name}:{version}@{digest}' for name, digest in
        zip(('nas-dependency-operator', 'nas-agent'), digests)]
if d['ci_verified'] != refs:
    parser.error('CI pins do not match registry')
path = Path('platform/nas-dependency-operator/values.yaml')
text = path.read_text()
values = yaml.safe_load(text)
if values['image']['repository'] != 'registry.lajas.tech/nas-dependency-operator':
    parser.error('unexpected repository')
for section, key, new in [('image', 'tag', version + '@' + digests[0]), ('release', 'agent', refs[1])]:
    text, count = re.subn(rf'^  {key}: "[^"]*"$', f'  {key}: "{new}"', text, flags=re.M)
    if count != 1:
        parser.error('ambiguous pin; review formatting')
    values[section][key] = new
if yaml.safe_load(text) != values:
    parser.error('unexpected YAML changes')
with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
    f.write(text)
tmp = Path(f.name)
tmp.chmod(path.stat().st_mode & 0o777)
tmp.replace(path)
print(d['pipeline'], *refs, sep='\n')
