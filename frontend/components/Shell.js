'use client';
import { useEffect, useState } from 'react';
import { getSession, setSession, ROLE_HOME } from '@/lib/api';

export default function Shell({ children, wide }) {
  const [s, setS] = useState(null);
  useEffect(function () { setS(getSession()); }, []);
  function out() { setSession(null); window.location.href = '/'; }
  return (
    <>
      <header className="topbar print-hide"><div className="inner">
        <a className="brand" href="/"><b>+</b>Clinic OS</a>
        <nav className="nav" aria-label="Main">
          {s ? <>
            <a className="btn ghost small" href={ROLE_HOME[s.user.role] || '/'}>{s.user.name.split(' ')[0]} · {s.user.role}</a>
            <button className="btn small" onClick={out}>Sign out</button>
          </> : <>
            <a className="btn ghost small" href="/login">Sign in</a>
            <a className="btn small" href="/register">Create account</a>
          </>}
        </nav>
      </div></header>
      <main className="container" style={wide ? { maxWidth: 1280 } : null}>{children}</main>
    </>
  );
}
