"""Render the real VM chart and prove browser opt-in cannot publish a new native port."""
import json
import subprocess
from pathlib import Path

import yaml

chart = Path(__file__).resolve().parent.parent / "virtual-machines"


def render(*args):
    return list(yaml.safe_load_all(subprocess.check_output([
        "helm", "template", "virtual-machines", str(chart), "-n", "virtual-machines", *args])))


def inventory(docs):
    cms = [d for d in docs if d["kind"] == "ConfigMap" and d["metadata"]["name"] == "guest-catalog"]
    assert len(cms) == 1, "expected one guest catalog"
    assert cms[0]["metadata"]["namespace"] == "guacamole"
    return json.loads(cms[0]["data"]["guests.json"])


live = render()
arch = inventory(live)["arch-desktop"]
assert arch["rdp"]["username"] == "desktop" and arch["sshUser"] == "arch"
base = "machines.arch-desktop.access.guacamole."
off = render("--set", base + "enabled=false")
assert "arch-desktop" not in inventory(off)
assert [d for d in live if d["kind"] in ("Service", "VirtualMachine", "DataVolume")] == [
    d for d in off if d["kind"] in ("Service", "VirtualMachine", "DataVolume")]
vm = yaml.safe_load((chart / "values.yaml").read_text())["machines"]["arch-desktop"]
vm.update(macAddress="02:00:00:00:00:02", seedSecret="second-seed")
vm["access"].update(hostname="second.vm.lajas.tech", ip="192.0.2.2")
vm["access"]["guacamole"].pop("power", None)
second = render("--set-json", "machines.second=" + json.dumps(vm))
assert inventory(second)["second"]["hostname"] == "second.vm.lajas.tech"
assert not inventory(second)["second"].get("power")
assert not any(d["kind"] in ("Role", "RoleBinding") for d in off)
for enabled in (True, False):
    rendered = render("--set-json", "machines.second=" + json.dumps(vm), "--set", base + "power=" + str(enabled).lower())
    assert bool(inventory(rendered)["arch-desktop"].get("power")) == enabled
    roles = {d["metadata"]["name"]: d["rules"] for d in rendered if d["kind"] == "Role"}
    expected = {"guacamole-status": [{"apiGroups":["kubevirt.io"], "resources":["virtualmachines"],
                 "verbs":["get"], "resourceNames":["arch-desktop", "second"]}]}
    if enabled:
        expected["guacamole-power"] = [{"apiGroups":["subresources.kubevirt.io"],"resources":["virtualmachines/start","virtualmachines/stop"],
                                        "verbs":["update"],"resourceNames":["arch-desktop"]}]
    assert roles == expected, roles
    bindings = [d for d in rendered if d["kind"] == "RoleBinding"]
    assert {b["roleRef"]["name"] for b in bindings} == set(expected)
    assert all(b["subjects"] == [{"kind":"ServiceAccount","name":"guest-inventory","namespace":"guacamole"}] for b in bindings)
policy = next(d for d in second if d["metadata"]["name"] == "browser-second")
assert policy["spec"]["egress"][0]["toEndpoints"][0]["matchLabels"]["k8s:guest"] == "second"
assert policy["spec"]["egress"][0]["toPorts"][0]["ports"] == [{"port": "3389", "protocol": "TCP"}]
for opt in ("power=true", "fingerprint=bad", "rdpUser=<bad>", "enabled=notabool"):
    assert subprocess.run(["helm", "template", "test", str(chart), "--set-string", base + opt],
                          capture_output=True).returncode != 0
print("PASS: opt-in, native resources unchanged, second VM, egress, invalid settings")
portal = chart.parent / "guacamole"
docs = list(yaml.safe_load_all(subprocess.check_output(["helm", "template", "guacamole", str(portal)])))
values = yaml.safe_load((portal / "values.yaml").read_text())
web, gateway = [f"{values[k]['repository']}:{values[k]['tag']}" for k in ("webImage", "gatewayImage")]
version, digest = values["webImage"]["tag"].split("@")
for invalid in ("0.0.0@" + values["gatewayImage"]["tag"].split("@")[1], version, version + "@" + digest):
    result = subprocess.run(["helm", "template", "guacamole", str(portal), "--set-string",
                             "gatewayImage.tag=" + invalid], capture_output=True, text=True)
    assert result.returncode != 0 and "Guacamole runtime pair" in result.stderr, invalid
assert {d["metadata"]["name"] for d in docs if d["kind"] == "Deployment"} == {"portal", "login"}
configs = {d["metadata"]["name"]: d["data"] for d in docs if d["kind"] == "ConfigMap"}
assert "launch" not in configs and set(configs["portal"]) == {"bootstrap.sql", "ca.crt"}
for d in docs:
    if d["kind"] != "Deployment":
        continue
    pod = d["spec"]["template"]["spec"]
    assert not pod["automountServiceAccountToken"]
    assert any(v.get("configMap", {}).get("name") == "guest-catalog" for v in pod["volumes"]), "catalog not mounted"
    role = d["metadata"]["name"]
    containers = {c["name"]: c for c in pod["initContainers"] + pod["containers"]}
    assert containers["web"]["image"] == web
    assert {"name": "BROWSER_ROLE", "value": role} in containers["web"]["env"]
    sidecar = "inventory" if role == "portal" else "launch"
    assert containers["session"]["command"] == ["node", "/app/session.mjs", role]
    assert containers[sidecar]["command"] == ["node", f"/app/{sidecar}.mjs"]
    for name in ("session", sidecar):
        assert containers[name]["image"] == gateway
        assert all(m["mountPath"] != "/app" for m in containers[name]["volumeMounts"])
    if role == "portal":
        assert containers["schema"]["image"] == web
        assert "--alpha-config=/proxy/proxy.yaml" in containers["login"]["args"]
        assert pod["serviceAccountName"] == "guest-inventory"
        proxy = yaml.safe_load(configs["portal-proxy"]["proxy.yaml"])
        upstream = proxy["upstreamConfig"]["upstreams"][0]
        assert upstream["path"] == "/kubevirt/" and upstream["uri"] == "unix:///control/api.sock" and not upstream["proxyWebSockets"]
        assert proxy["providers"][0]["oidcConfig"]["emailClaim"] == "sub"
        assert next(h for h in proxy["injectRequestHeaders"] if h["name"] == "Cookie")["values"] == [{"secretSource":{"value":"ignored=1"}}]
        assert {h["name"] for h in proxy["injectRequestHeaders"] if not h["preserveRequestValue"]} == {"Cookie", "X-Forwarded-Email"}
        assert [v["projected"]["sources"][0]["serviceAccountToken"]["expirationSeconds"] for v in pod["volumes"] if "projected" in v] == [600]
    else:
        assert "serviceAccountName" not in pod and not any("projected" in v for v in pod["volumes"])
    for volume, allowed in [("control", {"inventory", "login"}), ("kube", {"inventory"})]:
        actual = {n for n,c in containers.items() if any(m["name"] == volume for m in c.get("volumeMounts", []))}
        assert actual == (allowed if role == "portal" else set())
print("PASS: scoped VM permissions, isolated socket and projected token, image-backed runtimes")