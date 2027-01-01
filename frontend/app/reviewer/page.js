'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Badge, Field, Msg, Loading, Tabs } from '@/components/ui';
import { useAuth, useAction, useLoad } from '@/lib/hooks';
import { api } from '@/lib/api';
import { dateText } from '@/lib/format';

function Detail({ id, onChanged }) {
  const { data, loading, reload } = useLoad('/admin/clinics/' + id);
  const [note, setNote] = useState('');
  const a = useAction();
  if (loading && !data) return <Loading />;
  if (!data) return null;
  const c = data.clinic;
  function decide(action) { a.run(function () { return api('/admin/clinics/' + id + '/decision', { body: { action: action, note: note || null } }); }, 'Done.').then(function () { reload(); onChanged(); }); }
  function doctor(did, decision) { a.run(function () { return api('/admin/doctors/' + did + '/verify', { body: { decision: decision } }); }).then(reload); }
  return <div className="card stack"><div className="row between"><div><h2>{c.name}</h2><p className="muted small">{c.address || ''} {c.city || ''} · {c.phone || ''} · Reg. {c.reg_ref_masked || 'not given'}</p></div><Badge status={c.status} /></div>
    <Msg m={a.msg} />
    <div><h3>Doctors</h3>{data.doctors.map(function (d) { return <div key={d.id} className="row between card" style={{ margin: '8px 0' }}><div><b>{d.name}</b><div className="muted small">{d.specialty || ''} · {d.council || 'council not given'} · Reg. {d.reg_no_masked || 'not given'}</div><div className="small">Check the name and number on the public register of the doctor’s medical council.</div></div>
      <div className="row"><Badge status={d.verification} /><button className="btn small" onClick={function () { doctor(d.id, 'verified'); }}>Verify</button><button className="btn small ghost" onClick={function () { doctor(d.id, 'rejected'); }}>Reject</button></div></div>; })}</div>
    <Field label="Note to the clinic (needed for reject or suspend)"><textarea value={note} onChange={function (e) { setNote(e.target.value); }} /></Field>
    <div className="row">
      {c.status === 'submitted' ? <button className="btn small ghost" onClick={function () { decide('start_review'); }}>Start review</button> : null}
      {(c.status === 'submitted' || c.status === 'under_review') ? <><button className="btn small" onClick={function () { decide('verify'); }}>Verify clinic</button><button className="btn small danger" onClick={function () { decide('reject'); }}>Reject</button></> : null}
      {c.status === 'verified' ? <button className="btn small danger" onClick={function () { decide('suspend'); }}>Suspend</button> : null}
      {c.status === 'suspended' ? <button className="btn small" onClick={function () { decide('reinstate'); }}>Reinstate</button> : null}</div>
    <p className="small muted">Reviewers see clinic and doctor details only. Patient records are not visible to this role.</p></div>;
}

function Queue() {
  const [status, setStatus] = useState('submitted');
  const [open, setOpen] = useState('');
  const { data, loading, reload } = useLoad('/admin/clinics' + (status ? '?status=' + status : ''));
  return <div><h1>Verification queue</h1>
    <label className="field" style={{ maxWidth: 260 }}><span>Show</span><select value={status} onChange={function (e) { setStatus(e.target.value); setOpen(''); }}>{['submitted', 'under_review', 'verified', 'rejected', 'suspended', ''].map(function (x) { return <option key={x} value={x}>{x ? x.replace('_', ' ') : 'all'}</option>; })}</select></label>
    {loading && !data ? <Loading /> : null}{data && !data.length ? <div className="card">Nothing here.</div> : null}
    <div className="stack">{(data || []).map(function (c) {
      return <div key={c.id}><div className="card row between" style={{ cursor: 'pointer' }} onClick={function () { setOpen(open === c.id ? '' : c.id); }}><div><b>{c.name}</b><div className="muted small">{c.city || ''} · {c.template_key.replace('_', ' ')} · submitted {dateText(String(c.created_at).slice(0, 10))}</div></div><Badge status={c.status} /></div>
        {open === c.id ? <Detail id={c.id} onChanged={reload} /> : null}</div>;
    })}</div></div>;
}

function Resets() {
  const { data, loading, reload } = useLoad('/admin/password-resets');
  const [link, setLink] = useState({});
  const a = useAction();
  function issue(id) { a.run(function () { return api('/admin/password-resets/' + id + '/issue', { method: 'POST' }); }).then(function (r) { if (r) { setLink({ ...link, [id]: r.link }); reload(); } }); }
  return <div className="stack"><h1>Password help</h1><p className="muted small">Only clinic staff requests appear here. Give the one-time link to the person yourself after you are sure who they are. It works once and expires in 30 minutes. Patients reset by email only.</p><Msg m={a.msg} />
    {loading && !data ? <Loading /> : null}{data && !data.length ? <div className="card">No open requests.</div> : null}
    {(data || []).map(function (r) { return <div key={r.id} className="card"><div className="row between"><div><b>{r.email}</b><div className="muted small">{r.user_role} · asked {dateText(String(r.created_at).slice(0, 10))}</div></div><Badge status={r.status === 'requested' ? 'pending' : r.status} /></div>
      <button className="btn small" disabled={a.busy} onClick={function () { issue(r.id); }}>Create one-time link</button>
      {link[r.id] ? <p className="small" style={{ wordBreak: 'break-all' }}><b>Link (shown once):</b> {link[r.id]}</p> : null}</div>; })}</div>;
}

function Messages() {
  const { data, loading, reload } = useLoad('/admin/messages');
  const a = useAction();
  return <div className="stack"><h1>Contact messages</h1><Msg m={a.msg} />{loading && !data ? <Loading /> : null}{data && !data.length ? <div className="card">No messages yet.</div> : null}
    {(data || []).map(function (m) { return <div key={m.id} className="card"><div className="row between"><div><b>{m.name}</b> · <span className="muted small">{m.email} · {m.topic}</span></div>{m.handled ? <Badge status="done" /> : <Badge status="pending" />}</div>
      <p style={{ whiteSpace: 'pre-wrap' }}>{m.message}</p>{!m.handled ? <button className="btn small ghost" onClick={function () { a.run(function () { return api('/admin/messages/' + m.id + '/handled', { method: 'POST' }); }).then(reload); }}>Mark handled</button> : null}</div>; })}</div>;
}

export default function Reviewer() {
  const s = useAuth(['reviewer']);
  const [tab, setTab] = useState('clinics');
  if (!s) return <Shell><Loading /></Shell>;
  return <Shell><Tabs tabs={[['clinics', 'Clinics'], ['resets', 'Password help'], ['msgs', 'Messages']]} value={tab} onChange={setTab} />
    {tab === 'clinics' ? <Queue /> : tab === 'resets' ? <Resets /> : <Messages />}</Shell>;
}
