"""Argo Sync hook. No Plex, exec, Git or write credentials."""
import http.client
import json
import os
from pathlib import Path
import ssl
import sys
import time


def required(live, target):
    return any(old is not None and old != new for old, new in zip(live, target, strict=True))


def valid(ticket, uid, now):
    ident, issued = ticket.split()
    return ident == uid and 0 <= now - float(issued) <= 5


def image(kind, name):
    sa = Path('/var/run/secrets/kubernetes.io/serviceaccount')
    conn = http.client.HTTPSConnection(os.environ['KUBERNETES_SERVICE_HOST'],
        int(os.environ['KUBERNETES_SERVICE_PORT_HTTPS']), timeout=5,
        context=ssl.create_default_context(cafile=str(sa / 'ca.crt')))
    path = f'/apis/apps/v1/namespaces/{(sa / "namespace").read_text()}/{kind}/{name}'
    conn.request('GET', path, headers={'Authorization': 'Bearer ' + (sa / 'token').read_text()})
    response = conn.getresponse()
    obj = json.load(response)
    if response.status == 404 and obj['reason'] == 'NotFound' and obj['details']['name'] == name:
        return None
    if response.status != 200 or obj['metadata']['name'] != name:
        raise ValueError('workload lookup failed')
    container, = obj['spec']['template']['spec']['containers']
    if not container['image']:
        raise ValueError('missing image')
    return container['image']


def main(plex, fork):
    live = [image('deployments', 'clusterplex-pms'), image('statefulsets', 'clusterplex-worker'),
            image('deployments', 'clusterplex-orchestrator')]
    if not required(live, [plex, plex, fork]):
        print('No existing release image changes')
        return
    print('Waiting for reviewed release and live idle check', flush=True)
    ticket = Path('/run/gate/allow')
    while not ticket.exists():
        time.sleep(0.2)
    if not valid(ticket.read_text(), os.environ['POD_UID'], time.time()):
        sys.exit('Expired or mismatched release')
    print('Idle check accepted')


if __name__ == '__main__':
    try:
        main(*sys.argv[1:])
    except Exception:
        sys.exit('Gate unavailable; defer')
