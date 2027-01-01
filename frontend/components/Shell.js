'use client';
import { useEffect, useState } from 'react';
import { getSession, setSession, ROLE_HOME } from '@/lib/api';

const LINKS = [['/', 'Find a clinic'], ['/for-clinics', 'For clinics'], ['/pricing', 'Pricing'], ['/faq', 'FAQ'], ['/contact', 'Contact']];

export function Footer() {
  return (
    <footer className="footer print-hide"><div className="cols">
      <div><h3>Universal Clinic OS</h3><p className="small">Tokens, arrival windows and live queues for clinics and their patients. A pilot service: always call the clinic if you are unsure.</p></div>
      <div><h3>Product</h3><ul><li><a href="/">Find a clinic</a></li><li><a href="/for-clinics">For clinics</a></li><li><a href="/pricing">Pricing</a></li></ul></div>
      <div><h3>Help</h3><ul><li><a href="/faq">FAQ</a></li><li><a href="/contact">Contact</a></li><li><a href="/forgot">Forgot password</a></li></ul></div>
      <div><h3>Legal</h3><ul><li><a href="/privacy">Privacy policy</a></li><li><a href="/terms">Terms of use</a></li></ul></div>
    </div><div className="legal">&copy; {new Date().getFullYear()} Universal Clinic OS. Not a substitute for medical advice. In an emergency call your local emergency number.</div></footer>
  );
}

export default function Shell({ children, wide }) {
  const [s, setS] = useState(null);
  const [open, setOpen] = useState(false);
  const [path, setPath] = useState('');
  useEffect(function () { setS(getSession()); setPath(window.location.pathname); }, []);
  function out() { setSession(null); window.location.href = '/'; }
  const actions = s ? <>
    <a className="btn ghost small" href={ROLE_HOME[s.user.role] || '/'}>{s.user.name.split(' ')[0]} · {s.user.role}</a>
    <button className="btn small" onClick={out}>Sign out</button>
  </> : <>
    <a className="btn ghost small" href="/login">Sign in</a>
    <a className="btn ghost small" href="/start">Register</a>
    <a className="btn small amber" href="/#clinics">Book my token</a>
  </>;
  return (
    <>
      <header className="topbar print-hide"><div className="inner">
        <a className="brand" href="/"><b>+</b>Universal Clinic OS</a>
        <nav className="navlinks" aria-label="Main">{LINKS.map(function (l) { return <a key={l[0]} href={l[0]} aria-current={path === l[0] ? 'page' : undefined}>{l[1]}</a>; })}</nav>
        <div className="navactions nav">{actions}</div>
        <button className="burger" aria-label={open ? 'Close menu' : 'Open menu'} aria-expanded={open} onClick={function () { setOpen(!open); }}>
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true" style={{ transform: open ? 'rotate(90deg)' : 'none' }}>
            {open ? <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" /> : <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />}
          </svg>
        </button>
        <div className={'drawer' + (open ? ' open' : '')}><div>
          {LINKS.map(function (l) { return <a key={l[0]} href={l[0]}>{l[1]}</a>; })}
          <div className="row" style={{ padding: '12px 0' }}>{actions}</div>
        </div></div>
      </div></header>
      <main className="container" style={wide ? { maxWidth: 1280 } : null}>{children}</main>
      <Footer />
    </>
  );
}
