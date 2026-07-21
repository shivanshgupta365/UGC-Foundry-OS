'use client';

import {useCallback, useEffect, useMemo, useState} from 'react';
import {api, type Brand, type Product} from '@/lib/api';
import {StatusPill} from './StatusPill';

type Collection<T> = {items: T[]; total: number};
type Recipe = {
  id:string; name:string; brand_id:string; product_id:string; campaign_objective:string;
  platforms:string[]; formats:string[]; variant_count:number; cadence:Record<string,unknown>;
  timezone:string; approval_mode:string; state:string; next_run_at?:string; last_run_at?:string;
};
type Stage = {id:string;stage_key:string;status:string;attempt_count:number;error_message?:string};
type RecipeRun = {id:string;recipe_id:string;status:string;current_stage?:string;created_at:string;stages:Stage[]};
type SocialAccount = {id:string;platform:string;display_name:string;status:string};
type Approval = {id:string;project_id:string;status:string;approval_type:string;requested_payload:Record<string,unknown>};
type JobSummary = {counts:Record<string,number>};

const stages = [
  'INTAKE','CAMPAIGN_PLANNING','VARIANT_PLANNING','SCRIPT','STORYBOARD',
  'SCENE_ASSET_GENERATION','NARRATION','CAPTION_ALIGNMENT','AUDIO_MIX',
  'PRE_RENDER_QUALITY','RENDER','POST_RENDER_QUALITY','HUMAN_APPROVAL',
  'PLATFORM_PACKAGING','PUBLISHING','PROCESSING_STATUS','ANALYTICS_IMPORT',
  'WINNER_ANALYSIS','NEXT_BATCH_GENERATION',
];

