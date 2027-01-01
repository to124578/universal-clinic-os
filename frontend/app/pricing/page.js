import Shell from '@/components/Shell';
export const metadata = { title: 'Pricing', description: 'Universal Clinic OS is free during the pilot for patients and clinics.' };
export default function Pricing() {
  return <Shell><div className="sec"><h1 className="center">Simple pricing</h1><p className="lead center" style={{ margin: '0 auto 24px' }}>Free while we run the pilot. We will tell you well in advance before anything changes.</p>
    <div className="grid two">
      <div className="card"><h2>Patients</h2><div className="token">Free</div><ul><li>Book at any verified clinic</li><li>Live queue position</li><li>Bills and prescriptions in one place</li></ul><a className="btn block" href="/register">Create patient account</a></div>
      <div className="card" style={{ borderColor: 'var(--amber)', borderWidth: 2 }}><span className="pill">Pilot</span><h2>Clinics</h2><div className="token">Free during pilot</div><ul><li>Tokens, queue and arrival windows</li><li>Billing, UPI QR and receipts</li><li>Doctors, timings and waiting-room board</li></ul><a className="btn amber block" href="/register-clinic">Register my clinic</a></div>
    </div>
    <p className="small muted center" style={{ marginTop: 16 }}>Online card payments are not part of the pilot. Patients pay by UPI QR, cash or card at the desk.</p></div></Shell>;
}
