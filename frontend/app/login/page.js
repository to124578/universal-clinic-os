'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, setSession, ROLE_HOME } from '@/lib/api';

export default function Login() {
  const [f, setF] = useState({ email: '', password: '' });
  const [show, setShow] = useState(false);
  const [emailErr, setEmailErr] = useState('');
  const a = useAction();
  function go(e) {
    e.preventDefault();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(f.email)) { setEmailErr('Enter a valid email, like name@example.com'); return; }
    setEmailErr('');
    a.run(function () { return api('/auth/login', { body: f }); }).then(function (s) {
      if (s) { setSession(s); const nx = new URLSearchParams(window.location.search).get('next'); setTimeout(function () { window.location.href = (nx && nx.charAt(0) === '/' && nx.charAt(1) !== '/') ? nx : (ROLE_HOME[s.user.role] || '/'); }, 700); }
    });
  }
  return (
    <Shell><div className="narrow container card reveal">
      <h1>Sign in</h1><p className="muted small">Welcome back. View your token, bills and prescriptions.</p>
      <Msg m={a.msg} />
      <form onSubmit={go} noValidate>
        <Field label="Email" error={emailErr}><input type="email" autoComplete="username" placeholder="name@example.com" value={f.email} onChange={function (e) { setF({ ...f, email: e.target.value }); setEmailErr(''); }} /></Field>
        <Field label="Password"><input type={show ? 'text' : 'password'} autoComplete="current-password" required placeholder="Your password" value={f.password} onChange={function (e) { setF({ ...f, password: e.target.value }); }} /></Field>
        <div className="row between small"><label className="check" style={{ margin: 0 }}><input type="checkbox" checked={show} onChange={function (e) { setShow(e.target.checked); }} />Show password</label><a href="/forgot">Forgot password?</a></div>
        <AsyncButton busy={a.busy} done={a.done} className="block">Sign in</AsyncButton>
      </form>
      <p className="small muted" style={{ marginTop: 16 }}>New here? <a href="/start">Choose how to register</a></p>
    </div></Shell>
  );
}
