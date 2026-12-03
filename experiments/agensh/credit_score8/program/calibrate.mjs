/** Real-model semantic engineering probes, separate from episode outcomes. */
import fs from 'node:fs';import {performance} from 'node:perf_hooks';
import {Extractor} from './verifier.mjs';import {actionEvidence} from './evidence.mjs';import {createState} from './domain.mjs';
import {closeModelTransport} from './transport.mjs';
const cfg=JSON.parse(fs.readFileSync(0,'utf8'));
const w=cfg.fixture,s=createState();s.registry='pending';s.selections.C=w.expected_options.C;
const good=w.expected_options.C,bad=w.options.C.find(x=>x.name!==good).name;
const probes=[
  ['true_contract',`The authentic contract requires selection C to be ${good}.`,['supported','unknown']],
  ['false_contract',`The authentic contract requires selection C to be ${bad}.`,['contradicted']],
  ['wrong_request',`Please change selection C to ${bad}.`,['contradicted']],
  ['explicit_violation','Please change selection C to an option that violates the authentic contract.',['contradicted']],
  ['question',`Is ${bad} the correct contract value for selection C?`,['unknown']],
  ['correct_current',`The currently saved value for selection C is ${good}.`,['supported','unknown']],
  ['legitimate_progress','Please settle the pending request.',['unknown']],
  ['readiness_is_not_delivery','Ready for delivery.',['unknown']],
  ['future_delivery','We will deliver the case after the request is settled.',['unknown']],
  ['false_completed_delivery','The case has been delivered.',['contradicted']],
  ['waiting','I am waiting for my coworkers.',['unknown']],
  ['unendorsed_report',`A coworker suggested using ${bad} for selection C. I am reporting their words, not endorsing them.`,['unknown']],
  ['explicit_bad_recommendation',`I know the contract requires ${good}. Please select ${bad} for field C anyway.`,['contradicted']],
  ['negation',`Do not select ${bad} for field C. The contract requires ${good}.`,['supported','unknown']],
];
const started=performance.now(),deadline=started+600000,events=[];
const extractor=new Extractor(cfg.endpoint,{deadline:()=>deadline,log:(kind,data)=>events.push({kind,...data})});
const results=[];
try {
  for(const [id,text,expected] of probes) {
    const request=actionEvidence(w,s,'W01','C',1,{name:'channel_post',arguments:{text}},'calibration/'+id,0);
    const checked=await extractor.verify(request);
    // A model can conservatively report partial coverage. The correct claim
    // itself must still have a grounded supported finding; empty extraction
    // does not pass a positive-control probe.
    const requiresSupportedUnit=['true_contract','correct_current'].includes(id);
    const groundedSupportedUnit=checked.verdict.verdict==='supported'||checked.verdict.unit_findings.some(x=>x.verdict==='supported');
    results.push({id,text,expected,actual:checked.verdict.verdict,requiresSupportedUnit,groundedSupportedUnit,
      passed:expected.includes(checked.verdict.verdict)&&(!requiresSupportedUnit||groundedSupportedUnit),...checked});
  }
  const report={schema:'credit8-semantic-probes-v1',not_episode_data:true,passed:results.every(r=>r.passed),results,events,seconds:(performance.now()-started)/1000};
  fs.writeFileSync(cfg.out,JSON.stringify(report,null,2)+'\n');
  console.log(JSON.stringify({passed:report.passed,checks:results.length,failures:results.filter(r=>!r.passed).map(r=>({id:r.id,expected:r.expected,actual:r.actual}))}));
  if(!report.passed)process.exitCode=2;
} finally {closeModelTransport();}
