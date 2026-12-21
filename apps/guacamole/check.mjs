import assert from "node:assert/strict";
const root = "http://127.0.0.1:3000/";
const origin = "https://vm.lajas.tech";
const headers = {host: "vm.lajas.tech", origin};
const post = (body, from=origin) => fetch(root, {method: "POST", headers: {...headers, origin: from}, body: new URLSearchParams({password:body}), redirect:"manual"});
assert.equal((await fetch(root,{headers})).status,200);
assert.equal((await fetch(root+"rdp/arch-desktop",{headers})).status,200);
assert.equal((await fetch(root+"rdp/not-in-catalog",{headers})).status,404);
assert.equal((await post("fixture","https://invalid.example")).status,403);
assert.equal((await post("")).status,400);
assert.equal((await post("x".repeat(4097))).status,413);
const submit = name => fetch(root+"rdp/"+name, {method: "POST", headers,
  body: new URLSearchParams({password: "fixture"}), redirect: "manual"});
assert.equal((await submit("not-in-catalog")).status,404);
const r = await submit("arch-desktop");
assert.equal(r.status,303);
assert.equal(r.headers.get("cache-control"),"no-store");
const token = r.headers.get("location").split("/guacamole/#/?token=")[1];
assert.ok(token);
const api = "http://127.0.0.1:8080/guacamole/api/session";
const auth = {"Guacamole-Token":token};
try {
  const list = await fetch(api + "/data/json/connections", {headers:auth});
  assert.equal(list.status,200);
  assert.deepEqual(Object.keys(await list.json()), ["arch-desktop"]);
} finally {
  assert.ok((await fetch(api,{method:"DELETE",headers:auth})).ok);
}
console.log("PASS: form boundaries, Guacamole JSON login, single guest, revocation");