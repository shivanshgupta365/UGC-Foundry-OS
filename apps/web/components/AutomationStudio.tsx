'use client';

import Link from 'next/link';
import {useCallback, useEffect, useMemo, useState} from 'react';
import {api, type Project} from '@/lib/api';
import {MediaPreview, PostCarousel, type PreviewItem} from './MediaPreview';
import {StatusPill} from './StatusPill';

type PipelineStage = {key:string;label:string;status:string;detail:string;quality_score:number|null;output:Record<string,unknown>};
type PipelineRun = {id:string;project_id:string;project_name:string;run_type:string;status:string;current_stage?:string;progress:number;operator_input:string;use_codex:boolean;quality_target:string;render_quality:string;improvement_stages:string[];stages:PipelineStage[];outputs:Record<string,unknown>;error?:string;created_at:string};
type StudioPayload = {codex:Record<string,unknown>;projects:Project[];runs:PipelineRun[];workflow:{publish_enabled:boolean;codex_role:string}};
const qualityStages = ['STRATEGY','HOOK','SCRIPT','STORYBOARD','MEDIA','RENDER','METADATA'];

function outputPreviews(run: PipelineRun | null): PreviewItem[] {
  if (!run || !Array.isArray(run.outputs.previews)) return [];
  return run.outputs.previews as PreviewItem[];
}

