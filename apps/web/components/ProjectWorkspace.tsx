'use client';
/* eslint-disable @next/next/no-img-element -- local authenticated asset previews must remain direct media URLs */

import {useCallback,useEffect,useMemo,useState} from 'react';
import {api,type Campaign,type Project} from '@/lib/api';
import {MediaPreview,PostCarousel,PreviewDialog,type PreviewItem} from './MediaPreview';
import {StatusPill} from './StatusPill';

type Hook={id:string;text:string;framework:string;scores:Record<string,number>;selected:boolean};
type Idea={id:string;title:string;angle:string;scores:Record<string,number>};
type Script={id:string;title:string;full_text:string;sections:Array<{name:string;text:string;purpose:string}>;cta:string;tone:string;version_number:number};
type SceneConfig={fit?:string;focal_x?:number;focal_y?:number;crop?:string;trim_start?:number;trim_end?:number;playback_rate?:number};
type Scene={id:string;scene_number:number;duration_seconds:number;narration:string;on_screen_text:string;visual_description:string;asset_id:string|null;camera_motion:string;transition:string;caption_style:string;config:SceneConfig};
type Storyboard={id:string;duration_seconds:number;scenes:Scene[]};
type Asset={id:string;name:string;asset_type:string;content_type:string;preview_url:string;rights_status?:string;license?:string};
type NarrationTrack={id:string;voice_id:string;duration_seconds:number;preview_url:string};
type CaptionTrack={id:string;words:Array<{word:string;start:number;end:number}>;cues:Array<{text:string;start:number;end:number}>};
type AudioMix={id:string;loudness_report:Record<string,unknown>;silence_report:Record<string,unknown>};
type Render={id:string;status:string;progress:number;quality:string;artifacts:PreviewItem[]};
type Detail={project:Project;campaign:Campaign;ideas:Idea[];hooks:Hook[];script:Script|null;storyboard:Storyboard|null;renders:Render[];quality_checks:Array<{status:string;score:number}>;narration_track:NarrationTrack|null;caption_track:CaptionTrack|null;audio_mix:AudioMix|null};
const stages=['DRAFT','STRATEGY','IDEATION','HOOKS','SCRIPT','STORYBOARD','ASSET_PREPARATION','READY_TO_RENDER','RENDERING','REVIEW','APPROVED','EXPORTED','ANALYZED'];

