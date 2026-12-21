"""Run from repo root with Grafana and cnpg-system Helm dependencies built."""
import subprocess

import yaml


def render(chart, *flags):
    name = chart.split('/')[-1]
    args = ['helm', 'template', name, chart, '-n', name]
    # Exercise both states independently of the site's deployed flags.
    switches = ('keepMirror',)
    if chart == 'platform/grafana':
        switches = tuple('grafana.' + key for key in (
            'keepStage', 'keepMirror', 'keepRemoveContact', 'keepUnraid', 'keepKubernetes'))
    assert set(flags) <= set(switches)
    for flag in switches:
        args.extend(['--set', flag + '=' + str(flag in flags).lower()])
    docs = yaml.safe_load_all(subprocess.check_output(args))
    return {(d['kind'], d['metadata']['name']): d for d in docs if d}


def webhook(am):
    receiver, = am['spec']['receivers']
    hook, = receiver.pop('webhookConfigs', [])
    assert hook == dict(sendResolved=True, url='https://keep.lajas.tech/backend/alerts/event/prometheus',
                       httpConfig=dict(followRedirects=False, basicAuth=dict(
                           username=dict(name='keep-protocol', key='username'),
                           password=dict(name='keep-alert-ingest', key='password'))))


for chart, name in [('ai/honcho', 'honcho'), ('system/cnpg-system', 'cnpg')]:
    base = render(chart)
    active = render(chart, 'keepMirror')
    key = ('AlertmanagerConfig', name + '-discord')
    webhook(active[key])
    assert active[key] == base[key]  # includes every matcher and Discord setting
    if name == 'honcho':
        def queue(objects):
            data = objects['ConfigMap', 'honcho-queue-alert']['data']
            return yaml.safe_load(data['honcho-queue.yaml'])['groups'][0]['rules'][0]
        rule = queue(active)
        assert rule['uid'] == 'honcho-queue-terminal'
        assert rule['notification_settings'].pop('receiver') == 'Discord + Keep'
        old = queue(base)
        assert old['notification_settings'].pop('receiver') == 'Discord'
        assert rule == old
    assert render(chart)[key] == base[key]
print('Scoped Alertmanager mirrors and queue rollback OK')


def grafana(*flags):
    return render('platform/grafana', *('grafana.' + f for f in flags))


def config(objects, file):
    return yaml.safe_load(objects['ConfigMap', 'grafana']['data'][file + '.yaml'])


base = grafana()
pilot = grafana('keepMirror')
assert ('OnePasswordItem', 'keep-alert-ingest') not in base
assert pilot['OnePasswordItem', 'keep-alert-ingest']['spec']['itemPath'].endswith('/items/keep-alert-ingest')
assert config(base, 'contactpoints') == config(pilot, 'contactpoints')
assert config(base, 'rules') == config(pilot, 'rules')
contact, = yaml.safe_load(pilot['ConfigMap', 'keep-contact']['data']['keep.yaml'])['contactPoints']
assert contact['name'] == 'Discord + Keep'
discord, hook = contact['receivers']
shared, = config(base, 'contactpoints')['contactPoints'][0]['receivers']
assert discord == dict(shared, uid='keep-discord')
assert hook['disableResolveMessage'] is False and hook['type'] == 'webhook'
assert hook['settings']['url'] == 'http://127.0.0.1:19218/grafana'
containers = pilot['Deployment', 'grafana']['spec']['template']['spec']['containers']
proxy, = [c for c in containers if c['name'] == 'keep-header']
assert proxy['env'][0]['valueFrom']['secretKeyRef'] == dict(name='keep-alert-ingest', key='password')
assert 'header_up X-API-KEY {env.KEEP_KEY}' in proxy['args'][0]
assert 'https://keep.lajas.tech' in proxy['args'][0]
assert not any('KEEP_KEY' in str(o) for (kind, _), o in pilot.items() if kind == 'ConfigMap')
assert ('AlertmanagerConfig', 'keep-kubernetes') not in pilot
infra = grafana('keepMirror', 'keepKubernetes', 'keepUnraid')
am = infra['AlertmanagerConfig', 'keep-kubernetes']
webhook(am)
assert am['metadata']['namespace'] == 'grafana'
assert am['spec']['route']['matchers'][0]['value'] == '^(KubePodCrashLooping|KubeDeploymentReplicasMismatch)$'
expected = config(base, 'rules')
rule, = [r for r in expected['groups'][0]['rules'] if r['uid'] == 'btrfs-io-error-unraid']
rule['notification_settings']['receiver'] = 'Discord + Keep'
assert config(infra, 'rules') == expected
stage = grafana('keepStage')
assert stage.keys() - base.keys() == {('Secret', 'keep-protocol'), ('OnePasswordItem', 'keep-alert-ingest')}
assert all(stage[k] == v for k, v in base.items())
cleanup = grafana('keepStage', 'keepRemoveContact')
delete = yaml.safe_load(cleanup['ConfigMap', 'keep-contact']['data']['keep.yaml'])
assert {d['uid'] for d in delete['deleteContactPoints']} == {'keep-discord', 'keep-events'}
assert 'contactPoints' not in delete
assert grafana() == base and grafana('keepMirror') == pilot
print('Grafana contact isolation, family scope, rerun and rollback OK')
