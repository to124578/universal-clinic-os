'use client';
import { useState } from 'react';
import Shell from '@/components/Shell';
import { Badge, Msg, Tabs, Loading } from '@/components/ui';
import { useAuth, useAction, usePoll, useLoad } from '@/lib/hooks';
import { api, openFile } from '@/lib/api';
import { dateText, label, money, time, slotLabel } from '@/lib/format';

function Appointments() {
  const [list, setList] = useState(null);
  const a = useAction();
  function load() { return api('/me/appointments').then(setList).catch(function () {}); }
  usePoll(load, 15000, []);
  if (!list) return <Loading />;
  const live = list.filter(function (x) { return x.status === 'booked' || x.status === 'checked_in' || x.status === 'in_consult'; });
  const past = list.filter(function (x) { return live.indexOf(x) < 0; });
  return <div className="stack">
    <Msg m={a.msg} />
    {!live.length ? <div className="card"><p>You have no upcoming visits.</p><a className="btn" href="/">Find a clinic</a></div> : null}
    {live.map(function (x) {
      return <div key={x.id} className="card">
        <div className="row between"><div><h3>{x.clinic_name}</h3><p className="muted small">{x.doctor_name} · {dateText(x.day)}{x.slot_start ? ' · ' + slotLabel(x.slot_start) : ' · walk-in'}</p></div><Badge status={x.status} /></div>
        <div className="grid three">
          <div><div className="muted small">Token</div><div className="token">{x.token}</div></div>
          <div><div className="muted small">Expected around</div><div className="bignum">{time(x.eta)}</div><div className="small">Arrive {time(x.window_start)} – {time(x.window_end)}</div></div>
          <div><div className="muted small">Ahead of you</div><div className="bignum">{x.status === 'in_consult' ? 'Your turn' : (x.ahead === null ? '-' : x.ahead)}</div><div className="small muted">Estimate, updates live</div></div>
        </div>
        {x.status === 'in_consult' ? <div className="alert ok">Please go to the doctor now.</div> : null}
        <div className="row">
          {x.status === 'booked' && !x.on_my_way ? <button className="btn ghost small" disabled={a.busy} onClick={function () { a.run(function () { return api('/appointments/' + x.id + '/on-my-way', { method: 'POST' }); }, 'The clinic knows you are on your way.').then(load); }}>I am on my way</button> : null}
          {x.on_my_way && x.status === 'booked' ? <span className="badge ok">On my way</span> : null}
          {(x.status === 'booked' || x.status === 'checked_in') ? <button className="btn ghost small" disabled={a.busy} onClick={function () { if (window.confirm('Cancel this visit? Your token will be cancelled.')) a.run(function () { return api('/bookings/' + x.id + '/cancel', { method: 'POST' }); }, 'Cancelled.').then(load); }}>Cancel visit</button> : null}
        </div>
      </div>;
    })}
    {past.length ? <><h2>Earlier</h2><table className="tbl"><thead><tr><th>Date</th><th>Clinic</th><th>Token</th><th>Status</th></tr></thead><tbody>{past.map(function (x) {
      return <tr key={x.id}><td data-label="Date">{dateText(x.day)}</td><td data-label="Clinic">{x.clinic_name}</td><td data-label="Token">{x.token}{x.token_void ? ' (cancelled)' : ''}</td><td data-label="Status"><Badge status={x.status} /></td></tr>;
    })}</tbody></table></> : null}
  </div>;
}

function Bills() {
  const { data, error, loading, reload } = useLoad('/me/invoices');
  const [qr, setQr] = useState({});
  const a = useAction();
  function payOnline(inv) {
    a.run(async function () {
      const o = await api('/invoices/' + inv.id + '/pay-online', { method: 'POST' });
      if (o.mode === 'test') {
        if (!window.confirm('TEST MODE: no real money moves.\nPay ' + money(o.amount) + ' using the demo gateway?')) return;
        await api('/dev/gateway/simulate', { body: { order_ref: o.order_ref } });
      } else if (o.upi_uri) { window.location.href = o.upi_uri; }
      reload();
    }, 'Payment received. Your bill is ready.');
  }
  async function showQr(inv) {
    const { blobUrl } = await import('@/lib/api');
    try { const u = await blobUrl('/invoices/' + inv.id + '/qr.png'); setQr({ ...qr, [inv.id]: u }); } catch (e) { alert(e.message); }
  }
  if (loading) return <Loading />;
  if (error) return <div className="alert bad">{error}</div>;
  return <div className="stack"><Msg m={a.msg} />
    {!data.length ? <div className="card">No bills yet. Bills appear here after a visit.</div> : null}
    {data.map(function (i) {
      return <div key={i.id} className="card">
        <div className="row between"><div><h3>{i.clinic_name || 'Clinic'} · {i.number}</h3><p className="muted small">{dateText(String(i.created_at).slice(0, 10))}</p></div><Badge status={i.status} /></div>
        <ul className="small" style={{ paddingLeft: 18 }}>{i.items.map(function (it, k) { return <li key={k}>{it.name}{it.qty !== 1 ? ' × ' + it.qty : ''} — {money(it.amount)}</li>; })}</ul>
        <p><b>Total {money(i.total)}</b>{i.receipt_no ? <span className="muted small"> · Receipt {i.receipt_no}</span> : null}</p>
        <div className="row">
          {i.status === 'unpaid' ? <><button className="btn small" disabled={a.busy} onClick={function () { payOnline(i); }}>Pay online</button><button className="btn ghost small" onClick={function () { showQr(i); }}>Show UPI QR</button></> : null}
          <button className="btn ghost small" onClick={function () { openFile('/invoices/' + i.id + '/bill.pdf').catch(function (e) { alert(e.message); }); }}>View / print bill</button>
        </div>
        {qr[i.id] ? <div className="center" style={{ marginTop: 12 }}><img src={qr[i.id]} alt="UPI payment QR code" width="220" height="220" style={{ maxWidth: '100%', height: 'auto' }} /><p className="small muted">Scan with any UPI app. The clinic marks the bill paid when it receives the money.</p></div> : null}
      </div>;
    })}
  </div>;
}

function Documents() {
  const { data, error, loading } = useLoad('/me/prescriptions');
  if (loading) return <Loading />;
  if (error) return <div className="alert bad">{error}</div>;
  return <div className="stack">{!data.length ? <div className="card">Prescriptions and exercise plans from your visits will appear here.</div> : null}
    {data.map(function (d) {
      return <div key={d.id} className="card"><div className="row between"><h3>{label(d.doc_type)}</h3><span className="muted small">{dateText(String(d.created_at).slice(0, 10))} · {d.clinic_name || ''}</span></div>
        <ul>{d.items.map(function (it, k) { return <li key={k}><b>{it.name}</b>{it.detail ? ' — ' + it.detail : ''}</li>; })}</ul>{d.notes ? <p className="small muted">{d.notes}</p> : null}
        <button className="btn ghost small print-hide" onClick={function () { window.print(); }}>Print</button></div>;
    })}</div>;
}

export default function Patient() {
  const s = useAuth(['patient']);
  const [tab, setTab] = useState('visits');
  if (!s) return <Shell><Loading /></Shell>;
  return <Shell><h1>Hello, {s.user.name.split(' ')[0]}</h1>
    <Tabs tabs={[['visits', 'My visits'], ['bills', 'Bills'], ['docs', 'Prescriptions']]} value={tab} onChange={setTab} />
    {tab === 'visits' ? <Appointments /> : tab === 'bills' ? <Bills /> : <Documents />}
  </Shell>;
}
