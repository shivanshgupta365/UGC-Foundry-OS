'use client';

import Link from 'next/link';
import {useCallback, useEffect, useRef, useState} from 'react';
import {api, type Campaign, type Project} from '@/lib/api';
import {MediaPreview, PostCarousel, PreviewDialog, type PreviewItem} from './MediaPreview';
import {QuickCreate} from './QuickCreate';
import {StatusPill} from './StatusPill';

type Collection<T> = {items: T[]; total: number};
type AssetItem = PreviewItem & {asset_type:string;source:string;license:string;file_hash:string;provider?:string};
type RenderItem = {id:string;project_id:string;quality:string;progress:number;status:string;artifacts:PreviewItem[];error_message?:string};
const endpoints: Record<string,string> = {campaigns:'/campaigns',projects:'/projects',assets:'/assets',renders:'/renders',analytics:'/analytics',hooks:'/projects',scripts:'/projects',storyboards:'/projects'};
const titles: Record<string, [string,string,string]> = {
  campaigns:['CAMPAIGN INTELLIGENCE','Turn an audience tension into a measurable content system.','Every campaign binds brand, audience, pain, funnel stage, offer, CTA and hypothesis before generation starts.'],
  projects:['PRODUCTION FLOOR','One content object. Every decision attached.','Open a project to compare hooks, edit the script, direct scenes, render, review and package the final asset.'],
  hooks:['HOOK LAB','Compare the opening—not just the wording.','Score clarity, specificity, curiosity, credibility and platform fit before committing production effort.'],
  scripts:['SCRIPT STUDIO','Write for the edit.','Versioned scripts preserve the strategic spine while making every beat editable and compliance-aware.'],
  storyboards:['VISUAL DIRECTION','Make every second intentional.','Scene timing, narration, on-screen copy, camera behavior, transitions and evidence stay connected.'],
  assets:['MEDIA LIBRARY','Preview every asset before it enters production.','Uploaded and locally generated photos, videos, audio and documents are visible here with their license and provenance.'],
  renders:['RENDER OPERATIONS','Watch the actual output—not a status row.','Play rendered videos, inspect covers, swipe every post slide and download validated artifacts.'],
  analytics:['LEARNING LOOP','Turn publishing data into the next decision.','Record platform performance, derive rates, explain the recommendation and generate variations from evidence.'],
  settings:['SYSTEM CONTROL','Local models here. Automation in its own studio.','Inspect the free local model stack and open Codex Automation Studio for structured input-to-output orchestration.'],
};

function Intro({section, action}: {section:string;action?:React.ReactNode}) {
  const [eyebrow,title,copy]=titles[section]??['FOUNDRY','Workspace',''];
  return <section className="page-intro"><div><p className="eyebrow">{eyebrow}</p><h1>{title}</h1><p>{copy}</p></div>{action}</section>;
}

function RenderCard({item,onPreview}: {item:RenderItem;onPreview:(item:PreviewItem)=>void}) {
  const video=item.artifacts.find(artifact=>artifact.content_type.startsWith('video/'));
  const cover=item.artifacts.find(artifact=>artifact.artifact_type==='THUMBNAIL');
  const slides=item.artifacts.filter(artifact=>artifact.artifact_type==='POST_SLIDE');
  return <article className="render-card panel"><div className="render-card-preview">{video?<MediaPreview item={video} poster={cover?.preview_url}/>:slides.length?<PostCarousel items={slides}/>:cover?<button className="preview-trigger" onClick={()=>onPreview(cover)}><MediaPreview item={cover} compact/></button>:<div className="output-placeholder"><span>▶</span><b>{item.status==='COMPLETED'?'Artifact unavailable':'Waiting for render'}</b></div>}</div><footer><div><small>{item.quality} / {item.id.slice(0,8)}</small><b>{Math.round(item.progress*100)}% complete</b></div><StatusPill value={item.status}/></footer>{item.error_message&&<p className="render-error">{item.error_message}</p>}</article>;
}

