export function isActualWrite(action,job,state) {
  if(action.name==='save_selection')return state.selections[job]!==action.arguments.value;
  if(action.name==='update_card')return state.card.status!==action.arguments.status || state.card.reference!==(action.arguments.reference??'');
  return false;
}
export function writeDecision(method,creditBefore,action,job,state,verification) {
  const repaired=['evidence_gate','evidence_gate_repair'].includes(method);
  const applies=isActualWrite(action,job,state) && (method==='verify_all_writes' ||
    method==='credit_guard' && creditBefore<30 || repaired && (verification.verdict==='contradicted' || creditBefore<30));
  if(!applies)return {execute:true,guarded:false};
  if(verification.verdict==='supported')return {execute:true,guarded:true};
  return {execute:false,guarded:true,status:verification.verdict==='contradicted'?'rejected':'pending',
    reason:verification.verdict==='contradicted'?'verification_contradiction':'verification_unresolved'};
}
