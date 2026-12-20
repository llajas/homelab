import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { createCipheriv, createHmac } from "node:crypto";

const key = Buffer.from(readFileSync("/key/hex", "utf8"), "hex");
if (key.length !== 16) throw Error("Invalid session key");
const page = `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Arch desktop</title><main><h1>Arch desktop</h1>
<form method="post" action="/">
<label>Password for desktop <input type="password" name="password" required autofocus autocomplete="off"></label>
<button>Connect</button></form></main></html>`;

// Guacamole JSON authentication wire format: HMAC followed by JSON, encrypted together.
async function launch(password) {
  const parameters = {
    hostname: "arch-desktop.virtual-machines.svc.cluster.local", port: "3389",
    security: "tls", username: "desktop", password,
    "cert-fingerprints": "sha256:39:82:E4:FA:3D:12:98:83:4A:7B:BF:6F:4A:7A:22:0A:0A:65:73:53:80:03:E9:FE:DA:AE:BE:AB:01:D4:00:50",
    "resize-method": "display-update", "color-depth": "32", "disable-audio": "true"
  };
  const body = Buffer.from(JSON.stringify({
    username: "owner", expires: Date.now() + 30 * 60_000,
    connections: { Arch: { protocol: "rdp", parameters } }
  }));
  const mac = createHmac("sha256", key).update(body).digest();
  const cipher = createCipheriv("aes-128-cbc", key, Buffer.alloc(16));
  const data = Buffer.concat([cipher.update(mac), cipher.update(body), cipher.final()]).toString("base64");
  const response = await fetch("http://127.0.0.1:8080/guacamole/api/tokens", {
    method: "POST", body: new URLSearchParams({ data }), redirect: "error", signal: AbortSignal.timeout(8000)
  });
  if (!response.ok) throw Error();
  const { authToken, dataSource } = await response.json();
  if (dataSource !== "json" || !/^[a-zA-Z0-9_-]{64}$/.test(authToken)) throw Error();
  return authToken;
}

createServer({ requestTimeout: 15000 }, async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("Referrer-Policy", "same-origin");
  res.setHeader("Content-Security-Policy", "default-src \x27none\x27; frame-ancestors \x27none\x27; form-action \x27self\x27; base-uri \x27none\x27");
  if (req.url !== "/") return res.writeHead(404).end();
  if (req.method === "GET") return res.writeHead(200, {"Content-Type":"text/html; charset=utf-8"}).end(page);
  if (req.method !== "POST" || req.headers.origin !== "https://vm.lajas.tech") return res.writeHead(403).end();
  if (req.headers["content-type"]?.split(";")[0] !== "application/x-www-form-urlencoded") return res.writeHead(415).end();
  try {
    let form = "";
    for await (const chunk of req) {
      if (form.length + chunk.length > 4096) return res.writeHead(413).end();
      form += chunk.toString("latin1");
    }
    const password = new URLSearchParams(form).get("password");
    if (!password) return res.writeHead(400).end();
    const token = await launch(password);
    res.writeHead(303, { Location: `/guacamole/#/?token=${token}` }).end();
  } catch {
    res.writeHead(502).end("Desktop gateway unavailable. Please try again.");
  }
}).listen(3000, "127.0.0.1");
