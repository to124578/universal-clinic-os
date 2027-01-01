import Shell from '@/components/Shell';
export const metadata = { title: 'For clinics', description: 'Run tokens, queues, arrival windows, billing and UPI payments for your clinic from any phone or computer.' };
const F = [['Token and queue', 'Patients book a slot and get a token. You see the live queue and call the next patient in one tap.'], ['Arrival windows', 'Each patient gets an estimated time and a window, so your waiting room stays calm.'], ['Billing and UPI', 'Make bills in seconds, show a UPI QR, record cash or card, and print a receipt.'], ['Doctors and timings', 'Add doctors, weekly timings and visit types. A reviewer verifies your clinic before it goes public.'], ['Waiting-room board', 'Show tokens only, never names, on any TV or tablet browser.'], ['Works on any device', 'Phone, tablet or desktop. No app to install.']];
export default function ForClinics() {
  return <Shell><div className="hero reveal"><span className="pill">For clinics</span><h1>Run your whole front desk from one screen</h1><p className="lead">Free during the pilot. Set up in minutes, then send your clinic for verification.</p>
    <div className="row"><a className="btn amber" href="/register-clinic">Register my clinic</a><a className="btn ghost" href="/pricing">See pricing</a></div></div>
    <div className="grid three sec">{F.map(function (f) { return <div key={f[0]} className="card lift"><h3>{f[0]}</h3><p className="muted small">{f[1]}</p></div>; })}</div>
    <div className="card soft"><h2>How onboarding works</h2><ol><li>Create the owner account and clinic.</li><li>Add doctors, timings and fees.</li><li>Send for verification. Until then you work in a practice mode and no real patient is messaged.</li><li>Once verified, patients can find and book you.</li></ol></div></Shell>;
}
