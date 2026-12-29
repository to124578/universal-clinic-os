'use client';
import { useState } from 'react';
import { label } from '@/lib/format';

export function Field({ label: text, children, hint }) {
  return <label className="field"><span>{text}</span>{children}{hint ? <small className="muted">{hint}</small> : null}</label>;
}
export function Msg({ m }) { return m ? <div className={'alert ' + (m.ok ? 'ok' : 'bad')} role="alert">{m.text}</div> : null; }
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
