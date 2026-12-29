'use client';
import { useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { Badge, Field, Msg, Tabs, Loading } from '@/components/ui';
import { useAuth, useAction, useLoad } from '@/lib/hooks';
import { api } from '@/lib/api';
import { label, time } from '@/lib/format';

const STATUS_TEXT = {
  draft: 'Practice mode. Add doctors and timings, then send the clinic for verification.',
  submitted: 'Sent for verification. A reviewer will check your clinic and doctors.',
  under_review: 'A reviewer is checking your clinic now.',
  verified: 'Your clinic is verified and open for public booking.',
  rejected: 'Not verified yet. Please read the reviewer’s note, fix the issue and send it again.',
  suspended: 'Your clinic is suspended. Public booking is closed.',
};
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

function Setup({ info, reload }) {
  const c = info.clinic, cfg = info.config;
  const [f, setF] = useState({ name: c.name, city: c.city || '', address: c.address || '', phone: c.phone || '', upi_vpa: c.upi_vpa || '' });
  const [k, setK] = useState({ slot: cfg.booking.slot_minutes, adv: cfg.booking.advance_days, margin: cfg.queue.window_margin_minutes, bp: cfg.token.booked_prefix, wp: cfg.token.walkin_prefix, fee: cfg.fees[0] ? cfg.fees[0].amount : 0 });
  const [adv, setAdv] = useState(JSON.stringify(c.config || {}, null, 2));
  const a = useAction();
  const locked = ['submitted', 'under_review', 'suspended'].indexOf(c.status) >= 0;
  function save() {
    let overrides;
    try { overrides = JSON.parse(adv || '{}'); } catch (e) { a.run(function () { throw new Error('The advanced settings are not valid JSON.'); }); return; }
    const fees = cfg.fees.map(function (x, i) { return i === 0 ? { name: x.name, amount: Number(k.fee) } : x; });
    overrides = { ...overrides, booking: { ...(overrides.booking || {}), slot_minutes: Number(k.slot), advance_days: Number(k.adv) }, queue: { ...(overrides.queue || {}), window_margin_minutes: Number(k.margin) }, token: { ...(overrides.token || {}), booked_prefix: k.bp, walkin_prefix: k.wp }, fees: fees };
    a.run(function () { return api('/clinic', { method: 'PUT', body: { ...f, config: overrides } }); }, 'Saved.').then(reload);
  }
  return <div className="stack">
    <div className={'alert' + (c.status === 'verified' ? ' ok' : c.status === 'rejected' ? ' bad' : '')}><b>{label(c.status)}.</b> {STATUS_TEXT[c.status]} {c.review_note ? <div>Reviewer’s note: {c.review_note}</div> : null}</div>
    <Msg m={a.msg} />
    <div className="card"><h2>Clinic details</h2><div className="grid two">
      <Field label="Name"><input value={f.name} onChange={function (e) { setF({ ...f, name: e.target.value }); }} disabled={locked} /></Field>
      <Field label="City"><input value={f.city} onChange={function (e) { setF({ ...f, city: e.target.value }); }} disabled={locked} /></Field>
      <Field label="Address"><input value={f.address} onChange={function (e) { setF({ ...f, address: e.target.value }); }} disabled={locked} /></Field>
      <Field label="Phone"><input value={f.phone} onChange={function (e) { setF({ ...f, phone: e.target.value }); }} disabled={locked} /></Field>
      <Field label="UPI address for QR payments"><input value={f.upi_vpa} onChange={function (e) { setF({ ...f, upi_vpa: e.target.value }); }} disabled={locked} /></Field></div></div>
    <div className="card"><h2>How this clinic works ({cfg.label})</h2><p className="muted small">These are settings, not code. The same software runs every clinic type.</p><div className="grid three">
      <Field label="Slot length (minutes)"><input type="number" min="5" max="240" value={k.slot} onChange={function (e) { setK({ ...k, slot: e.target.value }); }} disabled={locked} /></Field>
      <Field label="Book up to (days ahead)"><input type="number" min="0" max="365" value={k.adv} onChange={function (e) { setK({ ...k, adv: e.target.value }); }} disabled={locked} /></Field>
      <Field label="Arrival window margin (± minutes)"><input type="number" min="0" max="120" value={k.margin} onChange={function (e) { setK({ ...k, margin: e.target.value }); }} disabled={locked} /></Field>
      <Field label="Token letter (booked)"><input maxLength={3} value={k.bp} onChange={function (e) { setK({ ...k, bp: e.target.value.toUpperCase() }); }} disabled={locked} /></Field>
      <Field label="Token letter (walk-in)"><input maxLength={3} value={k.wp} onChange={function (e) { setK({ ...k, wp: e.target.value.toUpperCase() }); }} disabled={locked} /></Field>
      <Field label={'Fee: ' + (cfg.fees[0] ? cfg.fees[0].name : '')}><input type="number" min="0" value={k.fee} onChange={function (e) { setK({ ...k, fee: e.target.value }); }} disabled={locked} /></Field></div>
      <details><summary>Advanced (JSON overrides: visit types, consultation fields, breaks)</summary><textarea style={{ minHeight: 200, fontFamily: 'monospace' }} value={adv} onChange={function (e) { setAdv(e.target.value); }} disabled={locked} /></details>
      <p><button className="btn" onClick={save} disabled={a.busy || locked}>Save settings</button></p></div>
    {(c.status === 'draft' || c.status === 'rejected') ? <div className="card soft"><h2>Ready?</h2><p className="small">You need at least one doctor with a weekly schedule, and the clinic address and phone filled in.</p>
      <button className="btn" disabled={a.busy} onClick={function () { a.run(function () { return api('/clinic/submit', { method: 'POST' }); }, 'Sent for verification.').then(reload); }}>Send for verification</button></div> : null}
  </div>;
}

function Doctors({ info, reload }) {
  const [f, setF] = useState({ name: '', specialty: '', council: '', reg_no: '', login_email: '', login_password: '' });
  const [sch, setSch] = useState(null);
  const [rows, setRows] = useState([]);
  const a = useAction();
  function add(e) {
    e.preventDefault();
    const body = {}; Object.keys(f).forEach(function (x) { if (f[x]) body[x] = f[x]; });
    a.run(function () { return api('/clinic/doctors', { body: body }); }, 'Doctor added. Now set the weekly timings.').then(function (r) { if (r) { setF({ name: '', specialty: '', council: '', reg_no: '', login_email: '', login_password: '' }); reload(); } });
  }
  function edit(d) { setSch(d.id); setRows(info.schedules.filter(function (s) { return s.doctor_id === d.id; }).map(function (s) { return { weekday: s.weekday, start: s.start, end: s.end }; })); }
  function quick() { const r = []; for (let w = 0; w < 6; w++) { r.push({ weekday: w, start: '09:00', end: '13:00' }); r.push({ weekday: w, start: '16:00', end: '19:00' }); } setRows(r); }
  function saveSch() { a.run(function () { return api('/clinic/doctors/' + sch + '/schedule', { method: 'PUT', body: rows }); }, 'Timings saved.').then(function () { setSch(null); reload(); }); }
  return <div className="stack"><Msg m={a.msg} />
    {info.doctors.map(function (d) {
      const n = info.schedules.filter(function (s) { return s.doctor_id === d.id; }).length;
      return <div className="card" key={d.id}><div className="row between"><div><h3>{d.name}</h3><p className="muted small">{d.specialty || ''} {d.council ? '· ' + d.council : ''} {d.reg_no_masked ? '· Reg. ' + d.reg_no_masked : ''}</p></div><Badge status={d.verification} /></div>
        <p className="small">{n ? n + ' timing block(s) per week' : 'No timings yet'} {d.user_id ? '· has a login' : ''}</p>
        <button className="btn small ghost" onClick={function () { edit(d); }}>Edit weekly timings</button>
        {sch === d.id ? <div className="card soft" style={{ marginTop: 12 }}>
          {rows.map(function (r, i) { return <div className="row" key={i}><select value={r.weekday} onChange={function (e) { const n2 = rows.slice(); n2[i] = { ...r, weekday: Number(e.target.value) }; setRows(n2); }}>{DAYS.map(function (x, k) { return <option key={k} value={k}>{x}</option>; })}</select>
            <input type="time" value={r.start} onChange={function (e) { const n2 = rows.slice(); n2[i] = { ...r, start: e.target.value }; setRows(n2); }} /><input type="time" value={r.end} onChange={function (e) { const n2 = rows.slice(); n2[i] = { ...r, end: e.target.value }; setRows(n2); }} />
            <button className="btn small ghost" onClick={function () { setRows(rows.filter(function (x, k) { return k !== i; })); }}>Remove</button></div>; })}
          <div className="row"><button className="btn small ghost" onClick={function () { setRows(rows.concat([{ weekday: 0, start: '09:00', end: '13:00' }])); }}>Add timing</button><button className="btn small ghost" onClick={quick}>Mon–Sat, 9–1 and 4–7</button><button className="btn small" disabled={a.busy} onClick={saveSch}>Save timings</button></div></div> : null}</div>;
    })}
    <form className="card" onSubmit={add}><h2>Add a doctor</h2><div className="grid two">
      <Field label="Name"><input required value={f.name} onChange={function (e) { setF({ ...f, name: e.target.value }); }} /></Field>
      <Field label="Speciality"><input value={f.specialty} onChange={function (e) { setF({ ...f, specialty: e.target.value }); }} /></Field>
      <Field label="Medical council"><input value={f.council} onChange={function (e) { setF({ ...f, council: e.target.value }); }} /></Field>
      <Field label="Registration number" hint="Only the last 3 characters are kept. The reviewer checks it on the public register."><input value={f.reg_no} onChange={function (e) { setF({ ...f, reg_no: e.target.value }); }} /></Field>
      <Field label="Login email (so the doctor can sign in)"><input type="email" value={f.login_email} onChange={function (e) { setF({ ...f, login_email: e.target.value }); }} /></Field>
      <Field label="Login password"><input type="password" minLength={8} autoComplete="new-password" value={f.login_password} onChange={function (e) { setF({ ...f, login_password: e.target.value }); }} /></Field></div>
      <button className="btn" disabled={a.busy}>Add doctor</button></form></div>;
}

function Staff() {
  const [f, setF] = useState({ full_name: '', email: '', password: '', phone: '' });
  const a = useAction();
  function add(e) { e.preventDefault(); a.run(function () { return api('/clinic/staff', { body: { ...f, phone: f.phone || null } }); }, 'Receptionist account created.').then(function (r) { if (r) setF({ full_name: '', email: '', password: '', phone: '' }); }); }
  return <form className="card narrow" onSubmit={add}><h2>Add a receptionist</h2><Msg m={a.msg} />
    <Field label="Name"><input required value={f.full_name} onChange={function (e) { setF({ ...f, full_name: e.target.value }); }} /></Field>
    <Field label="Email"><input type="email" required value={f.email} onChange={function (e) { setF({ ...f, email: e.target.value }); }} /></Field>
    <Field label="Password (8 or more characters)"><input type="password" required minLength={8} autoComplete="new-password" value={f.password} onChange={function (e) { setF({ ...f, password: e.target.value }); }} /></Field>
    <button className="btn" disabled={a.busy}>Create account</button><p className="small muted">The receptionist signs in at the same sign-in page and sees the desk screen.</p></form>;
}

function Audit() {
  const { data, loading } = useLoad('/clinic/audit');
  if (loading) return <Loading />;
  return <table className="tbl"><thead><tr><th>When</th><th>Who</th><th>What</th></tr></thead><tbody>{(data || []).map(function (r) { return <tr key={r.id}><td data-label="When">{new Date(r.at).toLocaleString()}</td><td data-label="Who">{r.actor_role || 'system'}</td><td data-label="What">{r.action}</td></tr>; })}</tbody></table>;
}

export default function Owner() {
  const s = useAuth(['owner']);
  const [tab, setTab] = useState('setup');
  const info = useLoad('/clinic');
  if (!s || !info.data) return <Shell><Loading /></Shell>;
  return <Shell><div className="row between"><div><h1>{info.data.clinic.name}</h1><p className="muted small">Owner</p></div>
    <div className="row"><a className="btn ghost small" href="/reception">Open the desk</a><a className="btn ghost small" href={'/board/' + info.data.clinic.id} target="_blank" rel="noreferrer">Waiting-room screen</a></div></div>
    <Tabs tabs={[['setup', 'Clinic & settings'], ['doctors', 'Doctors & timings'], ['staff', 'Staff'], ['audit', 'Activity log']]} value={tab} onChange={setTab} />
    {tab === 'setup' ? <Setup key={info.data.clinic.config_version + info.data.clinic.status} info={info.data} reload={info.reload} /> : tab === 'doctors' ? <Doctors info={info.data} reload={info.reload} /> : tab === 'staff' ? <Staff /> : <Audit />}
  </Shell>;
}
