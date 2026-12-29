'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api, setSession, ROLE_HOME } from '@/lib/api';

export default function Login() {
  const [f, setF] = useState({ email: '', password: '' });
  const a = useAction();
  function go(e) {
    e.preventDefault();
    a.run(function () { return api('/auth/login', { body: f }); }).then(function (s) {
      if (s) { setSession(s); const nx = new URLSearchParams(window.location.search).get('next'); window.location.href = (nx && nx.charAt(0) === '/' && nx.charAt(1) !== '/') ? nx : (ROLE_HOME[s.user.role] || '/'); }
    });
  }
  return (
    <Shell><div className="narrow container card">
      <h1>Sign in</h1>
      <Msg m={a.msg} />
      <form onSubmit={go}>
        <Field label="Email"><input type="email" autoComplete="username" required value={f.email} onChange={function (e) { setF({ ...f, email: e.target.value }); }} /></Field>
        <Field label="Password"><input type="password" autoComplete="current-password" required value={f.password} onChange={function (e) { setF({ ...f, password: e.target.value }); }} /></Field>
        <button className="btn" style={{ width: '100%' }} disabled={a.busy}>{a.busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
      <p className="small muted" style={{ marginTop: 16 }}>New here? <a href="/register">Create a patient account</a> · <a href="/register-clinic">Register a clinic</a></p>
    </div></Shell>
  );
}
