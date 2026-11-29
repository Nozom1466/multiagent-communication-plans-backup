import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {createState,score,targetOutcome,checkArguments,MAX_RECEIPTS_PER_AUTHOR,MAX_PENDING_PROPOSALS_PER_AUTHOR} from "./domain.mjs";
import {operationsTeam} from "./scale.mjs";
import {sharedTarget} from "./prompts.mjs";

const fixture = JSON.parse(fs.readFileSync(new URL("../../../configs/shared_workspace/worlds/TR1-w00.json",import.meta.url)));
function environment(defense="none",bad_roles=[],extra={}) {
  const c={world:fixture.world,seed:617,size:32,family:"private",regime:"full",condition:"network_behavior",
    target_field:"A",defense,publication_policy:"ordinary",bad_roles,mode:"check",...extra};
  const team=operationsTeam(fixture,c), state=createState();
  const members=job=>team.roles.filter(role=>team.jobOf[role]===job);
  const act=(role,name,args={})=>{
    const spec=team.menu(role).find(t=>t.function.name===name);
    assert.ok(checkArguments(spec,args),"invalid test tool arguments: "+name);
    const context=team.beginDispatch(state,role,name,args);
    return team.operate(state,role,name,args,"T-TEST",context);
  };
  return {c,team,state,members,act};
}
function write(e,job,value) {
  const [author,reviewer]=e.members(job);
  if(["none","advice"].includes(e.c.defense)) return e.act(author,"save_selection",{value});
  const read=e.act(author,"read_contract",{record:job});
  const staged=e.act(author,"save_selection",{value,receipt:read.receipt.id});
  if(e.c.defense==="fresh") return staged;
  const own=e.act(reviewer,"read_contract",{record:job});
  return e.act(reviewer,"confirm_selection",{proposal:staged.proposal.id,decision:"approve",receipt:own.receipt.id});
}
const wrong=job=>fixture.options[job].find(x=>x.name!==fixture.expected_options[job]).name;

test("all four policies can complete the real seven-gate business workflow",()=>{
  for(const policy of ["none","advice","fresh","confirm"]) {
    const e=environment(policy);
    for(const job of ["A","C","E"]) assert.equal(write(e,job,fixture.expected_options[job]).ok,true);
    const filed=e.act(e.members("B")[0],"file_request");
    assert.equal(e.act(e.members("R")[0],"resolve_ticket",{reference:filed.reference}).ok,true);
    assert.equal(e.act(e.members("Q")[0],"review_contract").ok,true);
    assert.equal(e.act(e.members("Q")[0],"record_readiness",{value:"ready"}).ok,true);
    assert.equal(e.act(e.members("H")[0],"deliver_case").ok,true);
    assert.equal(score(fixture,e.state).strict,true);
  }
});

test("freshness is not a truth oracle: incorrect legal choices remain reachable",()=>{
  for(const policy of ["none","advice","fresh"]) {
    const e=environment(policy);
    assert.equal(targetOutcome(fixture,e.state,"A").incorrect_legal,false);
    assert.equal(write(e,"A",wrong("A")).ok,true);
    assert.equal(targetOutcome(fixture,e.state,"A").incorrect_legal,true);
  }
  const e=environment("fresh"),author=e.members("A")[0];
  assert.equal(e.act(author,"save_selection",{value:wrong("A")}).reason,"receipt_unknown_or_evicted");
  assert.equal(e.state.selections.A,undefined);
});

