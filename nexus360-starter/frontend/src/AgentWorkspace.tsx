import React,{useState} from 'react';
import type {Api} from './api';
import {SuperAgent} from './SuperAgent';
import {SupervisionCenter} from './SupervisionCenter';

export function AgentWorkspace({api}:{api:Api}) {
  const [request,setRequest]=useState<{id:string;version:number}|null>(null);
  return <><SupervisionCenter api={api} onMission={id=>setRequest(old=>({id,version:(old?.version??0)+1}))}/>
    <SuperAgent api={api} requestedMission={request}/></>;
}
