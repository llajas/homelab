import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROLE = Path(__file__).resolve().parents[1] / "roles/k3s"

class TokenBootstrapTest(unittest.TestCase):
    def run_case(self, server_token=None, join_token=None, server_dir=False, upgrade=False, repeat=False):
        with tempfile.TemporaryDirectory(prefix="k3s-token-test-") as tmp:
            root = Path(tmp)
            (root / "data").mkdir()
            (root / "node").mkdir()
            (root / "k3s").mkdir()
            (root / "node/password").write_text("node-secret\n")
            if server_dir or server_token is not None:
                (root / "data/server").mkdir()
            if server_token is not None:
                (root / "data/server/token").write_text(server_token)
            if join_token is not None:
                (root / "k3s/join-token").write_text(join_token)
            tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
            start = next(i for i, task in enumerate(tasks) if task["name"] == "Check if k3s token file exists on the first node")
            end = next(i for i, task in enumerate(tasks) if task["name"] == "Copy k3s config files")
            play = [{"hosts": "all", "gather_facts": False, "vars_files": [str(ROLE / "defaults/main.yml")], "tasks": tasks[start:end]}]
            (root / "play.yml").write_text(yaml.safe_dump(play))
            variables = {"k3s_data_dir": str(root / "data"), "k3s_join_token_file": str(root / "k3s/join-token"), "k3s_upgrade_mode": upgrade}
            (root / "vars.json").write_text(json.dumps(variables))
            (root / "inventory").write_text("[masters]\nmaster ansible_connection=local ansible_python_interpreter=/usr/bin/python3\n")
            env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root / "tmp"), ANSIBLE_REMOTE_TEMP=str(root / "remote"))
            def run():
                return subprocess.run(["ansible-playbook", "-i", str(root / "inventory"), str(root / "play.yml"), "-e", "@" + str(root / "vars.json")], env=env, capture_output=True, text=True)
            result = run()
            token_path = root / "k3s/join-token"
            first = token_path.read_text() if token_path.exists() else None
            second = run() if repeat and result.returncode == 0 else None
            self.assertEqual((root / "node/password").read_text(), "node-secret\n")
            if second:
                self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                self.assertEqual(token_path.read_text(), first)
                self.assertIn("changed=0", second.stdout)
            self.assertNotIn("cluster-secret", result.stdout + result.stderr)
            self.assertNotIn("node-secret", result.stdout + result.stderr)
            return result, first

    def test_existing_cluster_token_is_preserved(self):
        result, token = self.run_case("K10fixture::server:cluster-secret\n", "cluster-secret\n", repeat=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(token, "cluster-secret\n")

    def test_incorrect_join_token_is_replaced_from_server(self):
        result, token = self.run_case("K10fixture::server:cluster-secret\n", "node-secret\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(token, "K10fixture::server:cluster-secret\n")

    def test_fresh_first_server_generates_once(self):
        result, token = self.run_case(repeat=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(token), 32)

    def test_empty_server_token_fails_closed(self):
        result, token = self.run_case(server_token="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(token)

    def test_upgrade_without_token_fails_closed(self):
        result, token = self.run_case(upgrade=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(token)

    def test_existing_server_without_token_fails_closed(self):
        result, token = self.run_case(server_dir=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(token)

    def test_first_master_runs_before_other_nodes(self):
        cluster = yaml.safe_load((ROLE.parents[1] / "cluster.yml").read_text())
        play = next(item for item in cluster if item.get("name") == "Create Kubernetes cluster")
        self.assertEqual(play["serial"], 1)
        with tempfile.TemporaryDirectory(prefix="k3s-order-test-") as tmp:
            root = Path(tmp)
            inventory = "[workers]\nworker ansible_connection=local\n[masters]\nfirst ansible_connection=local\nsecond ansible_connection=local\n"
            (root / "inventory").write_text(inventory)
            play = [{"hosts": play["hosts"], "serial": play["serial"], "gather_facts": False, "tasks": [{"ansible.builtin.debug": {"msg": "ORDER={{ inventory_hostname }}"}}]}]
            (root / "play.yml").write_text(yaml.safe_dump(play))
            env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root / "tmp"), ANSIBLE_REMOTE_TEMP=str(root / "remote"))
            result = subprocess.run(["ansible-playbook", "-i", str(root / "inventory"), str(root / "play.yml")], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertLess(result.stdout.index("ORDER=first"), result.stdout.index("ORDER=second"))
            self.assertLess(result.stdout.index("ORDER=second"), result.stdout.index("ORDER=worker"))

if __name__ == "__main__":
    unittest.main()