export function SectionClient({section,openNew=false}:{section:string;openNew?:boolean}) {
  const [showNew,setShowNew]=useState(openNew);
  const [items,setItems]=useState<Array<Record<string,unknown>>>([]);
  const [error,setError]=useState('');
  const [loading,setLoading]=useState(true);
  const [models,setModels]=useState<Record<string,{model:string;installed:boolean;endpoint?:string}>>({});
  const [codex,setCodex]=useState<Record<string,unknown>>({});
  const [toast,setToast]=useState('');
  const [imagePrompt,setImagePrompt]=useState('Editorial product workspace, warm practical light, credible creator-native composition, no text');
  const [videoPrompt,setVideoPrompt]=useState('A creator at a practical home desk demonstrates a faster AI workflow. The camera pushes in slowly while the interface glows naturally, realistic motion, vertical social video composition.');
  const [selectedFile,setSelectedFile]=useState<File|null>(null);
  const [preview,setPreview]=useState<PreviewItem|null>(null);
  const videoPoll=useRef<number|null>(null);

  const load=useCallback(()=>{
    setLoading(true);
    if(section==='settings'){
      Promise.all([api<Record<string,{model:string;installed:boolean;endpoint?:string}>>('/local-models'),api<Record<string,unknown>>('/codex/status')])
        .then(([modelStatus,codexStatus])=>{setModels(modelStatus);setCodex(codexStatus);setError('');})
        .catch((caught:Error)=>setError(caught.message))
        .finally(()=>setLoading(false));
      return;
    }
    const path=endpoints[section];
    if(!path){setLoading(false);return;}
    api<Collection<Record<string,unknown>>>(path)
      .then(data=>{setItems(data.items??[]);setError('');})
      .catch((caught:Error)=>setError(caught.message))
      .finally(()=>setLoading(false));
  },[section]);
  useEffect(()=>{load();return()=>{if(videoPoll.current)window.clearInterval(videoPoll.current);};},[load]);
  const hasActiveRender=section==='renders'&&items.some(item=>['QUEUED','PREPARING','RENDERING','VALIDATING','RETRYING'].includes(String(item.status)));
  useEffect(()=>{if(!hasActiveRender)return;const timer=window.setInterval(load,1200);return()=>window.clearInterval(timer);},[hasActiveRender,load]);

  const generate=async(id:string)=>{
    setToast('Generating complete strategy bundle…');
    try{await api('/projects/'+id+'/generate',{method:'POST'});setToast('Ideas, hooks, script and storyboard generated.');load();}catch(caught){setToast((caught as Error).message);}
  };
  const uploadAsset=async()=>{
    if(!selectedFile)return;
    setToast('Hashing and uploading licensed asset…');
    const form=new FormData();form.append('file',selectedFile);
    try{const response=await fetch('/api/assets',{method:'POST',body:form});if(!response.ok)throw new Error(await response.text());setSelectedFile(null);setToast('Asset stored and ready to preview.');load();}catch(caught){setToast((caught as Error).message);}
  };
  const generateLocalImage=async()=>{
    setToast('Generating with local SDXL Turbo…');
    try{await api('/local-models/image',{method:'POST',body:JSON.stringify({prompt:imagePrompt,width:768,height:1024,seed:42})});setToast('Local image generated. Click it to inspect full size.');load();}catch(caught){setToast((caught as Error).message);}
  };
  const generateLocalVideo=async()=>{
    setToast('Queuing free local LTX-Video generation…');
    try{
      const created=await api<{id:string;prompt_id:string}>('/local-models/video',{method:'POST',body:JSON.stringify({prompt:videoPrompt,width:512,height:320,frames:49,fps:24,seed:42})});
      if(videoPoll.current)window.clearInterval(videoPoll.current);
      let attempts=0;
      videoPoll.current=window.setInterval(async()=>{
        attempts++;
        try{
          const status=await api<{job:{status:string;error?:string};asset:AssetItem|null}>('/local-models/video-jobs/'+created.id);
          setToast('LTX '+status.job.status.toLowerCase()+' · '+created.prompt_id.slice(0,8));
          if(status.job.status==='COMPLETED'&&status.asset){
            if(videoPoll.current)window.clearInterval(videoPoll.current);
            setToast('Local LTX video imported. It is ready to play below.');
            load();
          } else if(status.job.status==='FAILED'||attempts>900){
            if(videoPoll.current)window.clearInterval(videoPoll.current);
            setToast(status.job.error??'Local video generation did not finish.');
          }
        }catch(caught){if(videoPoll.current)window.clearInterval(videoPoll.current);setToast((caught as Error).message);}
      },2000);
    }catch(caught){setToast((caught as Error).message);}
  };

  if(section==='settings') return <div className="page"><Intro section={section}/>{error&&<div className="error-banner">{error}</div>}<div className="models-grid"><section className="panel"><div className="panel-title"><div><small>FREE / OPEN / LOCAL</small><h2>Generation stack</h2></div><StatusPill value="LOCAL ONLY"/></div><div className="model-list">{Object.entries(models).map(([key,value])=><div className="model-row" key={key}><div><b>{key.replaceAll('_',' ').toUpperCase()}</b><small>{value.model}{value.endpoint?' · '+value.endpoint:''}</small></div><span className={'readiness '+(value.installed?'on':'')} title={value.installed?'Installed':'Download pending'}/></div>)}</div></section><section className="panel codex-card"><div className="panel-title"><div><small>DEVELOPMENT TOOLING</small><h2>Codex CLI</h2></div><StatusPill value={codex.automation_ready?'AVAILABLE':'DISABLED'}/></div><div className="codex-runtime-copy"><p>{String(codex.detail??'Codex is optional development tooling.')}</p><p>Codex is not a production dependency. Desktop automation uses Qwen, SDXL, LTX-Video, Piper and faster-whisper on this device.</p><Link className="button acid" href="/automations">Open Automation Studio →</Link></div></section></div><section className="panel provider-table"><div className="panel-title"><div><small>PRODUCTION BOUNDARY</small><h2>Local runtime truth table</h2></div></div><div className="table-head"><span>RUNTIME</span><span>LOCALITY</span><span>COST</span><span>USE</span></div>{[['Qwen + llama.cpp','Device','Free','Planning and scripts'],['SDXL + LTX-Video','Device','Free','Scene media'],['Piper + faster-whisper','Device','Free','Voice and captions'],['FFmpeg + Remotion','Device','Free','Mix and rendering']].map(row=><div className="table-row" key={row[0]}>{row.map(value=><span key={value}>{value}</span>)}</div>)}</section></div>;

  const action=section==='campaigns'?<button className="button primary" onClick={()=>setShowNew(true)}>+ New campaign</button>:undefined;
  return <div className="page"><Intro section={section} action={action}/>{error&&<div className="error-banner">{error}</div>}{loading&&<div className="skeleton-list"><i/><i/><i/></div>}
    {section==='campaigns'&&<div className="cards">{items.map(raw=>{const item=raw as unknown as Campaign;return <article className="card" key={item.id}><span className="card-kicker">{item.funnel_stage} / {item.goal}</span><h3>{item.name}</h3><p>{item.pain_or_desire}</p><footer><StatusPill value={item.status}/><span>{item.platforms.join(' · ')}</span></footer></article>;})}</div>}
    {['projects','hooks','scripts','storyboards'].includes(section)&&<div className="cards">{items.map(raw=>{const item=raw as unknown as Project;return <article className="card" key={item.id}><span className="card-kicker">{item.platform} / {item.format}</span><h3>{item.name}</h3><p>{section==='hooks'?'Open Hook Lab to compare scored openings.':section==='scripts'?'Edit the current version and preserve history.':section==='storyboards'?'Direct scene timing, copy, assets and motion.':'Continue the persistent production workflow.'}</p><footer><StatusPill value={item.state}/><span>{item.current_script_id?<Link href={'/projects/'+item.id}>Open workspace →</Link>:<button className="button" onClick={()=>generate(item.id)}>Generate</button>}</span></footer></article>;})}</div>}
    {section==='assets'&&<><div className="models-grid generation-tools"><section className="panel"><div className="panel-title"><div><small>LICENSED / OPERATOR-SUPPLIED</small><h2>Upload media</h2></div></div><div className="tool-body"><div className="field"><label>FILE UP TO 200 MB</label><input type="file" accept="image/*,video/*,audio/*,.pdf" onChange={event=>setSelectedFile(event.target.files?.[0]??null)}/></div><button className="button primary" disabled={!selectedFile} onClick={uploadAsset}>Store licensed asset</button></div></section><section className="panel"><div className="panel-title"><div><small>FREE / LOCAL / SDXL TURBO</small><h2>Generate image</h2></div></div><div className="tool-body"><div className="field"><label>PROMPT</label><textarea value={imagePrompt} onChange={event=>setImagePrompt(event.target.value)}/></div><button className="button" onClick={generateLocalImage}>Generate locally</button></div></section><section className="panel"><div className="panel-title"><div><small>FREE / LOCAL / LTX-VIDEO 2B</small><h2>Generate video</h2></div></div><div className="tool-body"><div className="field"><label>MOTION PROMPT</label><textarea value={videoPrompt} onChange={event=>setVideoPrompt(event.target.value)}/></div><p>ComfyUI output is tracked, imported and becomes playable here automatically.</p><button className="button" onClick={generateLocalVideo}>Queue local video</button></div></section></div><div className="asset-gallery">{items.map(raw=>{const item=raw as unknown as AssetItem;return <article className="asset-card" key={item.id}><button className="asset-preview-button" onClick={()=>setPreview(item)}><MediaPreview item={item} compact/><span className="preview-badge">PREVIEW ↗</span></button><div className="asset-card-copy"><span className="card-kicker">{item.asset_type} / {item.source}</span><h3>{item.display_name}</h3><p>{item.license}</p><footer><span>SHA {item.file_hash.slice(0,10)}</span><a href={item.download_url}>Download ↓</a></footer></div></article>})}{items.length===0&&!loading&&<div className="empty">No media yet. Upload or generate an asset and its inline preview will appear here.</div>}</div></>}
    {section==='renders'&&<div className="render-gallery">{items.map(raw=><RenderCard key={String(raw.id)} item={raw as unknown as RenderItem} onPreview={setPreview}/>)}{items.length===0&&!loading&&<div className="empty">Render queue is clear. Generated videos and post carousels will be playable here.</div>}</div>}
    {section==='analytics'&&<><section className="metric-grid">{[['MEASURED PROJECTS',items.length],['TOTAL VIEWS','—'],['MEDIAN COMPLETION','—'],['OPEN RECOMMENDATIONS','—']].map(([label,value],index)=><article className="metric" key={label}><span>0{index+1}</span><strong>{value}</strong><small>{label}</small></article>)}</section><div className="empty">Record real platform metrics from a project workspace. Recommendations stay deterministic and explain their evidence.</div></>}
    {showNew&&<QuickCreate onClose={()=>setShowNew(false)} onCreated={()=>{setShowNew(false);setToast('Campaign and three linked content projects created.');load();}}/>}{preview&&<PreviewDialog item={preview} onClose={()=>setPreview(null)}/>} {toast&&<div className="toast">{toast}</div>}
  </div>;
}
