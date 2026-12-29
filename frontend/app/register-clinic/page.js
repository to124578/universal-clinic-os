'use client';
import { useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, setSession } from '@/lib/api';

export default function RegisterClinic() {
  const [tpl, setTpl] = useState({});
  const [o, setO] = useState({ full_name: '', email: '', phone: '', password: '' });
  const [c, setC] = useState({ name: '', template_key: 'general_opd', city: '', address: '', phone: '', upi_vpa: '', reg_ref: '' });
  const a = useAction();
  useEffect(function () { api('/public/templates').then(setTpl).catch(function () {}); }, []);
  const so = function (k) { return function (e) { setO({ ...o, [k]: e.target.value }); }; };
  const sc = function (k) { return function (e) { setC({ ...c, [k]: e.target.value }); }; };
  function go(e) {
    e.preventDefault();
    const clean = {}; Object.keys(c).forEach(function (k) { clean[k] = c[k] || null; });
    a.run(function () { return api('/auth/register-clinic', { body: { owner: { ...o, phone: o.phone || null }, clinic: clean } }); }).then(function (s) {
      if (s) { setSession(s); window.location.href = '/owner'; }
    });
  }
  return (
    <Shell><div className="container narrow card">
      <h1>Register your clinic</h1>
      <p className="muted small">Step 1 of 3: create the account. Next you add doctors and timings, then send the clinic for verification. Until it is verified you work in a practice mode and no real patient is messaged.</p>
      <Msg m={a.msg} />
      <form onSubmit={go}>
        <h2>Clinic</h2>
        <Field label="Clinic name"><input required value={c.name} onChange={sc('name')} /></Field>
        <Field label="Type of clinic" hint="Decides the visit types, token style, consultation form and fees. You can fine-tune everything later.">
          <select value={c.template_key} onChange={sc('template_key')}>{Object.keys(tpl).map(function (k) { return <option key={k} value={k}>{tpl[k].label}</option>; })}{!Object.keys(tpl).length ? <option value="general_opd">General OPD</option> : null}</select>
        </Field>
        <Field label="City"><input value={c.city} onChange={sc('city')} /></Field>
        <Field label="Address"><input value={c.address} onChange={sc('address')} /></Field>
        <Field label="Clinic phone"><input type="tel" value={c.phone} onChange={sc('phone')} /></Field>
        <Field label="UPI address for payments (optional)" hint="Patients scan a QR for this address. Example: myclinic@bank"><input value={c.upi_vpa} onChange={sc('upi_vpa')} /></Field>
        <Field label="Clinic registration number" hint="Only the last 3 characters are kept; the number itself is not stored."><input value={c.reg_ref} onChange={sc('reg_ref')} /></Field>
        <h2>Owner account</h2>
        <Field label="Your name"><input required minLength={2} value={o.full_name} onChange={so('full_name')} /></Field>
        <Field label="Email"><input type="email" required value={o.email} onChange={so('email')} /></Field>
        <Field label="Mobile number"><input type="tel" value={o.phone} onChange={so('phone')} /></Field>
        <Field label="Password (8 or more characters)"><input type="password" required minLength={8} autoComplete="new-password" value={o.password} onChange={so('password')} /></Field>
        <button className="btn" style={{ width: '100%' }} disabled={a.busy}>{a.busy ? 'Creating…' : 'Create clinic account'}</button>
      </form>
    </div></Shell>
  );
}
