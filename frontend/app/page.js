'use client';
import { useCallback, useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { api } from '@/lib/api';
import { Skeletons } from '@/components/ui';

export default function Home() {
  const [q, setQ] = useState('');
  const [type, setType] = useState('');
  const [list, setList] = useState(null);
  const [err, setErr] = useState('');
  const load = useCallback(function () {
    setErr(''); setList(null);
    return api('/public/clinics' + (q ? '?q=' + encodeURIComponent(q) : ''), { timeout: 8000 }).then(setList).catch(function (e) { setErr(e.message); });
  }, [q]);
  useEffect(function () { const t = setTimeout(load, 250); return function () { clearTimeout(t); }; }, [load]);
  const types = []; (list || []).forEach(function (c) { if (types.indexOf(c.type) < 0) types.push(c.type); });
  const shown = (list || []).filter(function (c) { return !type || c.type === type; });
  return (
    <Shell>
      <section className="stack">
        <div className="hero reveal">
          <span className="pill">Free during the pilot</span>
          <h1>Know when to arrive. Skip the long wait.</h1>
          <p className="lead">Book a clinic visit and get your <b>token</b> and an <b>arrival window</b> straight away. Track your place in the queue live, pay by UPI and keep your bills and prescriptions in one place.</p>
          <div className="row"><a className="btn amber" href="/register">Create a patient account</a><a className="btn ghost" href="/register-clinic">Register my clinic</a></div>
        </div>
        <div id="clinics">
          <h2>Find a verified clinic</h2>
          <div className="grid two">
            <label className="field"><span>Search by name or city</span><input value={q} onChange={function (e) { setQ(e.target.value); }} placeholder="e.g. Dehradun" type="search" /></label>
            <label className="field"><span>Type of clinic</span><select value={type} onChange={function (e) { setType(e.target.value); }}><option value="">All types</option>{types.map(function (t) { return <option key={t} value={t}>{t}</option>; })}</select></label>
          </div>
          {err ? <div className="alert bad shake">{err} <button className="btn small ghost" onClick={load}>Retry</button></div> : null}
          {!list && !err ? <Skeletons n={3} /> : null}
          {list && !shown.length ? <div className="card"><p>No verified clinic matches yet.</p><p className="muted small">Clinics appear here once a reviewer has verified them. Own a clinic? <a href="/register-clinic">Register it</a>.</p></div> : null}
          <div className="grid three">{shown.map(function (c) {
            return <a key={c.id} className="card lift reveal" href={'/clinic/' + c.id} style={{ textDecoration: 'none', color: 'inherit' }}>
              <h3>{c.name}</h3><p className="muted small">{c.type} · {c.city || ''}</p><span className="btn small">View and book</span>
            </a>;
          })}</div>
        </div>
        <div className="grid three">
          <div className="card"><h3>1. Book</h3><p className="small muted">Pick a doctor and a slot. Your token is reserved with the slot, so nobody can take it.</p></div>
          <div className="card"><h3>2. Get your window</h3><p className="small muted">You see your expected time and when to arrive, by message and on your dashboard.</p></div>
          <div className="card"><h3>3. Visit, pay, done</h3><p className="small muted">Pay by UPI QR or at the desk, then download the bill and prescription any time.</p></div>
        </div>
      </section>
    </Shell>
  );
}
