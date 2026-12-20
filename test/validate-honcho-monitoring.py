"""From repo root: python3 test/validate-honcho-monitoring.py [baseline.yaml]."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


def objects(text):
    result = {}
    for doc in yaml.safe_load_all(text):
        if not doc:
            continue
        meta = doc['metadata']
        key = (doc['kind'], meta.get('namespace', ''), meta['name'])
        assert key not in result, key
        result[key] = doc
    return result


render = subprocess.check_output(['helm', 'template', 'honcho', 'ai/honcho', '-n', 'honcho',
    '-f', 'test/fixtures/honcho-validation-values.yaml'], text=True)
current = objects(render)
queue_alert = current.pop(('ConfigMap', 'honcho', 'honcho-queue-alert'))
assert queue_alert['metadata']['labels']['grafana_alert'] == '1'
group, = yaml.safe_load(queue_alert['data']['honcho-queue.yaml'])['groups']
terminal, = group['rules']
assert terminal['notification_settings']['receiver'] == 'Discord'
query, reduce, threshold = terminal['data']
assert query['datasourceUid'] == 'P8E80F9AEF21F6940'
assert 'Error processing ([a-z_]+ batch|queue item) for work unit' in query['model']['expr']
assert threshold['model']['expression'] == reduce['refId']
assert reduce['model']['expression'] == query['refId']
assert terminal['condition'] == threshold['refId']
if len(sys.argv) > 1:
    for key, obj in objects(Path(sys.argv[1]).read_text()).items():
        assert current.pop(key, None) == obj, ('existing object changed', key)
cm = current.pop(('ConfigMap', 'monitoring-system', 'honcho-health-dashboard'), None)
assert cm, 'missing dashboard'
assert cm['metadata']['labels']['grafana_dashboard'] == '1'
d = json.loads(cm['data']['honcho-health.json'])
assert d['uid'] == 'honcho-health'
p = {panel['id']: panel for panel in d['panels']}
assert len(d['panels']) == len(p) == 6
for i, needle in enumerate(['total_duration=', 'ms > 90000', 'total_processing_time=',
                             'honcho-api', 'container_memory_working_set_bytes',
                             'DCGM_FI_DEV_FB_USED_BYTES'], 1):
    assert p[i]['datasource']['uid'] == ('P8E80F9AEF21F6940' if i <= 3 else 'prometheus')
    assert needle in p[i]['targets'][0]['expr']
    assert p[i]['type'] == 'timeseries'
assert [p[i]['gridPos'].get('y') for i in range(1, 7)] == [0, 0, 8, 8, 16, 16], 'lost y coordinates'
assert len(p[4]['targets']) == 4
assert all('or vector(0)' not in p[i]['targets'][0]['expr'] for i in (1,3,4,5,6))

rule = current.pop(('PrometheusRule', 'honcho', 'honcho-health'), None)
spec = rule['spec'] if rule else {'groups': []}
with tempfile.TemporaryDirectory() as temp:
    rules = Path(temp) / 'rules.yml'
    rules.write_text(yaml.safe_dump(spec))
    fixture = Path(temp) / 'honcho-health.test.yml'
    fixture.write_bytes(Path('test/honcho-health.test.yml').read_bytes())
    subprocess.run(['promtool', 'test', 'rules', fixture.name], cwd=temp, check=True)
    subprocess.run(['promtool', 'check', 'rules', str(rules)], check=True)
assert rule['metadata']['labels']['release'] == 'monitoring-system'

am = current.pop(('AlertmanagerConfig', 'grafana', 'honcho-discord'), None)
assert am, 'missing Honcho route'
route = am['spec']['route']
receiver, = am['spec']['receivers']
assert route['receiver'] == receiver['name'] == 'discord-infrastructure'
config, = receiver['discordConfigs']
assert config['apiURL'] == {'name': 'grafana-onepassword', 'key': 'credential'}
assert config['sendResolved'] is True
service, names = route['matchers']
assert service == {'name': 'service', 'matchType': '=', 'value': 'honcho'}
assert names['name'] == 'alertname' and names['matchType'] == '=~'
allowed = [r['alert'] for r in spec['groups'][0]['rules']]
assert names['value'] == '^(' + '|'.join(allowed) + ')$'
if len(sys.argv) > 1:
    assert not current, list(current)
print('Honcho monitoring render OK')
