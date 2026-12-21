"""helm template vibepollo-exporter apps/vibepollo-exporter -n vibepollo-exporter | python3 test/validate-vibepollo-exporter.py"""
import json
import sys

import yaml

ns = 'vibepollo-exporter'
docs = [doc for doc in yaml.safe_load_all(sys.stdin) if doc]
objects = {(d['kind'], d['metadata']['namespace'], d['metadata']['name']): d for d in docs}
assert len(objects) == len(docs), 'duplicate Kubernetes resource'
assert ('Deployment', ns, ns + '-aku') in objects, 'missing Aku exporter'
archive = objects.pop(('OnePasswordItem', ns, 'vibepollo-archive'))
items = {archive['spec']['itemPath']}
for host, suffix in [('sector-nu', ''), ('aku', '-aku')]:
    name = ns + suffix
    selector = {'app': name}
    api_secret_name = 'vibepollo-api' + suffix
    item = objects.pop(('OnePasswordItem', ns, api_secret_name))['spec']['itemPath']
    assert item and item not in items
    items.add(item)
    deploy = objects.pop(('Deployment', ns, name))['spec']
    assert deploy['replicas'] == 1 and deploy['strategy']['type'] == 'Recreate'
    assert deploy['selector']['matchLabels'] == deploy['template']['metadata']['labels'] == selector
    pod = deploy['template']['spec']
    assert pod['volumes'][0]['secret']['secretName'] == api_secret_name
    assert pod['volumes'][0]['secret']['items'] == [{'key': 'VIBE_TOKEN', 'path': 'token'}]
    env = {e['name']: e for e in pod['containers'][0]['env']}
    assert env['VIBE_HOST']['value'] == host and env['VIBE_INSTANCE']['value'] == '01'
    assert env['S3_BUCKET']['value'] == 'vibepollo-history'
    svc = objects.pop(('Service', ns, name))
    assert svc['spec']['type'] == 'ClusterIP' and svc['spec']['selector'] == selector
    monitor = objects.pop(('ServiceMonitor', ns, name))['spec']
    assert monitor['selector']['matchLabels'] == svc['metadata']['labels'] == selector
    policy = objects.pop(('NetworkPolicy', ns, name))['spec']
    assert policy['podSelector']['matchLabels'] == selector
    access = objects.pop(('NetworkPolicy', 'vibepollo-access', 'allow-' + name))['spec']
    assert access['ingress'][0]['from'] == [{
        'namespaceSelector': {'matchLabels': {'kubernetes.io/metadata.name': ns}},
        'podSelector': {'matchLabels': selector},
    }]
    uid = 'vibepollo-' + host
    cm = objects.pop(('ConfigMap', 'monitoring-system', 'grafana-' + uid))
    dashboard = json.loads(cm['data'][uid + '.json'])
    assert dashboard['uid'] == uid and len(dashboard['panels']) == 15
    for panel in dashboard['panels']:
        for target in panel['targets']:
            expr = target['expr']
            assert f'host="{host}"' in expr and 'vibepollo_instance="01"' in expr, expr
assert not objects, objects.keys()
print('Verified two isolated scrapes, API credentials, policies and dashboards')
