'use client';
import { Fragment, useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { Badge, Field, Msg, Tabs, Loading } from '@/components/ui';
import { useAuth, useAction, usePoll, useLoad } from '@/lib/hooks';
import { api, openFile } from '@/lib/api';
import { dateText, isoDay, label, money, slotLabel, time } from '@/lib/format';

function InvoiceForm({ appt, fees, onDone }) {
  const [on, setOn] = useState(fees.map(function () { return true; }));
  const [extra, setExtra] = useState({ name: '', price: '' });
  const a = useAction();
  function make() {
    const items = fees.filter(function (f, i) { return on[i]; }).map(function (f) { return { name: f.name, qty: 1, price: f.amount }; });
    if (extra.name && extra.price !== '') items.push({ name: extra.name, qty: 1, price: Number(extra.price) });
    a.run(function () { return api('/invoices', { body: { appointment_id: appt.id, items: items } }); }).then(function (r) { if (r) onDone('Bill ' + r.number + ' created. Find it under Bills & payments.'); });
  }
  return <div className="card soft"><Msg m={a.msg} />
    {fees.map(function (f, i) { return <label key={i} className="check"><input type="checkbox" checked={on[i]} onChange={function (e) { const n = on.slice(); n[i] = e.target.checked; setOn(n); }} /><span>{f.name} — {money(f.amount)}</span></label>; })}
    <div className="row"><input style={{ flex: '2 1 140px' }} placeholder="Extra item (optional)" value={extra.name} onChange={function (e) { setExtra({ ...extra, name: e.target.value }); }} /><input style={{ flex: '1 1 90px' }} type="number" min="0" placeholder="Price" value={extra.price} onChange={function (e) { setExtra({ ...extra, price: e.target.value }); }} /></div>
    <div className="row"><button className="btn small" disabled={a.busy} onClick={make}>Create bill</button><button className="btn ghost small" onClick={function () { onDone(); }}>Close</button></div></div>;
}

function Queue({ doctors, fees }) {
  const [doc, setDoc] = useState('');
  const [q, setQ] = useState(null);
  const [open, setOpen] = useState('');
  const [note, setNote] = useState('');
  const a = useAction();
  function load() { return api('/queue' + (doc ? '?doctor_id=' + doc : '')).then(setQ).catch(function () {}); }
  usePoll(load, 8000, [doc]);
  function act(path, text, body) { a.run(function () { return api(path, { method: 'POST', body: body }); }, text).then(load); }
  return <div className="stack">
    <div className="row between"><label className="field" style={{ margin: 0, minWidth: 220 }}><span>Doctor</span><select value={doc} onChange={function (e) { setDoc(e.target.value); }}><option value="">All doctors</option>{doctors.map(function (d) { return <option key={d.id} value={d.id}>{d.name}</option>; })}</select></label>
      {q ? <div className="row">{['booked', 'checked_in', 'in_consult', 'done'].map(function (k) { return <span key={k} className="badge">{label(k)}: {q.counts[k]}</span>; })}</div> : null}</div>
    <Msg m={a.msg} />{note ? <div className="alert ok" role="status">{note}</div> : null}
    {!q ? <Loading /> : !q.items.length ? <div className="card">No visits today yet.</div> :
      <table className="tbl"><thead><tr><th>Token</th><th>Patient</th><th>Doctor</th><th>Slot</th><th>Status</th><th>Expected</th><th>Actions</th></tr></thead><tbody>{q.items.map(function (x) {
        return <Fragment key={x.id}><tr>
          <td data-label="Token"><b>{x.token}</b>{x.priority ? <span className="badge bad" title={x.priority_reason}>priority</span> : null}</td>
          <td data-label="Patient">{x.patient_name}<div className="muted small">{x.patient_phone || ''}</div></td>
          <td data-label="Doctor">{x.doctor_name}</td>
          <td data-label="Slot">{x.slot_start ? slotLabel(x.slot_start) : 'walk-in'}</td>
          <td data-label="Status"><Badge status={x.status} />{x.on_my_way && x.status === 'booked' ? <div className="small">on the way</div> : null}</td>
          <td data-label="Expected">{x.eta ? time(x.eta) + ' (' + time(x.window_start) + '–' + time(x.window_end) + ')' : '-'}{x.ahead !== null && x.ahead !== undefined ? <div className="small muted">{x.ahead} ahead</div> : null}</td>
          <td data-label="Actions"><div className="row">
            {x.status === 'booked' ? <button className="btn small" disabled={a.busy} onClick={function () { act('/appointments/' + x.id + '/checkin', 'Checked in.'); }}>Check in</button> : null}
            {(x.status === 'booked' || x.status === 'checked_in') ? <button className="btn small ghost" disabled={a.busy} onClick={function () { const r = window.prompt('Reason for priority (for example: elderly, child, emergency)'); if (r && r.length > 2) act('/appointments/' + x.id + '/priority', 'Moved up.', { priority: 1, reason: r }); }}>Priority</button> : null}
            {(x.status === 'booked' || x.status === 'checked_in') ? <button className="btn small ghost" disabled={a.busy} onClick={function () { if (window.confirm('Mark ' + x.patient_name + ' as no-show?')) act('/appointments/' + x.id + '/no-show', 'Marked no-show.'); }}>No-show</button> : null}
            {x.status !== 'cancelled' ? <button className="btn small ghost" onClick={function () { setOpen(open === x.id ? '' : x.id); }}>Bill</button> : null}
          </div></td></tr>
          {open === x.id ? <tr><td colSpan={7}><InvoiceForm appt={x} fees={fees} onDone={function (m) { setOpen(''); setNote(m || ''); }} /></td></tr> : null}</Fragment>;
      })}</tbody></table>}
  </div>;
}

function NewBooking({ doctors, cfg }) {
  const [doc, setDoc] = useState(doctors[0] ? doctors[0].id : '');
  const [kind, setKind] = useState(cfg.booking.allow_walkins ? 'walkin' : 'booked');
  const [vt, setVt] = useState(Object.keys(cfg.visit_types)[0]);
  const [name, setName] = useState(''); const [phone, setPhone] = useState('');
  const [found, setFound] = useState([]); const [pid, setPid] = useState('');
  const [day, setDay] = useState(isoDay(0)); const [slots, setSlots] = useState([]); const [slot, setSlot] = useState('');
  const [prio, setPrio] = useState(0); const [why, setWhy] = useState('');
  const [slip, setSlip] = useState(null);
  const a = useAction();
  useEffect(function () {
    if (name.length < 2 && phone.length < 4) { setFound([]); return; }
    const t = setTimeout(function () { api('/reception/patients?q=' + encodeURIComponent(phone.length >= 4 ? phone : name)).then(setFound).catch(function () {}); }, 300);
    return function () { clearTimeout(t); };
  }, [name, phone]);
  useEffect(function () { if (kind === 'booked' && doc) { setSlot(''); api('/reception/slots?doctor_id=' + doc + '&day=' + day).then(function (r) { setSlots(r.slots); }).catch(function () { setSlots([]); }); } }, [kind, doc, day]);
  function go(e) {
    e.preventDefault();
    const body = { doctor_id: doc, kind: kind, visit_type: vt, patient: pid ? { id: pid } : { name: name, phone: phone || null }, priority: Number(prio), priority_reason: prio > 0 ? why : null };
    if (kind === 'booked') { body.day = day; body.slot_start = slot; }
    a.run(function () { return api('/reception/bookings', { body: body }); }).then(function (r) { if (r) setSlip({ ...r, patient: pid ? (found.filter(function (f) { return f.id === pid; })[0] || {}).name : name }); });
  }
  if (slip) return <div className="card center stack"><div className="print-hide"><span className="badge ok">Booked</span></div>
    <div><div className="muted small">Token for {slip.patient}</div><div className="token" style={{ fontSize: '4rem' }}>{slip.token}</div></div>
    <div>Expected around <b>{time(slip.eta)}</b><br />Please be here between {time(slip.window_start)} and {time(slip.window_end)}</div>
    <div className="row print-hide" style={{ justifyContent: 'center' }}><button className="btn" onClick={function () { window.print(); }}>Print slip</button><button className="btn ghost" onClick={function () { setSlip(null); setName(''); setPhone(''); setPid(''); }}>New booking</button></div></div>;
  const days = []; for (let i = 0; i < 8; i++) days.push(isoDay(i));
  return <form className="card" onSubmit={go}><Msg m={a.msg} />
    <div className="grid two">
      <Field label="Doctor"><select value={doc} onChange={function (e) { setDoc(e.target.value); }} required>{doctors.map(function (d) { return <option key={d.id} value={d.id}>{d.name}</option>; })}</select></Field>
      <Field label="Visit type"><select value={vt} onChange={function (e) { setVt(e.target.value); }}>{Object.keys(cfg.visit_types).map(function (k) { return <option key={k} value={k}>{cfg.visit_types[k].label}</option>; })}</select></Field>
      <Field label="Patient name"><input required={!pid} value={name} onChange={function (e) { setName(e.target.value); setPid(''); }} /></Field>
      <Field label="Patient phone"><input type="tel" value={phone} onChange={function (e) { setPhone(e.target.value); setPid(''); }} /></Field>
    </div>
    {found.length ? <div className="field"><span>Existing patients (tap to use)</span><div className="row">{found.map(function (f) { return <button type="button" key={f.id} className={'btn small ' + (pid === f.id ? '' : 'ghost')} onClick={function () { setPid(f.id); setName(f.name); setPhone(f.phone || ''); }}>{f.name} {f.phone || ''}</button>; })}</div></div> : null}
    <div className="field"><span>Type</span><div className="row">
      <label className="check" style={{ margin: 0 }}><input type="radio" name="kind" checked={kind === 'booked'} onChange={function () { setKind('booked'); }} /><span>Appointment</span></label>
      {cfg.booking.allow_walkins ? <label className="check" style={{ margin: 0 }}><input type="radio" name="kind" checked={kind === 'walkin'} onChange={function () { setKind('walkin'); }} /><span>Walk-in (today)</span></label> : null}</div></div>
    {kind === 'booked' ? <><Field label="Day"><select value={day} onChange={function (e) { setDay(e.target.value); }}>{days.map(function (d) { return <option key={d} value={d}>{dateText(d)}</option>; })}</select></Field>
      <div className="field"><span>Slot</span>{!slots.length ? <p className="muted small">No slots on this day for this doctor.</p> : null}<div className="slots">{slots.map(function (s) { return <button type="button" key={s.start} disabled={!s.free} className={'btn small ghost' + (!s.free ? ' taken' : '') + (slot === s.start ? ' chosen' : '')} onClick={function () { setSlot(s.start); }}>{slotLabel(s.start)}</button>; })}</div></div></> : null}
    <div className="grid two"><Field label="Priority"><select value={prio} onChange={function (e) { setPrio(e.target.value); }}><option value={0}>Normal</option><option value={1}>Senior / child</option><option value={2}>Emergency</option></select></Field>
      {prio > 0 ? <Field label="Reason (recorded)"><input required minLength={3} value={why} onChange={function (e) { setWhy(e.target.value); }} /></Field> : null}</div>
    <button className="btn" disabled={a.busy || (kind === 'booked' && !slot)}>{a.busy ? 'Booking…' : 'Book and issue token'}</button></form>;
}

function Row({ i, role, reload }) {
  const [pay, setPay] = useState(null);
  const a = useAction();
  function record() { a.run(function () { return api('/invoices/' + i.id + '/payments', { body: { method: pay.method, amount: Number(pay.amount), reference: pay.ref || null } }); }, 'Payment recorded.').then(function (r) { if (r) { setPay(null); reload(); } }); }
  return <><tr>
    <td data-label="Bill">{i.number}<div className="muted small">{dateText(String(i.created_at).slice(0, 10))}</div></td>
    <td data-label="Patient">{i.patient_name}<div className="muted small">{i.patient_phone || ''} {i.token ? '· ' + i.token : ''}</div></td>
    <td data-label="Total">{money(i.total)}</td>
    <td data-label="Status"><Badge status={i.status} />{i.receipt_no ? <div className="small muted">{i.receipt_no}</div> : null}<div className="small muted">{i.methods || ''}</div></td>
    <td data-label="Actions">{!pay ? <Msg m={a.msg} /> : null}<div className="row">
      {i.status === 'unpaid' ? <button className="btn small" onClick={function () { setPay({ method: 'cash', amount: Math.max(i.total - i.net_paid, 0), ref: '' }); }}>Record payment</button> : null}
      {i.status === 'unpaid' ? <button className="btn small ghost" onClick={function () { openFile('/invoices/' + i.id + '/qr.png').catch(function (e) { alert(e.message); }); }}>UPI QR</button> : null}
      <button className="btn small ghost" onClick={function () { openFile('/invoices/' + i.id + '/bill.pdf').catch(function (e) { alert(e.message); }); }}>Bill</button>
      <button className="btn small ghost" onClick={function () { openFile('/invoices/' + i.id + '/bill.pdf?format=thermal').catch(function (e) { alert(e.message); }); }}>Slip</button>
      {i.status === 'unpaid' && i.net_paid === 0 ? <button className="btn small ghost" onClick={function () { if (window.confirm('Void this bill?')) a.run(function () { return api('/invoices/' + i.id + '/void', { method: 'POST' }); }).then(reload); }}>Void</button> : null}
      {i.status === 'paid' && role === 'owner' ? <button className="btn small ghost" onClick={function () { const amt = window.prompt('Refund amount', String(i.net_paid)); const why = amt ? window.prompt('Reason for the refund') : null; if (amt && why) a.run(function () { return api('/invoices/' + i.id + '/refund', { body: { amount: Number(amt), reason: why } }); }, 'Refund entry added.').then(reload); }}>Refund</button> : null}
    </div></td></tr>
    {pay ? <tr><td colSpan={5}><div className="card soft"><Msg m={a.msg} /><div className="row">
      <select style={{ flex: '1 1 120px' }} value={pay.method} onChange={function (e) { setPay({ ...pay, method: e.target.value }); }}><option value="cash">Cash</option><option value="card">Card machine</option><option value="upi_qr">UPI QR (seen on phone)</option></select>
      <input style={{ flex: '1 1 100px' }} type="number" min="1" value={pay.amount} onChange={function (e) { setPay({ ...pay, amount: e.target.value }); }} />
      <input style={{ flex: '2 1 140px' }} placeholder="Reference / UTR (optional)" value={pay.ref} onChange={function (e) { setPay({ ...pay, ref: e.target.value }); }} /></div>
      <div className="row"><button className="btn small" disabled={a.busy} onClick={record}>Save payment</button><button className="btn small ghost" onClick={function () { setPay(null); }}>Cancel</button></div></div></td></tr> : null}</>;
}

function Billing({ role }) {
  const [status, setStatus] = useState('');
  const { data, error, loading, reload } = useLoad('/invoices' + (status ? '?status=' + status : ''));
  usePoll(reload, 20000, [status]);
  return <div className="stack"><div className="row between"><label className="field" style={{ margin: 0, minWidth: 180 }}><span>Show</span><select value={status} onChange={function (e) { setStatus(e.target.value); }}><option value="">All bills</option><option value="unpaid">Unpaid</option><option value="paid">Paid</option><option value="void">Void</option></select></label>
    {data ? <div className="card" style={{ padding: '8px 16px' }}><span className="muted small">Collected (net of refunds)</span><div className="bignum">{money(data.collected)}</div></div> : null}</div>
    {error ? <div className="alert bad">{error}</div> : null}{loading && !data ? <Loading /> : null}
    {data && !data.items.length ? <div className="card">No bills yet.</div> : null}
    {data && data.items.length ? <table className="tbl"><thead><tr><th>Bill</th><th>Patient</th><th>Total</th><th>Status</th><th>Actions</th></tr></thead><tbody>{data.items.map(function (i) { return <Row key={i.id} i={i} role={role} reload={reload} />; })}</tbody></table> : null}</div>;
}

function Messages() {
  const { data, loading, reload } = useLoad('/notifications');
  usePoll(reload, 15000, []);
  if (loading && !data) return <Loading />;
  return <div className="stack"><p className="muted small">Messages sent to patients. They never contain medical details. In practice mode they are listed here but not sent.</p>
    {data && !data.length ? <div className="card">No messages yet.</div> : null}
    {(data || []).map(function (m) { return <div key={m.id} className="card"><div className="row between"><b>{label(m.kind)}</b><Badge status={m.status} /></div><p className="small">{m.body}</p><p className="small muted">To {m.to_phone || 'no number'} · {time(m.created_at)}</p></div>; })}</div>;
}

export default function Reception() {
  const s = useAuth(['receptionist', 'owner']);
  const [tab, setTab] = useState('queue');
  const info = useLoad('/clinic');
  if (!s || !info.data) return <Shell wide><Loading /></Shell>;
  const docs = info.data.doctors; const cfg = info.data.config;
  return <Shell wide><div className="row between"><div><h1>{info.data.clinic.name}</h1><p className="muted small">Reception · {cfg.label} {info.data.clinic.status !== 'verified' ? <span className="badge warn">Practice mode: not yet verified</span> : null}</p></div>
    <a className="btn ghost small" href={'/board/' + info.data.clinic.id} target="_blank" rel="noreferrer">Open waiting-room screen</a></div>
    <Tabs tabs={[['queue', 'Today’s queue'], ['new', 'New booking'], ['bills', 'Bills & payments'], ['msgs', 'Messages']]} value={tab} onChange={setTab} />
    {tab === 'queue' ? <Queue doctors={docs} fees={cfg.fees} /> : tab === 'new' ? (docs.length ? <NewBooking doctors={docs} cfg={cfg} /> : <div className="card">Add a doctor first.</div>) : tab === 'bills' ? <Billing role={s.user.role} /> : <Messages />}
  </Shell>;
}
