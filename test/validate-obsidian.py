"""Run in repo root with Python 3.13, PyYAML, helm v3 and git."""
import json
from pathlib import Path
import subprocess as sp
import unittest
import yaml

chart = Path('charts/obsidian')
appset = Path('bootstrap/obsidian-appset/applicationset.yaml')

class Chart(unittest.TestCase):
    def test_private_owner(self):
        self.assertTrue(appset.is_file())
        spec = yaml.safe_load(appset.read_text())['spec']
        instances = spec['generators'][0]['list']['elements']
        names = [row['instance'] for row in instances]
        self.assertEqual(len(set(names)), len(names))
        self.assertIn('obsidian', names)
        for row in instances + [{'instance': 'obsidian-test', 'plugin': 'false', 'clientNamespace': '', 'browser': 'false', 'sync': 'false', 'appearance': 'false'}]:
            name = row['instance']
            params = spec['template']['spec']['source']['helm']['parameters']
            opts = []
            for param in params:
                key = param['value'].removeprefix('{{.').removesuffix('}}')
                opts.extend(['--set', param['name'] + '=' + row[key]])
            if row.get('browser') != 'true':
                pilot = list(yaml.safe_load_all(sp.check_output(['helm','template',name,str(chart),'-n',name,*opts])))
                self.assertFalse(any(o['kind'] in ('HTTPRoute','ExternalSecret') for o in pilot))
                self.assertTrue(any(o['kind']=='Deployment' and o['metadata']['name']=='desktop' for o in pilot))
            opts += ['--set','browser.enabled=true']
            sp.run(['helm','lint',str(chart),'--strict',*opts],check=True)
            objs = list(yaml.safe_load_all(sp.check_output(['helm','template',name,str(chart),'-n',name,*opts])))
            resources = {(x['kind'],x['metadata']['name']):x for x in objs}
            self.assertEqual(len(resources),len(objs))
            self.assertEqual(('OnePasswordItem', 'vault-sync') in resources, name == 'obsidian')
            route = resources['HTTPRoute','browser']['spec']
            self.assertEqual(route['hostnames'],[name+'.lajas.tech'])
            # Match admitted lists exactly: omitted defaults trigger continuous Argo self-heal.
            self.assertEqual(route['parentRefs'], [{
                'group': 'gateway.networking.k8s.io', 'kind': 'Gateway', 'name': 'public-gateway',
                'namespace': 'kube-system', 'sectionName': 'https',
            }])
            self.assertEqual(route['rules'], [{
                'matches': [{'path': {'type': 'PathPrefix', 'value': '/'}}],
                'backendRefs': [{'group': '', 'kind': 'Service', 'name': 'login', 'port': 4180, 'weight': 1}],
            }])
            identity = resources['ExternalSecret', 'browser-identity']['spec']
            self.assertEqual(identity['refreshInterval'], '1h')
            self.assertEqual(identity['target'], {
                'name': 'browser-identity', 'creationPolicy': 'Owner', 'deletionPolicy': 'Retain',
            })
            self.assertEqual(identity['data'], [
                {'secretKey': field, 'remoteRef': {
                    'key': name + '-' + suffix, 'property': 'password', 'conversionStrategy': 'Default',
                    'decodingStrategy': 'None', 'metadataPolicy': 'None',
                }} for field, suffix in [('client', 'oidc-client-secret'), ('owner', 'owner')]
            ])
            proxy = resources['Deployment','login']['spec']['template']['spec']
            args = proxy['containers'][0]['args']
            for arg in ['--oidc-email-claim=sub','--authenticated-emails-file=/session/owner','--code-challenge-method=S256','--redirect-url=https://'+name+'.lajas.tech/oauth2/callback','--insecure-oidc-skip-nonce=false']:
                self.assertIn(arg,args)
            self.assertFalse(any(a.startswith('--email-domain') for a in args))
            desk = resources['Deployment','desktop']['spec']
            self.assertEqual(desk['strategy']['type'],'Recreate')
            self.assertEqual(desk['replicas'],1)
            pod = desk['template']['spec']
            self.assertEqual([o.get('value') for o in pod.get('dnsConfig', {}).get('options', [])
                              if o['name'] == 'ndots'], ['1'])
            init, = pod['initContainers']
            self.assertEqual(init['name'], 'initialize')
            self.assertEqual(init['image'], pod['containers'][0]['image'])
            self.assertRegex(init['image'], r'^registry\.lajas\.tech/obsidian-runtime:\d+\.\d+\.\d+@sha256:')
            self.assertEqual(row['appearance'], 'true' if name == 'obsidian' else 'false')
            self.assertEqual(init['command'], ['/lsiopy/bin/python3', '-B', '/opt/hosted/init.py',
                                               '/config', '/settings', '/runtime',
                                               row['plugin'], row['sync'], row['appearance']])
            self.assertEqual(init['securityContext']['runAsUser'], 1000)
            self.assertEqual({m['name'] for m in init['volumeMounts']}, {'profile', 'settings', 'runtime'})
            self.assertNotIn('github.com', str(resources['CiliumNetworkPolicy', 'desktop']))
            for s in [pod, proxy]:
                self.assertFalse(s['automountServiceAccountToken'])
                for c in s['containers']+s['initContainers']:
                    self.assertRegex(c['image'],r'@sha256:[0-9a-f]{64}$')
            active = row['plugin']=='true'
            caller = name == 'obsidian'
            self.assertEqual(row['clientNamespace'], 'hermes-agent' if caller else '')
            self.assertEqual(('OnePasswordItem','mcp-caller') in resources, caller)
            if caller:
                mcp = next(c for c in pod['containers'] if c['name']=='mcp')
                self.assertIn({'name':'WRITES','value':'false'}, mcp['env'])
                rules = resources['CiliumNetworkPolicy','desktop']['spec']['ingress']
                self.assertEqual(rules[1:], [{'fromEndpoints':[{'matchLabels':{
                    'k8s:io.kubernetes.pod.namespace':'hermes-agent','k8s:obsidian-client':name}}],
                    'toPorts':[{'ports':[{'port':'8443','protocol':'TCP'}]}]}])
            self.assertEqual(('Service','mcp') in resources,active)
            self.assertEqual(any(c['name']=='mcp' for c in pod['containers']),active)
            self.assertEqual(resources['PersistentVolumeClaim','profile']['metadata']['annotations']['argocd.argoproj.io/sync-options'],'Prune=false,Delete=false')
            self.assertIn(('CiliumNetworkPolicy','desktop'),resources)
            self.assertNotIn('NodePort',str(objs))
            self.assertNotIn('hostNetwork',str(objs))

    def test_git_import_identity(self):
        args = ['helm', 'template', 'obsidian', str(chart), '--set', 'git.enabled=true,mcp.enabled=true']
        objs = yaml.safe_load_all(sp.check_output(args))
        resources = {(x['kind'], x['metadata']['name']): x for x in objs}
        pod = resources['Deployment', 'desktop']['spec']['template']['spec']
        git = next(c for c in pod['initContainers'] if c['name'] == 'import')
        self.assertEqual(git['image'], yaml.safe_load((chart / 'values.yaml').read_text())['git']['image'])
        ctx = git['securityContext']
        self.assertIs(ctx['runAsNonRoot'], True)
        self.assertEqual((ctx['runAsUser'], ctx['runAsGroup']), (1000, 1000))
        mounts = [(c['name'], m['name'], m.get('subPath'), m.get('readOnly'))
                  for c in pod['initContainers'] + pod['containers']
                  for m in c['volumeMounts'] if m['mountPath'] == '/etc/passwd']
        self.assertEqual(mounts, [('import', 'startup', 'passwd', True)])
        startup = next(v for v in pod['volumes'] if v['name'] == 'startup')
        data = resources['ConfigMap', startup['configMap']['name']]['data']
        self.assertEqual(data['passwd'].splitlines(), ['root:x:0:0:root:/root:/bin/sh',
                                                  'obsidian:x:1000:1000:obsidian:/tmp:/bin/sh'])

if __name__ == '__main__':
    unittest.main()
