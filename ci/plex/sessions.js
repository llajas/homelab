'use strict';
// Executed via stdin inside PMS. Never forward a response, token or error.
function classify(status, date, text) {
  if (status !== 200 || !(Math.abs(Date.now() - date) <= 3000)) return 'unknown';
  try {
    const n = JSON.parse(text).MediaContainer.size;
    if (Number.isSafeInteger(n) && n > 0) return 'busy';
    // Accept only the observed idle wire format. Reject duplicate keys,
    // contradictory metadata and unexpected fields, even if size parses as 0.
    if (/^\s*\{\s*"MediaContainer"\s*:\s*\{\s*"size"\s*:\s*0\s*\}\s*\}\s*$/.test(text)) return 'idle';
  } catch {}
  return 'unknown';
}
module.exports = classify;

async function probe() {
  const prefs = require('fs').readFileSync('/config/Library/Application Support/Plex Media Server/Preferences.xml', 'utf8');
  const token = prefs.match(/ PlexOnlineToken="([A-Za-z0-9_-]+)"/)[1];
  const start = performance.now();
  const r = await fetch('http://127.0.0.1:32400/status/sessions', {
    signal: AbortSignal.timeout(3000), redirect: 'error', cache: 'no-store',
    headers: {Accept: 'application/json', 'X-Plex-Token': token, Pragma: 'no-cache'}
  });
  if (r.headers.has('age') || !/^application\/json(;|$)/i.test(r.headers.get('content-type'))) return 'unknown';
  const state = classify(r.status, Date.parse(r.headers.get('date')), await r.text());
  return performance.now() - start <= 3000 ? state : 'unknown';
}
if (process.argv[1] === '-') probe().then(console.log, () => console.log('unknown'));
