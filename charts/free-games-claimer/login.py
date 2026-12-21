"""Convert a suspended live CronJob (JSON stdin) to a one-off login Job."""
import json
import sys

cron = json.load(sys.stdin)
name = cron['metadata']['name']
namespace = cron['metadata']['namespace']
if not name.startswith('fgc-') or namespace != name or cron['kind'] != 'CronJob':
    sys.exit('Expected a dedicated fgc- CronJob')
if cron['spec'].get('suspend') is not True or cron.get('status', {}).get('active'):
    sys.exit('Suspend in Git and drain scheduled Jobs first')
job = cron['spec']['jobTemplate']['spec']
container = job['template']['spec']['containers'][0]
store = sys.argv[1]
if store not in ('prime-gaming', 'gog') or f'node {store} ' not in container['args'][-1]:
    sys.exit('Choose one enabled store: prime-gaming or gog')
container.update(args=['node', store], stdin=True, tty=True)
container['env'] = [e for e in container['env'] if e['name'] != 'NOWAIT'] + [
    {'name': 'NOWAIT', 'value': '0'}, {'name': 'LOGIN_TIMEOUT', 'value': '600'},
    {'name': 'DRYRUN', 'value': '1'}]
job['ttlSecondsAfterFinished'] = 900
json.dump({'apiVersion': 'batch/v1', 'kind': 'Job', 'spec': job,
           'metadata': {'name': name + '-login', 'namespace': namespace}}, sys.stdout)
