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
            play = [{"hosts": "all", "gather_facts": False, "vars": {"k3s_upgrade_mode": False}, "tasks": [t for t in tasks[start:end] if t["name"] not in ("Download k3s binary", "Copy k3s binary to nodes")]}]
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

    def test_preflight_precedes_binary_replacement(self):
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        names = [t["name"] for t in tasks]
        self.assertLess(names.index("Refuse to overwrite a different local server token"), names.index("Copy k3s binary to nodes"))

    def test_config_uses_selected_data_directory(self):
        self.assertIn("data-dir: {{ k3s_data_dir | to_json }}", (ROLE / "templates/config.yaml.j2").read_text())

    def test_service_uses_configured_config_path(self):
        self.assertIn("--config=", (ROLE / "templates/k3s.service.j2").read_text())
        self.assertIn("k3s_config_file", (ROLE / "templates/k3s.service.j2").read_text())

    def test_kubeconfig_tasks_suppress_secrets(self):
        tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
        for name in ("Get Kubernetes config file", "Write Kubernetes config file with the correct cluster address"):
            self.assertTrue(next(t for t in tasks if t["name"] == name).get("no_log"))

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

    def test_stale_join_does_not_substitute_for_missing_server_token(self):
        result, token = self.run_case(join_token="stale-secret", server_dir=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(token, "stale-secret")

    def test_secure_tokens_with_different_ca_hashes_are_not_equivalent(self):
        result, token = self.run_case("K10source::server:cluster-secret\n", "K10other::server:cluster-secret\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(token, "K10source::server:cluster-secret\n")

    def test_limited_join_refuses_empty_source(self):
        result, source, target = self.run_two_nodes(source_token=None, target_token=None)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(source)
        self.assertIsNone(target)

    def test_existing_server_with_different_token_is_not_overwritten(self):
        result, source, target = self.run_two_nodes(source_token="K10source::server:cluster-secret\n", target_token="K10other::server:other-secret\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target, "original-target\n")

    def test_matching_existing_server_can_continue(self):
        result, source, target = self.run_two_nodes(source_token="K10source::server:cluster-secret\n", target_token="K10source::server:cluster-secret\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(target, "K10source::server:cluster-secret\n")

    def test_fresh_target_uses_existing_source_token(self):
        result, source, target = self.run_two_nodes(source_token="K10source::server:cluster-secret\n", target_token=None)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(target, "K10source::server:cluster-secret\n")

    def test_fresh_join_preserves_server_ca_hash(self):
        secure = "K10source::server:cluster-secret\n"
        short = "cluster-secret\n"
        for worker in (False, True):
            with self.subTest(worker=worker):
                result, source, target = self.run_two_nodes(secure, None, source_join=short, worker=worker)
                self.assertEqual(result.returncode, 0)
                self.assertTrue(source == short)
                self.assertTrue(target == secure, "Joining node lost the server CA hash")

    def test_existing_server_ca_hash_mismatch_fails_closed(self):
        result, source, target = self.run_two_nodes(source_token="K10source::server:cluster-secret\n", target_token="K10other::server:cluster-secret\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target, "original-target\n")

    def test_short_source_join_does_not_hide_local_ca_mismatch(self):
        result, source, target = self.run_two_nodes(source_token="K10source::server:cluster-secret\n", target_token="K10other::server:cluster-secret\n", source_join="cluster-secret\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target, "original-target\n")

    def test_empty_first_master_with_empty_peer_initializes(self):
        result, source, target = self.run_two_nodes(source_token=None, target_token=None, limit="source")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(source), 32)

    def test_empty_first_master_with_existing_peer_does_not_initialize(self):
        result, source, target = self.run_two_nodes(source_token=None, target_token="K10peer::server:cluster-secret\n", limit="source")
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(source)

    def run_two_nodes(self, source_token, target_token, source_join=None, limit="target", worker=False):
        with tempfile.TemporaryDirectory(prefix="k3s-two-node-") as tmp:
            root = Path(tmp)
            for name in ("source", "target"):
                (root / name / "data").mkdir(parents=True)
                (root / name / "config").mkdir()
            if source_token is not None:
                (root / "source/data/server").mkdir()
                (root / "source/data/server/token").write_text(source_token)
            if source_join is not None:
                (root / "source/config/join-token").write_text(source_join)
            if target_token is not None:
                (root / "target/data/server").mkdir()
                (root / "target/data/server/token").write_text(target_token)
                (root / "target/config/join-token").write_text("original-target\n")
            tasks = yaml.safe_load((ROLE / "tasks/main.yml").read_text())
            start = next(i for i, task in enumerate(tasks) if task["name"] == "Check if k3s token file exists on the first node")
            end = next(i for i, task in enumerate(tasks) if task["name"] == "Copy k3s config files")
            (root / "play.yml").write_text(yaml.safe_dump([{"hosts": "all", "gather_facts": False, "vars": {"k3s_upgrade_mode": False}, "tasks": [t for t in tasks[start:end] if t["name"] not in ("Download k3s binary", "Copy k3s binary to nodes")]}]))
            inventory = "[masters]\n"
            for name in ("source", "target"):
                if worker and name == "target":
                    inventory += "[workers]\n"
                inventory += f"{name} ansible_connection=local ansible_python_interpreter=/usr/bin/python3 k3s_data_dir={root}/{name}/data k3s_join_token_file={root}/{name}/config/join-token\n"
            (root / "inventory").write_text(inventory)
            env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root / "tmp"), ANSIBLE_REMOTE_TEMP=str(root / "remote"))
            result = subprocess.run(["ansible-playbook", "-i", str(root / "inventory"), str(root / "play.yml"), "--limit", limit], env=env, capture_output=True, text=True)
            def read(name):
                p = root / name / "config/join-token"
                return p.read_text() if p.exists() else None
            return result, read("source"), read("target")

    def test_cluster_play_includes_other_metal_members(self):
        cluster = yaml.safe_load((ROLE.parents[1] / "cluster.yml").read_text())
        play = next(item for item in cluster if item.get("name") == "Create Kubernetes cluster")
        with tempfile.TemporaryDirectory(prefix="k3s-metal-") as tmp:
            root = Path(tmp)
            (root / "inventory").write_text("[masters]\nfirst ansible_connection=local\n[workers]\nworker ansible_connection=local\n[metal:children]\nmasters\nworkers\n[metal]\nother ansible_connection=local\n")
            (root / "play.yml").write_text(yaml.safe_dump([{"hosts": play["hosts"], "serial": play["serial"], "gather_facts": False, "tasks": [{"ansible.builtin.debug": {"msg": "ORDER={{ inventory_hostname }}"}}]}]))
            env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root / "tmp"), ANSIBLE_REMOTE_TEMP=str(root / "remote"))
            result = subprocess.run(["ansible-playbook", "-i", str(root / "inventory"), str(root / "play.yml")], env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("ORDER=other", result.stdout)
            self.assertLess(result.stdout.index("ORDER=first"), result.stdout.index("ORDER=other"))

    def test_first_master_runs_before_other_nodes(self):
        cluster = yaml.safe_load((ROLE.parents[1] / "cluster.yml").read_text())
        play = next(item for item in cluster if item.get("name") == "Create Kubernetes cluster")
        self.assertEqual(play["serial"], 1)
        with tempfile.TemporaryDirectory(prefix="k3s-order-test-") as tmp:
            root = Path(tmp)
            inventory = "[workers]\nworker ansible_connection=local\n[masters]\nfirst ansible_connection=local\nsecond ansible_connection=local\n[metal:children]\nmasters\nworkers\n"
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