export function AutomationStudio() {
  const [studio,setStudio] = useState<StudioPayload|null>(null);
  const [selectedProject,setSelectedProject] = useState('');
  const [selectedRunId,setSelectedRunId] = useState('');
  const [runType,setRunType] = useState<'FULL_PIPELINE'|'IMPROVE_STAGE'>('FULL_PIPELINE');
  const [operatorInput,setOperatorInput] = useState('Build the strongest credible, creator-native version of this campaign from strategy through approved publishing package.');
  const [stages,setStages] = useState(qualityStages);
  const [renderQuality,setRenderQuality] = useState<'PREVIEW'|'FINAL'>('PREVIEW');
  const [qualityTarget,setQualityTarget] = useState<'DRAFT'|'POLISHED'|'CAMPAIGN_READY'>('POLISHED');
  const [busy,setBusy] = useState('');
  const [error,setError] = useState('');
  const [detached,setDetached] = useState(false);

  const load = useCallback(async()=>{
    try {
      const payload = await api<StudioPayload>('/automation-studio');
      setStudio(payload);
      setSelectedProject(current=>current || payload.projects[0]?.id || '');
      setSelectedRunId(current=>current || payload.runs[0]?.id || '');
      setError('');
    } catch (caught) {
      setError((caught as Error).message);
    }
  },[]);
  useEffect(()=>{const query=new URLSearchParams(window.location.search);setDetached(query.get('detached')==='1');const project=query.get('project');if(project)setSelectedProject(project);void load();},[load]);
  const selectedRun = useMemo(()=>studio?.runs.find(run=>run.id===selectedRunId)??studio?.runs[0]??null,[studio,selectedRunId]);
  useEffect(()=>{
    if(!selectedRun || !['QUEUED','RUNNING'].includes(selectedRun.status)) return;
    const timer=window.setInterval(()=>void load(),1200);
    return ()=>window.clearInterval(timer);
  },[selectedRun,load]);

  const start = async()=>{
    if(!selectedProject)return;
    setBusy('start');
    try {
      const created=await api<{id:string}>('/automation-studio/runs',{method:'POST',body:JSON.stringify({project_id:selectedProject,run_type:runType,operator_input:operatorInput,use_codex:true,quality_target:qualityTarget,render_quality:renderQuality,improvement_stages:stages})});
      setSelectedRunId(created.id);
      await load();
    } catch(caught) {
      setError((caught as Error).message);
    } finally {setBusy('');}
  };
  const act = async(action:'cancel'|'retry')=>{
    if(!selectedRun)return;
    setBusy(action);
    try {
      const result=await api<{id?:string}>('/automation-studio/runs/'+selectedRun.id+'/'+action,{method:'POST'});
      if(result.id)setSelectedRunId(result.id);
      await load();
    } catch(caught) {setError((caught as Error).message);} finally {setBusy('');}
  };
  const toggleStage=(stage:string)=>setStages(current=>current.includes(stage)?current.filter(item=>item!==stage):[...current,stage]);
  const previews=outputPreviews(selectedRun);
  const video=previews.find(item=>item.content_type.startsWith('video/'));
  const images=previews.filter(item=>item.content_type.startsWith('image/')&&item.artifact_type!=='THUMBNAIL');
  const cover=previews.find(item=>item.artifact_type==='THUMBNAIL');
  const codexReady=Boolean(studio?.codex.automation_ready);

  return <div className="page automation-page">
    <section className="automation-hero"><div><p className="eyebrow">CODEX AUTOMATION STUDIO</p><h1>Input → quality gates → output.</h1><p>Codex works inside a deterministic production pipeline. It is not a chat window: every stage receives structured context, returns schema-validated decisions, applies auditable improvements, and hands off to the next stage.</p></div><div className="automation-hero-actions"><StatusPill value={codexReady?'AUTOMATION READY':'AUTH REQUIRED'}/>{!detached&&<button className="button" onClick={()=>window.open('/automations?detached=1','ugc-foundry-automation','popup,width=1500,height=980')}>Open separate window ↗</button>}</div></section>
    {error&&<div className="error-banner">{error}</div>}
    <div className="automation-layout">
      <aside className="automation-builder panel">
        <div className="panel-title"><div><small>01 / PIPELINE INPUT</small><h2>Configure run</h2></div></div>
        <div className="automation-form">
          <div className="field"><label>CONTENT PROJECT</label><select value={selectedProject} onChange={event=>setSelectedProject(event.target.value)}>{studio?.projects.map(project=><option key={project.id} value={project.id}>{project.name} · {project.format}</option>)}</select></div>
          <div className="segmented"><button className={runType==='FULL_PIPELINE'?'active':''} onClick={()=>setRunType('FULL_PIPELINE')}>Full pipeline</button><button className={runType==='IMPROVE_STAGE'?'active':''} onClick={()=>setRunType('IMPROVE_STAGE')}>Improve stages</button></div>
          <div className="field"><label>OPERATOR BRIEF</label><textarea value={operatorInput} onChange={event=>setOperatorInput(event.target.value)}/></div>
          <div className="form-grid"><div className="field"><label>QUALITY TARGET</label><select value={qualityTarget} onChange={event=>setQualityTarget(event.target.value as typeof qualityTarget)}><option>POLISHED</option><option>CAMPAIGN_READY</option><option>DRAFT</option></select></div><div className="field"><label>RENDER</label><select value={renderQuality} onChange={event=>setRenderQuality(event.target.value as typeof renderQuality)}><option>PREVIEW</option><option>FINAL</option></select></div></div>
          <div className="field"><label>CODEX QUALITY GATES</label><div className="stage-toggle-grid">{qualityStages.map(stage=><button type="button" key={stage} className={stages.includes(stage)?'active':''} onClick={()=>toggleStage(stage)}><span>{stages.includes(stage)?'✓':'+'}</span>{stage}</button>)}</div></div>
          <button className="button acid pipeline-start" disabled={!selectedProject||!codexReady||busy==='start'||stages.length===0} onClick={start}>{runType==='FULL_PIPELINE'?'Run total workflow':'Run quality improvement'} →</button>
          {!codexReady&&<div className="auth-callout"><b>Codex CLI authorization required</b><span>{String(studio?.codex.detail??'Run codex login once, then reopen this studio.')}</span></div>}
        </div>
      </aside>
      <main className="automation-run">
        <section className="panel run-monitor"><div className="panel-title"><div><small>02 / LIVE ORCHESTRATION</small><h2>{selectedRun?.project_name??'No pipeline selected'}</h2></div>{selectedRun&&<StatusPill value={selectedRun.status}/>}</div>
          {selectedRun?<><div className="run-progress"><span style={{width:String(Math.round(selectedRun.progress*100))+'%'}}/><b>{Math.round(selectedRun.progress*100)}%</b></div><div className="pipeline-stage-list">{selectedRun.stages.map((stage,index)=><article className={'pipeline-stage '+stage.status.toLowerCase()} key={stage.key}><span className="stage-index">{String(index+1).padStart(2,'0')}</span><div><b>{stage.label}</b><small>{stage.detail}</small></div>{stage.quality_score!==null&&<em>{Math.round(stage.quality_score)} Q</em>}<StatusPill value={stage.status}/></article>)}</div>{selectedRun.error&&<div className="pipeline-error">{selectedRun.error}</div>}<div className="run-actions">{['QUEUED','RUNNING'].includes(selectedRun.status)&&<button className="button" disabled={!!busy} onClick={()=>act('cancel')}>Cancel run</button>}{['FAILED','CANCELLED'].includes(selectedRun.status)&&<button className="button primary" disabled={!!busy} onClick={()=>act('retry')}>Retry from input</button>}{Boolean(selectedRun.outputs.project_url)&&<Link className="button" href={String(selectedRun.outputs.project_url)}>Open project →</Link>}</div></>:<div className="empty">Configure a project and start a persisted automation run.</div>}
        </section>
        <section className="panel automation-output"><div className="panel-title"><div><small>03 / OUTPUT PROOF</small><h2>Preview and package</h2></div></div><div className="automation-output-body">{video?<MediaPreview item={video} poster={cover?.preview_url}/>:images.length?<PostCarousel items={images}/>:<div className="output-placeholder"><span>▶</span><b>Rendered media appears here</b><p>The output panel updates when the render stage completes.</p></div>}{Boolean(selectedRun?.outputs.download_url)&&<a className="button acid" href={String(selectedRun?.outputs.download_url)}>Download publishing ZIP ↓</a>}</div></section>
      </main>
      <aside className="run-history panel"><div className="panel-title"><div><small>RUN LEDGER</small><h2>Automation history</h2></div></div><div>{studio?.runs.map(run=><button key={run.id} className={run.id===selectedRun?.id?'active':''} onClick={()=>setSelectedRunId(run.id)}><span><b>{run.project_name}</b><small>{run.run_type.replaceAll('_',' ')} · {new Date(run.created_at).toLocaleString()}</small></span><StatusPill value={run.status}/></button>)}</div></aside>
    </div>
  </div>;
}
