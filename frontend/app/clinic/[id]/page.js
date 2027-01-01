'use client';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Shell from '@/components/Shell';
import { Loading } from '@/components/ui';
import { api } from '@/lib/api';
import { money } from '@/lib/format';

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export default function ClinicProfile() {
  const id = useParams().id;
  const [c, setC] = useState(null);
  const [err, setErr] = useState('');
  useEffect(function () { api('/public/clinics/' + id, { timeout: 15000 }).then(function (x) { setC(x); document.title = x.name + ' | Universal Clinic OS'; }).catch(function (e) { setErr(e.message); }); }, [id]);
  if (err) return <Shell><div className="alert bad">{err}</div><a className="btn" href="/">Back to clinics</a></Shell>;
  if (!c) return <Shell><Loading what="clinic" /></Shell>;
  const ld = { '@context': 'https://schema.org', '@type': 'MedicalClinic', name: c.name, address: [c.address, c.city].filter(Boolean).join(', '), telephone: c.phone || undefined };
  return <Shell><div className="stack"><script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }} />
    <nav className="small"><a href="/">Find a clinic</a> / {c.city || 'Clinic'} / {c.name}</nav>
    <div className="hero reveal"><span className="pill">Verified clinic</span><h1>{c.name}</h1><p className="lead">{c.config.label}{c.city ? ' · ' + c.city : ''}</p><p className="small">{c.address || ''}</p>
      <div className="row"><a className="btn amber" href={'/book/' + c.id}>Book a visit</a>{c.phone ? <span className="btn ghost" style={{ cursor: 'default' }}>{c.phone}</span> : null}</div></div>
    <div className="grid two"><div className="card"><h2>Doctors</h2>{!c.doctors.length ? <p className="muted">No doctor is open for booking yet.</p> : c.doctors.map(function (d) { return <div key={d.id} style={{ margin: '10px 0' }}><b>{d.name}</b><div className="muted small">{d.specialty || ''}</div><div className="small">{d.weekdays.map(function (w) { return DAYS[w]; }).join(', ')}</div></div>; })}</div>
      <div className="card"><h2>Fees</h2><ul>{c.config.fees.map(function (f, i) { return <li key={i}>{f.name}: <b>{money(f.amount)}</b></li>; })}</ul><p className="small muted">Pay by UPI QR or at the desk.</p></div></div></div></Shell>;
}
