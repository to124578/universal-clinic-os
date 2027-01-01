'use client';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Shell from '@/components/Shell';
import { Field, Msg, Loading, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, getSession } from '@/lib/api';
import { dateText, isoDay, slotLabel, time, money } from '@/lib/format';

export default function Book() {
  const id = useParams().id;
  const [clinic, setClinic] = useState(null);
  const [err, setErr] = useState('');
  const [doc, setDoc] = useState('');
  const [day, setDay] = useState('');
  const [slots, setSlots] = useState(null);
  const [slot, setSlot] = useState('');
  const [vt, setVt] = useState('');
  const [consent, setConsent] = useState(false);
  const [done, setDone] = useState(null);
  const [me, setMe] = useState(null);
  const a = useAction();

  useEffect(function () {
    setMe(getSession());
    api('/public/clinics/' + id).then(function (c) {
      setClinic(c);
      if (c.doctors.length) setDoc(c.doctors[0].id);
      setVt(Object.keys(c.config.visit_types)[0]);
    }).catch(function (e) { setErr(e.message); });
  }, [id]);

  const doctor = clinic && clinic.doctors.filter(function (d) { return d.id === doc; })[0];
  const days = [];
  if (clinic && doctor) for (let i = 0; i <= clinic.config.booking.advance_days && days.length < 14; i++) {
    const d = isoDay(i); const wd = (new Date(d + 'T00:00:00').getDay() + 6) % 7;
    if (doctor.weekdays.indexOf(wd) >= 0) days.push(d);
  }
  useEffect(function () { if (days.length && days.indexOf(day) < 0) setDay(days[0]); }, [doc, clinic]); // eslint-disable-line
  function loadSlots() {
    if (!doc || !day) return;
    setSlots(null); setSlot('');
    api('/public/clinics/' + id + '/doctors/' + doc + '/slots?day=' + day).then(function (r) { setSlots(r.slots); }).catch(function (e) { setErr(e.message); });
  }
  useEffect(loadSlots, [doc, day]); // eslint-disable-line

  function confirm() {
    a.run(function () { return api('/bookings', { body: { clinic_id: id, doctor_id: doc, day: day, slot_start: slot, visit_type: vt, consent: consent } }); }).then(function (r) { if (r) setDone(r); else loadSlots(); });
  }
  function waitlist() {
    a.run(function () { return api('/waitlist', { body: { clinic_id: id, doctor_id: doc, day: day, visit_type: vt } }); }, 'You are on the waitlist. If a slot opens you will get it automatically and we will message you.');
  }

  if (err && !clinic) return <Shell><div className="alert bad">{err}</div></Shell>;
  if (!clinic) return <Shell><Loading what="clinic" /></Shell>;
  if (done) return (
    <Shell><div className="narrow container card center stack">
      <span className="badge ok">Booked</span>
      <div><div className="muted small">Your token</div><div className="token">{done.token}</div></div>
      <div><div className="muted small">Expected around</div><div className="bignum">{time(done.eta)}</div>
        <p className="small">Please arrive between <b>{time(done.window_start)}</b> and <b>{time(done.window_end)}</b>. This is an estimate and may change; we will message you if it does.</p></div>
      <a className="btn" href="/patient">Go to my dashboard</a>
    </div></Shell>
  );
  const needLogin = !me || me.user.role !== 'patient';
  const free = (slots || []).filter(function (s) { return s.free; });
  return (
    <Shell><div className="container narrow stack">
      <div><h1>{clinic.name}</h1><p className="muted small">{clinic.address || ''} {clinic.city || ''} · {clinic.config.label}</p></div>
      <Msg m={a.msg} />
      {!clinic.doctors.length ? <div className="alert">No doctor is open for online booking yet.</div> : <div className="card">
        <Field label="Doctor"><select value={doc} onChange={function (e) { setDoc(e.target.value); }}>{clinic.doctors.map(function (d) { return <option key={d.id} value={d.id}>{d.name}{d.specialty ? ' · ' + d.specialty : ''}</option>; })}</select></Field>
        <Field label="Visit type"><select value={vt} onChange={function (e) { setVt(e.target.value); }}>{Object.keys(clinic.config.visit_types).map(function (k) { return <option key={k} value={k}>{clinic.config.visit_types[k].label} (about {clinic.config.visit_types[k].minutes} min)</option>; })}</select></Field>
        <Field label="Day"><select value={day} onChange={function (e) { setDay(e.target.value); }}>{days.map(function (d) { return <option key={d} value={d}>{dateText(d)}</option>; })}</select></Field>
        <div className="field"><span>Time slot</span>
          {!slots ? <Loading what="slots" /> : null}
          {slots && !slots.length ? <p className="muted small">No slots left on this day.</p> : null}
          <div className="slots">{(slots || []).map(function (s) {
            return <button key={s.start} type="button" disabled={!s.free} className={'btn small ghost' + (!s.free ? ' taken' : '') + (slot === s.start ? ' chosen' : '')} onClick={function () { setSlot(s.start); }}>{slotLabel(s.start)}</button>;
          })}</div>
          {slots && !free.length ? <p><button className="btn small ghost" onClick={waitlist} disabled={a.busy || needLogin}>Join the waitlist for this day</button></p> : null}
        </div>
        <p className="small muted">Fee: {clinic.config.fees.map(function (f) { return f.name + ' ' + money(f.amount); }).join(', ')}. Pay online or at the desk.</p>
        {needLogin ? <div className="alert">Please <a href={'/login?next=/book/' + id}>sign in</a> or <a href={'/register?next=/book/' + id}>create a free account</a> to book.</div> : <>
          <label className="check"><input type="checkbox" checked={consent} onChange={function (e) { setConsent(e.target.checked); }} /><span className="small">I agree that the clinic may keep my name, phone and visit details to run my appointments and send me visit messages. I can ask for my data to be deleted at any time. <a href="/privacy" target="_blank" rel="noopener">Privacy policy</a></span></label>
          <AsyncButton type="button" busy={a.busy} done={a.done} disabled={!slot || !consent} className="block" onClick={confirm}>{slot ? 'Confirm booking at ' + slotLabel(slot) : 'Choose a time slot'}</AsyncButton>
        </>}
      </div>}
    </div></Shell>
  );
}
