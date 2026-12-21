.POSIX:

env ?= "prod"

default: boot cluster

~/.ssh/id_ed25519:
	ssh-keygen -t ed25519 -P '' -f "$@"

boot: ~/.ssh/id_ed25519
	ansible-playbook \
		--inventory inventories/${env}.yml \
		boot.yml

cluster:
	ansible-playbook \
		--inventory inventories/${env}.yml \
		cluster.yml $(TAGS)

upgrade-cilium:
	ansible-playbook \
		--inventory inventories/${env}.yml \
		cilium.yml $(TAGS)

upgrade-k3s:
	ansible-playbook \
		--inventory inventories/${env}.yml \
		--extra-vars k3s_upgrade_mode=true \
		upgrade-k3s.yml $(TAGS)

console:
	ansible-console \
		--inventory inventories/${env}.yml
