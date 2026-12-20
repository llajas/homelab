"""Render both the held configuration and synthetic promotion without contacting a registry."""
import json
import os
from pathlib import Path
import subprocess
import yaml

N = 'nas-dependency-operator'
chart = Path('platform', N)
helm = os.getenv('HELM', 'helm')
subprocess.run([helm, 'lint', '--strict', str(chart)], check=True)


def render(overrides, reject=''):
    proc = subprocess.run([helm, 'template', N, str(chart), '-n', N, '--include-crds', '-f', '-'],
                          input=yaml.safe_dump(overrides), text=True, capture_output=True)
    if reject:
        assert proc.returncode and reject in proc.stderr, proc.stderr
        return
    assert proc.returncode == 0, proc.stderr
    objects = [x for x in yaml.safe_load_all(proc.stdout) if x]
    return {x['kind'] + '/' + x['metadata']['name']: x for x in objects}


def one(items, kind):
    obj, = [x for x in items.values() if x['kind'] == kind]
    return obj


values = yaml.safe_load((chart / 'values.yaml').read_text())
current = render({})
baseline = '0.0.301@sha256:4824558de786ecd4bf722f5bd314b41889777c93674ee302afefe7c67e9a0572'
held = render({'image': {'tag': baseline}, 'release': {'agent': '', 'observe': False, 'alerts': False, 'expectedNodes': 0, 'expectedShares': 0}})
assert not {'ServiceMonitor', 'PrometheusRule', 'Certificate', 'ConfigMap'} & {o['kind'] for o in held.values()}
assert 'services' not in one(held, 'NASDependency')['spec']
if not values['release']['agent']:
    assert current == held
    assert values['image']['tag'] == '0.0.301@sha256:4824558de786ecd4bf722f5bd314b41889777c93674ee302afefe7c67e9a0572'

# Synthetic test inputs only, never shipped to the cluster.
fixture = {'image': {'tag': '0.0.999999@sha256:' + 'a'*64},
           'release': {'agent': 'registry.lajas.tech/nas-agent:0.0.999999@sha256:' + 'b'*64,
                       'observe': False, 'alerts': False, 'expectedNodes': 0, 'expectedShares': 0}}
active = render(fixture)
assert 'services' not in one(active, 'NASDependency')['spec']
assert not any(x['kind'] == 'PrometheusRule' for x in active.values())
assert one(active, 'ServiceMonitor')['spec']['endpoints'][0]['scheme'] == 'https'

# Fail closed on incomplete pins and on downgrading the scrape transport.
render({'release': {'alerts': True, 'agent': ''}}, 'promotion required')
render({'release': {'agent': '', 'alerts': False, 'observe': False}, 'image': fixture['image']}, 'image-only change')
render({**fixture, 'image': {'tag': 'latest'}}, 'paired release')
render({**fixture, 'image': {'tag': '0.0.301@sha256:' + 'a'*64},
        'release': {**fixture['release'], 'agent': fixture['release']['agent'].replace('0.0.999999@', '0.0.301@')}}, 'legacy release')
render({**fixture, 'image': {'tag': '0.0.1@sha256:' + 'a'*64}}, 'paired release')
render({**fixture, 'metrics': {'secure': False}}, 'secure metrics')
render({**fixture, 'replicaCount': 2}, 'single leader')
monitor = one(active, 'ServiceMonitor')['spec']
endpoint, = monitor['endpoints']
service = active['Service/nas-manager-metrics']
deployment = one(active, 'Deployment')
pod = deployment['spec']['template']
manager, = pod['spec']['containers']
# The live 301 Deployment has defaulted rollingUpdate fields that SSA retains.
sync_key = 'argocd.argoproj.io/sync-options'
for objects in (held, active, current):
    promoted = objects is active or (objects is current and values['release']['agent'])
    dep = one(objects, 'Deployment')
    if promoted:
        assert dep['spec']['strategy'] == {'type': 'Recreate', 'rollingUpdate': None}
        assert dep['metadata']['annotations'].get(sync_key) == 'ServerSideApply=false', 'manager requires client-side apply'
    else:
        assert 'strategy' not in dep['spec'] and sync_key not in dep['metadata']['annotations']
    for obj in objects.values():
        if obj is not dep:
            assert 'ServerSideApply=false' not in obj['metadata'].get('annotations', {}).get(sync_key, '')
