import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
import yaml

ROLE = Path(__file__).resolve().parents[1] / 'roles/k3s'

class RestartTest(unittest.TestCase):
    def test_config_changes_and_interrupted_binary_are_recovered(self):
        with tempfile.TemporaryDirectory(prefix='k3s-restart-') as tmp:
            root = Path(tmp)
            (root / 'binary-source').write_text('binary-v1')
            (root / 'config-source').write_text('config-v1')
            (root / 'service-source').write_text('service-v1')
            (root / 'token').write_text('fixture-token')
            tasks = yaml.safe_load((ROLE / 'tasks/main.yml').read_text())
            start = next(i for i,t in enumerate(tasks) if t['name'] == 'Copy k3s binary to nodes')
            end = next(i for i,t in enumerate(tasks) if t['name'] == 'Get Kubernetes config file')
            selected = []
            for task in tasks[start:end]:
                if task['name'] == 'Copy kube-vip manifests':
                    continue
                if task['name'] == 'Copy k3s binary to nodes':
                    task['ansible.builtin.copy'].update(src=str(root/'binary-source'), dest=str(root/'binary'))
                    task['ansible.builtin.copy'].pop('owner', None)
                    task['ansible.builtin.copy'].pop('group', None)
                if task['name'] == 'Fingerprint K3s service inputs':
                    task['loop'][0] = str(root/'binary')
                if task['name'] == 'Copy k3s config files':
                    task['loop'] = [{'src':str(root/'config-source'), 'dest':str(root/'config')}, {'src':str(root/'service-source'), 'dest':str(root/'service')}]
                if task['name'] == 'Enable k3s service':
                    selected.append({'name':'Simulate interrupted service operation', 'ansible.builtin.fail':{'msg':'simulated interruption'}, 'when':'simulate_interruption | bool'})
                    state = task.pop('ansible.builtin.systemd')['state']
                    task['ansible.builtin.debug'] = {'msg':'SERVICE_STATE=' + state}
                    task.pop('until', None)
                    task.pop('retries', None)
                selected.append(task)
            play = [{'hosts':'all','gather_facts':False,'vars':{'k3s_join_token_file':str(root/'token'), 'k3s_config_file':str(root/'config'), 'k3s_service_file':str(root/'service'), 'k3s_data_dir':str(root), 'simulate_interruption':False},'tasks':selected}]
            (root/'play.yml').write_text(yaml.safe_dump(play))
            (root/'inventory').write_text('[masters]\nfixture ansible_connection=local ansible_python_interpreter=/usr/bin/python3\n')
            env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(root/'tmp'), ANSIBLE_REMOTE_TEMP=str(root/'remote'), ANSIBLE_NOCOLOR='1')
            def run(interrupt=False):
                return subprocess.run(['ansible-playbook','-i',str(root/'inventory'),str(root/'play.yml'),'-e',json.dumps({'simulate_interruption':interrupt})],capture_output=True,text=True,env=env,timeout=90)
            def state(expected):
                result = run()
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertIn('SERVICE_STATE='+expected,result.stdout)
            state('restarted')
            state('started')
            (root/'config-source').write_text('config-v2')
            state('restarted')
            state('started')
            (root/'service-source').write_text('service-v2')
            state('restarted')
            state('started')
            (root/'binary-source').write_text('binary-v2')
            interrupted = run(True)
            self.assertNotEqual(interrupted.returncode,0,interrupted.stdout+interrupted.stderr)
            self.assertEqual((root/'binary').read_text(),'binary-v2')
            state('restarted')
            state('started')

if __name__ == '__main__':
    unittest.main()
