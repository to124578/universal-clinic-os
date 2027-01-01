'use client';
import { useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, setSession } from '@/lib/api';

export default function RegisterClinic() {
  const [tpl, setTpl] = useState({});
  const [step, setStep] = useState(1);
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState('');
  const [o, setO] = useState({ full_name: '', email: '', phone: '', password: '' });
  const [c, setC] = useState({ name: '', template_key: 'general_opd', city: '', address: '', phone: '', upi_vpa: '', reg_ref: '' });
  const a = useAction();
  useEffect(function () { api('/public/templates').then(setTpl).catch(function () {}); }, []);
  const so = function (k) { return function (e) { setO({ ...o, [k]: e.target.value }); }; };
  const sc = function (k) { return function (e) { setC({ ...c, [k]: e.target.value }); }; };
  function next(e) { e.preventDefault(); setStep(step + 1); window.scrollTo(0, 0); }
  function go(e) {
    e.preventDefault();
    if (!agree) { setErr('Please tick the box to continue.'); return; }
    const clean = {}; Object.keys(c).forEach(function (k) { clean[k] = c[k] || null; });
    a.run(function () { return api('/auth/register-clinic', { body: { owner: { ...o, phone: o.phone || null }, clinic: clean } }); }).then(function (s) {
      if (s) { setSession(s); setTimeout(function () { window.location.href = '/owner'; }, 700); }
    });
  }
  return (
    <Shell><div className="container narrow card reveal">
      <h1>Register your clinic</h1>
      <div className="steps" aria-label={'Step ' + step + ' of 3'}><i className="on" /><i className={step > 1 ? 'on' : ''} /><i className={step > 2 ? 'on' : ''} /></div>
      <p className="muted small">Step {step} of 3. Until your clinic is verified you work in a practice mode and no real patient is messaged.</p>
      <Msg m={a.msg} />
      {step === 1 ? <form onSubmit={next}>
        <h2>Your clinic</h2>
        <Field label="Clinic name"><input required placeholder="e.g. Sunrise Family Clinic" value={c.name} onChange={sc('name')} /></Field>
        <Field label="Type of clinic" hint="Decides the visit types, token style, consultation form and fees. You can fine-tune everything later.">
          <select value={c.template_key} onChange={sc('template_key')}>{Object.keys(tpl).map(function (k) { return <option key={k} value={k}>{tpl[k].label}</option>; })}{!Object.keys(tpl).length ? <option value="general_opd">General OPD</option> : null}</select>
        </Field>
        <Field label="City"><input value={c.city} onChange={sc('city')} placeholder="e.g. Dehradun" /></Field>
        <Field label="Address"><input value={c.address} onChange={sc('address')} placeholder="Street and area" /></Field>
        <button className="btn block">Continue</button>
      </form> : null}
      {step === 2 ? <form onSubmit={next}>
        <h2>Contact and payments</h2>
        <Field label="Clinic phone"><input type="tel" value={c.phone} onChange={sc('phone')} placeholder="+91 ..." /></Field>
        <Field label="UPI address for payments (optional)" hint="Patients scan a QR for this address. Example: myclinic@bank"><input value={c.upi_vpa} onChange={sc('upi_vpa')} placeholder="myclinic@bank" /></Field>
        <Field label="Clinic registration number" hint="Only the last 3 characters are kept; the number itself is not stored."><input value={c.reg_ref} onChange={sc('reg_ref')} /></Field>
        <div className="row"><button type="button" className="btn ghost" onClick={function () { setStep(1); }}>Back</button><button className="btn">Continue</button></div>
      </form> : null}
      {step === 3 ? <form onSubmit={go}>
        <h2>Owner account</h2>
        <Field label="Your name"><input required minLength={2} value={o.full_name} onChange={so('full_name')} placeholder="Full name" /></Field>
        <Field label="Email"><input type="email" required value={o.email} onChange={so('email')} placeholder="name@example.com" /></Field>
        <Field label="Mobile number"><input type="tel" value={o.phone} onChange={so('phone')} placeholder="+91 ..." /></Field>
        <Field label="Password (8 or more characters, letters and numbers)"><input type="password" required minLength={8} autoComplete="new-password" value={o.password} onChange={so('password')} /></Field>
        <Field label="" error={err}><span className="check"><input type="checkbox" checked={agree} onChange={function (e) { setAgree(e.target.checked); setErr(''); }} /><span style={{ fontWeight: 400 }}>I agree to the <a href="/terms" target="_blank" rel="noopener">Terms</a> and the <a href="/privacy" target="_blank" rel="noopener">Privacy policy</a>, and I am authorised to register this clinic.</span></span></Field>
        <div className="row"><button type="button" className="btn ghost" onClick={function () { setStep(2); }}>Back</button><AsyncButton busy={a.busy} done={a.done}>Create clinic account</AsyncButton></div>
      </form> : null}
    </div></Shell>
  );
}
