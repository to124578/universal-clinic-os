'use client';
import { useEffect, useState } from 'react';
import { Field, Msg, AsyncButton } from '@/components/ui';
import { useAction } from '@/lib/hooks';
import { api } from '@/lib/api';
export default function ContactForm() {
  const [f, setF] = useState({ name: '', email: '', topic: 'general', message: '' });
  const [info, setInfo] = useState(null);
  const a = useAction();
  useEffect(function () { api('/public/support').then(setInfo).catch(function () {}); }, []);
  const set = function (k) { return function (e) { setF({ ...f, [k]: e.target.value }); }; };
  function go(e) { e.preventDefault(); a.run(function () { return api('/public/contact', { body: f }); }, 'Thank you. We have your message and will reply by email.').then(function (r) { if (r) setF({ name: '', email: '', topic: 'general', message: '' }); }); }
  return <div className="grid two">
    <form className="card" onSubmit={go}><h2>Send a message</h2><Msg m={a.msg} />
      <Field label="Your name"><input required minLength={2} autoComplete="name" value={f.name} onChange={set('name')} placeholder="Full name" /></Field>
      <Field label="Email"><input type="email" required autoComplete="email" value={f.email} onChange={set('email')} placeholder="name@example.com" /></Field>
      <Field label="Topic"><select value={f.topic} onChange={set('topic')}><option value="general">General question</option><option value="clinic">Registering a clinic</option><option value="account">Account help</option><option value="privacy">Privacy or data request</option></select></Field>
      <Field label="Message" hint="At least 10 characters."><textarea required minLength={10} maxLength={2000} value={f.message} onChange={set('message')} placeholder="How can we help?" /></Field>
      <AsyncButton busy={a.busy} done={a.done} className="block">Send message</AsyncButton>
    </form>
    <div className="card soft"><h2>Other ways to reach us</h2>
      {info && info.email ? <p>Email: <b>{info.email}</b></p> : null}{info && info.phone ? <p>Phone: <b>{info.phone}</b></p> : null}
      {info && !info.email && !info.phone ? <p className="muted">During the pilot we answer messages sent through this form.</p> : null}
      <p className="small muted">For a medical emergency call your local emergency number. We cannot give medical advice.</p></div>
  </div>;
}
