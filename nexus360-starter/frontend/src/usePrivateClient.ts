import {useEffect,useMemo,useRef,useState} from 'react';
import type {Api} from './api';
import {PrivateClient} from './privateClient';

export function usePrivateClient(api:Api, clear:()=>void, scope:unknown=undefined) {
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const reset=useRef(clear);reset.current=clear;
  const client=useMemo(()=>new PrivateClient(api,setBusy,setError,()=>reset.current()),[api,scope]);
  useEffect(()=>()=>client.dispose(),[client]);
  return {client,busy,error};
}
export const jsonRequest=(body:unknown,method='POST'):RequestInit=>({method,
  headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
