"""Run from repository root with python3, PyYAML and Helm 3."""
import json
from pathlib import Path
import subprocess
import yaml

spec = yaml.safe_load(Path('bootstrap/free-games-claimer-appset/applicationset.yaml').read_text())['spec']
users = spec['generators'][0]['list']['elements']
assert len(users) == len({u['instance'] for u in users}), 'duplicate instance'
chart = 'charts/free-games-claimer'
example = yaml.safe_load(Path(chart, 'README.md').read_text().split('```yaml\n')[1].split('```')[0])[0]
for u in users + [example, dict(example, instance='fgc-second', prime='false', suspend='false'),
                  dict(example, instance='fgc-third', gog='false')]:
    name = u['instance']
    template = yaml.safe_dump(spec['template'])
    for key, value in u.items():
        template = template.replace('{{.' + key + '}}', value)
    app = yaml.safe_load(template)
    source = app['spec']['source']
    assert name == app['metadata']['name'] == app['spec']['destination']['namespace'] == source['helm']['releaseName']
    assert source['path'] == chart
    args = ['-n', name]
    for p in source['helm']['parameters']:
        args.extend(['--set-string' if p.get('forceString') else '--set', p['name'] + '=' + p['value']])
    subprocess.run(['helm', 'lint', '--strict', chart, *args], check=True)
    output = subprocess.check_output(['helm', 'template', name, chart, *args])
    docs = list(yaml.safe_load_all(output))
    objects = {d['kind']: d for d in docs}
    assert len(docs) == 4 and set(objects) == {'CronJob', 'PersistentVolumeClaim', 'NetworkPolicy', 'OnePasswordItem'}
    assert all(d['metadata']['namespace'] == name and d['metadata']['name'].startswith(name) for d in docs)
    assert objects['OnePasswordItem']['spec']['itemPath'].endswith('/items/homelab-' + name + '-vnc')
    assert objects['PersistentVolumeClaim']['spec']['accessModes'] == ['ReadWriteOncePod']
    assert objects['NetworkPolicy']['spec']['ingress'] == []
    cron = objects['CronJob']['spec']
    assert cron['concurrencyPolicy'] == 'Forbid' and cron['schedule'] == u['schedule']
    assert cron['suspend'] is (u['suspend'] == 'true')
    pod = cron['jobTemplate']['spec']['template']['spec']
    assert pod['volumes'][0]['persistentVolumeClaim']['claimName'] == name + '-data'
    container = pod['containers'][0]
    assert 'command' not in container and '@sha256:' in container['image']
    env = {e['name']: e for e in container['env']}
    assert env['VNC_PASSWORD']['valueFrom']['secretKeyRef'] == {'name': name + '-vnc', 'key': 'password'}
    for key, store in [('prime', 'prime-gaming'), ('gog', 'gog')]:
        assert (store in ' '.join(container['args'])) == (u[key] == 'true')
        result = subprocess.run(['python3', chart + '/login.py', store], text=True,
                                input=json.dumps(objects['CronJob']), capture_output=True)
        if cron['suspend'] and u[key] == 'true':
            assert result.returncode == 0, result.stderr
            login = json.loads(result.stdout)['spec']['template']['spec']
            assert login['volumes'] == pod['volumes']
            browser = login['containers'][0]
            assert browser['args'] == ['node', store] and browser['stdin'] and browser['tty']
            settings = {e['name']: e.get('value') for e in browser['env']}
            assert settings['NOWAIT'] == '0' and settings['DRYRUN'] == '1'
        else:
            assert result.returncode and not result.stdout
    print(name, 'OK')
