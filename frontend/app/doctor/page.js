'use client';
import { useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { Badge, Field, Msg, Loading } from '@/components/ui';
import { useAuth, useAction, usePoll } from '@/lib/hooks';
import { api } from '@/lib/api';
import { dateText, label, slotLabel, time } from '@/lib/format';

function Consult({ appt, onFinished }) {
  const [enc, setEnc] = useState(null);
  const [data, setData] = useState({});
  const [items, setItems] = useState([{ name: '', detail: '' }]);
  const [notes, setNotes] = useState('');
  const [hist, setHist] = useState(null);
  const a = useAction();
  useEffect(function () {
    api('/appointments/' + appt.id + '/encounter').then(function (e) { setEnc(e); setData(e.data || {}); }).catch(function () {});
    api('/patients/' + appt.patient_id + '/history').then(setHist).catch(function () {});
  }, [appt.id]); // eslint-disable-line
  if (!enc) return <Loading />;
  function save() { return api('/appointments/' + appt.id + '/encounter', { method: 'PUT', body: { data: data } }); }
  function issue() {
    const clean = items.filter(function (i) { return i.name.trim(); });
    a.run(async function () { await save(); if (clean.length) await api('/appointments/' + appt.id + '/prescription', { body: { items: clean, notes: notes || null } }); }, 'Saved' + (items.some(function (i) { return i.name.trim(); }) ? ' and ' + enc.document.label.toLowerCase() + ' issued to the patient.' : '.'));
  }
  return <div className="card stack">
    <div className="row between"><div><h2>{appt.patient_name} · {appt.token}</h2><p className="muted small">{appt.visit_type} visit</p></div><Badge status={appt.status} /></div>
    <Msg m={a.msg} />
    {hist && hist.length ? <details><summary>Previous visits ({hist.length})</summary>{hist.map(function (h) { return <div key={h.id} className="card" style={{ marginTop: 8 }}><b>{dateText(String(h.day))}</b> · {h.doctor_name}<div className="small muted">{h.encounter ? Object.keys(h.encounter).map(function (k) { return label(k) + ': ' + h.encounter[k]; }).join(' · ') : ''}</div>
      {(h.documents || []).map(function (d, k) { return <div key={k} className="small">{label(d.doc_type)}: {d.items.map(function (i) { return i.name; }).join(', ')}</div>; })}</div>; })}</details> : null}
    <div className="grid two">{enc.fields.map(function (f) {
      return <Field key={f.key} label={f.label}>{f.type === 'number' ? <input type="number" inputMode="decimal" value={data[f.key] === null || data[f.key] === undefined ? '' : data[f.key]} onChange={function (e) { setData({ ...data, [f.key]: e.target.value }); }} /> : <textarea value={data[f.key] || ''} onChange={function (e) { setData({ ...data, [f.key]: e.target.value }); }} />}</Field>;
    })}</div>
    <div><h3>{enc.document.label}</h3>
      {items.map(function (it, i) { return <div className="row" key={i}><input style={{ flex: '2 1 160px' }} placeholder="Item" value={it.name} onChange={function (e) { const n = items.slice(); n[i] = { ...it, name: e.target.value }; setItems(n); }} /><input style={{ flex: '3 1 200px' }} placeholder="Dose / frequency / sets and reps" value={it.detail} onChange={function (e) { const n = items.slice(); n[i] = { ...it, detail: e.target.value }; setItems(n); }} />
        {items.length > 1 ? <button className="btn small ghost" type="button" onClick={function () { setItems(items.filter(function (x, k) { return k !== i; })); }}>Remove</button> : null}</div>; })}
      <button type="button" className="btn small ghost" onClick={function () { setItems(items.concat([{ name: '', detail: '' }])); }}>Add item</button>
      <Field label="Notes for the patient"><textarea value={notes} onChange={function (e) { setNotes(e.target.value); }} /></Field></div>
    <div className="row"><button className="btn" disabled={a.busy} onClick={issue}>Save {enc.document.label.toLowerCase()}</button>
      <button className="btn ghost" disabled={a.busy} onClick={function () { a.run(async function () { await save(); await api('/appointments/' + appt.id + '/finish', { method: 'POST' }); }).then(onFinished); }}>Finish consultation</button></div>
  </div>;
}

export default function Doctor() {
  const s = useAuth(['doctor']);
  const [q, setQ] = useState(null);
  const [doctorId, setDoctorId] = useState('');
  const a = useAction();
  function load() { return api('/queue').then(setQ).catch(function () {}); }
  usePoll(load, 6000, []);
  useEffect(function () { if (s) api('/clinic').then(function (c) { const me = c.doctors.filter(function (d) { return d.user_id === s.user.id; })[0]; if (me) setDoctorId(me.id); }).catch(function () {}); }, [s]);
  if (!s) return <Shell><Loading /></Shell>;
  const current = q && q.items.filter(function (x) { return x.status === 'in_consult'; })[0];
  const waiting = q ? q.items.filter(function (x) { return x.status === 'checked_in'; }) : [];
  const upcoming = q ? q.items.filter(function (x) { return x.status === 'booked'; }) : [];
  return <Shell wide><h1>Today’s patients</h1>
    <Msg m={a.msg} />
    {q ? <div className="row"><span className="badge">Waiting: {q.counts.checked_in}</span><span className="badge">Yet to arrive: {q.counts.booked}</span><span className="badge ok">Seen: {q.counts.done}</span></div> : <Loading />}
    <div className="stack" style={{ marginTop: 16 }}>
      {!current ? <div className="card row between"><div><h2 style={{ margin: 0 }}>{waiting.length ? 'Next: ' + waiting[0].patient_name + ' (' + waiting[0].token + ')' : 'No patient is waiting'}</h2></div>
        <button className="btn" disabled={!waiting.length || a.busy || !doctorId} onClick={function () { a.run(function () { return api('/queue/call-next?doctor_id=' + doctorId, { method: 'POST' }); }).then(load); }}>Call next patient</button></div> : <Consult key={current.id} appt={current} onFinished={load} />}
      {waiting.length ? <div><h2>Waiting</h2><table className="tbl"><thead><tr><th>Token</th><th>Patient</th><th>Visit</th><th>Expected</th></tr></thead><tbody>{waiting.map(function (x) { return <tr key={x.id}><td data-label="Token"><b>{x.token}</b>{x.priority ? <span className="badge bad">priority</span> : null}</td><td data-label="Patient">{x.patient_name}</td><td data-label="Visit">{x.visit_type}</td><td data-label="Expected">{time(x.eta)}</td></tr>; })}</tbody></table></div> : null}
      {upcoming.length ? <div><h2>Yet to arrive</h2><table className="tbl"><thead><tr><th>Token</th><th>Patient</th><th>Slot</th></tr></thead><tbody>{upcoming.map(function (x) { return <tr key={x.id}><td data-label="Token">{x.token}</td><td data-label="Patient">{x.patient_name}</td><td data-label="Slot">{x.slot_start ? slotLabel(x.slot_start) : 'walk-in'}</td></tr>; })}</tbody></table></div> : null}
    </div></Shell>;
}
