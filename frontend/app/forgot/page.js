'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api } from '@/lib/api';
export default function Forgot() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const a = useAction();
  function go(e) { e.preventDefault(); a.run(function () { return api('/auth/forgot', { body: { email: email } }); }).then(function (r) { if (r) setSent(true); }); }
  return <Shell><div className="narrow container card reveal"><h1>Forgot password</h1>
    {sent ? <><div className="alert ok">If that email is registered, we have started the reset. Check your inbox. Clinic owners and staff can also ask the platform reviewer for a link.</div><a className="btn" href="/login">Back to sign in</a></>
    : <form onSubmit={go}><p className="muted small">Enter your email and we will start a reset. The link works once and expires in 30 minutes.</p><Msg m={a.msg} />
      <Field label="Email"><input type="email" required placeholder="name@example.com" value={email} onChange={function (e) { setEmail(e.target.value); }} /></Field>
      <AsyncButton busy={a.busy} done={a.done} className="block">Send reset link</AsyncButton><p className="small" style={{ marginTop: 12 }}><a href="/login">Back to sign in</a></p></form>}
  </div></Shell>;
}
