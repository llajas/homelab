import { readFileSync } from "node:fs";
import { Resolver } from "node:dns/promises";

const dns = new Resolver({timeout: 1500, tries: 2});
export const catalog = () => Object.entries(JSON.parse(readFileSync("/inventory/guests.json", "utf8")));
export const service = name => `${name}.virtual-machines.svc.cluster.local`;

// The reviewed inventory authorizes targets. DNS can only suppress an entry.
export async function published(name, protocol, port) {
  const host = service(name);
  try {
    const records = await dns.resolveSrv(`_${protocol}._tcp.${host}`);
    return records.some(r => r.name === host && r.port === port);
  } catch (err) {
    if (["ENODATA", "ENOTFOUND"].includes(err.code)) return false;
    throw err;
  }
}
