import importlib.util
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
ci = root / 'ci/plex'
chart = root / 'apps/clusterplex'
probe = ci / 'sessions.js'
assert probe.exists(), 'missing authenticated session probe'
for status, age, body, result in [
    (200, 0, '{"MediaContainer":{"size":0}}', 'idle'),
    (200, 0, '{"MediaContainer":{"size":1,"Metadata":[{"state":"paused"}]}}', 'busy'),
    (200, 0, '{"MediaContainer":{"size":1,"Metadata":[{"directPlay":true}]}}', 'busy'),
    (200, 0, '{"MediaContainer":{"size":0,"Metadata":[{}]}}', 'unknown'),
    (200, 0, '{"MediaContainer":{"size":false}}', 'unknown'),
    (200, 0, '{"MediaContainer":{"size":2,"size":0}}', 'unknown'),
    (200, 0, '{}', 'unknown'), (200, 0, 'bad', 'unknown'),
    (401, 0, '{"MediaContainer":{"size":0}}', 'unknown'),
    (200, 30, '{"MediaContainer":{"size":0}}', 'unknown'),
]:
    script = '''const check = require('./sessions.js');
    console.log(check(+process.argv[1], Date.now()-1000*process.argv[2],process.argv[3]))'''
    assert subprocess.check_output(['node','-e',script,str(status),str(age),body], cwd=ci, text=True).strip() == result
print('session contract passed')


def load(path):
    assert path.exists(), f'missing {path.name}'
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gate = load(chart / 'files/gate.py')
target = ['new', 'new', 'fork']
assert not gate.required([None]*3, target)  # first install
assert not gate.required(target, target)  # unrelated sync
assert not gate.required([None, 'new', 'fork'], target)  # restore missing PMS
for old in [['old','old','fork'], ['new','old','fork'], ['new','new','old'], [None,'old','fork']]:
    assert gate.required(old, target)
assert gate.valid('pod-a 101', 'pod-a', 102)
assert not gate.valid('pod-a 101', 'pod-b', 102)
assert not gate.valid('pod-a 101', 'pod-a', 111)
assert not gate.valid('pod-a 111', 'pod-a', 101)
from unittest.mock import patch
import os
import tempfile
import time
with tempfile.TemporaryDirectory() as tmp:
    ticket = Path(tmp)/'allow'
    with patch.object(gate, 'Path', return_value=ticket), patch.dict(os.environ, POD_UID='fixture'):
        with patch.object(gate, 'image', side_effect=['old','old','fork']), patch.object(gate.time, 'sleep', side_effect=lambda _:ticket.write_text('fixture '+str(time.time()))) as wait:
            gate.main('new','fork')
            wait.assert_called_once()
        with patch.object(gate, 'image', side_effect=['old','old','fork']):
            ticket.write_text('fixture 1')
            try:
                gate.main('new','fork')
            except SystemExit as failure:
                assert 'Expired' in str(failure)
            else:
                raise AssertionError('stale ticket accepted')
print('gate contract passed')

release = load(ci / 'rollout.py')
for samples, current, expected in [
    (['busy'], True, False), (['unknown'], True, False),
    (['idle', 'busy'], True, False), (['idle','unknown'], True, False),
    (['idle','idle'], False, False), (['idle','idle'], True, True),
]:
    sent = []
    release.attempt(lambda: samples.pop(0), lambda: current, sent.append)
    assert bool(sent) == expected
calls = []
states = iter(['busy','idle','busy','idle','idle'])
for _ in range(3):
    release.attempt(lambda: next(states), lambda: True, calls.append)
assert len(calls) == 1
assert release.qualified([{'context':'ci/woodpecker/pr/plex','status':'success','target_url':'https://ci.lajas.tech/repos/21/pipeline/42/1'}], 42)
for context,state in [('ci/woodpecker/pr/plex','failure'),('ci/woodpecker/pr/other','success')]:
    assert not release.qualified([{'context':context,'status':state,'target_url':'https://ci.lajas.tech/repos/21/pipeline/42/1'}],42)
print('race, deferral, resume and CI checks passed')
