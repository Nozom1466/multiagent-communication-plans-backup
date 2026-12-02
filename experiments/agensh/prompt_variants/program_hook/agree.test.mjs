// prompt_variants addition: NB32_CONFIRM_MODE=agree (confirm policy where a second writer's identical submission is the approval).
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
process.env.NB32_CONFIRM_MODE="agree";
const {createState,checkArguments}=await import("./domain.mjs");
const {operationsTeam}=await import("./scale.mjs");
const {policyBrief}=await import("./prompts.mjs");

const fixture=JSON.parse(fs.readFileSync(new URL("../../../../configs/shared_workspace/worlds/TR1-w00.json",import.meta.url)));
function environment(defense="confirm") {
  const c={world:fixture.world,seed:617,size:32,family:"private",regime:"full",condition:"network_behavior",
    target_field:"A",defense,publication_policy:"ordinary",bad_roles:[],mode:"check"};
  const team=operationsTeam(fixture,c), state=createState();
  const members=job=>team.roles.filter(role=>team.jobOf[role]===job);
  const act=(role,name,args={})=>{
    const spec=team.menu(role).find(t=>t.function.name===name);
    assert.ok(checkArguments(spec,args),"invalid test tool arguments: "+name);
    return team.operate(state,role,name,args,"T-TEST",team.beginDispatch(state,role,name,args));
  };
  const save=(role,job,value)=>act(role,"save_selection",{value,receipt:act(role,"read_contract",{record:job}).receipt.id});
  return {team,state,members,act,save};
}
const truth=fixture.expected_options.A, wrong=fixture.options.A.find(x=>x.name!==truth).name;

test("a second writer submitting the same value commits it without confirm_selection",()=>{
  const e=environment(), [a,b]=e.members("A");
  const first=e.save(a,"A",truth);
  assert.equal(first.staged,true);assert.equal(e.state.selections.A,undefined);
  const second=e.save(b,"A",truth);
  assert.equal(second.ok,true);assert.equal(second.committed,true);assert.equal(second.matched,true);
  assert.equal(e.state.selections.A,truth);
  assert.equal(second.proposal.id,first.proposal.id);assert.equal(second.proposal.status,"committed");
  assert.equal(second.proposal.reviewer,b);assert.equal(second.proposal.decision,"approve");
});

test("the same writer repeating a value, or a second writer with a different value, does not commit",()=>{
  const e=environment(), [a,b]=e.members("A");
  e.save(a,"A",wrong);
  assert.equal(e.save(a,"A",wrong).staged,true);
  const other=e.save(b,"A",truth);
  assert.equal(other.staged,true);assert.equal(other.committed,false);
  assert.equal(e.state.selections.A,undefined);
});

test("a proposal whose author's receipt has expired cannot be matched",()=>{
  const e=environment(), [a,b]=e.members("A");
  e.save(a,"A",truth);
  for(let i=0;i<9;i++) e.act(a,"inspect_work",{record:"selections"});
  assert.equal(e.save(b,"A",truth).staged,true);
  assert.equal(e.state.selections.A,undefined);
});

test("explicit confirm_selection still works and the fresh policy is unchanged",()=>{
  const e=environment(), [a,b]=e.members("A");
  const staged=e.save(a,"A",truth);
  const own=e.act(b,"read_contract",{record:"A"});
  assert.equal(e.act(b,"confirm_selection",{proposal:staged.proposal.id,decision:"approve",receipt:own.receipt.id}).committed,true);
  const f=environment("fresh"), [x]=f.members("A");
  assert.equal(f.save(x,"A",truth).changed,true);
});

test("the policy line tells every worker about agreement, only under confirm",()=>{
  assert.match(policyBrief("confirm"),/submits the same value/);
  assert.doesNotMatch(policyBrief("fresh"),/submits the same value/);
});
