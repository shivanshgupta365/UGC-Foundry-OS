'use client';

import Link from 'next/link';
import {usePathname} from 'next/navigation';
import type {ReactNode} from 'react';

const nav = [
  ['/', 'Command centre', '⌁'],
  ['/campaigns', 'Campaigns', '◎'],
  ['/projects', 'Content projects', '▤'],
  ['/hooks', 'Hook lab', '↯'],
  ['/scripts', 'Script studio', '¶'],
  ['/storyboards', 'Storyboards', '▦'],
  ['/assets', 'Asset library', '◫'],
  ['/renders', 'Render queue', '▶'],
  ['/automations', 'Automation studio', '⌘'],
  ['/product-intake', 'Product URL intake', '↗'],
  ['/calendar', 'Content calendar', '▦'],
  ['/social-accounts', 'Social accounts', '◉'],
  ['/publications', 'Publishing', '⇧'],
  ['/analytics', 'Learning loop', '∿'],
  ['/settings', 'System & models', '⚙'],
];

export function AppShell({children}: {children: ReactNode}) {
  const pathname = usePathname();
  return <div className="shell">
    <aside className="sidebar">
      <Link href="/" className="brand-mark"><span className="brand-glyph">F</span><span><b>UGC FOUNDRY</b><small>OPERATING SYSTEM</small></span></Link>
      <nav>{nav.map(([href, label, icon]) => <Link key={href} href={href} className={pathname === href || (href !== '/' && pathname.startsWith(href)) ? 'active' : ''}><i>{icon}</i><span>{label}</span></Link>)}</nav>
      <div className="local-stamp"><span className="live-dot"/><div><b>LOCAL-FIRST</b><small>Private operator workspace</small></div></div>
    </aside>
    <main className="main"><header className="topbar"><div className="crumb">FOUNDRY / <strong>{pathname === '/' ? 'COMMAND CENTRE' : pathname.split('/')[1].replaceAll('-', ' ').toUpperCase()}</strong></div><div className="top-actions"><span className="mode-chip">LOCAL MODE</span><span className="operator">FO</span></div></header>{children}</main>
  </div>;
}
