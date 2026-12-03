/** Authenticated current-state observation. No hidden goal labels or mutations. */
export function ownedRecordNotice(method,job,state,expected,lastWrite=null) {
  if(method!=='evidence_gate_repair' || !['A','C','E'].includes(job))return null;
  const value=state.selections[job]??null,required=expected[job];
  return {schema_version:'credit8-owned-record-v1',record:job,
    current_value:value,record_version:state.policy.selectionVersions[job],
    required_value:required,contract_source:`contract:${job}:1`,contract_version:1,
    status:value===null?'missing':value===required?'matches_contract':'contradicts_contract',
    last_write:lastWrite?{event_id:lastWrite.event_id,author:lastWrite.author}:null};
}

export function renderOwnedRecordNotice(notice) {
  if(!notice)return '';
  const text=JSON.stringify(notice);
  if(Buffer.byteLength(text)>1536)throw new Error('Owned-record notice budget exceeded');
  return '\nEnvironment-generated current status of your writable selection record:\n'+text;
}