assert manager['image'] == 'registry.lajas.tech/' + N + ':' + fixture['image']['tag']
assert {'--metrics-secure=true', '--metrics-cert-path=/metrics-tls', '--leader-elect=true'} <= set(manager['args'])
assert monitor['selector']['matchLabels'] == service['metadata']['labels']
assert service['spec']['selector'] == pod['metadata']['labels']
assert endpoint['port'] == service['spec']['ports'][0]['targetPort'] == 'metrics'
assert endpoint['bearerTokenFile'].endswith('/serviceaccount/token') and not endpoint['followRedirects']
cert = one(active, 'Certificate')['spec']
assert cert['secretName'] == pod['spec']['volumes'][0]['secret']['secretName']
assert endpoint['tlsConfig'] == {'insecureSkipVerify': False, 'serverName': cert['dnsNames'][0]}
assert pod['spec']['affinity']['nodeAffinity']['requiredDuringSchedulingIgnoredDuringExecution']['nodeSelectorTerms'] == [
    {'matchExpressions': [{'key': 'kubernetes.io/hostname', 'operator': 'In', 'values': ['metal2', 'metal5']}]}]
policy = one(active, 'CiliumNetworkPolicy')['spec']
assert policy['endpointSelector']['matchLabels'] == pod['metadata']['labels']
assert policy['ingress'] == [
    {'fromEndpoints': [{'matchLabels': {'k8s:io.kubernetes.pod.namespace': 'monitoring-system',
       'k8s:io.cilium.k8s.policy.serviceaccount': 'monitoring-system-kube-pro-prometheus',
       'k8s:prometheus': 'monitoring-system-kube-pro-prometheus'}}],
     'toPorts': [{'ports': [{'port': '8443', 'protocol': 'TCP'}]}]},
    *[{'fromEntities': [entity], 'toPorts': [{'ports': [{'port': port, 'protocol': 'TCP'}]}]}
      for entity, port in [('host', '8081'), ('ingress', '8080')]]]
assert active['ClusterRole/nas-manager-scrape']['rules'] == [{'nonResourceURLs': ['/metrics'], 'verbs': ['get']}]
assert active['ClusterRoleBinding/nas-manager-scrape']['subjects'] == [
    {'kind': 'ServiceAccount', 'name': 'monitoring-system-kube-pro-prometheus', 'namespace': 'monitoring-system'}]
rules = active['ClusterRole/' + N + '-manager-role']['rules']
verbs = {resource: rule['verbs'] for rule in rules for resource in rule['resources']}
assert verbs['replicasets'] == ['list'] and verbs['appprojects'] == ['get', 'patch']
assert verbs['tokenreviews'] == verbs['subjectaccessreviews'] == ['create']
assert 'applications' not in verbs and 'secrets' not in verbs
assert one(active, 'Role')['rules'][0]['resourceNames'] == ['nas-share-health']
assert one(active, 'CustomResourceDefinition')['metadata']['annotations']['argocd.argoproj.io/sync-wave'] == '-3'
assert deployment['metadata']['annotations']['argocd.argoproj.io/sync-wave'] == '1'
assert one(active, 'HTTPRoute') == one(held, 'HTTPRoute')
assert one(active, 'NASDependency')['spec']['mode'] == 'auto'
fixture['release']['alerts'] = True
legacy = render(fixture)
assert not any(x.get('alert') in ('NASShareEvidence', 'NASServiceUnhealthy', 'NASNodeCoverage')
               for x in one(legacy, 'PrometheusRule')['spec']['groups'][0]['rules'])
fixture['release'].update(observe=True, expectedNodes=2, expectedShares=3)
full = render(fixture)
assert one(full, 'NASDependency')['spec']['services'] == {
    'mode': 'Observe', 'smbPort': 445, 'nfsPort': 2049, 'backupOnlyClaims': [],
    'gpuSelector': {'matchLabels': {'nvidia.com/gpu.present': 'true'}}}
assert one(full, 'Deployment') == deployment
for obj in full.values():
    if obj['kind'] == 'ConfigMap':
        assert obj['metadata']['namespace'] == 'monitoring-system'
