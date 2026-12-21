"""Trusted operator only. No merge, git write, sync or persistent credential."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import time
import urllib.request

import yaml

HERE = Path(__file__).resolve().parent
CHART = 'apps/clusterplex'
VALUES = CHART + '/values.yaml'
GATE = 'plex-release-gate'


def require(ok):
    if not ok:
        raise ValueError('release mismatch')


def run(*cmd, data=None, timeout=20):
    return sp.check_output(cmd, input=data, timeout=timeout, stderr=sp.DEVNULL)


def kube(*cmd, ns='clusterplex', **kwargs):
    return run('kubectl', '-n', ns, *cmd, **kwargs)


def api(path):
    url = 'https://git.lajas.tech/api/v1/repos/ops/homelab/' + path
    with urllib.request.urlopen(urllib.request.Request(url, headers={'Cache-Control':'no-cache'}), timeout=10) as r:
        require(r.url == url and r.status == 200 and not r.headers.get('Age'))
        return json.load(r)


def qualified(statuses, pipeline):
    checks = [s for s in statuses if s['context'] == 'ci/woodpecker/pr/plex']
    return (len(checks) == 1 and checks[0]['status'] == 'success' and
            bool(re.fullmatch(rf'https://ci\.lajas\.tech/repos/21/pipeline/{pipeline}/\d+', checks[0]['target_url'])))


def plan(a):
    for sha in (a.reviewed, a.revision):
        require(re.fullmatch('[a-f0-9]{40}', sha))
    diff = run('git','diff','--no-renames','--name-only', a.reviewed, a.revision, '--',
               CHART, 'ci/plex', '.woodpecker/plex.yaml').decode().splitlines()
    require(diff in ([], [VALUES]))
    def show(sha, path):
        return run('git', 'show', sha + ':' + path)
    for path in ['sessions.js', 'rollout.py', 'nvenc.sh']:
        require(show(a.revision, 'ci/plex/' + path) == (HERE / path).read_bytes())
    candidate = show(a.reviewed, 'ci/plex/candidate.txt').decode().strip()
    version, short, digest = re.fullmatch(
        r'linuxserver/plex:((\d+\.\d+\.\d+)\.\d+-[0-9a-f]+)-ls\d+@(sha256:[a-f0-9]{64})', candidate).groups()
    before = yaml.safe_load(show(a.reviewed, VALUES))
    before['global']['plexImage']['tag'] = short + '@' + digest
    require(before == yaml.safe_load(show(a.revision, VALUES)))
    fork = before['global']['clusterplexVersion']
    require(re.fullmatch(r'\d+\.\d+\.\d+', fork))
    registry = 'registry.lajas.tech/clusterplex-'
    images = {tag:digest for tag in ('docker.io/' + candidate.split('@')[0],
              'docker.io/linuxserver/plex:' + short, 'docker.io/linuxserver/plex:version-' + version)}
    for role, pin in zip(['orchestrator','pms-dockermod','worker-dockermod'], a.fork, strict=True):
        require(re.fullmatch('sha256:[a-f0-9]{64}', pin))
        images[registry + role + ':' + fork] = pin
    return version, ['linuxserver/plex:' + short + '@' + digest, registry + 'orchestrator:' + fork], images


def evidence(a, images):
    pr = api('pulls/' + str(a.pr))
    require(pr['merged'] is True and pr['base']['ref'] == 'master' and pr['head']['sha'] == a.reviewed)
    run('git','merge-base','--is-ancestor',pr['merge_commit_sha'],a.revision)
    require(qualified(api('commits/' + a.reviewed + '/status')['statuses'], a.pipeline))
    for tag, pin in images.items():
        raw = run('skopeo','inspect','--raw','docker://' + tag, timeout=30)
        require('sha256:' + hashlib.sha256(raw).hexdigest() == pin)


def application():
    return json.loads(kube('get','application.argoproj.io/clusterplex','-ojson',ns='argocd'))['status']


def pods(selector):
    return json.loads(kube('get','pods','-l',selector,'-ojson'))['items']


def ready(p):
    return (not p['metadata'].get('deletionTimestamp') and p['status']['phase'] == 'Running' and
            any(c['type']=='Ready' and c['status']=='True' for c in p['status']['conditions']))


def pms():
    p, = pods('app.kubernetes.io/name=pms')
    require(ready(p))
    return p['metadata']['name']


def sessions():
    try:
        return kube('exec','-i',pms(),'-c','clusterplex-pms','--','node','-',
                    data=(HERE/'sessions.js').read_bytes(),timeout=7).decode().strip()
    except Exception:
        return 'unknown'


def attempt(sample, current, send):
    if sample() != 'idle' or not current():
        return False
    issued = time.time()
    if sample() != 'idle' or not 0 <= time.time() - issued < 5:
        return False
    send(issued)
    return True


def authorize(a, target, images):
    gate = {}
    def current():
        evidence(a, images)
        p, = pods('batch.kubernetes.io/job-name=' + GATE)
        require(ready(p) and p['spec']['containers'][0]['args'][1:] == target)
        gate.update(p['metadata'])
        status = application()
        op = status['operationState']
        require(op['phase']=='Running' and not op['operation']['sync'].get('resources'))
        require(status['sync']['revision'] == op['syncResult']['revision'] == a.revision)
        require(any(r['kind']=='Job' and r['name']==GATE and r.get('hookPhase')=='Running'
                    for r in op['syncResult']['resources']))
        require(api('branches/master')['commit']['id'] == a.revision)
        return True

    def send(issued):
        # Never retry a write with uncertain outcome. The hook validates UID and age too.
        kube('exec',gate['name'],'-c','gate','--','python','-I','-c',
             'import os,sys; from pathlib import Path; p=Path("/run/gate/new"); '
             'p.write_text(" ".join(sys.argv[1:])); p.rename("/run/gate/allow")',
             gate['uid'],str(issued),timeout=5)

    for _ in range(360):
        if attempt(sessions, current, send):
            print('Released; waiting for Argo verification', flush=True)
            return
        print('Playback or unknown; deferred', flush=True)
        time.sleep(30)
    raise TimeoutError()


def post(a, version, target):
    for _ in range(120):
        status = application()
        op = status['operationState']
        require(op['syncResult']['revision'] == a.revision and op['phase'] in ('Running','Succeeded'))
        if op['phase']=='Succeeded' and status['health']['status']=='Healthy' and status['sync']['status']=='Synced':
            break
        time.sleep(10)
    else:
        raise TimeoutError()
    for role, image in zip(['pms','worker','orchestrator'], [*target[:1],*target], strict=True):
        pod, = pods('app.kubernetes.io/name=' + role)
        require(ready(pod) and pod['spec']['containers'][0]['image']==image)
        state, = pod['status']['containerStatuses']
        require(state['ready'] and state['imageID'].endswith(image.split('@')[-1] if '@' in image else a.fork[0]))
    server = pms()
    def get(url):
        return kube('exec',server,'--','curl','-fsS','--max-time','5',url).decode()
    identity = get('http://clusterplex-pms:32400/identity')
    require(f'version="{version}"' in identity and re.search(r'machineIdentifier="[^"]+"', identity))
    url = 'http://clusterplex-orchestrator:3500/'
    get(url+'health')
    for _ in range(30):
        metrics = get(url+'metrics')
        if re.search(r'^workers_active 1$',metrics,re.M) and 'worker_last_stats_timestamp_seconds{' in metrics:
            break
        time.sleep(5)
    else:
        raise TimeoutError()
    stamp = re.search(r'^worker_last_stats_timestamp_seconds\{worker_name="clusterplex-worker-0"\} ([\d.]+)$',metrics,re.M)
    require(0 <= time.time()-float(stamp[1]) < 120)
    print('Argo, pods, identity and worker registration passed', flush=True)
    if not re.search(r'^worker_load_tasks\{worker_name="clusterplex-worker-0"\} 0$',metrics,re.M) or sessions()!='idle':
        sys.exit('NVENC pending: busy or unknown; rerun --post-only when idle')
    data = kube('exec','-i',server,'--','s6-setuidgid','abc','sh','-se',data=(HERE/'nvenc.sh').read_bytes(),timeout=40)
    stream, = json.loads(run('ffprobe','-v','error','-count_frames','-show_entries',
        'stream=codec_name,width,height,nb_read_frames','-of','json','pipe:0', data=data))['streams']
    require(stream==dict(codec_name='h264',width=256,height=256,nb_read_frames='10'))
    def counter(text, name):
        return int(re.search(rf'^{name} (\d+)$',text,re.M)[1])
    after = get(url+'metrics')
    for name in ('jobs_posted','jobs_completed'):
        require(counter(after,name) > counter(metrics,name))
    require(counter(after,'jobs_failed') == counter(metrics,'jobs_failed'))
    print('Remote-only NVENC passed')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pr',type=int,required=True)
    parser.add_argument('--pipeline',type=int,required=True)
    parser.add_argument('--reviewed',required=True)
    parser.add_argument('--revision',required=True)
    parser.add_argument('--fork',nargs=3,required=True,metavar=('ORCH','PMS','WORKER'))
    parser.add_argument('--post-only',action='store_true')
    a = parser.parse_args()
    version, target, images = plan(a)
    if not a.post_only:
        authorize(a, target, images)
    post(a, version, target)


if __name__=='__main__':
    try:
        main()
    except Exception as error:
        print('Rollout check failed:', type(error).__name__, file=sys.stderr)
        alert = [{'labels':dict(alertname='ClusterPlexReleaseFailed',namespace='grafana',service='clusterplex',severity='warning'),
                  'annotations':dict(summary='Plex release check failed; inspect Argo and operator output before retrying')}]
        try:
            kube('create','--raw','/api/v1/namespaces/monitoring-system/services/http:monitoring-system-kube-pro-alertmanager:http-web/proxy/api/v2/alerts',
                 '-f','-',data=json.dumps(alert).encode())
        except Exception:
            print('Alertmanager submission failed; notify manually',file=sys.stderr)
        sys.exit(1)
