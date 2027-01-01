import Shell from '@/components/Shell';
export const metadata = { title: 'Page not found', robots: { index: false } };
export default function NotFound() {
  return <Shell><div className="card center reveal" style={{ maxWidth: 520, margin: '32px auto' }}>
    <div className="token">404</div><h1>We could not find that page</h1>
    <p className="muted">The link may be old or mistyped. Here is where to go next.</p>
    <div className="row" style={{ justifyContent: 'center' }}><a className="btn" href="/">Find a clinic</a><a className="btn ghost" href="/contact">Contact us</a></div>
  </div></Shell>;
}
