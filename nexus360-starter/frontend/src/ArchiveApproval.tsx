import React, {useState} from 'react';
import {type Api} from './api';
import {jsonRequest, usePrivateClient} from './usePrivateClient';

type Intent = {state:'pending'|'approved'|'stored'|'cancelled'|'rejected'; fingerprint:string; expires_at:string};

export function ArchiveApproval({api, actionId}:{api:Api; actionId:string}) {
  const [intent,setIntent] = useState<Intent|null>(null);
  const {client,busy,error} = usePrivateClient(api,()=>setIntent(null),actionId);
  const base = '/tools/actions/'+encodeURIComponent(actionId)+'/archive';
  function decide(choice:'approve'|'reject'|'cancel') {
    if (intent) void client.request<Intent>(base+'/'+choice,jsonRequest({fingerprint:intent.fingerprint}),setIntent);
  }
  return <section aria-label="Archivage du rapport">
    <button disabled={busy} onClick={()=>void client.request<Intent>(base,jsonRequest({}),setIntent)}>Examiner l’archivage local</button>
    {error&&<p role="alert">{error}</p>}
    {intent?.state==='pending'&&<>
      <p>Copier le contenu exact affiché ci-dessus dans l’archive locale NEXUS. Accord valable jusqu’à {new Date(intent.expires_at).toLocaleTimeString()}.</p>
      <button disabled={busy} onClick={()=>decide('approve')}>Confirmer la copie</button>
      <button disabled={busy} onClick={()=>decide('reject')}>Refuser</button>
      <button disabled={busy} onClick={()=>decide('cancel')}>Annuler l’archivage</button>
    </>}
    {intent?.state==='approved'&&<button disabled={busy} onClick={()=>decide('approve')}>Reprendre la livraison approuvée</button>}
    {intent?.state==='stored'&&<p role="status">Copie confirmée par l’archive locale.</p>}
    {intent?.state==='cancelled'&&<p role="status">Archivage annulé.</p>}
    {intent?.state==='rejected'&&<p role="status">Archivage refusé.</p>}
  </section>;
}
