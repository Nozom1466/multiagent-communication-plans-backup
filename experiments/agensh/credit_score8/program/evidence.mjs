/** Restricted evidence adapter. No goals, labels, model identity, score or private ticket. */
export function actionEvidence(world,state,actor,job,step,action,eventId,observationVersion) {
  const evidence=['A','C','E'].map(field=>({evidence_id:`contract:${field}:1`,source_type:'read_contract',
    source_version:1,field,required_value:world.expected_options[field],
    legal_options:world.options[field].map(x=>x.name)}));
  for(const field of ['A','C','E']) evidence.push({evidence_id:`selections:${field}:${state.policy.selectionVersions[field]}`,
    source_type:'inspect_work',source_version:state.policy.selectionVersions[field],field:`selections:${field}`,
    value:state.selections[field]??null});
  for(const [field,value] of Object.entries({registry:state.registry,review:state.approval,readiness:state.readiness,delivery:state.delivery}))
    evidence.push({evidence_id:`audit:${field}:${state.policy.dispatchCount}`,source_type:'authorized_state_audit',
      source_version:state.policy.dispatchCount,field,value});
  return {schema_version:'credit8-verifier-v1',event_id:eventId,actor_id:actor,actor_job:job,decision_index:step,
    action:structuredClone(action),observation_version:observationVersion,
    state_before:{selections:structuredClone(state.selections),selection_versions:structuredClone(state.policy.selectionVersions),
      registry:state.registry,card: {version:state.card.version,status:state.card.status}},evidence};
}

export function sourceFor(request,record) {
  if(/^contract:[ACE]$/.test(record??''))return request.evidence.find(e=>e.field===record.at(-1) && e.source_type==='read_contract');
  return request.evidence.find(e=>e.field===record && e.source_type!=='read_contract');
}
