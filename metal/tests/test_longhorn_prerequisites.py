import unittest
from pathlib import Path
import yaml

ROLE = Path(__file__).resolve().parents[1] / "roles/nfs_utils/tasks/main.yml"

class LonghornPrerequisitesTest(unittest.TestCase):
    def test_kickstart_storage_packages(self):
        template = ROLE.parents[2] / "pxe_server/templates/kickstart.ks.j2"
        packages = template.read_text().split("%packages\n", 1)[1].split("%end", 1)[0].splitlines()
        self.assertIn("nfs-utils", packages)
        self.assertIn("cryptsetup", packages)
        self.assertNotIn("python3.13", packages)  # Not on the Fedora Server DVD.

    def test_fedora45_storage_requirements(self):
        tasks = yaml.safe_load(ROLE.read_text())
        commands = [str(t.get("ansible.builtin.command", "")) for t in tasks]
        self.assertTrue(any("dnf5" in c and "cryptsetup" in c and "nfs-utils" in c for c in commands))
        self.assertTrue(any("modprobe" in c and "dm_crypt" in c for c in commands))
        copies = [t["ansible.builtin.copy"] for t in tasks if "ansible.builtin.copy" in t]
        self.assertTrue(any(c.get("dest") == "/etc/modules-load.d/longhorn.conf" and c.get("content", "").strip() == "dm_crypt" for c in copies))

if __name__ == "__main__":
    unittest.main()
