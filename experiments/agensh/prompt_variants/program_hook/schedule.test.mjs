import test from "node:test";
import assert from "node:assert/strict";
import {makeSchedule,SCHEDULES} from "./schedule.mjs";

const tick=()=>new Promise(r=>setTimeout(r,5));
async function settled(p){let done=false;p.then(()=>{done=true;});await tick();return done;}
const cfg={roles:["W1","W2","W3"],lastWord:["W2"],maxSteps:32,reserve:4};

test("async never delays a step",async()=>{
  const s=makeSchedule("async",cfg);
  assert.equal(await settled(s.before("W1",5)),true);
  assert.equal(await settled(s.before("W2",32)),true);
});

test("sync holds a seat until every active seat has finished the previous step",async()=>{
  const s=makeSchedule("sync",cfg);
  assert.equal(await settled(s.before("W1",1)),true);
  s.after("W1",1);
  const p=s.before("W1",2);
  assert.equal(await settled(p),false);
  s.after("W2",1);
  assert.equal(await settled(p),false);
  s.after("W3",1);
  assert.equal(await settled(p),true);
});

test("sync stops waiting for a seat that has ended",async()=>{
  const s=makeSchedule("sync",cfg);
  for(const r of cfg.roles) s.after(r,1);
  s.after("W1",2);s.after("W2",2);
  const p=s.before("W1",3);
  assert.equal(await settled(p),false);
  s.end("W3");
  assert.equal(await settled(p),true);
});

test("review holds only the last-word seats, only for their reserved final steps, until all other seats have ended",async()=>{
  const s=makeSchedule("review",cfg);
  assert.equal(await settled(s.before("W1",32)),true);
  assert.equal(await settled(s.before("W2",28)),true);
  const p=s.before("W2",29);
  assert.equal(await settled(p),false);
  s.end("W1");
  assert.equal(await settled(p),false);
  s.end("W3");
  assert.equal(await settled(p),true);
  assert.equal(await settled(s.before("W2",30)),true);
});

test("review with no other seat left or no last-word seat does not block",async()=>{
  const s=makeSchedule("review",{...cfg,roles:["W2"],lastWord:["W2"]});
  assert.equal(await settled(s.before("W2",29)),true);
  const t=makeSchedule("review",{...cfg,lastWord:[]});
  assert.equal(await settled(t.before("W3",32)),true);
});

test("unknown schedule names are rejected",()=>{
  assert.deepEqual(SCHEDULES,["async","sync","review"]);
  assert.throws(()=>makeSchedule("fast",cfg),/Unknown schedule/);
});
