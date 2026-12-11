// Cloudflare Worker: a read-only proxy between Body Browser and the lepoly API.
// The lepoly API key is kept in this Worker as the secret LEPOLY_KEY; it is never sent to the browser
// and never stored in the repository.
//
// Routes (GET only):
//   /list                        -> every asset in the collection: [{id, name, versionId, processing}]
//   /glb?asset=ID&version=VID    -> the GLB file itself (status 202 + Retry-After while lepoly is still preparing it)
//
// Optional Worker variables: LIBRARY (default "my-assets"), COLLECTION (default "caesar-bodies"),
// ALLOWED_ORIGINS (comma-separated; default below).

const API = 'https://api.lepoly.com/v1';
const DEFAULT_ORIGINS = ['https://sressler.github.io', 'http://localhost', 'http://127.0.0.1'];

export default {
  async fetch(req, env) {
    const origin = req.headers.get('Origin') || '';
    const allowed = (env.ALLOWED_ORIGINS ? env.ALLOWED_ORIGINS.split(',').map(s => s.trim()) : DEFAULT_ORIGINS);
    const ok = allowed.some(a => origin === a || origin.startsWith(a + ':'));   // localhost on any port
    const cors = {
      'Access-Control-Allow-Origin': ok ? origin : allowed[0],
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Access-Control-Expose-Headers': 'Retry-After',
      'Vary': 'Origin',
    };
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors });
    if (req.method !== 'GET') return json({ error: 'GET only' }, 405, cors);
    if (origin && !ok) return json({ error: 'origin not allowed' }, 403, cors);
    if (!env.LEPOLY_KEY) return json({ error: 'LEPOLY_KEY secret is not set on this Worker' }, 500, cors);

    const url = new URL(req.url);
    const lib = env.LIBRARY || 'my-assets', col = env.COLLECTION || 'caesar-bodies';
    const api = (path, init = {}) => fetch(API + path, {
      ...init, headers: { 'Authorization': 'Bearer ' + env.LEPOLY_KEY, 'Accept': 'application/json', ...(init.headers || {}) },
    });

    try {
      if (url.pathname === '/list') {
        const out = [];
        let cursor = '';
        for (let page = 0; page < 200; page++) {   // 100 per page; 200 pages = 20,000 assets at most
          const r = await api(`/libraries/${encodeURIComponent(lib)}/collections/${encodeURIComponent(col)}/assets?limit=100${cursor ? '&cursor=' + encodeURIComponent(cursor) : ''}`);
          if (!r.ok) return json({ error: `lepoly ${r.status}`, detail: await r.text() }, r.status, cors);
          const d = await r.json();
          for (const a of d.data || []) out.push({
            id: a.id, name: a.name,
            versionId: a.currentVersion ? a.currentVersion.id : null,
            processing: a.currentVersion ? !!a.currentVersion.processing : false,
          });
          if (!d.nextCursor) break;
          cursor = d.nextCursor;
        }
        return json(out, 200, { ...cors, 'Cache-Control': 'max-age=60' });
      }

      if (url.pathname === '/glb') {
        const asset = url.searchParams.get('asset'), version = url.searchParams.get('version');
        if (!/^[\w-]+$/.test(asset || '') || !/^[\w-]+$/.test(version || '')) return json({ error: 'asset and version are required' }, 400, cors);
        const base = `/assets/${asset}/versions/${version}`;
        let r = await api(base + '/download?file=glb');
        if (r.status === 409) {   // GLB not prepared yet: ask lepoly to prepare it, tell the page to try again
          const e = await r.json().catch(() => ({}));
          const code = e && e.error && e.error.code;
          if (code === 'EXPORT_NOT_READY') {
            await api(base + '/exports', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ format: 'glb' }) });
            return json({ preparing: true }, 202, { ...cors, 'Retry-After': '5' });
          }
          return json({ error: code || 'lepoly 409', detail: e }, 409, cors);
        }
        if (!r.ok) return json({ error: `lepoly ${r.status}`, detail: await r.text() }, r.status, cors);
        const d = await r.json();
        const f = await fetch(d.url);   // signed URL, valid for 15 minutes
        if (!f.ok) return json({ error: `file ${f.status}` }, 502, cors);
        const headers = { ...cors, 'Content-Type': 'model/gltf-binary', 'Cache-Control': 'private, max-age=600' };
        // The stored file may be brotli-compressed. If the file server labelled it, fetch() has already decoded it;
        // if not, pass the compressed bytes through labelled as br so the browser decodes them.
        if (d.contentEncoding === 'br' && !f.headers.get('Content-Encoding')) {
          return new Response(f.body, { status: 200, headers: { ...headers, 'Content-Encoding': 'br' }, encodeBody: 'manual' });
        }
        return new Response(f.body, { status: 200, headers });
      }

      return json({ error: 'not found', routes: ['/list', '/glb?asset=&version='] }, 404, cors);
    } catch (err) {
      return json({ error: String(err) }, 500, cors);
    }
  },
};

function json(obj, status, headers) {
  return new Response(JSON.stringify(obj), { status, headers: { ...headers, 'Content-Type': 'application/json' } });
}
