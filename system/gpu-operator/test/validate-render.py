import os, sys, subprocess, yaml
helm=os.environ.get('HELM', 'helm')
chart=sys.argv[1]
r=subprocess.run([helm,'template','gpu-operator',chart,'--namespace','gpu-operator','--include-crds','--kube-version','1.36.6'],text=True,capture_output=True,check=True)
docs=[x for x in yaml.safe_load_all(r.stdout) if isinstance(x,dict)]
policy=next(x for x in docs if x.get('kind')=='ClusterPolicy')
cp=policy['spec']
policy_options=set(policy['metadata'].get('annotations',{}).get('argocd.argoproj.io/sync-options','').replace(' ','').split(','))
assert {'Prune=false','Delete=false'} <= policy_options, 'ClusterPolicy must be protected from Argo prune and application deletion'
dep=next(x for x in docs if x.get('kind')=='Deployment' and x['metadata']['name']=='gpu-operator')
assert dep['spec']['template']['spec']['containers'][0]['image']=='nvcr.io/nvidia/gpu-operator:v26.7.3', 'expected upstream v26.7.3 operator'
assert cp['driver']['enabled'] is False
assert cp['cdi']['enabled'] is False
assert cp['operator']['runtimeClass']=='nvidia'
assert cp['toolkit']['version']=='v1.20.3'
env={x['name']:x['value'] for x in cp['toolkit']['env']}
assert env['CONTAINERD_CONFIG']=='/var/lib/rancher/k3s/agent/etc/containerd/config.toml'
assert env['CONTAINERD_SOCKET']=='/run/k3s/containerd/containerd.sock'
assert env['RUNTIME_CONFIG_SOURCE']=='file'
assert {x['name']:x['value'] for x in cp['devicePlugin']['env']}['DEVICE_LIST_STRATEGY']=='envvar'
assert cp['migManager']['config']['name']=='default-mig-parted-config', 'preserve existing MIG ConfigMap reference'
assert cp['migManager']['config']['default']=='all-disabled', 'preserve current MIG default'
crds=[x for x in docs if x.get('kind')=='CustomResourceDefinition']
expected_crds={'clusterpolicies.nvidia.com','nvidiadrivers.nvidia.com','gpuclusters.nvidia.com','computedomains.resource.nvidia.com','computedomaincliques.resource.nvidia.com','nodefeatures.nfd.k8s-sigs.io','nodefeaturerules.nfd.k8s-sigs.io','nodefeaturegroups.nfd.k8s-sigs.io'}
assert {x['metadata']['name'] for x in crds}==expected_crds, 'rendered CRD set changed'
assert all(x['metadata'].get('annotations',{}).get('argocd.argoproj.io/sync-wave')=='-10' for x in crds), 'CRDs must sync before ClusterPolicy'
for crd in crds:
    options = set(crd['metadata'].get('annotations', {}).get('argocd.argoproj.io/sync-options', '').replace(' ', '').split(','))
    assert {'Prune=false', 'Delete=false'} <= options, f"missing CRD retention options: {crd['metadata']['name']}"
assert not any(x.get('kind')=='Job' and x['metadata']['name']=='gpu-operator-upgrade-crd' for x in docs)
assert not any(x['metadata'].get('name') == 'gpu-operator-node-feature-discovery-prune' for x in docs), 'NFD post-delete cleanup resources must be disabled'
print('PASS: upstream image, host-driver, CDI, runtime, toolkit, envvar, CRD waves and no Helm upgrade hook; CRDs:',len(crds))
