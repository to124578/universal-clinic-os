'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { api, getSession, ROLE_HOME } from './api';

// Requires a signed-in user of one of `roles`; otherwise sends them to the login page.
export function useAuth(roles) {
  const [session, setS] = useState(null);
  const [ready, setReady] = useState(false);
  useEffect(function () {
    const s = getSession();
    if (!s) { window.location.href = '/login'; return; }
    if (roles && roles.indexOf(s.user.role) < 0) { window.location.href = ROLE_HOME[s.user.role] || '/'; return; }
    setS(s); setReady(true);
  }, []); // eslint-disable-line
  return ready ? session : null;
}

// Runs `fn` now and then every `ms` milliseconds while the tab is visible (works on every browser, no websockets needed).
export function usePoll(fn, ms, deps) {
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(function () {
    let stop = false;
    function tick() { if (!stop && (typeof document === 'undefined' || !document.hidden)) saved.current(); }
    tick();
    const id = setInterval(tick, ms);
    return function () { stop = true; clearInterval(id); };
  }, deps || []); // eslint-disable-line
}

// Loads data once (and on demand), tracking loading and error state.
export function useLoad(path, deps) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const load = useCallback(function () {
    setLoading(true);
    return api(path).then(function (d) { setData(d); setError(''); }).catch(function (e) { setError(e.message); }).then(function () { setLoading(false); });
  }, [path]);
  useEffect(function () { load(); }, deps ? deps.concat([path]) : [path]); // eslint-disable-line
  return { data: data, error: error, loading: loading, reload: load, setData: setData };
}

// Wraps an action: shows busy state and a toast-like message.
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null);
  const [done, setDone] = useState(false);
  const run = useCallback(function (fn, okText) {
    setBusy(true); setMsg(null);
    return Promise.resolve().then(fn).then(function (r) { if (okText) setMsg({ ok: true, text: okText }); setBusy(false); if (r !== undefined) { setDone(true); setTimeout(function () { setDone(false); }, 1600); } return r; })
      .catch(function (e) { setMsg({ ok: false, text: e.message }); setBusy(false); return undefined; });
  }, []);
  return { busy: busy, done: done, msg: msg, run: run, clear: function () { setMsg(null); } };
}
