'use client';

import {useCallback,useEffect,useMemo,useState} from 'react';
import {api,type Campaign,type Project} from '@/lib/api';
import {MediaPreview,PostCarousel,PreviewDialog,type PreviewItem} from './MediaPreview';
import {StatusPill} from './StatusPill';

type Hook={id:string;text:string;framework:string;scores:Record<string,number>;selected:boolean};
type Idea={id:string;title:string;angle:string;scores:Record<string,number>};
type Script={id:string;title:string;full_text:string;sections:Array<{name:string;text:string;purpose:string}>;cta:string;tone:string;version_number:number};
type Storyboard={id:string;duration_seconds:number;scenes:Array<{id:string;scene_number:number;duration_seconds:number;on_screen_text:string;visual_description:string}>};
type Render={id:string;status:string;progress:number;quality:string;artifacts:PreviewItem[]};
type Detail={project:Project;campaign:Campaign;ideas:Idea[];hooks:Hook[];script:Script|null;storyboard:Storyboard|null;renders:Render[];quality_checks:Array<{status:string;score:number}>};
const stages=['DRAFT','STRATEGY','IDEATION','HOOKS','SCRIPT','STORYBOARD','ASSET_PREPARATION','READY_TO_RENDER','RENDERING','REVIEW','APPROVED','EXPORTED','ANALYZED'];

