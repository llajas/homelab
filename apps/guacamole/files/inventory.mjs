import { createServer } from "node:http";
import { catalog, published } from "./catalog.mjs";

async function discover([name, guest]) {
  const rdp = !!guest.rdp && await published(name, "rdp", 3389);
  const ssh = guest.sshUser && await published(name, "ssh", 22)
    ? `ssh ${guest.sshUser}@${guest.hostname}` : null;
  return rdp || ssh ? {name, rdp, ssh} : null;
}

createServer(async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  if (req.method !== "GET" || req.url !== "/kubevirt/guests") return res.writeHead(404).end();
  try {
    const guests = await Promise.all(catalog().map(discover));
    res.writeHead(200, {"Content-Type": "application/json"}).end(JSON.stringify(guests.filter(Boolean)));
  } catch {
    res.writeHead(503).end();
  }
}).listen(3100, "127.0.0.1");
