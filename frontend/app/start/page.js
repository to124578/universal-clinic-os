import Shell from '@/components/Shell';
function Tile({ icon, title, text, href, cta, amber }) {
  return <a href={href} className="card lift" style={{ textDecoration: 'none', color: 'inherit', borderTop: '5px solid ' + (amber ? 'var(--amber)' : 'var(--brand)'), display: 'flex', flexDirection: 'column' }}>
    <div style={{ fontSize: 32 }} aria-hidden="true">{icon}</div><h2>{title}</h2><p className="muted" style={{ flex: 1 }}>{text}</p><span className={'btn small' + (amber ? ' amber' : '')} style={{ alignSelf: 'flex-start' }}>{cta}</span>
  </a>;
}
export default function Start() {
  return <Shell><div className="sec"><h1 className="center">Create an account</h1><p className="lead center" style={{ margin: '0 auto 24px' }}>Choose who you are. Each path has its own short form.</p>
    <div className="grid three">
      <Tile icon="🧑" title="I am a patient" text="Book tokens, see your queue position, pay bills and keep prescriptions in one place." href="/register" cta="Patient registration" />
      <Tile icon="🏥" title="I run a clinic" text="Set up your clinic, doctors, fees and queue. A reviewer checks it before it goes public." href="/register-clinic" cta="Register a clinic" amber />
      <Tile icon="🩺" title="I work at a clinic" text="Doctors and reception staff are added by the clinic owner from the owner dashboard. Ask your owner to add you, then sign in." href="/login" cta="Sign in" />
    </div>
    <p className="center small" style={{ marginTop: 24 }}>Already registered? <a href="/login">Sign in</a></p></div></Shell>;
}
