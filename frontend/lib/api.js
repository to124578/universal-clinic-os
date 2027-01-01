// Small API layer. Every call goes to the Python backend; the session token lives in localStorage (with a memory fallback).
const BASE = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '') + '/api';
let mem = null;
const KEY = 'clinicos.session';

export function getSession() {
  if (mem) return mem;
  try { const s = window.localStorage.getItem(KEY); if (s) { mem = JSON.parse(s); return mem; } } catch (e) { /* private mode */ }
  return null;
}
export function setSession(s) {
  mem = s;
  try { if (s) window.localStorage.setItem(KEY, JSON.stringify(s)); else window.localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
}

function message(data, status) {
  const d = data && data.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d)) return d.map(function (x) { return (x.loc ? x.loc[x.loc.length - 1] + ': ' : '') + x.msg; }).join('; ');
  return 'Request failed (' + status + ')';
}

export async function api(path, opts) {
  opts = opts || {};
  const headers = {};
  const s = getSession();
  if (s && s.token) headers.Authorization = 'Bearer ' + s.token;
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
  let res, timer, ctl;
  if (opts.timeout && typeof AbortController !== 'undefined') { ctl = new AbortController(); timer = setTimeout(function () { ctl.abort(); }, opts.timeout); }
  try {
    res = await fetch(BASE + path, { signal: ctl ? ctl.signal : undefined, method: opts.method || (opts.body !== undefined ? 'POST' : 'GET'), headers: headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined, cache: 'no-store' });
  } catch (e) {
    if (timer) clearTimeout(timer);
    if (e && e.name === 'AbortError') throw new Error('The server is taking longer than usual to wake up. Please try again.');
    throw new Error('Cannot reach the server. Check your internet connection. (A free server may take up to a minute to wake up.)');
  }
  if (timer) clearTimeout(timer);
  if (opts.blob) { if (!res.ok) throw new Error('Could not load the file'); return res.blob(); }
  let data = null;
  try { data = await res.json(); } catch (e) { /* empty body */ }
  if (res.status === 401 && s) { setSession(null); if (typeof window !== 'undefined') window.location.href = '/login'; }
  if (!res.ok) throw new Error(message(data, res.status));
  return data;
}

export async function openFile(path) {           // opens a PDF / image the server protects with the login token
  const blob = await api(path, { blob: true });
  const url = URL.createObjectURL(blob);
  const w = window.open(url, '_blank');
  if (!w) window.location.href = url;
}
export async function blobUrl(path) { return URL.createObjectURL(await api(path, { blob: true })); }

export const ROLE_HOME = { patient: '/patient', receptionist: '/reception', doctor: '/doctor', owner: '/owner', reviewer: '/reviewer' };
