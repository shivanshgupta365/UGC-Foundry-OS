'use client';

import Link from 'next/link';
import {useEffect, useState} from 'react';
import {api, type Project} from '@/lib/api';
import {StatusPill} from '@/components/StatusPill';

type Dashboard = {metrics: Record<string, number>; daily_spend: number; recent_projects: Project[]; recommendations: Array<{id: string; title: string; explanation: string}>; failed_renders: Array<{id: string; error_message?: string}>; suggested_actions: string[]};

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {api<Dashboard>('/dashboard').then(setData).catch((e: Error) => setError(e.message));}, []);
  return <div className="page dashboard">
    <section className="page-intro"><div><p className="eyebrow">THE CONTENT OPERATING FLOOR</p><h1>Make strategy executable.</h1><p>Move one measurable idea through script, storyboard, media, render, review and learning—without losing the evidence chain.</p></div><Link href="/campaigns?new=1" className="button primary">+ Start campaign</Link></section>
    {error && <div className="error-banner">API unavailable: {error}. Start it with <code>make api</code>.</div>}
    <section className="metric-grid">
      {[['ACTIVE PROJECTS', data?.metrics.projects ?? '—'], ['READY TO REVIEW', data?.metrics.pending_approvals ?? '—'], ['RENDER QUEUE', data?.metrics.active_renders ?? '—'], ['LOCAL / CLOUD SPEND', `$${(data?.daily_spend ?? 0).toFixed(2)}`]].map(([label, value], index) => <article className="metric" key={label}><span>0{index + 1}</span><strong>{value}</strong><small>{label}</small></article>)}
    </section>
    <div className="dashboard-grid">
      <section className="panel project-table"><div className="panel-title"><div><small>PRODUCTION</small><h2>Live content projects</h2></div><Link href="/projects">View all →</Link></div>
        <div className="table-head"><span>PROJECT</span><span>FORMAT</span><span>PLATFORM</span><span>STATE</span></div>
        {(data?.recent_projects ?? []).map(project => <Link href={`/projects/${project.id}`} className="table-row" key={project.id}><span><b>{project.name}</b><small>{project.id.slice(0, 8)}</small></span><span>{project.format}</span><span>{project.platform}</span><StatusPill value={project.state}/></Link>)}
        {!data && <div className="skeleton-list"><i/><i/><i/></div>}
      </section>
      <aside className="right-stack">
        <section className="panel next-actions"><div className="panel-title"><div><small>OPERATOR QUEUE</small><h2>Next best actions</h2></div></div>{(data?.suggested_actions ?? ['Loading action queue…']).map((action, index) => <Link href={index === 0 ? '/campaigns?new=1' : '/projects'} key={action}><b>0{index + 1}</b><span>{action}</span><i>↗</i></Link>)}</section>
        <section className="signal-card"><small>FOUNDRY SIGNAL</small><h3>Local generation stack</h3><p>Free open models are the default. Codex Power Mode is optional and operator-triggered.</p><Link href="/settings">Inspect system →</Link></section>
      </aside>
    </div>
  </div>;
}
