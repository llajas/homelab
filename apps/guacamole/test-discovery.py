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
vm["access"]["hostname"] = "second.vm.lajas.tech"
second = render("--set-json", "machines.second=" + json.dumps(vm))
assert inventory(second)["second"]["hostname"] == "second.vm.lajas.tech"
policy = next(d for d in second if d["metadata"]["name"] == "browser-second")
assert policy["spec"]["egress"][0]["toEndpoints"][0]["matchLabels"]["k8s:guest"] == "second"
assert policy["spec"]["egress"][0]["toPorts"][0]["ports"] == [{"port": "3389", "protocol": "TCP"}]
for opt in ("fingerprint=bad", "rdpUser=<bad>", "enabled=notabool"):
    assert subprocess.run(["helm", "template", "test", str(chart), "--set-string", base + opt],
                          capture_output=True).returncode != 0
print("PASS: opt-in, native resources unchanged, second VM, egress, invalid settings")
portal = chart.parent / "guacamole"
docs = list(yaml.safe_load_all(subprocess.check_output(["helm", "template", "guacamole", str(portal)])))
for d in docs:
    if d["kind"] != "Deployment":
        continue
    pod = d["spec"]["template"]["spec"]
    assert not pod["automountServiceAccountToken"]
    assert any(v.get("configMap", {}).get("name") == "guest-catalog" for v in pod["volumes"]), "catalog not mounted"
    if d["metadata"]["name"] == "portal":
        assert "--upstream=http://127.0.0.1:3100/kubevirt/" in pod["containers"][0]["args"]
print("PASS: shared inventory and loopback proxy")