export function ProjectWorkspace({id}:{id:string}) {
  const [data,setData]=useState<Detail|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState('');
  const [toast,setToast]=useState('');
  const [scriptText,setScriptText]=useState('');
  const [preview,setPreview]=useState<PreviewItem|null>(null);
  const load=useCallback(()=>api<Detail>('/projects/'+id).then(detail=>{setData(detail);setScriptText(detail.script?.full_text??'');setError('');}).catch((caught:Error)=>setError(caught.message)),[id]);
  useEffect(()=>{void load();},[load]);
  const activeRender=data?.renders.some(render=>['QUEUED','PREPARING','RENDERING','VALIDATING','RETRYING'].includes(render.status));
  useEffect(()=>{if(!activeRender)return;const timer=window.setInterval(()=>void load(),1200);return()=>window.clearInterval(timer);},[activeRender,load]);
  const currentStage=useMemo(()=>Math.max(0,stages.indexOf(data?.project.state??'DRAFT')),[data]);
  const act=async(name:string,fn:()=>Promise<unknown>)=>{setBusy(name);try{await fn();setToast(name+' complete.');await load();}catch(caught){setToast((caught as Error).message);}finally{setBusy('');}};
  if(!data)return <div className="page">{error?<div className="error-banner">{error}</div>:<div className="skeleton-list"><i/><i/><i/></div>}</div>;
  const project=data.project;
  const transition=async(target:string)=>api('/projects/'+id+'/transition',{method:'POST',body:JSON.stringify({target_state:target,reason:'operator workspace action'})});
  const render=async()=>{
    if(project.format==='educational-carousel'){
      const post=await api<{job:{id:string}}>('/projects/'+id+'/posts/render',{method:'POST',body:JSON.stringify({template_slug:'educational-carousel',slide_count:7})});
      setToast('Seven-slide post '+post.job.id.slice(0,8)+' rendered.');
      return;
    }
    const template=project.format==='screen-demo'?'screen-demo':'ugc-problem-solution';
    const receipt=await api<{id:string}>('/projects/'+id+'/renders',{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({template_slug:template,quality:'PREVIEW',duration_seconds:data.storyboard?.duration_seconds??30})});
    setToast('Render '+receipt.id.slice(0,8)+' queued.');
  };
  const saveScript=async()=>{
    if(!data.script)return;
    await api('/projects/'+id+'/script',{method:'PUT',body:JSON.stringify({sections:data.script.sections,full_text:scriptText,cta:data.script.cta,tone:data.script.tone,change_reason:'workspace autosave'})});
  };
  const completed=data.renders.find(item=>item.status==='COMPLETED'&&item.artifacts.length);
  const video=completed?.artifacts.find(item=>item.content_type.startsWith('video/'));
  const cover=completed?.artifacts.find(item=>item.artifact_type==='THUMBNAIL');
  const slides=completed?.artifacts.filter(item=>item.artifact_type==='POST_SLIDE')??[];

  return <div className="page"><section className="page-intro"><div><p className="eyebrow">{data.campaign.funnel_stage} / {project.platform} / {project.format}</p><h1>{project.name}</h1><p>{data.campaign.hypothesis}</p></div><StatusPill value={project.state}/></section><div className="workspace"><aside className="stage-rail"><h3>PRODUCTION STAGES</h3><div className="stages">{stages.map((stage,index)=><div key={stage} className={'stage '+(index===currentStage?'current':'')}>{stage.replaceAll('_',' ')}</div>)}</div></aside><section className="canvas"><div className="workspace-preview">{video?<><MediaPreview item={video} poster={cover?.preview_url}/><button className="preview-expand" onClick={()=>setPreview(video)}>Open large preview ↗</button></>:slides.length?<PostCarousel items={slides}/>:<div className="preview-phone"><div className="preview-copy"><small>{project.format.toUpperCase()} / LIVE PREVIEW PENDING</small><h2>{data.hooks.find(item=>item.selected)?.text??data.script?.title??'Generate the creative system'}</h2><p>{project.content_declaration.replaceAll('_',' ')}</p></div></div>}</div><div className="timeline">{(data.storyboard?.scenes??[]).map(scene=><span key={scene.id} style={{flex:scene.duration_seconds}} title={scene.visual_description}>{scene.scene_number} · {scene.duration_seconds}s</span>)}</div><div className="detail-block"><small>HOOK LAB / {data.hooks.length} OPTIONS</small><div className="hook-list">{data.hooks.slice(0,4).map(hook=><button className={'hook-item '+(hook.selected?'selected':'')} key={hook.id} onClick={()=>act('Hook selection',()=>api('/projects/'+id+'/hooks/'+hook.id+'/select',{method:'POST'}))}>{hook.text}</button>)}</div></div>{data.script&&<div className="detail-block"><small>SCRIPT STUDIO / VERSION {data.script.version_number}</small><textarea className="editor" value={scriptText} onChange={event=>setScriptText(event.target.value)} onBlur={()=>act('Script save',saveScript)}/></div>}</section><aside className="inspector"><h3>CONTEXTUAL CONTROLS</h3>{!data.script&&<button className="button primary" disabled={!!busy} onClick={()=>act('Generation',()=>api('/projects/'+id+'/generate',{method:'POST'}))}>Generate strategy → storyboard</button>}{data.script&&project.state==='STORYBOARD'&&<button className="button primary" onClick={()=>act('Asset preparation',()=>transition('ASSET_PREPARATION'))}>Prepare assets</button>}{project.state==='ASSET_PREPARATION'&&<button className="button primary" onClick={()=>act('Ready to render',()=>transition('READY_TO_RENDER'))}>Mark ready to render</button>}{['READY_TO_RENDER','FAILED','REVIEW','APPROVED'].includes(project.state)&&<button className="button primary" onClick={()=>act('Render',render)}>{project.format==='educational-carousel'?'Render 7-slide carousel':'Render preview'}</button>}{project.state==='REVIEW'&&<button className="button acid" onClick={()=>act('Approval',()=>api('/projects/'+id+'/approve',{method:'POST'}))}>Run compliance + approve</button>}{project.state==='APPROVED'&&<button className="button acid" onClick={()=>act('Export',()=>api('/projects/'+id+'/exports',{method:'POST'}))}>Build publishing ZIP</button>}<a className="button" href={'/automations?project='+project.id}>Improve in Automation Studio ↗</a><div className="detail-block"><small>CAMPAIGN INVARIANT</small><p><b>Audience:</b> linked<br/><b>Pain:</b> {data.campaign.pain_or_desire}<br/><b>Stage:</b> {data.campaign.funnel_stage}<br/><b>CTA:</b> {data.campaign.cta}<br/><b>Hypothesis:</b> measurable</p></div><div className="detail-block"><small>RENDER HISTORY</small>{data.renders.map(item=><button className="render-history-row" key={item.id} disabled={!item.artifacts.length} onClick={()=>setPreview(item.artifacts.find(artifact=>artifact.content_type.startsWith('video/'))??item.artifacts[0])}><StatusPill value={item.status}/><span>{item.quality} · {Math.round(item.progress*100)}%</span>{item.artifacts.length>0&&<b>VIEW ↗</b>}</button>)}{!data.renders.length&&<p>No render jobs yet.</p>}</div></aside></div>{preview&&<PreviewDialog item={preview} onClose={()=>setPreview(null)}/>} {toast&&<div className="toast">{toast}</div>}</div>;
}
