// API calls in a guide: send the real request to the sample app, keep the real answer with every secret masked, and
// write the request as a curl command the reader can copy. Used by capture.cjs, which saves both in shots.json for build.cjs.
//
// A call in the spec:
//   { method: "POST", path: "/oauth/token", basic: ["{{CLIENT_ID}}", "{{CLIENT_SECRET}}"],
//     form: { grant_type: "client_credentials" }, expect: 200, save: (json, vars) => { vars.TOKEN = json.access_token } }
// {{NAME}} is filled from the flow's variables when sending, and shown as $NAME in the curl command, so no real
// value is ever written into the guide.

const SECRET_KEY = /token|secret|password|passwd|api[_-]?key|authorization|credential/i;
const SECRET_VAR = /secret|token|password|key/i;
const short = (v) => `${String(v).slice(0, 6)}…`;

function fill(v, vars) {
  return typeof v === "string"
    ? v.replace(/\{\{(\w+)\}\}/g, (_, k) => {
        if (!(k in vars)) throw new Error(`no value for {{${k}}}: set it in the flow's vars() or an earlier call's save()`);
        return String(vars[k]);
      })
    : v;
}
const fillDeep = (o, vars) =>
  Array.isArray(o) ? o.map((x) => fillDeep(x, vars))
  : o && typeof o === "object" ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, fillDeep(v, vars)]))
  : fill(o, vars);

async function send(base, c, vars) {
  const headers = {};
  for (const [k, v] of Object.entries(c.headers || {})) headers[k.toLowerCase()] = fill(v, vars);
  if (c.basic) headers.authorization = `Basic ${Buffer.from(`${fill(c.basic[0], vars)}:${fill(c.basic[1], vars)}`).toString("base64")}`;
  if (c.bearer) headers.authorization = `Bearer ${fill(c.bearer, vars)}`;
  let body;
  if (c.form) {
    headers["content-type"] = "application/x-www-form-urlencoded";
    body = new URLSearchParams(Object.entries(c.form).map(([k, v]) => [k, fill(v, vars)])).toString();
  } else if (c.json !== undefined) {
    headers["content-type"] = "application/json";
    body = JSON.stringify(fillDeep(c.json, vars));
  } else if (c.body !== undefined) body = fill(c.body, vars);
  // Plain fetch, not the browser's request context, so no signed-in cookie rides along: the reader's call has none.
  const res = await fetch(base + fill(c.path, vars), { method: c.method || "GET", headers, body, redirect: "manual" });
  const text = await res.text();
  return { status: res.status, headers: Object.fromEntries(res.headers), text };
}

function maskJson(o) {
  if (Array.isArray(o)) return o.map(maskJson);
  if (o && typeof o === "object") {
    return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, SECRET_KEY.test(k) && typeof v === "string" && v.length > 8 ? short(v) : maskJson(v)]));
  }
  return o;
}

// The answer as the reader will see it: status, the headers that matter, the body, with secrets cut short.
function answerText(r, c, vars) {
  const keep = (c.showHeaders || ["content-type", "cache-control", "retry-after", "www-authenticate", "location"]).map((h) => h.toLowerCase());
  const lines = [`HTTP ${r.status}`];
  for (const h of keep) if (r.headers[h] !== undefined) lines.push(`${h}: ${SECRET_KEY.test(h) ? short(r.headers[h]) : r.headers[h]}`);
  let body = r.text;
  try { body = JSON.stringify(maskJson(JSON.parse(r.text)), null, 2); } catch { /* not JSON: shown as text */ }
  for (const [k, v] of Object.entries(vars)) {
    if (SECRET_VAR.test(k) && v && String(v).length >= 6) body = body.split(String(v)).join(short(v));
  }
  if (body.length > 2000) body = `${body.slice(0, 2000)}\n…`;
  if (body) lines.push("", body);
  return lines.join("\n");
}

// The request as a curl command, with {{NAME}} shown as $NAME (or <NAME> inside a JSON body).
function curlText(c, publicBase) {
  const sh = (v) => String(v).replace(/\{\{(\w+)\}\}/g, "$$$1");
  // The address has its own line: on a phone, a line that wraps before it reads as a broken command.
  const L = [`curl -X ${c.method || "GET"}`, `"${publicBase}${sh(c.path)}"`];
  if (c.basic) L.push(`-u "${sh(c.basic[0])}:${sh(c.basic[1])}"`);
  if (c.bearer) L.push(`-H "Authorization: Bearer ${sh(c.bearer)}"`);
  for (const [k, v] of Object.entries(c.headers || {})) L.push(`-H "${k}: ${sh(v)}"`);
  if (c.form) for (const [k, v] of Object.entries(c.form)) L.push(`--data-urlencode "${k}=${sh(v)}"`);
  if (c.json !== undefined) L.push(`-H "Content-Type: application/json"`, `-d '${JSON.stringify(c.json).replace(/\{\{(\w+)\}\}/g, "<$1>")}'`);
  else if (c.body !== undefined) L.push(`--data '${String(c.body).replace(/\{\{(\w+)\}\}/g, "<$1>")}'`);
  return L.join(" \\\n  ");
}

// A real secret must never reach the guide: true when any secret-looking variable's full value is in the text.
const leaks = (text, vars) => Object.entries(vars).some(([k, v]) => SECRET_VAR.test(k) && v && String(v).length >= 6 && text.includes(String(v)));

module.exports = { send, answerText, curlText, leaks, maskJson };
