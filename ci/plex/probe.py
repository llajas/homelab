"""Run the published entrypoints with fresh state and worker-only media."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

os.chdir(sys.argv[1])
processes = []
server = '/usr/lib/plexmediaserver/Plex Media Server'
transcoder = '/usr/lib/plexmediaserver/Plex Transcoder'
version = Path('version').read_text().strip()


def start(role, *args):
    orch = role == 'orchestrator'
    spec = json.loads(Path('orchestrator/config.json' if orch else 'plex/config.json').read_text())['process']
    root = Path(role, 'rootfs' if orch else 'runtime').resolve()
    env = dict(item.split('=', 1) for item in spec['env'])
    env.update(HOME='/tmp', HOSTNAME='ci-' + role, EAE_SUPPORT='0', LOCAL_RELAY_ENABLED='0',
               PMS_IP='127.0.0.1', TRANSCODE_OPERATING_MODE='remote', ORCHESTRATOR_URL='http://127.0.0.1:3500')
    env['TMPDIR'] = '/tmp'

    def enter():
        if orch or args[0] == transcoder:
            os.chroot(root)
            os.chdir('/app' if orch else '/job')
        os.setgroups([])
        os.setgid(1000)
        os.setuid(65532 if orch else 1000)

    cmd = spec['args'] if orch else list(args)
    if role == 'pms' and args == (server,):
        cmd = ['proot', '-r', str(root), '-b', '/dev', '-b', '/proc', '-w', '/job', server]
    with open(role + '.log', 'ab') as log:
        p = sp.Popen(cmd, preexec_fn=enter,
                     env=env, start_new_session=True, stdout=log, stderr=log)
    processes.append(p)
    return p


def get(path):
    with urllib.request.urlopen('http://127.0.0.1:' + path, timeout=2) as response:
        return response.read().decode()


def metrics():
    return dict(re.findall(r'^(workers_active|jobs_posted|jobs_succeeded|jobs_failed) (\d+)$', get('3500/metrics'), re.M))


def wait(check, name):
    for _ in range(120):
        if any(p.poll() is not None for p in services):
            raise SystemExit('service exited during ' + name)
        try:
            if check():
                print('PASS', name, flush=True)
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit('timeout: ' + name)


try:
    services = [start('orchestrator'), start('pms', server)]
    wait(lambda: get('3500/health'), 'orchestrator health')
    wait(lambda: ET.fromstring(get('32400/identity')).get('version') == version, 'PMS ' + version)
    services.append(start('worker', server))
    wait(lambda: metrics().get('workers_active') == '1', 'worker registered')
    media = Path('worker/runtime/job')
    data = os.urandom(16000)
    (media / 'in.raw').write_bytes(data)
    job = start('pms', transcoder, '-y', '-f', 's16le', '-ar', '8000', '-ac', '1', '-i', '/job/in.raw',
                '-c:a', 'copy', '-f', 's16le', '/job/out.raw')
    if job.wait(timeout=45) or (media / 'out.raw').read_bytes() != data:
        raise SystemExit('remote job failed')
    wait(lambda: metrics() == dict(workers_active='1', jobs_posted='1', jobs_succeeded='1', jobs_failed='0'),
         'one successful remote job; worker-only PCM matched')
finally:
    for child in reversed(processes):
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
