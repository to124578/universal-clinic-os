'use client';
import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Shell from '@/components/Shell';
import { Badge, Msg, Loading, AsyncButton } from '@/components/ui';
import { useAuth, useAction, usePoll } from '@/lib/hooks';
import { api, blobUrl, openFile } from '@/lib/api';
import { money, dateText } from '@/lib/format';

export default function Pay() {
  const id = useParams().id;
  const s = useAuth(['patient']);
  const [inv, setInv] = useState(null);
  const [clinic, setClinic] = useState(null);
  const [err, setErr] = useState('');
  const [mode, setMode] = useState('upi');
  const [qr, setQr] = useState('');
  const [info, setInfo] = useState(null);
  const a = useAction();
  function load() { return api('/invoices/' + id).then(setInv).catch(function (e) { setErr(e.message); }); }
  useEffect(function () { api('/public/support').then(setInfo).catch(function () {}); }, []);
  usePoll(function () { if (s && (!inv || inv.status === 'unpaid')) load(); }, 10000, [s]);
  useEffect(function () { if (inv && !clinic) api('/public/clinics/' + inv.clinic_id).then(setClinic).catch(function () {}); }, [inv]); // eslint-disable-line
  useEffect(function () { if (inv && inv.status === 'unpaid' && inv.upi_uri && !qr) blobUrl('/invoices/' + id + '/qr.png').then(setQr).catch(function () {}); }, [inv]); // eslint-disable-line
  function payTest() {
    a.run(async function () {
      const o = await api('/invoices/' + id + '/pay-online', { method: 'POST' });
      await api('/dev/gateway/simulate', { body: { order_ref: o.order_ref } });
      await load();
      return true;
    });
  }
  if (!s) return <Shell><Loading /></Shell>;
  if (err && !inv) return <Shell><div className="alert bad">{err}</div><a className="btn" href="/patient">Back to my bills</a></Shell>;
  if (!inv) return <Shell><Loading what="bill" /></Shell>;
  const paid = inv.status === 'paid';
  const hasUpi = !!inv.upi_uri;
  const test = info && info.gateway_mode === 'test';
  return <Shell><div className="stack" style={{ maxWidth: 900, margin: '0 auto' }}>
    <nav className="small"><a href="/patient">My dashboard</a> / Bills / {inv.number}</nav>
    <div className="grid two">
      <div className="card"><div className="row between"><div><h1 style={{ fontSize: '1.4rem' }}>Bill {inv.number}</h1><p className="muted small">{clinic ? clinic.name : 'Clinic'} · {dateText(String(inv.created_at).slice(0, 10))}</p></div><Badge status={inv.status} /></div>
        <table className="tbl"><tbody>{inv.items.map(function (it, k) { return <tr key={k}><td>{it.name}{it.qty !== 1 ? ' × ' + it.qty : ''}</td><td style={{ textAlign: 'right' }}>{money(it.amount)}</td></tr>; })}
          <tr><td><b>Total</b></td><td style={{ textAlign: 'right' }}><b>{money(inv.total)}</b></td></tr></tbody></table>
        <button className="btn ghost small" onClick={function () { openFile('/invoices/' + id + '/bill.pdf').catch(function (e) { alert(e.message); }); }}>View or print bill</button></div>
      <div className="card">
        {paid ? <div className="reveal"><div className="alert ok"><span className="tick">{'\u2713'}</span> Payment received{inv.receipt_no ? '. Receipt ' + inv.receipt_no : ''}.</div><a className="btn" href="/patient">Back to my bills</a></div>
        : inv.status !== 'unpaid' ? <p>This bill is {inv.status}.</p>
        : <>
          <h2>How would you like to pay?</h2><Msg m={a.msg} />
          <div className="tabs" role="tablist">
            {hasUpi ? <button role="tab" aria-selected={mode === 'upi'} onClick={function () { setMode('upi'); }}>UPI QR</button> : null}
            {test ? <button role="tab" aria-selected={mode === 'online'} onClick={function () { setMode('online'); }}>Test payment</button> : null}
            <button role="tab" aria-selected={mode === 'desk' || (!hasUpi && !test)} onClick={function () { setMode('desk'); }}>Pay at the desk</button>
          </div>
          {mode === 'upi' && hasUpi ? <div className="center">{qr ? <img className="qr" src={qr} alt="UPI payment QR code" width="220" height="220" style={{ maxWidth: '100%', height: 'auto' }} /> : <Loading what="QR" />}
            <p><b>Scan with any UPI app</b></p><p className="small muted">Pays {money(inv.total)} to the clinic&apos;s own UPI address. Then tell reception. This page updates when the clinic confirms.</p></div> : null}
          {mode === 'online' && test ? <div><div className="notice" style={{ marginBottom: 12 }}><b>Test mode:</b> no real money moves. Real online payments are not switched on in the pilot.</div><AsyncButton type="button" busy={a.busy} done={a.done} className="block" onClick={payTest}>Pay {money(inv.total)} (test)</AsyncButton></div> : null}
          {(mode === 'desk' || (!hasUpi && !test)) ? <p>Show your token at reception and pay by cash or card. Reception records it and you will see the receipt here.</p> : null}
        </>}
      </div>
    </div></div></Shell>;
}
