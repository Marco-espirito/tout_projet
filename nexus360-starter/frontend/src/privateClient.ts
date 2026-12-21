import {ApiError, type Api} from './api';

export class PrivateClient {
  private disposed = false;
  private busy = false;
  private version = 0;
  private abort: AbortController | null = null;
  constructor(private api: Api, private pending: (value:boolean)=>void,
    private error: (value:string)=>void, private clear: ()=>void) {}
  dispose() {this.disposed=true;this.version++;this.abort?.abort();}
  async perform<T>(work:(signal:AbortSignal)=>Promise<T>, apply:(value:T)=>void):Promise<boolean> {
    if(this.disposed||this.busy)return false;
    const version=++this.version;this.abort=new AbortController();this.busy=true;
    this.pending(true);this.error('');
    try {
      const value=await work(this.abort.signal);
      if(this.disposed||version!==this.version)return false;
      apply(value);return true;
    } catch(error) {
      if(this.disposed||version!==this.version)return false;
      if(error instanceof ApiError&&[401,403,404].includes(error.status)) {
        this.clear();this.error('Accès refusé ou élément indisponible.');
      } else this.error(error instanceof ApiError&&error.status===429?error.message:
        error instanceof ApiError&&error.status===409?'Les données ont changé, l’action a expiré ou sa limite est atteinte. Actualisez avant de confirmer.':
        error instanceof ApiError&&error.status===422?'Vérifiez les champs et la taille du contexte.':
        'Opération non confirmée. Actualisez avant de réessayer.');
      return false;
    } finally {if(!this.disposed&&version===this.version){this.busy=false;this.pending(false);}}
  }
  request<T>(path:string, init:RequestInit, apply:(value:T)=>void) {
    return this.perform(signal=>this.api<T>(path,{...init,signal}),apply);
  }
}