export function AutomationStudio() {
  const [recipes,setRecipes]=useState<Recipe[]>([]);
  const [runs,setRuns]=useState<RecipeRun[]>([]);
  const [brands,setBrands]=useState<Brand[]>([]);
  const [products,setProducts]=useState<Product[]>([]);
  const [accounts,setAccounts]=useState<SocialAccount[]>([]);
  const [approvals,setApprovals]=useState<Approval[]>([]);
  const [jobs,setJobs]=useState<JobSummary>({counts:{}});
  const [selectedRunId,setSelectedRunId]=useState('');
  const [busy,setBusy]=useState('');
  const [error,setError]=useState('');
  const [form,setForm]=useState({
    name:'Weekly creator-native growth batch', brand_id:'', product_id:'',
    campaign_objective:'Increase qualified product discovery', brief:'',
    platforms:['tiktok'], formats:['vertical-video'], hook_bank:'', variant_count:3,
    variant_dimensions:['hook','opening_frame','cta'], cadence_type:'MANUAL',
    interval_minutes:1440, time:'09:00', timezone:Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
    approval_mode:'APPROVAL_REQUIRED', max_runtime_minutes:180,
  });

  const load=useCallback(async()=>{
    try{
      const [recipeData,runData,brandData,productData,accountData,approvalData,jobData]=await Promise.all([
        api<Collection<Recipe>>('/automation-recipes'),
        api<Collection<RecipeRun>>('/automation-recipes/runs'),
        api<Collection<Brand>>('/brands'),
        api<Collection<Product>>('/products'),
        api<Collection<SocialAccount>>('/social-accounts'),
        api<Collection<Approval>>('/approvals?status=PENDING'),
        api<JobSummary>('/jobs/summary'),
      ]);
      setRecipes(recipeData.items);setRuns(runData.items);setBrands(brandData.items);setProducts(productData.items);
      setAccounts(accountData.items);setApprovals(approvalData.items);setJobs(jobData);
      setForm(current=>({...current,brand_id:current.brand_id||brandData.items[0]?.id||'',product_id:current.product_id||productData.items[0]?.id||''}));
      setSelectedRunId(current=>current||runData.items[0]?.id||'');setError('');
    }catch(caught){setError((caught as Error).message);}
  },[]);
  useEffect(()=>{void load();},[load]);
  const hasActive=runs.some(run=>['QUEUED','RUNNING'].includes(run.status));
  useEffect(()=>{if(!hasActive)return;const timer=window.setInterval(()=>void load(),1500);return()=>window.clearInterval(timer);},[hasActive,load]);
  const selectedRun=useMemo(()=>runs.find(run=>run.id===selectedRunId)??runs[0]??null,[runs,selectedRunId]);
  const selectedRecipe=recipes.find(recipe=>recipe.id===selectedRun?.recipe_id);
  const filteredProducts=products.filter(product=>!form.brand_id||product.brand_id===form.brand_id);

  const createRecipe=async()=>{
    setBusy('create');
    try{
      const cadence=form.cadence_type==='MANUAL'?{type:'MANUAL',missed_run:'WITHIN_GRACE'}:form.cadence_type==='INTERVAL'?{type:'INTERVAL',interval_minutes:form.interval_minutes,grace_minutes:360}:{type:form.cadence_type,time:form.time,grace_minutes:360};
      await api('/automation-recipes',{method:'POST',body:JSON.stringify({
        name:form.name,brand_id:form.brand_id,product_id:form.product_id,campaign_objective:form.campaign_objective,
        brief:form.brief,platforms:form.platforms,formats:form.formats,hook_bank:form.hook_bank.split('\n').map(value=>value.trim()).filter(Boolean),
        variant_count:form.variant_count,variant_dimensions:form.variant_dimensions,provider_settings:{mode:'LOCAL_ONLY'},cadence,
        timezone:form.timezone,approval_mode:form.approval_mode,budget:{max_runtime_minutes:form.max_runtime_minutes,max_cost_usd:0},
        connected_account_ids:accounts.filter(account=>form.platforms.includes(account.platform)).map(account=>account.id),
      })});
      await load();
    }catch(caught){setError((caught as Error).message);}finally{setBusy('');}
  };
  const runRecipe=async(id:string)=>{setBusy(id);try{const result=await api<{id:string}>('/automation-recipes/'+id+'/runs',{method:'POST'});setSelectedRunId(result.id);await load();}catch(caught){setError((caught as Error).message);}finally{setBusy('');}};
  const decide=async(id:string,decision:'APPROVED'|'REJECTED')=>{setBusy(id);try{await api('/approvals/'+id+'/approve',{method:'POST',body:JSON.stringify({decision,notes:'Desktop operator decision'})});await load();}catch(caught){setError((caught as Error).message);}finally{setBusy('');}};
  const toggle=(key:'platforms'|'variant_dimensions',value:string)=>setForm(current=>({...current,[key]:current[key].includes(value)?current[key].filter(item=>item!==value):[...current[key],value]}));

  return <div className="page automation-page">
    <section className="automation-hero"><div><p className="eyebrow">DURABLE DESKTOP AUTOMATION</p><h1>Recipe → media → approval → publish → learn.</h1><p>Every production stage is checkpointed in SQLite, resumable after restart, and executed by warm local workers. Publishing stays approval-gated and platform capability limits degrade safely to draft or export.</p></div><div className="automation-hero-actions"><StatusPill value={hasActive?'RUNNING':'READY'}/><span className="mode-chip">{(jobs.counts.QUEUED??0)} QUEUED · {(jobs.counts.RUNNING??0)} ACTIVE</span></div></section>
    {error&&<div className="error-banner">{error}</div>}
    <div className="automation-layout">
      <aside className="automation-builder panel"><div className="panel-title"><div><small>01 / AUTOMATION RECIPE</small><h2>Create recurring engine</h2></div></div><div className="automation-form">
        <div className="field"><label>RECIPE NAME</label><input value={form.name} onChange={event=>setForm({...form,name:event.target.value})}/></div>
        <div className="form-grid"><div className="field"><label>BRAND</label><select value={form.brand_id} onChange={event=>setForm({...form,brand_id:event.target.value,product_id:''})}>{brands.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></div><div className="field"><label>PRODUCT</label><select value={form.product_id} onChange={event=>setForm({...form,product_id:event.target.value})}>{filteredProducts.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></div></div>
        <div className="field"><label>CAMPAIGN OBJECTIVE</label><input value={form.campaign_objective} onChange={event=>setForm({...form,campaign_objective:event.target.value})}/></div>
        <div className="field"><label>BRIEF</label><textarea value={form.brief} onChange={event=>setForm({...form,brief:event.target.value})}/></div>
        <div className="field"><label>PLATFORMS</label><div className="stage-toggle-grid">{['tiktok','instagram','youtube'].map(item=><button type="button" className={form.platforms.includes(item)?'active':''} key={item} onClick={()=>toggle('platforms',item)}><span>{form.platforms.includes(item)?'✓':'+'}</span>{item.toUpperCase()}</button>)}</div></div>
        <div className="form-grid"><div className="field"><label>VARIANTS</label><input type="number" min="1" max="20" value={form.variant_count} onChange={event=>setForm({...form,variant_count:Number(event.target.value)})}/></div><div className="field"><label>APPROVAL MODE</label><select value={form.approval_mode} onChange={event=>setForm({...form,approval_mode:event.target.value})}><option>APPROVAL_REQUIRED</option><option>PLATFORM_DRAFT</option><option>EXPORT_ONLY</option></select></div></div>
        <div className="field"><label>CONTROLLED AXES</label><div className="stage-toggle-grid">{['hook','opening_frame','cta','asset','voice','duration','format'].map(item=><button type="button" className={form.variant_dimensions.includes(item)?'active':''} key={item} onClick={()=>toggle('variant_dimensions',item)}><span>{form.variant_dimensions.includes(item)?'✓':'+'}</span>{item.replaceAll('_',' ').toUpperCase()}</button>)}</div></div>
        <div className="form-grid"><div className="field"><label>CADENCE</label><select value={form.cadence_type} onChange={event=>setForm({...form,cadence_type:event.target.value})}><option>MANUAL</option><option>INTERVAL</option><option>DAILY</option><option>WEEKLY</option></select></div><div className="field"><label>TIMEZONE</label><input value={form.timezone} onChange={event=>setForm({...form,timezone:event.target.value})}/></div></div>
        <button className="button acid pipeline-start" disabled={busy==='create'||!form.brand_id||!form.product_id||form.platforms.length===0} onClick={createRecipe}>Save durable recipe →</button>
      </div></aside>
      <main className="automation-run"><section className="panel run-monitor"><div className="panel-title"><div><small>02 / CHECKPOINTED RUN</small><h2>{selectedRecipe?.name??'No run selected'}</h2></div>{selectedRun&&<StatusPill value={selectedRun.status}/>}</div>
        {selectedRun?<><div className="pipeline-stage-list">{stages.map((stage,index)=>{const record=selectedRun.stages.find(item=>item.stage_key===stage);return <article className={'pipeline-stage '+(record?.status??'pending').toLowerCase()} key={stage}><span className="stage-index">{String(index+1).padStart(2,'0')}</span><div><b>{stage.replaceAll('_',' ')}</b><small>{record?.error_message??(record?.status==='COMPLETED'?'Checkpoint saved':record?.status==='WAITING_APPROVAL'?'Waiting for operator':'Durable local stage')}</small></div>{record&&<em>{record.attempt_count} ATTEMPT</em>}<StatusPill value={record?.status??'PENDING'}/></article>;})}</div></>:<div className="empty">Create and run a recipe to see all nineteen durable stages.</div>}
      </section>{approvals.length>0&&<section className="panel"><div className="panel-title"><div><small>03 / HUMAN CONTROL</small><h2>Pending approvals</h2></div></div>{approvals.map(item=><div className="table-row" key={item.id}><span><b>{item.approval_type}</b><small>{String(item.requested_payload.platform??'platform package')}</small></span><StatusPill value={item.status}/><button className="button" onClick={()=>decide(item.id,'REJECTED')}>Reject</button><button className="button acid" onClick={()=>decide(item.id,'APPROVED')}>Approve</button></div>)}</section>}</main>
      <aside className="run-history panel"><div className="panel-title"><div><small>RECIPES + RUNS</small><h2>Automation ledger</h2></div></div><div>{recipes.map(recipe=><div className="recipe-ledger" key={recipe.id}><button onClick={()=>{const run=runs.find(item=>item.recipe_id===recipe.id);if(run)setSelectedRunId(run.id);}}><span><b>{recipe.name}</b><small>{recipe.platforms.join(' · ')} · {recipe.variant_count} variants</small></span><StatusPill value={recipe.state}/></button><button className="button" disabled={busy===recipe.id} onClick={()=>runRecipe(recipe.id)}>Run now</button></div>)}</div></aside>
    </div>
  </div>;
}
