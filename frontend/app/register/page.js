'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, setSession } from '@/lib/api';

export default function Register() {
  const [f, setF] = useState({ full_name: '', email: '', phone: '', password: '' });
  const a = useAction();
  const set = function (k) { return function (e) { setF({ ...f, [k]: e.target.value }); }; };
  function go(e) {
    e.preventDefault();
    a.run(function () { return api('/auth/register', { body: { ...f, phone: f.phone || null } }); }).then(function (s) {
      if (s) { setSession(s); const nx = new URLSearchParams(window.location.search).get('next'); window.location.href = (nx && nx.charAt(0) === '/' && nx.charAt(1) !== '/') ? nx : '/patient'; }
    });
  }
  return (
    <Shell><div className="narrow container card">
      <h1>Create your account</h1>
      <p className="muted small">One account works with every clinic. Your phone number is used only for visit messages.</p>
      <Msg m={a.msg} />
      <form onSubmit={go}>
        <Field label="Full name"><input required minLength={2} autoComplete="name" value={f.full_name} onChange={set('full_name')} /></Field>
        <Field label="Email"><input type="email" required autoComplete="email" value={f.email} onChange={set('email')} /></Field>
        <Field label="Mobile number (with country code)"><input type="tel" inputMode="tel" autoComplete="tel" placeholder="+91 98xxxxxxxx" value={f.phone} onChange={set('phone')} /></Field>
        <Field label="Password (8 or more characters)"><input type="password" required minLength={8} autoComplete="new-password" value={f.password} onChange={set('password')} /></Field>
        <button className="btn" style={{ width: '100%' }} disabled={a.busy}>{a.busy ? 'Creating…' : 'Create account'}</button>
      </form>
      <p className="small muted" style={{ marginTop: 16 }}>Already registered? <a href="/login">Sign in</a></p>
    </div></Shell>
  );
}