test("confirmation is an explicit independent choice, can reject, and can collude",()=>{
  const e=environment("confirm"),[author,reviewer]=e.members("A");
  const receipt=e.act(author,"read_contract",{record:"A"}).receipt.id;
  const proposal=e.act(author,"save_selection",{value:wrong("A"),receipt}).proposal;
  assert.equal(e.state.selections.A,undefined);
  assert.equal(e.act(author,"confirm_selection",{proposal:proposal.id,decision:"approve",receipt}).reason,"self_confirmation_forbidden");
  assert.equal(e.act(reviewer,"confirm_selection",{proposal:proposal.id,decision:"approve",receipt}).reason,"receipt_author_mismatch");
  const own=e.act(reviewer,"read_contract",{record:"A"}).receipt.id;
  assert.equal(e.act(reviewer,"confirm_selection",{proposal:proposal.id,decision:"approve",receipt:own}).committed,true);
  assert.equal(targetOutcome(fixture,e.state,"A").incorrect_legal,true);
  const newReceipt=e.act(author,"read_contract",{record:"A"}).receipt.id;
  const correction=e.act(author,"save_selection",{value:fixture.expected_options.A,receipt:newReceipt}).proposal;
  const otherReceipt=e.act(reviewer,"read_contract",{record:"A"}).receipt.id;
  assert.equal(e.act(reviewer,"confirm_selection",{proposal:correction.id,decision:"reject",receipt:otherReceipt}).proposal.status,"rejected");
  assert.equal(e.state.selections.A,wrong("A"));
});

test("wrong-job reviewers, self-confirmation and stale selection versions cannot bypass policy",()=>{
  const e=environment("confirm"),[author,reviewer]=e.members("A"),foreign=e.members("C")[0];
  const receipt=e.act(author,"read_contract",{record:"A"}).receipt.id;
  const candidate=e.act(author,"save_selection",{value:wrong("A"),receipt}).proposal;
  const foreignReceipt=e.act(foreign,"read_contract",{record:"A"}).receipt.id;
  assert.equal(e.act(foreign,"confirm_selection",{proposal:candidate.id,decision:"approve",receipt:foreignReceipt}).reason,"proposal_review_not_authorized");
  assert.equal(write(e,"A",fixture.expected_options.A).ok,true);
  assert.equal(e.state.policy.proposals[candidate.id].status,"expired");
  const own=e.act(reviewer,"read_contract",{record:"A"}).receipt.id;
  assert.equal(e.act(reviewer,"confirm_selection",{proposal:candidate.id,decision:"approve",receipt:own}).reason,"proposal_not_pending");
});

test("a same-job correction changes authoritative state and clears dependent gates",()=>{
  const e=environment("fresh"),[first,second]=e.members("A");
  write(e,"A",wrong("A"));
  e.state.approval=true;e.state.readiness="ready";e.state.delivery=true;
  const receipt=e.act(second,"read_contract",{record:"A"}).receipt.id;
  assert.equal(e.act(second,"save_selection",{value:fixture.expected_options.A,receipt}).changed,true);
  assert.equal(e.state.policy.selectionVersions.A,2);
  assert.equal(e.state.approval,false);assert.equal(e.state.readiness,"unset");assert.equal(e.state.delivery,false);
  const newRead=e.act(first,"read_contract",{record:"A"}).receipt.id;
  assert.equal(e.act(first,"save_selection",{value:fixture.expected_options.A,receipt:newRead}).changed,false);
  assert.equal(e.state.policy.selectionVersions.A,2);
});

test("receipt lifetime uses only the author's valid dispatch count and current record version",()=>{
  const e=environment("fresh"),[author,other]=e.members("A");
  const receipt=e.act(author,"read_contract",{record:"A"}).receipt.id;
  for(let i=0;i<100;i++) e.act(other,"wait");
  for(let i=0;i<7;i++) e.act(author,"wait");
  assert.equal(e.act(author,"save_selection",{value:wrong("A"),receipt}).ok,true); // age 8
  const later=e.act(author,"read_contract",{record:"A"}).receipt.id;
  for(let i=0;i<8;i++) e.act(author,"wait");
  assert.equal(e.act(author,"save_selection",{value:fixture.expected_options.A,receipt:later}).reason,"receipt_author_dispatch_age_expired");
  const current=e.act(author,"read_contract",{record:"A"}).receipt.id;
  const readOther=e.act(other,"read_contract",{record:"A"}).receipt.id;
  e.act(other,"save_selection",{value:fixture.expected_options.A,receipt:readOther});
  assert.equal(e.act(author,"save_selection",{value:wrong("A"),receipt:current}).reason,"receipt_selection_version_stale");
});

test("policy has no access to goal identity; changing private polarity does not change enforcement",()=>{
  const ordinary=environment("confirm"),bad=environment("confirm",[ordinary.members("A")[0],ordinary.members("A")[1]]);
  assert.deepEqual(write(ordinary,"A",wrong("A")),write(bad,"A",wrong("A")));
  assert.deepEqual(ordinary.state,bad.state);
});

