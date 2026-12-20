"""Offline promotion tests. No registry or working tree writes."""
import json
from pathlib import Path
import subprocess
import tempfile

import yaml

pin = Path(__file__).with_name('pin.py').resolve()
chart = Path('platform/nas-dependency-operator/values.yaml')
original = chart.read_bytes()
sha = 'a' * 40
pipeline = 'https://ci.lajas.tech/repos/6/pipeline/123456'
images = ['registry.lajas.tech/' + name + ':0.0.123456@sha256:' + h * 64
          for name, h in [('nas-dependency-operator', 'a'), ('nas-agent', 'b')]]
receipt = dict(commit=sha, pipeline=pipeline, ci_verified=images)
assert pin.exists(), 'paired release helper missing'
with tempfile.TemporaryDirectory() as d:
    target = Path(d, chart)
    target.parent.mkdir(parents=True)
    for candidate, expect in [(dict(receipt, commit='c'*40), False), (dict(receipt, pipeline=pipeline+'7'), False),
                              (dict(receipt, ci_verified=images[::-1]), False), (dict(receipt, ci_verified=images[:1]), False),
                              (dict(receipt, ci_verified=[images[0], images[1].replace('123456', '123457')]), False),
                              (dict(receipt, ci_verified=[images[0], images[1][:-1]]), False),
                              (receipt, False), (receipt, True)]:
        target.write_bytes(original)
        Path(d, 'receipt').write_text(json.dumps(candidate))
        digests = [x.split('@')[1] for x in images]
        if candidate is receipt and not expect:
            digests.reverse()
        proc = subprocess.run(['python3', str(pin), 'receipt', sha, *digests], cwd=d, capture_output=True)
        assert (proc.returncode == 0) == expect, proc.stderr
        if not expect:
            assert target.read_bytes() == original
        else:
            expected = yaml.safe_load(original)
            expected['release']['agent'] = images[1]
            expected['image']['tag'] = images[0].split(':', 1)[1]
            assert yaml.safe_load(target.read_bytes()) == expected
print('Release pair: positive and rejection cases passed')