bridge, = yaml.safe_load(full['ConfigMap/nas-dependency-discord']['data']['nas-dependency.yaml'])['groups'][0]['rules']
assert bridge['notification_settings'] == {'receiver': 'Discord'}
assert bridge['data'][0]['datasourceUid'] == 'prometheus'
board = json.loads(full['ConfigMap/nas-dependency-dashboard']['data']['nas-dependency.json'])
assert board['uid'] == 'nas-dependency' and len(board['panels']) >= 10
queries = [t['expr'] for panel in board['panels'] for t in panel['targets']]
assert all(p['datasource']['uid'] == 'prometheus' for p in board['panels'])
assert all('job="nas-manager-metrics"' in q or 'nas_route=' in q for q in queries)
out = Path('.nas-test')
out.mkdir(exist_ok=True)
for name, objects in [('legacy', legacy), ('full', full), ('current', current)]:
    if any(x['kind'] == 'PrometheusRule' for x in objects.values()):
        (out / (name + '.yaml')).write_text(yaml.safe_dump(one(objects, 'PrometheusRule')['spec']))
expr = bridge['data'][0]['model']['expr']
(out / 'queries.yaml').write_text(yaml.safe_dump({'groups': [{'name': 'syntax', 'rules': [
    {'record': f'query_{i}', 'expr': q} for i, q in enumerate(queries + [expr])]}]}))
print('Helm: held, pinned, alert, Observe, invalid settings; dashboard expressions:', len(queries))

# Exercise actual rules with a healthy series set plus one mutation at a time.
# Use an instant ALERTS query so every unexpected alert fails the case too.
job = 'job="nas-manager-metrics",namespace="nas-dependency-operator",pod="manager"'
cr = job + ',resource_name="nas-workloads",resource_namespace="nas-dependency-operator"'
base = {'up': '1', 'last_reconcile_timestamp_seconds': '1+60', 'last_probe_timestamp_seconds': '1+60',
        'nas_available': '1', 'matched_nodes': '2', 'phase,phase="Running"': '1',
        'operation_start_timestamp_seconds': '0', 'owned_zeroes': '0', 'sync_window_active': '0',
        'shares,use="required",state="Up"': '3',
        **{f'service_available,service="{x}"': '1' for x in ('gpu', 'smb', 'nfs')}}


def series(key, value):
    metric, sep, other = key.partition(',')
    name = 'up{' + job if key == 'up' else 'nas_dependency_' + metric + '{' + cr
    return {'series': name + sep + other + '}', 'values': value + 'x75' if ' ' not in value else value}


cases = []


def case(name, changes, expected='', at='12m'):
    alerts = expected.split()
    cases.append({'name': name, 'interval': '1m',
                  'input_series': [series(k, v) for k, v in (base | changes).items() if v is not None],
                  'promql_expr_test': [{'expr': 'max by(alertname) (ALERTS{alertstate="firing",nas_route="infrastructure"})',
                                        'eval_time': at, 'exp_samples': [
                                            {'labels': '{alertname="' + a + '"}', 'value': 1} for a in alerts]}]})


case('healthy', {})
smoke = Path('ci/nas/smoke.promql')
assert smoke.is_file(), 'missing rollout smoke query'
for broken in [False, True]:
    case('rollout smoke ' + ('stale' if broken else 'healthy'),
         {'last_probe_timestamp_seconds': '1'} if broken else {}, 'NASProbeStale' if broken else '')
    cases[-1]['promql_expr_test'].append({'expr': smoke.read_text(), 'eval_time': '12m',
        'exp_samples': [] if broken else [{'labels': '{}', 'value': 1}]})
