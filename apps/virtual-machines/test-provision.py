"""Offline scaffold tests; with Helm installed also check the merged chart."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

CHART = Path(__file__).resolve().parent
BASE = ["ssh", "lab-one", "--mac", "02:00:00:00:ab:01", "--ip", "192.0.2.10",
        "--client", "198.51.100.1/32"]
DESKTOP = ["desktop", "lab-two", "--mac", "02:00:00:00:ab:02", "--ip", "192.0.2.11",
           "--client", "198.51.100.2/32"]
PIN = "sha256:" + ":".join(f"{n:02X}" for n in range(32))


class Profiles(unittest.TestCase):
    def generate(self, *args):
        result = subprocess.run([sys.executable, "provision.py", *args], cwd=CHART,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_ssh(self):
        values = self.generate(*BASE, "--client", "203.0.113.0/28")
        self.assertEqual(values, {"machines": {"lab-one": {
            "imageProfile": "arch-desktop", "cores": 1, "memory": "2Gi", "disk": "20Gi",
            "macAddress": BASE[3], "seedSecret": "lab-one-seed",
            "access": {"hostname": "lab-one.vm.lajas.tech", "ip": BASE[5],
                       "clients": [BASE[7], "203.0.113.0/28"], "ssh": True, "rdp": False,
                       "guacamole": {"enabled": False, "power": False}},
        }}})

    def test_enrollment(self):
        ssh = self.generate(*BASE, "--guacamole")["machines"]["lab-one"]["access"]
        self.assertEqual(ssh["guacamole"], {"enabled": True, "power": False, "sshUser": "arch"})
        first = self.generate(*DESKTOP)["machines"]["lab-two"]
        self.assertEqual(first["memory"], "4Gi")
        self.assertIs(first["access"]["rdp"], False)
        self.assertIs(first["access"]["guacamole"]["enabled"], False)
        enrolled = [*DESKTOP, "--verified-fingerprint", PIN]
        native = self.generate(*enrolled)["machines"]["lab-two"]["access"]
        self.assertIs(native["rdp"], True)
        self.assertIs(native["guacamole"]["enabled"], False)
        for flags in ([], ["--power"]):
            vm = self.generate(*enrolled, "--guacamole", *flags)["machines"]["lab-two"]
            first["access"].update(rdp=True, guacamole={
                "enabled": True, "power": bool(flags), "sshUser": "arch", "rdpUser": "desktop",
                "rdpSecurity": "tls", "fingerprint": PIN})
            self.assertEqual(vm, first)

    def test_hostname_limits(self):
        name = "a" * 63
        ssh = self.generate("ssh", name, *BASE[2:])["machines"][name]
        self.assertEqual(ssh["access"]["hostname"], name + ".vm.lajas.tech")

        name = "a" * 50
        enrolled = ["--verified-fingerprint", PIN]
        for flags in ([], enrolled, [*enrolled, "--guacamole"]):
            with self.subTest(flags=flags):
                args = [*DESKTOP[2:], *flags]
                vm = self.generate("desktop", name, *args)["machines"][name]
                self.assertEqual(vm["access"]["hostname"], name + ".vm.lajas.tech")
                result = subprocess.run([sys.executable, "provision.py", "desktop", name + "a", *args],
                                        cwd=CHART, capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("KRdp", result.stderr)
                self.assertFalse(result.stdout)

    def test_invalid(self):
        cases = [BASE[:-2], [*BASE, "--power"], [*BASE, "--verified-fingerprint", PIN],
                 [*DESKTOP, "--guacamole"], [*DESKTOP, "--verified-fingerprint", "bad"],
                 [*DESKTOP, "--verified-fingerprint", PIN, "--power"]]
        for i, value in [(1, "arch-desktop"), (1, "a-"), (1, "a" * 64), (1, "true"),
                         (3, "01:00:00:00:00:01"), (3, "00:00:00:00:00:01"), (3, "bad"),
                         (5, "192.0.2.1,192.0.2.2"), (5, "0.0.0.0"), (7, "0.0.0.0/0"),
                         (7, "198.51.100.2/24"), (7, "198.51.100.2")]:
            cases.append([*BASE[:i], value, *BASE[i + 1:]])
        for case in cases:
            with self.subTest(args=case):
                result = subprocess.run([sys.executable, "provision.py", *case], cwd=CHART,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertIn("error:", result.stderr)
                self.assertFalse(result.stdout)

    @unittest.skipUnless(shutil.which("helm"), "install Helm for chart integration")
    def test_chart(self):
        def render(machines, error=None):
            result = subprocess.run(["helm", "template", "virtual-machines", ".", "-n", "virtual-machines",
                                     "--values", "-"], cwd=CHART, input=json.dumps({"machines": machines}),
                                    text=True, capture_output=True)
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

        one = self.generate(*BASE, "--guacamole")["machines"]["lab-one"]
        two = self.generate(*DESKTOP, "--guacamole", "--verified-fingerprint", PIN)["machines"]["lab-two"]
        baseline = render({})
        out = render({"lab-one": one, "lab-two": two})
        self.assertNotIn("kind: Secret", out)
        self.assertEqual(out.count("runStrategy: Manual"), baseline.count("runStrategy: Manual") + 2)
        for field in ("url", "checksum"):
            source = re.search(rf"^ +{field}: .+$", baseline, re.M).group()
            self.assertEqual(out.count(source), baseline.count(source) + 2)
        catalog = json.loads(json.loads(re.search(r"guests.json: (.+)", out).group(1)))
        self.assertEqual(catalog["lab-one"]["sshUser"], "arch")
        self.assertNotIn("rdp", catalog["lab-one"])
        self.assertEqual(catalog["lab-two"]["rdp"]["cert-fingerprints"], PIN)
        self.assertIn("name: browser-lab-two", out)
        self.assertNotIn("name: browser-lab-one", out)
        render({"arch-desktop": {"imageProfile": "arch-desktop"}}, "duplicate guest name")
        render({"bogus-": self.generate(*BASE)["machines"]["lab-one"]}, "invalid guest")
        invalid = {**one, "access": {**one["access"], "ip": "192.0.2.010"}}
        render({"lab-one": invalid}, "IPv4 VIP")
        for field in ("macAddress", "seedSecret", "hostname", "ip"):
            with self.subTest(field=field):
                conflict = {**two, "access": two["access"].copy()}
                if field in two:
                    conflict[field] = one[field].upper() if field == "macAddress" else one[field]
                else:
                    conflict["access"][field] = one["access"][field]
                render({"lab-one": one, "lab-two": conflict}, "duplicate " + field)
        render({"lab-one": one, "arch-desktop": {"checksum": "bad"}}, "pinned Arch")

    def test_seed_name(self):
        # No external commands on PATH. Only inspect the create target, never the payload.
        script = """
            PATH=/nonexistent
            cut() { printf '%s\\n' 'ssh-ed25519 Zml4dHVyZQ=='; }
            ssh-keygen() { :; }
            kubectl() { [[ $1 == -n && $2 == virtual-machines && $3 == create &&
                           $4 == secret && $5 == generic ]] && printf '%s' "$6"; }
            source ./seed.sh
        """
        for args, expected in (([], "arch-desktop-seed"), (["lab-two"], "lab-two-seed"),
                               (["-unsafe"], ""), (["lab\nother"], ""), ([""], ""),
                               (["lab", "extra"], ""), (["a" * 64], "")):
            with self.subTest(args=args):
                result = subprocess.run(["bash", "-c", script, "test", "/dev/stdin", *args],
                                        cwd=CHART, input="ssh-ed25519 Zml4dHVyZQ==\n",
                                        capture_output=True, text=True)
                self.assertEqual(result.stdout, expected)
                self.assertEqual(result.returncode == 0, bool(expected))


if __name__ == "__main__":
    unittest.main()
