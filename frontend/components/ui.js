'use client';
import { useState } from 'react';
import { label } from '@/lib/format';

export function Field({ label: text, children, hint, error }) {
  return <label className={'field' + (error ? ' err' : '')}><span>{text}</span>{children}{hint ? <small className="muted">{hint}</small> : null}{error ? <div className="errtext shake" role="alert">{error}</div> : null}</label>;
}
export function Msg({ m }) { return m ? <div key={m.text} className={'alert ' + (m.ok ? 'ok' : 'bad') + (m.ok ? '' : ' shake')} role="alert">{m.text}</div> : null; }
export function Badge({ status }) {
  const good = ['done', 'paid', 'verified', 'sent', 'succeeded'], bad = ['cancelled', 'no_show', 'rejected', 'suspended', 'failed', 'void'], warn = ['checked_in', 'in_consult', 'under_review', 'submitted', 'unpaid', 'queued', 'pending'];
  const cls = good.indexOf(status) >= 0 ? 'ok' : bad.indexOf(status) >= 0 ? 'bad' : warn.indexOf(status) >= 0 ? 'warn' : '';
  return <span className={'badge ' + cls}>{label(status)}</span>;
}
export function Tabs({ tabs, value, onChange }) {
  return <div className="tabs" role="tablist">{tabs.map(function (t) {
    return <button key={t[0]} role="tab" aria-selected={value === t[0]} onClick={function () { onChange(t[0]); }}>{t[1]}</button>;
  })}</div>;
}
export function Loading({ what }) { return <p className="muted" aria-live="polite">Loading {what || ''}…</p>; }
export function useTab(first) { return useState(first); }

/** Button that shows a spinner while busy and a tick when done. */
export function AsyncButton({ busy, done, children, className, type, onClick, disabled }) {
  return <button type={type || 'submit'} onClick={onClick} disabled={busy || done || disabled} aria-busy={busy ? 'true' : 'false'}
    className={'btn ' + (done ? 'done ' : '') + (className || '')}>
    {busy ? <span className="spinner" aria-label="Please wait" /> : done ? <span className="tick" aria-label="Done">{'\u2713'}</span> : children}
  </button>;
}
/** A list item that opens and closes with a chevron that turns. */
export function Accordion({ items }) {
  const [open, setOpen] = useState(0);
  return <div>{items.map(function (it, i) {
    const on = open === i;
    return <div key={i} className={'acc' + (on ? ' open' : '')}>
      <button type="button" aria-expanded={on} onClick={function () { setOpen(on ? -1 : i); }}>
        <span>{it[0]}</span>
        <svg className="chev" width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      <div className="panel"><div><p>{it[1]}</p></div></div>
    </div>;
  })}</div>;
}
export function Skeletons({ n }) { const a = []; for (let i = 0; i < (n || 3); i++) a.push(<div key={i} className="skel" aria-hidden="true" />); return <div className="grid three" aria-busy="true" aria-label="Loading">{a}</div>; }
