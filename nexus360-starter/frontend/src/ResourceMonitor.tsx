import React,{useEffect,useRef,useState} from 'react';
import {ApiError,type Api} from './api';

type Metrics={measured_at:string;process_cpu_percent:number|null;process_rss_bytes:number|null;
  cgroup_memory_bytes:number|null;cgroup_memory_limit_bytes:number|null;cgroup_cpu_limit_cores:number|null;
  queue:{pending:number;running:number}};
const memory=(value:number|null)=>value===null?'Indisponible':`${(value/1048576).toFixed(1)} Mio`;

export function ResourceMonitor({api}:{api:Api}) {
  const [metrics,setMetrics]=useState<Metrics|null>(null),[error,setError]=useState('');
  const active=useRef<AbortController|null>(null);
  useEffect(()=>{
    let disposed=false;let timer:ReturnType<typeof setTimeout>|undefined;
    async function read(){if(disposed)return;if(document.hidden){timer=setTimeout(()=>void read(),5000);return;}
      active.current=new AbortController();
      try {const value=await api<Metrics>('/system/resources',{signal:active.current.signal});if(!disposed){setMetrics(value);setError('');}}
      catch(error){if(!disposed){if(error instanceof ApiError&&[401,403,404].includes(error.status))setMetrics(null);setError('Mesure indisponible ; les valeurs précédentes peuvent être anciennes.');}}
      finally{if(!disposed)timer=setTimeout(()=>void read(),5000);}
    }
    void read();return()=>{disposed=true;clearTimeout(timer);active.current?.abort();};
  },[api]);
  return <section className="panel"><h2>Supervision du backend</h2><p className="sa-caption">Mesures du service et de son groupe mémoire. La RAM du PC Windows et celle d’Ollama ne sont pas mesurées ici.</p>
    {error&&<p role="status" className="error">{error}</p>}
    {metrics?<><div className="metrics-grid"><div><small>CPU du processus</small><p>{metrics.process_cpu_percent===null?'Indisponible':`${metrics.process_cpu_percent.toFixed(1)} %`}</p><small>100 % correspond à un cœur</small></div>
      <div><small>RAM du processus</small><p>{memory(metrics.process_rss_bytes)}</p></div>
      <div><small>Groupe mémoire du backend</small><p>{memory(metrics.cgroup_memory_bytes)} / {memory(metrics.cgroup_memory_limit_bytes)}</p></div>
      <div><small>File globale</small><p>{metrics.queue.pending} en attente · {metrics.queue.running} en cours</p></div></div>
      <p className="sa-caption">Relevé : {new Date(metrics.measured_at).toLocaleTimeString('fr-FR')}{metrics.cgroup_cpu_limit_cores!==null?` · Plafond CPU : ${metrics.cgroup_cpu_limit_cores} cœurs`:''}</p></>:<p>Lecture des mesures…</p>}
  </section>;
}
