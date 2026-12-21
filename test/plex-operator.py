"""Isolated end-to-end controller fixture; never contact a cluster or forge."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import shutil
import subprocess as sp
import sys
import tempfile
import time
import yaml

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'ci/plex'))
import rollout as r


def git(*args):
    return sp.check_output(['git',*args]).decode().strip()


def commit():
    git('add','.')
    git('-c','user.name=fixture','-c','user.email=fixture@example.invalid','commit','-qm','fixture')
    return git('rev-parse','HEAD')


def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('unexpected release')


with tempfile.TemporaryDirectory() as tmp:
    os.chdir(tmp)
    git('init','-q')
    shutil.copytree(root/'ci/plex','ci/plex')
    digest = 'sha256:' + hashlib.sha256(b'fixture').hexdigest()
    Path('ci/plex/candidate.txt').write_text('linuxserver/plex:1.2.3.4-abcdef-ls1@'+digest)
    Path(r.CHART).mkdir(parents=True)
    values = Path(r.VALUES)
    values.write_text('global: {plexImage: {tag: old}, clusterplexVersion: 0.0.18}')
    reviewed = commit()
    values.write_text(values.read_text().replace('old','1.2.3@'+digest))
    revision = commit()
    a = SimpleNamespace(reviewed=reviewed,revision=revision,pr=1,pipeline=42,fork=[digest]*3)
    version, target, images = r.plan(a)
    assert len(images)==6
    values.write_text(values.read_text().replace('0.0.18','0.0.19'))
    a.revision = commit()
    rejects(lambda: r.plan(a))
    a.revision = revision
    original = r.run
    r.run = lambda *args,**kw: b'fixture' if args[0]=='skopeo' else original(*args,**kw)
    responses = {'pulls/1':dict(merged=True,base=dict(ref='master'),head=dict(sha=reviewed),merge_commit_sha=reviewed),
                 'commits/'+reviewed+'/status':dict(statuses=[dict(context='ci/woodpecker/pr/plex',status='success',target_url='https://ci.lajas.tech/repos/21/pipeline/42/1')]),
                 'branches/master':dict(commit=dict(id=revision))}
    r.api = responses.__getitem__
    r.evidence(a, images)
    rejects(lambda:r.evidence(a,dict(images,other='stale')))
    def pod(name, image):
        return dict(metadata=dict(name=name,uid='pod-id'),spec=dict(containers=[dict(args=['script',*target],image=image)]),
                    status=dict(phase='Running',conditions=[dict(type='Ready',status='True')],containerStatuses=[dict(ready=True,imageID=digest)]))
    r.pods = lambda s:[pod(s.split('=')[1],target[int(s.endswith('orchestrator'))])]
    op = dict(phase='Running',operation=dict(sync={}),syncResult=dict(revision=revision,resources=[dict(kind='Job',name=r.GATE,hookPhase='Running')]))
    r.application = lambda:dict(operationState=op,sync=dict(revision=revision,status='Synced'),health=dict(status='Healthy'))
    calls = []
    r.kube = lambda *args,**kwargs:calls.append(args)
    r.sessions = lambda:'idle'
    responses['branches/master']['commit']['id']=reviewed
    rejects(lambda:r.authorize(a,target,images))
    assert not calls
    responses['branches/master']['commit']['id']=revision
    r.authorize(a,target,images)
    assert len(calls)==1 and calls[0][-2]=='pod-id'
    op['phase']='Succeeded'
    metrics = iter([0,1])
    def kube(*args,**kwargs):
        if args[-1].endswith('/metrics'):
            n = next(metrics)
            return ('workers_active 1\nworker_load_tasks{worker_name="clusterplex-worker-0"} 0\n'
                    'worker_last_stats_timestamp_seconds{worker_name="clusterplex-worker-0"} '+str(time.time())+
                    f'\njobs_posted {n}\njobs_completed {n}\njobs_failed 0\n').encode()
        if args[-1].endswith('/identity'):
            return b'<MediaContainer version="1.2.3.4-abcdef" machineIdentifier="fixture"/>'
        if args[-1].endswith('/health'):
            return b'ok'
        assert b'TRANSCODE_OPERATING_MODE=remote' in kwargs['data']
        return original('ffmpeg','-v','error','-f','lavfi','-i','color=size=256x256:rate=10',
                        '-frames:v','10','-c:v','libx264','-f','h264','pipe:1')
    r.kube = kube
    r.post(a,version,target)
    print('Fixture only: simulated APIs, software H.264, real Git and ffprobe')
    os.chdir(root)
