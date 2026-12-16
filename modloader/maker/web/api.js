// Talks to the Maker's local server. The token comes from the address the Maker opened (#t=...) and stays in this tab.
const fromHash = new URLSearchParams(location.hash.slice(1)).get('t');
if (fromHash) { sessionStorage.setItem('maker-token', fromHash); history.replaceState(null, '', location.pathname); }
export const token = sessionStorage.getItem('maker-token') || '';

async function call(method, path, body, raw) {
  const opts = { method, headers: { 'X-Maker-Token': token } };
  if (raw) { opts.body = raw; opts.headers['Content-Type'] = 'application/octet-stream'; }
  else if (body !== undefined) { opts.body = JSON.stringify(body); opts.headers['Content-Type'] = 'application/json'; }
  let res;
  try { res = await fetch('/api/' + path, opts); }
  catch (e) { throw new Error('The Mod Maker is not running any more. Start it again from the launcher.'); }
  const data = await res.json().catch(() => ({ error: 'Unexpected answer from the Mod Maker.' }));
  if (!res.ok) throw new Error(data.error || 'Error ' + res.status);
  return data;
}
export const get = path => call('GET', path);
export const post = (path, body) => call('POST', path, body ?? {});
export const del = path => call('DELETE', path);
export const upload = (path, blob) => call('POST', path, undefined, blob);
export const cardImage = (id, size = 200) => `/api/card/${id}.jpg?s=${size}&t=${encodeURIComponent(token)}`;
export const assetImage = (path, size = 400, bust = '') => `/api/asset?p=${encodeURIComponent(path)}&s=${size}&t=${encodeURIComponent(token)}${bust ? '&v=' + bust : ''}`;
