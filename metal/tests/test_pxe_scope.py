import unittest, subprocess, tempfile, pathlib, os, yaml
ROOT = pathlib.Path(__file__).resolve().parents[1]
ROLE = ROOT / 'roles/pxe_server'
class ScopeTest(unittest.TestCase):
 def check_render(self, targets):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d); tasks=yaml.safe_load((ROLE/'tasks/main.yml').read_text()); names=['Select PXE installation targets','Validate PXE installation targets','Generate dnsmasq config','Generate GRUB config','Generate init config for each machine']; selected=[t for t in tasks if t.get('name') in names]
   for t in selected:
    if 'ansible.builtin.template' in t:
     template=t['ansible.builtin.template']; template['src']=str(ROLE/'templates'/template['src']); template['dest']=str(p / ('{{ item }}.ks' if 'loop' in t else pathlib.Path(template['src']).name))
   play=[{'hosts':'localhost','gather_facts':False,'vars':{'pxe_interface':'eth0','pxe_vlan_ip':'192.0.2.1','dhcp_proxy':True,'iso_url':'https://example.org/test.iso','pxe_gateway':'192.0.2.1','pxe_netmask':'255.255.255.0','dns_server':'192.0.2.1','timezone':'UTC','ssh_public_key':'ssh-ed25519 fixture'},'tasks':selected}]; 
   if targets is not None: play[0]['vars']['pxe_install_targets']=targets
   (p/'play.yml').write_text(yaml.safe_dump(play)); (p/'inventory').write_text('[metal]\nmetal3 mac=00:23:24:ab:99:b9 disk=sda network_interface=eth0 ansible_host=192.0.2.3\nmetal4 mac=6c:4b:90:3e:58:61 disk=sda network_interface=eth0 ansible_host=192.0.2.4\n')
   r=subprocess.run(['ansible-playbook','-i',str(p/'inventory'),str(p/'play.yml')],text=True,capture_output=True,env=dict(os.environ,ANSIBLE_LOCAL_TEMP=str(p/'tmp'),ANSIBLE_REMOTE_TEMP=str(p/'remote')),timeout=90)
   if targets == ['unknown'] or targets == []:
    self.assertNotEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('PXE targets must be',r.stdout); return
   self.assertEqual(r.returncode,0,r.stdout+r.stderr)
   dns=(p/'dnsmasq.conf.j2').read_text(); grub=(p/'grub.cfg.j2').read_text()
   self.assertIn('dhcp-ignore=tag:!pxe-allowed',dns)
   self.assertIn('dhcp-host=00:23:24:ab:99:b9,set:pxe-allowed',dns)
   self.assertIn('inst.ks=http://192.0.2.1/init-config/${net_default_mac}.ks',grub)
   self.assertTrue((p/'metal3.ks').exists())
   packages=(p/'metal3.ks').read_text().split('%packages\n',1)[1].split('%end',1)[0].splitlines()
   self.assertIn('nfs-utils',packages); self.assertIn('cryptsetup',packages)
   self.assertNotIn('python3.13',packages)  # Not present on the Fedora Server DVD.
   self.assertIn('older controller Ansible cannot use Python 3.15', '\n'.join(packages))
   self.assertIn('Remove that workaround after upgrading controller Ansible', '\n'.join(packages))
   if targets is None:
    self.assertIn('6c:4b:90:3e:58:61',dns); self.assertIn('6c:4b:90:3e:58:61',grub); self.assertTrue((p/'metal4.ks').exists())
   else:
    self.assertNotIn('6c:4b:90:3e:58:61',dns); self.assertIn('if [ "${net_default_mac}" = "00:23:24:ab:99:b9" ]; then',grub); self.assertNotIn('6c:4b:90:3e:58:61',grub); self.assertFalse((p/'metal4.ks').exists())
 def test_targeted_render(self): self.check_render(['metal3'])
 def test_full_inventory_render(self): self.check_render(None)
 def test_unknown_target_rejected(self): self.check_render(['unknown'])
 def test_empty_target_rejected(self): self.check_render([])
if __name__ == '__main__': unittest.main()