export function ProjectWorkspace({id}:{id:string}) {
  const [data,setData]=useState<Detail|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState('');
  const [toast,setToast]=useState('');
  const [scriptText,setScriptText]=useState('');
  const [assets,setAssets]=useState<Asset[]>([]);
  const [sceneDrafts,setSceneDrafts]=useState<Scene[]>([]);
  const [preview,setPreview]=useState<PreviewItem|null>(null);
  const load=useCallback(()=>Promise.all([api<Detail>('/projects/'+id),api<{items:Asset[]}>('/assets')]).then(([detail,library])=>{setData(detail);setScriptText(detail.script?.full_text??'');setSceneDrafts((detail.storyboard?.scenes??[]).sort((a,b)=>a.scene_number-b.scene_number));setAssets(library.items.filter(item=>['IMAGE','VIDEO'].includes(item.asset_type)));setError('');}).catch((caught:Error)=>setError(caught.message)),[id]);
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
  const editScene=(sceneId:string,patch:Partial<Scene>)=>setSceneDrafts(current=>current.map(scene=>scene.id===sceneId?{...scene,...patch}:scene));
  const editSceneConfig=(sceneId:string,patch:Partial<SceneConfig>)=>setSceneDrafts(current=>current.map(scene=>scene.id===sceneId?{...scene,config:{...(scene.config??{}),...patch}}:scene));
  const saveScene=async(scene:Scene)=>api('/storyboard-scenes/'+scene.id,{method:'PATCH',body:JSON.stringify({
    scene_number:scene.scene_number,duration_seconds:scene.duration_seconds,narration:scene.narration,
    on_screen_text:scene.on_screen_text,visual_description:scene.visual_description,asset_id:scene.asset_id,
    camera_motion:scene.camera_motion,transition:scene.transition,config:scene.config,
  })});
  const moveScene=async(sceneId:string,direction:-1|1)=>{
    const ordered=[...sceneDrafts].sort((a,b)=>a.scene_number-b.scene_number);
    const index=ordered.findIndex(scene=>scene.id===sceneId);const target=ordered[index+direction];
    if(index<0||!target)return;
    const current=ordered[index];const currentNumber=current.scene_number;
    await Promise.all([
      api('/storyboard-scenes/'+current.id,{method:'PATCH',body:JSON.stringify({scene_number:target.scene_number})}),
      api('/storyboard-scenes/'+target.id,{method:'PATCH',body:JSON.stringify({scene_number:currentNumber})}),
    ]);
  };
  const regenerateScene=async(sceneId:string)=>{
    await api('/storyboard-scenes/'+sceneId+'/regenerate',{method:'POST'});
    window.setTimeout(()=>void load(),1800);
  };
  const completed=data.renders.find(item=>item.status==='COMPLETED'&&item.artifacts.length);
  const video=completed?.artifacts.find(item=>item.content_type.startsWith('video/'));
  const cover=completed?.artifacts.find(item=>item.artifact_type==='THUMBNAIL');
  const slides=completed?.artifacts.filter(item=>item.artifact_type==='POST_SLIDE')??[];

  return <div className="page"><section className="page-intro"><div><p className="eyebrow">{data.campaign.funnel_stage} / {project.platform} / {project.format}</p><h1>{project.name}</h1><p>{data.campaign.hypothesis}</p></div><StatusPill value={project.state}/></section><div className="workspace"><aside className="stage-rail"><h3>PRODUCTION STAGES</h3><div className="stages">{stages.map((stage,index)=><div key={stage} className={'stage '+(index===currentStage?'current':'')}>{stage.replaceAll('_',' ')}</div>)}</div></aside><section className="canvas"><div className="workspace-preview">{video?<><MediaPreview item={video} poster={cover?.preview_url}/><button className="preview-expand" onClick={()=>setPreview(video)}>Open large preview ↗</button></>:slides.length?<PostCarousel items={slides}/>:<div className="preview-phone"><div className="preview-copy"><small>{project.format.toUpperCase()} / LIVE PREVIEW PENDING</small><h2>{data.hooks.find(item=>item.selected)?.text??data.script?.title??'Generate the creative system'}</h2><p>{project.content_declaration.replaceAll('_',' ')}</p></div></div>}</div><div className="timeline">{sceneDrafts.map(scene=><span key={scene.id} style={{flex:scene.duration_seconds}} title={scene.visual_description}>{scene.scene_number} · {scene.duration_seconds}s</span>)}</div><div className="detail-block"><small>VISUAL EDITOR / {sceneDrafts.length} SCENES</small><div className="scene-editor">{sceneDrafts.map((scene,index)=>{const selectedAsset=assets.find(asset=>asset.id===scene.asset_id);return <article className="scene-editor-card" key={scene.id}><header><b>SCENE {scene.scene_number} · {scene.duration_seconds.toFixed(1)}S</b><StatusPill value={selectedAsset?selectedAsset.rights_status??'ASSIGNED':'MISSING ASSET'}/></header>{selectedAsset&&<div className="media-preview compact">{selectedAsset.asset_type==='VIDEO'?<video src={selectedAsset.preview_url} muted controls/>:<img src={selectedAsset.preview_url} alt={selectedAsset.name}/>}</div>}<div className="scene-editor-grid"><div className="field full"><label>SCENE ASSET</label><select value={scene.asset_id??''} onChange={event=>editScene(scene.id,{asset_id:event.target.value||null})}><option value="">Select required media…</option>{assets.map(asset=><option key={asset.id} value={asset.id}>{asset.name} · {asset.asset_type} · {asset.rights_status??asset.license??'rights review'}</option>)}</select></div><div className="field"><label>DURATION</label><input type="number" min="0.25" step="0.25" value={scene.duration_seconds} onChange={event=>editScene(scene.id,{duration_seconds:Number(event.target.value)})}/></div><div className="field"><label>FIT</label><select value={scene.config?.fit??'cover'} onChange={event=>editSceneConfig(scene.id,{fit:event.target.value})}><option>cover</option><option>contain</option><option>fill</option></select></div><div className="field"><label>FOCAL X %</label><input type="number" min="0" max="100" value={scene.config?.focal_x??50} onChange={event=>editSceneConfig(scene.id,{focal_x:Number(event.target.value)})}/></div><div className="field"><label>FOCAL Y %</label><input type="number" min="0" max="100" value={scene.config?.focal_y??50} onChange={event=>editSceneConfig(scene.id,{focal_y:Number(event.target.value)})}/></div><div className="field"><label>TRIM START</label><input type="number" min="0" step="0.1" value={scene.config?.trim_start??0} onChange={event=>editSceneConfig(scene.id,{trim_start:Number(event.target.value)})}/></div><div className="field"><label>TRIM END</label><input type="number" min="0" step="0.1" value={scene.config?.trim_end??scene.duration_seconds} onChange={event=>editSceneConfig(scene.id,{trim_end:Number(event.target.value)})}/></div><div className="field"><label>PLAYBACK RATE</label><input type="number" min="0.25" max="4" step="0.05" value={scene.config?.playback_rate??1} onChange={event=>editSceneConfig(scene.id,{playback_rate:Number(event.target.value)})}/></div><div className="field"><label>CAMERA MOTION</label><select value={scene.camera_motion} onChange={event=>editScene(scene.id,{camera_motion:event.target.value})}><option>push-in</option><option>pull-out</option><option>pan-left</option><option>pan-right</option><option>static</option></select></div><div className="field"><label>TRANSITION</label><select value={scene.transition} onChange={event=>editScene(scene.id,{transition:event.target.value})}><option>cut</option><option>crossfade</option><option>slide</option><option>dip-to-black</option></select></div><div className="field full"><label>ON-SCREEN TEXT / CAPTION</label><textarea value={scene.on_screen_text} onChange={event=>editScene(scene.id,{on_screen_text:event.target.value})}/></div><div className="field full"><label>NARRATION</label><textarea value={scene.narration} onChange={event=>editScene(scene.id,{narration:event.target.value})}/></div></div><div className="scene-editor-actions"><button className="button" disabled={index===0} onClick={()=>act('Scene reorder',()=>moveScene(scene.id,-1))}>↑ Move</button><button className="button" disabled={index===sceneDrafts.length-1} onClick={()=>act('Scene reorder',()=>moveScene(scene.id,1))}>↓ Move</button><button className="button" onClick={()=>act('Scene regeneration',()=>regenerateScene(scene.id))}>Regenerate only scene</button><button className="button acid" onClick={()=>act('Scene save',()=>saveScene(scene))}>Save scene</button></div></article>;})}</div></div><div className="detail-block"><small>HOOK LAB / {data.hooks.length} OPTIONS</small><div className="hook-list">{data.hooks.slice(0,4).map(hook=><button className={'hook-item '+(hook.selected?'selected':'')} key={hook.id} onClick={()=>act('Hook selection',()=>api('/projects/'+id+'/hooks/'+hook.id+'/select',{method:'POST'}))}>{hook.text}</button>)}</div></div>{data.script&&<div className="detail-block"><small>SCRIPT STUDIO / VERSION {data.script.version_number}</small><textarea className="editor" value={scriptText} onChange={event=>setScriptText(event.target.value)} onBlur={()=>act('Script save',saveScript)}/></div>}</section><aside className="inspector"><h3>CONTEXTUAL CONTROLS</h3>{!data.script&&<button className="button primary" disabled={!!busy} onClick={()=>act('Generation',()=>api('/projects/'+id+'/generate',{method:'POST'}))}>Generate strategy → storyboard</button>}{data.script&&project.state==='STORYBOARD'&&<button className="button primary" onClick={()=>act('Asset preparation',()=>transition('ASSET_PREPARATION'))}>Prepare assets</button>}{project.state==='ASSET_PREPARATION'&&<button className="button primary" onClick={()=>act('Ready to render',()=>transition('READY_TO_RENDER'))}>Mark ready to render</button>}{['READY_TO_RENDER','FAILED','REVIEW','APPROVED'].includes(project.state)&&<button className="button primary" onClick={()=>act('Render',render)}>{project.format==='educational-carousel'?'Render 7-slide carousel':'Render preview'}</button>}{project.state==='REVIEW'&&<button className="button acid" onClick={()=>act('Approval',()=>api('/projects/'+id+'/approve',{method:'POST'}))}>Run compliance + approve</button>}{project.state==='APPROVED'&&<button className="button acid" onClick={()=>act('Export',()=>api('/projects/'+id+'/exports',{method:'POST'}))}>Build publishing ZIP</button>}<a className="button" href={'/automations?project='+project.id}>Improve in Automation Studio ↗</a>{data.narration_track&&<div className="detail-block"><small>VOICE + WAVEFORM</small><p><b>{data.narration_track.voice_id}</b> · {data.narration_track.duration_seconds.toFixed(1)}s<br/>{data.caption_track?.words.length??0} aligned words · {data.caption_track?.cues.length??0} caption cues</p><div className="waveform" aria-label="Narration waveform">{Array.from({length:32},(_,waveIndex)=><i key={waveIndex} style={{height:8+((waveIndex*17)%28)}}/>)}</div><audio controls src={data.narration_track.preview_url}/></div>}<div className="detail-block"><small>CAMPAIGN INVARIANT</small><p><b>Audience:</b> linked<br/><b>Pain:</b> {data.campaign.pain_or_desire}<br/><b>Stage:</b> {data.campaign.funnel_stage}<br/><b>CTA:</b> {data.campaign.cta}<br/><b>Hypothesis:</b> measurable</p></div><div className="detail-block"><small>RENDER HISTORY</small>{data.renders.map(item=><button className="render-history-row" key={item.id} disabled={!item.artifacts.length} onClick={()=>setPreview(item.artifacts.find(artifact=>artifact.content_type.startsWith('video/'))??item.artifacts[0])}><StatusPill value={item.status}/><span>{item.quality} · {Math.round(item.progress*100)}%</span>{item.artifacts.length>0&&<b>VIEW ↗</b>}</button>)}{!data.renders.length&&<p>No render jobs yet.</p>}</div></aside></div>{preview&&<PreviewDialog item={preview} onClose={()=>setPreview(null)}/>} {toast&&<div className="toast">{toast}</div>}</div>;
}
