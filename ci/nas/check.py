"""Check the generated CRD and optionally compare against the reviewed release."""
import hashlib
from pathlib import Path
import sys

import yaml

N = 'nas-dependency-operator'
chart = Path('platform', N)
crd = next((chart / 'crds').glob('*.yaml'))
# Hash of the reviewed upstream CRD without local Argo annotations.
raw = crd.read_bytes()
for annotation in [b'    argocd.argoproj.io/sync-wave: "-3"\n',
                   b'    argocd.argoproj.io/sync-options: Prune=false,Delete=false\n']:
    raw = raw.replace(annotation, b'')
assert hashlib.sha256(raw).hexdigest() == '82ecccc2540596560694d93fd147d0e02a4199f7d9ab279e61a53e1b6b898565', 'stale CRD'
if len(sys.argv) > 1:
    assert yaml.safe_load(crd.read_bytes())['spec'] == yaml.safe_load(Path(sys.argv[1]).read_bytes())['spec']
