'use client';
import { useEffect, useState } from 'react';
import Shell from '@/components/Shell';
import { Field, Msg, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api } from '@/lib/api';
export default function Reset() {
  const [token, setToken] = useState('');
  const [pw, setPw] = useState('');
  const [ok, setOk] = useState(false);
  const a = useAction();
  useEffect(function () { setToken(new URLSearchParams(window.location.search).get('token') || ''); }, []);
  function go(e) { e.preventDefault(); a.run(function () { return api('/auth/reset', { body: { token: token, password: pw } }); }).then(function (r) { if (r) setOk(true); }); }
  return <Shell><div className="narrow container card reveal"><h1>Choose a new password</h1>
    {ok ? <><div className="alert ok">Your password has been changed.</div><a className="btn" href="/login">Sign in</a></>
    : !token ? <div className="alert bad">This link is missing its code. Ask for a new link on the <a href="/forgot">forgot password</a> page.</div>
    : <form onSubmit={go}><Msg m={a.msg} /><Field label="New password (8 or more characters, letters and numbers)"><input type="password" required minLength={8} autoComplete="new-password" value={pw} onChange={function (e) { setPw(e.target.value); }} /></Field>
      <AsyncButton busy={a.busy} done={a.done} className="block">Save new password</AsyncButton></form>}
  </div></Shell>;
}
