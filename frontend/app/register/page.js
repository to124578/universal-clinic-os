'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, setSession } from '@/lib/api';

export default function Register() {
  const [f, setF] = useState({ full_name: '', email: '', phone: '', password: '' });
  const [agree, setAgree] = useState(false);
  const [err, setErr] = useState('');
  const a = useAction();
  const set = function (k) { return function (e) { setF({ ...f, [k]: e.target.value }); }; };
  function go(e) {
    e.preventDefault();
    if (!agree) { setErr('Please tick the box to continue.'); return; }
    setErr('');
    const phone = f.phone.trim() ? '+91' + f.phone.replace(/\D/g, '').replace(/^91(?=\d{10}$)/, '') : null;
    a.run(function () { return api('/auth/register', { body: { ...f, phone: phone } }); }).then(function (s) {
      if (s) { setSession(s); const nx = new URLSearchParams(window.location.search).get('next'); setTimeout(function () { window.location.href = (nx && nx.charAt(0) === '/' && nx.charAt(1) !== '/') ? nx : '/patient'; }, 700); }
    });
  }
  return (
    <Shell><div className="narrow container card reveal">
      <h1>Create your account</h1>
      <p className="muted small">One account works with every clinic. Your phone number is used only for visit messages.</p>
      <Msg m={a.msg} />
      <form onSubmit={go}>
        <Field label="Full name"><input required minLength={2} autoComplete="name" placeholder="Your full name" value={f.full_name} onChange={set('full_name')} /></Field>
        <Field label="Email"><input type="email" required autoComplete="email" placeholder="name@example.com" value={f.email} onChange={set('email')} /></Field>
        <Field label="Mobile number (optional)" hint="Used only for visit messages."><div className="row" style={{ flexWrap: 'nowrap', margin: 0 }}><span className="btn ghost" style={{ margin: 0, cursor: 'default' }}>+91</span><input type="tel" inputMode="numeric" autoComplete="tel-national" placeholder="98xxxxxxxx" value={f.phone} onChange={set('phone')} style={{ margin: 0 }} /></div></Field>
        <Field label="Password (8 or more characters, letters and numbers)"><input type="password" required minLength={8} autoComplete="new-password" placeholder="Choose a password" value={f.password} onChange={set('password')} /></Field>
        <Field label="" error={err}><span className="check"><input type="checkbox" checked={agree} onChange={function (e) { setAgree(e.target.checked); setErr(''); }} /><span style={{ fontWeight: 400 }}>I agree to the <a href="/terms" target="_blank" rel="noopener">Terms</a> and the <a href="/privacy" target="_blank" rel="noopener">Privacy policy</a>.</span></span></Field>
        <AsyncButton busy={a.busy} done={a.done} className="block">Create account</AsyncButton>
      </form>
      <p className="small muted" style={{ marginTop: 16 }}>Already registered? <a href="/login">Sign in</a></p>
    </div></Shell>
  );
}
