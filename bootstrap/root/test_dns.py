"""Run from repo root after helm dependency build for the four releases."""
import subprocess
import yaml


def render(name, path, *args, values=None):
    output = subprocess.check_output(['helm', 'template', name, path, '-n',
                                      'argocd' if name == 'root' else name, *args], input=values)
    return [doc for doc in yaml.safe_load_all(output) if doc]


names = {'external-dns', 'ednsp-1', 'ednsp-2', 'external-dns-unifi'}
for seed in [[], ['-f', 'bootstrap/root/values-seed.yaml']]:
    root = render('root', 'bootstrap/root', *seed)
    system = next(x['spec'] for x in root if x['metadata']['name'] == 'system')
    git, *releases = system['generators']
    excluded = {d['path'] for d in git['git']['directories'] if d.get('exclude')}
    assert len(releases) == 4, 'expected four explicit DNS releases'
    assert {g['list']['elements'][0]['path.basename'] for g in releases} == names
    assert excluded == {'system/' + n for n in names if n != 'external-dns-unifi'}
    for gen in releases:
        source = gen['list']['template']['spec']['source']
        assert source['repoURL'] == git['git']['repoURL']

owners = []
for gen in releases:
    item, = gen['list']['elements']
    name = item['path.basename']
    spec = gen['list']['template']['spec']
    helm = spec['source']['helm']
    args = [] if helm['skipCrds'] else ['--include-crds']
    docs = render(name, item['path'], '-f', '/dev/stdin', *args, values=helm['values'].encode())
    if any(d['kind'] == 'CustomResourceDefinition' for d in docs):
        owners.append(name)
    deploy, = [d for d in docs if d['kind'] == 'Deployment']
    main, *rest = deploy['spec']['template']['spec']['containers']
    flags = main['args']
    assert '--policy=upsert-only' in flags
    if name == 'external-dns-unifi':
        assert spec['syncPolicy']['automated']['enabled'] is False
        for preview in (deploy, next(x for x in render(name, item['path']) if x['kind'] == 'Deployment')):
            controller, = preview['spec']['template']['spec']['containers']
            assert [f for f in controller['args'] if f.startswith('--provider=')] == ['--provider=inmemory']
            assert 'UNIFI_API_KEY' not in str(preview)
        assert '--inmemory-zone=lajas.tech' in flags and '--dry-run' in flags
        # Exercise the separate live render without contacting the provider.
        live = render(name, item['path'], '-f', '/dev/stdin', '--set',
                      'external-dns.provider.name=webhook', '--set-json',
                      'external-dns.extraArgs=[]', values=helm['values'].encode())
        writer, = [d for d in live if d['kind'] == 'Deployment']
        main, sidecar = writer['spec']['template']['spec']['containers']
        flags = main['args']
        assert '--dry-run' not in flags and '--policy=upsert-only' in flags
        assert {'--provider=webhook', '--managed-record-types=A',
                '--domain-filter=lajas.tech', '--exclude-domains=vm.lajas.tech',
                '--txt-owner-id=homelab-unifi'} <= set(flags), flags
        env = {x['name']: x for x in sidecar['env']}
        ref = env['UNIFI_API_KEY']['valueFrom']['secretKeyRef']
        assert ref == {'name': name, 'key': 'UNIFI_API_KEY'}
        assert any(x['kind'] == 'OnePasswordItem' and x['metadata']['name'] == name for x in docs)
    elif name == 'external-dns':
        assert '--provider=cloudflare' in flags and '--txt-owner-id=homelab' in flags
        assert '--gateway-label-filter=external-dns/public=true' in flags
    else:
        assert '--provider=pihole' in flags and '--registry=noop' in flags
        assert '--pihole-server=' + ('http://10.0.0.3' if name == 'ednsp-2' else 'http://pihole-web.pihole.svc.cluster.local') in flags
    if name != 'external-dns':
        assert any('target notin (homelab-tunnel.lajas.tech)' in x for x in flags)
assert owners == ['ednsp-1'], owners
print('PASS: both root entry points, four DNS deployments, one CRD owner, isolated UniFi preview and live render')
