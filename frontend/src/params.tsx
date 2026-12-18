import type {Block,Graph,Config} from './graph'
import type {Item} from './api'
import CodeMirror from '@uiw/react-codemirror'
import {json} from '@codemirror/lang-json'
import {useState} from 'react'
import {toast} from 'sonner'
const choices:Record<string,string[]>={logic:['AND','OR'],operation:['read_rows','append_row','update_row','search_rows'],parseMode:['','HTML','MarkdownV2'],method:['GET','POST','PUT','PATCH','DELETE']}
export function Json({value,change}:{value:unknown,change?:(v:unknown)=>void}){
const [invalid,set]=useState<string>()
return <><CodeMirror theme={document.documentElement.dataset.theme==='dark'?'dark':'light'} value={invalid??JSON.stringify(value,null,2)??'null'} extensions={[json()]} basicSetup={{lineNumbers:false,foldGutter:false}} maxHeight="300px" editable={!!change} onChange={s=>{try{const parsed=JSON.parse(s);change?.(parsed);set(undefined)}catch{set(s)}}}/>{invalid!==undefined&&<small className="failed">Invalid JSON · changes pending</small>}</>}
export function Params({n,update,creds,g}:{n:Block,update:(c:Config)=>void,creds:Item[],g:Graph}){
const c=n.data.config,write=(k:string,v:unknown)=>update({...c,[k]:v})
const [field,focus]=useState('')
const upstream:string[]=[];let cur=n.id
while(cur&&!upstream.includes(cur)){cur=g.edges.find(e=>e.target===cur)?.source||'';if(cur)upstream.push(cur)}
return <>{n.type==='schedule_trigger'&&<select aria-label="Frequency" value="" onChange={e=>write('cron',e.target.value)}><option disabled value="">Schedule presets</option>{Object.entries({'Every 5 minutes':'*/5 * * * *','Hourly':'0 * * * *','Daily':'0 9 * * *','Weekly':'0 9 * * 1','Monthly':'0 9 1 * *'}).map(([k,v])=><option key={k} value={v}>{k}</option>)}</select>}
{Object.entries(c).filter(([k])=>k!=='retries').map(([k,v])=><label key={k}>{k.replace(/[A-Z]/g,m=>' '+m.toLowerCase())}
{k==='credentialId'?<select value={String(v)} onChange={e=>write(k,e.target.value)}><option value="">Select credential</option>{creds.map(x=><option value={x.id} key={x.id}>{x.name} · {x.provider}</option>)}</select>:choices[k]||k==='timezone'?<select value={String(v)} onChange={e=>write(k,e.target.value)}>{(k==='timezone'?['UTC',...Intl.supportedValuesOf('timeZone')]:n.type==='webhook_trigger'?['GET','POST']:choices[k]).map(x=><option key={x} value={x}>{x||'Plain text'}</option>)}</select>:typeof v==='object'?<Json value={v} change={x=>write(k,x)}/>:typeof v==='boolean'?<input type="checkbox" checked={v} onChange={e=>write(k,e.target.checked)}/>:['prompt','system','message'].includes(k)?<textarea value={String(v)} onFocus={()=>focus(k)} onChange={e=>write(k,e.target.value)}/>:<input type={typeof v==='number'?'number':['start','end'].includes(k)?'datetime-local':'text'} value={String(v)} onFocus={()=>focus(k)} onChange={e=>write(k,typeof v==='number'?Number(e.target.value):e.target.value)}/>}</label>)}
{n.type==='if_else'&&<p>Operators · eq, ne, gt, lt, gte, lte, contains, excludes, starts, ends, empty, present, true, false</p>}
{n.type==='telegram'&&<p>Message preview · {String(c.message)}</p>}
{!n.type.endsWith('trigger')&&<select aria-label="Insert variable" value="" onChange={e=>{const value='{{'+e.target.value+'}}';if(field&&typeof c[field]==='string')write(field,c[field]+value);else navigator.clipboard.writeText(value).then(()=>toast.success('Variable copied'))}}><option disabled value="">Insert variable or copy</option>{['input','trigger.body','execution.id','execution.timestamp',...upstream.map(id=>'nodes.'+id+'.output')].map(x=><option key={x}>{x}</option>)}</select>}<a className="link" href="/credentials" target="_blank">Manage credentials ↗</a></>}
