"""Print one Arch guest as additive Helm values; no cluster or file writes."""
import argparse
import ipaddress
import json
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("profile", choices=["ssh", "desktop"])
    parser.add_argument("name")
    parser.add_argument("--mac", required=True)
    parser.add_argument("--ip", required=True, help="reserved Service VIP")
    parser.add_argument("--client", action="append", required=True, help="approved IPv4 CIDR (repeatable)")
    parser.add_argument("--verified-fingerprint", help="enable desktop RDP after verifying sha256:AA:... on guest")
    parser.add_argument("--guacamole", action="store_true", help="publish access in the catalog")
    parser.add_argument("--power", action="store_true", help="also opt in to Guacamole power controls")
    args = parser.parse_args()
    if (not re.fullmatch(r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", args.name)
            or args.name in ("arch-desktop", "true", "false", "null", "yes", "no", "on", "off", "y", "n")):
        parser.error("choose a new, non-reserved lowercase Service name")
    if not re.fullmatch(r"[0-9a-f][26ae](:[0-9a-f]{2}){5}", args.mac.lower()):
        parser.error("supply a locally administered unicast MAC")
    try:
        vip = ipaddress.IPv4Address(args.ip)
        if vip.is_unspecified or vip.is_multicast or vip.is_loopback or vip.is_reserved:
            parser.error("expected a unicast Service VIP")
        for client in args.client:
            net = ipaddress.IPv4Network(client)
            if not net.prefixlen or str(net) != client:
                parser.error("specify an explicit non-default client CIDR")
    except ValueError as exc:
        parser.error(str(exc))

    desktop = args.profile == "desktop"
    hostname = args.name + ".vm.lajas.tech"
    if desktop and len(hostname) > 64:
        parser.error("desktop hostname must fit the 64-character KRdp certificate CN limit")
    pin = args.verified_fingerprint
    if pin is not None and (not desktop or not re.fullmatch(r"sha256:([0-9a-fA-F]{2}:){31}[0-9a-fA-F]{2}", pin)):
        parser.error("only desktop accepts a verified SHA-256 certificate fingerprint")
    if args.power and not args.guacamole:
        parser.error("--power requires --guacamole")
    guac = {"enabled": args.guacamole, "power": args.power}
    if args.guacamole:
        guac["sshUser"] = "arch"
        if desktop:
            if not pin:
                parser.error("build the desktop first, then supply --verified-fingerprint")
            guac.update(rdpUser="desktop", rdpSecurity="tls", fingerprint=pin)

    guest = {
        "imageProfile": "arch-desktop", "cores": 2 if desktop else 1,
        "memory": "4Gi" if desktop else "2Gi", "disk": "40Gi" if desktop else "20Gi",
        "macAddress": args.mac.lower(), "seedSecret": args.name + "-seed",
        "access": {
            "hostname": hostname, "ip": args.ip, "clients": args.client,
            "ssh": True, "rdp": bool(pin), "guacamole": guac,
        },
    }
    print(json.dumps({"machines": {args.name: guest}}, indent=2))


if __name__ == "__main__":
    main()
