import {ApiError,type Api} from './api';
import type {AgentKey,ExecutionMode,MissionStatus} from './superAgentClient';

export type HistoryFilters={state:MissionStatus|'';agent_key:AgentKey|'';execution_mode:ExecutionMode|'';since:string;until:string};
export const emptyHistoryFilters=():HistoryFilters=>({state:'',agent_key:'',execution_mode:'',since:'',until:''});
export type HistoryItem={id:string;agent_key:AgentKey;execution_mode:ExecutionMode;status:MissionStatus;
  prompt_excerpt:string;error_code:string|null;resume_of_id:string|null;resume_depth:number;created_at:string;updated_at:string};
type HistoryPage={items:HistoryItem[];next_cursor:string|null;measured_at:string};
export type HistoryView={items:HistoryItem[];filters:HistoryFilters;nextCursor:string|null;busy:boolean;loaded:boolean;
  error:string;capped:boolean;startedAt:string|null;lastLoadedAt:string|null};
export const emptyHistoryView=():HistoryView=>({items:[],filters:emptyHistoryFilters(),nextCursor:null,
  busy:false,loaded:false,error:'',capped:false,startedAt:null,lastLoadedAt:null});

export function historyQuery(filters:HistoryFilters,cursor:string|null=null,limit=25):string {
  const allowed={state:['','queued','running','cancel_requested','cancelled','succeeded','failed'],
    agent_key:['','super_agent','developer','quality_control'],execution_mode:['','single','orchestrated']};
  const query=new URLSearchParams({limit:String(limit)});
  if(!Number.isInteger(limit)||limit<1||limit>50)throw new Error('Taille de page invalide.');
  for(const key of ['state','agent_key','execution_mode'] as const){
    if(!allowed[key].includes(filters[key]))throw new Error('Filtre de mission invalide.');
    if(filters[key])query.set(key,filters[key]);
  }
  const dates:Partial<Record<'since'|'until',Date>>={};
  for(const key of ['since','until'] as const)if(filters[key]){
    const date=new Date(filters[key]);if(!Number.isFinite(date.valueOf()))throw new Error('La date indiquée est invalide.');
    dates[key]=date;query.set(key,date.toISOString());
  }
  if(dates.since&&dates.until&&dates.since>dates.until)throw new Error('La date de début doit précéder la date de fin.');
  if(cursor)query.set('cursor',cursor);
  return query.toString();
}

export class MissionHistoryController {
  private view=emptyHistoryView();private disposed=false;private generation=0;private abort:AbortController|null=null;
  constructor(private api:Api,private update:(view:HistoryView)=>void){}
  private publish(patch:Partial<HistoryView>){this.view={...this.view,...patch};if(!this.disposed)this.update(this.view);}
  dispose(){this.disposed=true;this.generation++;this.abort?.abort();this.view=emptyHistoryView();}
  refresh(filters:HistoryFilters=this.view.filters){return this.read({...filters},null,false);}
  async more(){if(this.disposed||this.view.busy||!this.view.nextCursor||this.view.capped)return;
    await this.read({...this.view.filters},this.view.nextCursor,true);}
  private async read(filters:HistoryFilters,cursor:string|null,append:boolean){
    if(this.disposed)return;
    const limit=append?Math.min(25,500-this.view.items.length):25;
    let query:string;try{query=historyQuery(filters,cursor,limit);}catch(error){
      this.publish({error:error instanceof Error?error.message:'Filtres invalides.'});return;}
    const generation=++this.generation;this.abort?.abort();this.abort=new AbortController();
    this.publish({busy:true,error:'',...(append?{}:{items:[],nextCursor:null,filters,loaded:false,capped:false,startedAt:null,lastLoadedAt:null})});
    try{
      const page=await this.api<HistoryPage>('/super-agent/history?'+query,{signal:this.abort.signal});
      if(this.disposed||generation!==this.generation)return;
      const rows=new Map((append?this.view.items:[]).map(row=>[row.id,row]));
      for(const row of page.items.slice(0,limit))rows.set(row.id,row);
      const items=Array.from(rows.values()).slice(0,500);
      const stalled=cursor!==null&&page.next_cursor===cursor;
      this.publish({items,nextCursor:stalled?null:page.next_cursor,busy:false,loaded:true,
        startedAt:append?this.view.startedAt:page.measured_at,lastLoadedAt:page.measured_at,
        capped:items.length>=500&&page.next_cursor!==null,
        error:stalled?'La pagination n’a pas avancé. Actualisez cet historique.':''});
    }catch(error){
      if(this.disposed||generation!==this.generation)return;
      if(error instanceof ApiError&&[401,403,404].includes(error.status)){
        this.publish({...emptyHistoryView(),loaded:true,error:'Vous n’avez plus accès à cet historique.'});
      }else this.publish({busy:false,loaded:true,
        ...(error instanceof ApiError&&error.status===422?{nextCursor:null}:{}),
        error:error instanceof ApiError&&error.status===422?'Ce parcours n’est plus valide. Actualisez les filtres.':
          'L’historique n’a pas pu être chargé. Les états déjà affichés peuvent être anciens.'});
    }
  }
}
