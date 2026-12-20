"""Read-only smoke test inside the web container, without an owner session."""
import json
import subprocess

def fetch(path):
    return subprocess.check_output([
        "kubectl", "-n", "guacamole", "exec", "deploy/portal", "-c", "web", "--",
        "curl", "-fsS", "http://127.0.0.1:8080/" + path,
    ], text=True)

assert any("kubevirt-guests" in patch and ".home-view .all-connections" in patch
           for patch in json.loads(fetch("api/patches")))
home = fetch("templates.js").split("app/home/templates/home.html", 1)[1]
assert "home-view" in home and "all-connections" in home
assert "kubevirt-guests" in fetch("app.js")
print("KubeVirt extension and Guacamole home template present")