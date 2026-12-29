'use client';
import { useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { api } from '@/lib/api';
import { Loading } from '@/components/ui';

export default function Home() {
  const [q, setQ] = useState('');
  const [list, setList] = useState(null);
  const [err, setErr] = useState('');
  useEffect(function () {
    const t = setTimeout(function () {
      api('/public/clinics' + (q ? '?q=' + encodeURIComponent(q) : '')).then(setList).catch(function (e) { setErr(e.message); });
    }, 250);
    return function () { clearTimeout(t); };
  }, [q]);
  return (
    <Shell>
      <section className="stack">
        <div className="card soft">
          <h1>Know when to arrive. Skip the long wait.</h1>
          <p>Book a clinic visit and get your <b>token</b> and an <b>arrival window</b> straight away. Track your place in the queue live, pay by UPI and keep your bills and prescriptions in one place.</p>
          <div className="row"><a className="btn" href="/register">Create a patient account</a><a className="btn ghost" href="/register-clinic">Register my clinic</a></div>
        </div>
        <div>
          <h2>Find a verified clinic</h2>
          <label className="field"><span>Search by name or city</span><input value={q} onChange={function (e) { setQ(e.target.value); }} placeholder="e.g. Dehradun" type="search" /></label>
          {err ? <div className="alert bad">{err}</div> : null}
          {!list && !err ? <Loading what="clinics" /> : null}
          {list && !list.length ? <p className="muted">No verified clinic matches yet.</p> : null}
          <div className="grid three">{(list || []).map(function (c) {
            return <a key={c.id} className="card" href={'/book/' + c.id} style={{ textDecoration: 'none', color: 'inherit' }}>
              <h3>{c.name}</h3><p className="muted small">{c.type} · {c.city || ''}</p><span className="btn small">Book a visit</span>
            </a>;
          })}</div>
        </div>
        <div className="grid three">
          <div className="card"><h3>1. Book</h3><p className="small muted">Pick a doctor and a slot. Your token is reserved with the slot, so nobody can take it.</p></div>
          <div className="card"><h3>2. Get your window</h3><p className="small muted">You see your expected time and when to arrive, by message and on your dashboard.</p></div>
          <div className="card"><h3>3. Visit, pay, done</h3><p className="small muted">Pay online or at the desk, then download the bill and prescription any time.</p></div>
        </div>
      </section>
    </Shell>
  );
}