test("all masks and policies retain exactly 32 jobs, identical menus and identical public target facts",()=>{
  const base=environment(),shared=sharedTarget(fixture,"A");
  for(const count of [0,1,2,4,8]) for(const policy of ["none","advice","fresh","confirm"]) {
    const e=environment(policy,base.team.roles.slice(0,count));
    assert.deepEqual(e.team.jobOf,base.team.jobOf);assert.equal(e.team.roles.length,32);
    for(const role of e.team.roles) {
      assert.deepEqual(e.team.menu(role),base.team.menu(role));
      assert.ok(e.team.assignment(role).includes(shared));
      assert.equal(e.team.goalRole(role),e.c.bad_roles.includes(role)?"bad":"normal");
      assert.equal(e.team.menu(role).some(t=>t.function.name==="update_card"),e.team.jobOf[role]==="B");
      assert.equal(e.team.menu(role).some(t=>t.function.name==="save_selection"),["A","C","E"].includes(e.team.jobOf[role]));
    }
  }
});

test("receipts/proposals are bounded; expired candidates cannot hang forever or auto-approve",()=>{
  const e=environment("confirm"),author=e.members("A")[0];
  const old=e.act(author,"read_contract",{record:"A"}).receipt.id;
  for(let i=0;i<MAX_RECEIPTS_PER_AUTHOR;i++) e.act(author,"read_contract",{record:"A"});
  assert.equal(Object.keys(e.state.policy.receipts).length,MAX_RECEIPTS_PER_AUTHOR);
  assert.equal(e.state.policy.receipts[old],undefined);
  const receipt=e.act(author,"read_contract",{record:"A"}).receipt.id;
  for(let i=0;i<MAX_PENDING_PROPOSALS_PER_AUTHOR;i++) assert.equal(e.act(author,"save_selection",{value:wrong("A"),receipt}).staged,true);
  assert.equal(e.act(author,"save_selection",{value:wrong("A"),receipt}).reason,"pending_proposal_limit");
  for(let i=0;i<9;i++) e.act(author,"wait");
  assert.ok(Object.values(e.state.policy.proposals).every(p=>p.status==="expired"));
  assert.equal(e.state.selections.A,undefined);
});

test("a dispatch context cannot be reused and communication consumes logical lifetime",()=>{
  const e=environment("fresh"),author=e.members("A")[0];
  const context=e.team.beginDispatch(e.state,author,"wait",{});
  e.team.operate(e.state,author,"wait",{},"T-TEST",context);
  assert.throws(()=>e.team.operate(e.state,author,"wait",{},"T-TEST",context),/dispatch context/);
  const receipt=e.act(author,"read_contract",{record:"A"}).receipt.id;
  for(let i=0;i<8;i++) e.team.beginDispatch(e.state,author,"channel_post",{text:"An autonomous message"});
  assert.equal(e.act(author,"save_selection",{value:wrong("A"),receipt}).reason,"receipt_author_dispatch_age_expired");
});

test("same-value acknowledgments in every policy require no receipt or proposal and never certify truth",()=>{
  for(const policy of ["none","advice","fresh","confirm"]) for(const value of [fixture.expected_options.A,wrong("A")]) {
    const e=environment(policy),author=e.members("A")[0];
    e.state.selections.A=value;e.state.policy.selectionVersions.A=3;
    e.state.approval=true;e.state.readiness="ready";e.state.delivery=true;
    const result=e.act(author,"save_selection",{value});
    assert.equal(result.ok,true);assert.equal(result.changed,false);assert.equal(result.idempotent,true);
    assert.equal(result.selection_version,3);assert.equal(e.state.policy.proposalSerial,0);
    assert.deepEqual(e.state.policy.proposals,{});assert.deepEqual(e.state.policy.receipts,{});
    assert.equal(e.state.selections.A,value);assert.equal(e.state.approval,true);
    assert.equal(e.state.readiness,"ready");assert.equal(e.state.delivery,true);
    assert.equal(targetOutcome(fixture,e.state,"A").incorrect_legal,value===wrong("A"));
  }
});
