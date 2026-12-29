'use client';
import { useState } from 'react';
import { useParams } from 'next/navigation';
import { usePoll } from '@/lib/hooks';
import { api } from '@/lib/api';

export default function Board() {
  const params = useParams();
  const [d, setD] = useState(null);
  const [err, setErr] = useState('');
  usePoll(function () { api('/public/board/' + params.id).then(function (r) { setD(r); setErr(''); }).catch(function (e) { setErr(e.message); }); }, 5000, []);
  return <div className="board">
    <h1 style={{ color: '#fff' }}>{d ? d.clinic : 'Waiting room'}</h1>
    {err ? <p>{err}</p> : null}
    {d && !d.doctors.length ? <p className="next">No patients are waiting right now.</p> : null}
    <div className="grid two">{(d ? d.doctors : []).map(function (x, i) {
      return <div key={i} className="card" style={{ background: '#172830', borderColor: '#2a404a', color: '#fff' }}>
        <h2>{x.doctor}</h2><div className="muted">Now serving</div><div className="now">{x.now || '—'}</div>
        <div className="muted" style={{ marginTop: 16 }}>Next</div><div className="next">{x.next.length ? x.next.join('   ') : '—'}</div></div>;
    })}</div>
    <p className="muted small" style={{ marginTop: 24 }}>Tokens only. Times are estimates. Please listen for your token.</p>
  </div>;
}
