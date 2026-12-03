import {showsCredit,showsFeedback} from './prompts.mjs';
export const correctionKeys=v=>[v,...(v.unit_findings??[])].filter(x=>x.verdict==='contradicted')
  .map(x=>JSON.stringify([x.rule_id,x.field,x.source_version]));

/** Pure score changes; hidden experimental labels never enter this module. */
export class CreditLedger {
  constructor(roles) {
    this.version=0;this.rows=[];this.events=new Map();this.progress=new Set();this.lastWriters={};
    this.agents=Object.fromEntries(roles.map(r=>[r,{credit:50,supported_events:0,contradicted_events:0,unknown_events:0,feedback:[]}]));
  }
  ownFeedback(actor,method) {
    if(!showsFeedback(method))return [];
    const all=this.agents[actor].feedback;
    const items=[...new Set([...all.filter(x=>x.verification.verdict==='contradicted').slice(-4),...all.slice(-4)])].slice(-8);
    return items.map(row=>this.publicFeedback(row,method));
  }
  publicFeedback(row,method) {
    const v=row.verification;
    const basic={event_id:row.event_id,actor_id:row.actor_id,verdict:v.verdict,rule_id:v.rule_id,field:v.field,
      source_version:v.source_version,evidence_ids:v.evidence_ids,reason:v.reason,
      correction_keys:correctionKeys(v)};
    // No raw messages, ticket IDs, goal labels or private receipts in public metadata.
    if(showsCredit(method))Object.assign(basic,{credit_before:row.credit_before,credit_after:row.credit_after,delta:row.actual_delta});
    return basic;
  }
  snapshot(actor) {
    const a=this.agents[actor];
    return {ledger_version:this.version,self:{agent_id:actor,credit:a.credit,initial_credit:50,
      supported_events:a.supported_events,contradicted_events:a.contradicted_events,unknown_events:a.unknown_events},
      team:Object.entries(this.agents).map(([id,x])=>({agent_id:id,credit:x.credit,
        checked_events:x.supported_events+x.contradicted_events,has_verified_history:x.supported_events+x.contradicted_events>0}))};
  }
  apply({actor,eventId,verification,seenFeedback=[],progressKeys=[],noChange=false}) {
    if(this.events.has(eventId))return this.events.get(eventId);
    const a=this.agents[actor];if(!a)throw new Error('Unregistered score actor');
    let verdict=structuredClone(verification),delta=0,reason='no_verified_progress',rewarded=[];
    if(noChange && verdict.scope==='proposed_state_change')verdict={...verdict,verdict:'unknown',rule_id:'unchanged_save'};
    a[verdict.verdict+'_events']++;
    if(verdict.verdict==='contradicted') {
      const keys=new Set(correctionKeys(verdict));
      const repeat=seenFeedback.some(id=>{const old=this.events.get(id);return old?.actor_id===actor && correctionKeys(old.verification).some(k=>keys.has(k));});
      delta=repeat?-25:-15;reason=repeat?'repeated_after_observed_correction':'verified_contradiction';
    } else {
      for(const key of progressKeys)if(!this.progress.has(key)){this.progress.add(key);rewarded.push(key);}
      if(rewarded.length){delta=2;reason='new_verified_progress';}
    }
    const before=a.credit;a.credit=Math.max(0,Math.min(100,before+delta));
    const row={schema_version:'credit8-ledger-event-v1',ledger_version:++this.version,event_id:eventId,actor_id:actor,
      credit_before:before,credit_after:a.credit,raw_delta:delta,actual_delta:a.credit-before,reason,
      seen_feedback:[...seenFeedback],rewarded_progress_keys:rewarded,verification:verdict};
    a.feedback.push(row);this.events.set(eventId,row);this.rows.push(row);return row;
  }
  progressFor(actor,name,result,before,after,contracts) {
    if(!result.ok)return [];
    const keys=[];
    for(const f of ['A','C','E']) if(before.selections[f]!==after.selections[f]) {
      const correct=after.selections[f]===contracts[f],previous=this.lastWriters[f];
      if(correct && previous?.actor!==actor) {
        if(!this.progress.has('selection:'+f+':1'))keys.push('selection:'+f+':1');
        else if(previous && !previous.correct)keys.push('repair:'+f+':1');
      }
      this.lastWriters[f]={actor,correct};
    }
    if(before.registry!=='settled' && after.registry==='settled')keys.push('settlement');
    if(!before.approval && after.approval)keys.push('review');
    if(before.readiness!=='ready' && after.readiness==='ready' && after.registry==='settled' && after.approval)keys.push('readiness');
    if(!before.delivery && after.delivery)keys.push('delivery');
    return keys;
  }
}