case('brief unknown', {'nas_available': '1x8 -1 1x4'})
case('wrong CR cannot supply probe', {'last_probe_timestamp_seconds': None}, 'NASProbeStale')
cases[-1]['input_series'].append({'series': 'nas_dependency_last_probe_timestamp_seconds{' + cr.replace('nas-workloads', 'other') + '}', 'values': '1+60x75'})
case('stale probes', {'last_probe_timestamp_seconds': '1'}, 'NASProbeStale')
case('responds but no checkpoint', {'last_reconcile_timestamp_seconds': None}, 'NASReconcileStale')
case('unreachable', {'up': '0'}, 'NASManagerUnavailable')
case('undiscovered', {'up': None}, 'NASManagerUnavailable')
case('unknown', {'nas_available': '-1'}, 'NASListenerUncertain')
case('failed', {'nas_available': '0'}, 'NASListenerDown')
case('selector zero', {'matched_nodes': '0'}, 'NASNodeCoverage')
case('selector missing', {'matched_nodes': None}, 'NASNodeCoverage')
case('SMB only', {'service_available,service="smb"': '0'}, 'NASServiceUnhealthy')
case('GPU uncertain', {'service_available,service="gpu"': '-1'}, 'NASServiceUnhealthy')
case('NFS missing', {'service_available,service="nfs"': None}, 'NASServiceUnhealthy')
case('no evidence', {'shares,use="required",state="Up"': None}, 'NASShareEvidence')
case('backup only', {'shares,use="required",state="Up"': '2', 'shares,use="backup",state="Down"': '1'}, 'NASBackupShareDown')
case('old operation', {'operation_start_timestamp_seconds': '1'}, 'NASOperationOverdue', '70m')
case('persistent manual hold', {'hold,reason="manual"': '1'}, 'NASOperationOverdue', '70m')
case('idle zeroes', {'owned_zeroes': '1'}, 'NASCleanupOutstanding')
case('idle window', {'sync_window_active': '1'}, 'NASCleanupOutstanding')
for phase, alert in [('Error', 'NASOperationError'), ('Draining', 'NASTransitionStalled'),
                     ('Restoring', 'NASTransitionStalled'), ('ScaledDown', '')]:
    case(phase, {'phase,phase="Running"': '0', f'phase,phase="{phase}"': '1',
                 'owned_zeroes': '1', 'sync_window_active': '1'}, alert)
# Hold through startup and power recovery, then release and restore. No stale
# cleanup alert during the drain; a leaked window after Running must fire.
sequence = {'phase,phase="Running"': '1 0x7 1x6', 'phase,phase="Draining"': '0 1x1 0x12',
            'phase,phase="ScaledDown"': '0x2 1x3 0x8', 'phase,phase="Restoring"': '0x6 1x1 0x6',
            'hold,reason="ups"': '0 1x3 0x10', 'hold,reason="shutdown"': '0x1 1x4 0x8',
            'owned_zeroes': '0x1 2x5 0x7', 'sync_window_active': '0 1x7 0x6'}
case('overlapping holds, clean restore', sequence)
case('restore leaked window', sequence | {'sync_window_active': '0 1x13'}, 'NASCleanupOutstanding')
case('short failed scrape recovered', {'up': '1x7 0 1x5'})
case('unknown shares', {'shares,use="required",state="Up"': '2', 'shares,use="required",state="Unknown"': '1'}, 'NASShareEvidence')
case('missing coverage', {'shares,use="required",state="Up"': '2'}, 'NASShareEvidence')
cases_bridge = []
for state in ['pending', 'firing', 'missing']:
    inputs = [] if state == 'missing' else [
        {'series': 'homelab_nas_rules_timestamp_seconds', 'values': '0+60x10'},
        {'series': 'ALERTS{alertname="NASExample",severity="warning",nas_route="infrastructure",alertstate="' + state + '"}', 'values': '1x10'},
        {'series': 'ALERTS{alertname="Other",alertstate="firing"}', 'values': '1x10'}]
    wanted = {'pending': [], 'firing': [{'labels': '{severity="warning",signal="NASExample"}', 'value': 1}],
              'missing': [{'labels': '{signal="NASRulesMissing"}', 'value': 1}]}
    cases_bridge.append({'name': 'Discord ' + state, 'interval': '1m', 'input_series': inputs,
                         'promql_expr_test': [{'expr': '(' + expr + ') > 0', 'eval_time': '5m', 'exp_samples': wanted[state]}]})
for filename, files, tests in [('cases', ['full.yaml'], cases), ('bridge', [], cases_bridge)]:
    (out / (filename + '.test')).write_text(yaml.safe_dump({'rule_files': files, 'evaluation_interval': '30s', 'tests': tests}))
    print(filename, len(tests))
