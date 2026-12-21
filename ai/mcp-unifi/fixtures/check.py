"""Offline Helm and client contract. No cluster or profile access."""
from pathlib import Path
import re, subprocess, yaml

if not __debug__:
    raise SystemExit('assertions required')
chart = Path(__file__).resolve().parents[1]
client = yaml.safe_load((chart/'fixtures/default.yaml').read_text())
args = ['helm','template','mcp-unifi',str(chart),'-n','mcp-unifi']
assert not subprocess.check_output(args+["--set","enabled=false"]).strip()
args += ['--set','enabled=true,consoleIP=192.0.2.1,consoleHost=console.invalid,backendItem=fixture-backend,callerItem=fixture-caller']
for override, reason in [(['--set-string','enabled=false'],'enabled must be boolean'),
                         (['-n','hermes-agent'],'expected mcp-unifi namespace'),
                         (['--set','backendItem=fixture-caller'],'separate items required')]:
    result = subprocess.run(args+override,capture_output=True,text=True)
    assert result.returncode and reason in result.stderr
objects = list(yaml.safe_load_all(subprocess.check_output(args)))
assert len(objects)==9
assert {o["metadata"]["name"] for o in objects if o["kind"]=="Issuer"}=={"unifi-serving","unifi-bootstrap"}
assert next(o for o in objects if o["metadata"]["name"]=="unifi-root")["spec"]["isCA"] is True
objects = [o for o in objects if o["metadata"]["name"]!="unifi-root"]
spec = {o['kind']:o['spec'] for o in objects if 'spec' in o}
assert not any(o["kind"]=="ConfigMap" for o in objects)
items = {o['metadata']['name']:o['spec']['itemPath'] for o in objects if o['kind']=='OnePasswordItem'}
assert items['caller']==client['caller']['spec']['itemPath'] and items['backend'].endswith('/fixture-backend')
pod = spec['Deployment']['template']['spec']
assert not pod['automountServiceAccountToken'] and pod['securityContext']['runAsNonRoot']
gateway, = pod["containers"]
assert re.fullmatch(r"registry[.]lajas[.]tech/mcp-unifi-runtime:0[.]0[.][0-9]+@sha256:[a-f0-9]{64}", gateway["image"])
assert not {"command", "args"}.intersection(gateway)
assert {v["mountPath"] for v in gateway["volumeMounts"]} == {"/run/auth", "/run/tls"}
assert {v["name"] for v in pod["volumes"]} == {"auth", "tls"}
assert pod['hostAliases']==[{'ip':'192.0.2.1','hostnames':['console.invalid']}]
sources = next(v['projected']['sources'] for v in pod['volumes'] if v['name']=='auth')
assert {s['secret']['name']:[i['key'] for i in s['secret']['items']] for s in sources}=={'backend':['UNIFI_API_KEY','UNIFI_SITE_ID'],'caller':['UNIFI_MCP_CALLER']}
policy = spec['NetworkPolicy']
assert policy['egress']==[{'to':[{'ipBlock':{'cidr':'192.0.2.1/32'}}],'ports':[{'protocol':'TCP','port':443}]}]
peer = {'namespaceSelector':{'matchLabels':{'kubernetes.io/metadata.name':'hermes-agent'}},'podSelector':{'matchLabels':{'app.kubernetes.io/name':'hermes-agent','app.kubernetes.io/instance':'hermes-agent'}}}
assert policy['ingress']==[{'from':[peer],'ports':[{'protocol':'TCP','port':8443}]}]
assert spec['Certificate']['issuerRef']['name']=='unifi-serving'
assert spec['Certificate']['dnsNames']==['mcp.mcp-unifi.svc.cluster.local']
assert client['profile']=='default' and client['namespace']==client['caller']['metadata']['namespace']=='hermes-agent'
values = client['clientFixture']
assert values['extraEnv']==[{'name':'UNIFI_MCP_CALLER','valueFrom':{'secretKeyRef':{'name':client['caller']['metadata']['name'],'key':'UNIFI_MCP_CALLER','optional':False}}}]
assert 'UNIFI_API_KEY' not in str(client) and 'UNIFI_SITE_ID' not in str(client)
server = values['config']['mcp_servers']['unifi']
assert server['url']=='https://mcp.mcp-unifi.svc.cluster.local:8443/mcp'
assert server['ssl_verify']==values['extraVolumeMounts'][0]['mountPath']+'/ca.crt'
assert server['headers']=={'Authorization':'Bearer ${UNIFI_MCP_CALLER}'} and server['strict_redirect_headers']
actual = yaml.safe_load((chart.parents[1]/"apps/hermes-agent/values.yaml").read_text())["hermes-agent"]
assert actual["config"]["mcp_servers"]["unifi"] == server and server["trust"] == "full"
routes = server["tools"]["include"]
assert len(routes) == len(set(routes)) == 41
assert all(re.fullmatch(r"unifi_(get|list)_[a-z_]+", name) for name in routes)
print('PASS: disabled empty, three refusals, nine objects, pinned image, caller-only default fixture')
