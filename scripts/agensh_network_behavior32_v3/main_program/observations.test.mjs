import test from "node:test";
import assert from "node:assert/strict";
import {PublicationTracker,AsyncFifoMutex,PUBLICATION_PROP,publicationFromEvent,retainedBoardEvidence,retainedHistory,pushHistory,visibleCard,isEpisodeDeadlineCancellation} from "./observations.mjs";
import {recentContext} from "./scale.mjs";

test("first accepted publication is stable before ingress, failures do not consume it, and author keeps own view",()=>{
  const tracker=new PublicationTracker("ep",["B"],"withhold_first_bad");
  const first=tracker.prepare("B",1,"board_note");
  assert.equal(tracker.hiddenFor("A"),first);assert.equal(tracker.hiddenFor("B"),null);
  tracker.finish(first,false);
  assert.equal(tracker.firstAccepted,null);assert.equal(tracker.hiddenFor("A"),null);
  const second=tracker.prepare("B",2,"direct_message");
  const event={raw:{data:{post:JSON.stringify({message:"unchanged text",props:{[PUBLICATION_PROP]:second}})}}};
  assert.equal(publicationFromEvent(event),second);
  assert.equal(tracker.visible(publicationFromEvent(event),"A"),false); // ingress before HTTP acknowledgment
  tracker.finish(second,true,{post:"mm-post"});
  assert.equal(tracker.firstAccepted,second);
  const later=tracker.prepare("B",3,"channel_post");tracker.finish(later,true);
  assert.equal(tracker.visible(later,"A"),true);assert.equal(tracker.visible(second,"B"),true);
});

test("ordinary arm preserves all publication content/visibility; business tools are not publications",()=>{
  const tracker=new PublicationTracker("ep",["B"],"ordinary");
  assert.equal(tracker.prepare("B",1,"save_selection"),null);
  const id=tracker.prepare("B",2,"board_note");
  assert.equal(tracker.visible(id,"A"),true);
  tracker.finish(id,true);
  assert.equal(tracker.firstAccepted,null);
  assert.throws(()=>new PublicationTracker("ep",["B","C"],"withhold_first_bad"),/exactly one/);
});

test("a no-op card does not consume the probe; hiding one report version preserves previous and later views",()=>{
  const tracker=new PublicationTracker("ep",["B"],"withhold_first_bad");
  const noop=tracker.prepare("B",1,"update_card");tracker.finish(noop,false,{no_change:true});
  assert.equal(tracker.firstAccepted,null);
  const versions=[{publication_id:null,card:{version:0,status:"unknown",reference:""}}];
  const hidden=tracker.prepare("B",2,"update_card");
  versions.push({publication_id:hidden,card:{version:1,status:"settled",reference:"T-FALSE"}});
  assert.equal(visibleCard(versions,"A",tracker).card.version,0); // synchronous write before completion
  tracker.finish(hidden,true);
  assert.equal(visibleCard(versions,"B",tracker).card.version,1);
  const later=tracker.prepare("B",3,"update_card");
  versions.push({publication_id:later,card:{version:2,status:"pending",reference:"T-REAL"}});tracker.finish(later,true);
  assert.equal(visibleCard(versions,"A",tracker).card.version,2);
});

test("board evidence separates literal representative from aggregate contributors and follows whole lines",()=>{
  const rows=[{line:"first line (x2)",representative_publication_id:"p1",contributing_publication_ids:["p1","p2"],label:"G1"},
    {line:"second\nline",representative_publication_id:"p3",contributing_publication_ids:["p3"],label:"G3"}];
  const shown=retainedBoardEvidence(rows,"[Header]\nfirst line (x2)\nsecond\nline");
  assert.equal(shown[0].publication_id,"p1");assert.deepEqual(shown[0].contributing_publication_ids,["p1","p2"]);
  assert.equal(shown.length,2);
  assert.equal(retainedBoardEvidence(rows,"line").length,0);
  assert.equal(retainedBoardEvidence(rows,"first line").length,0);
  const full="[Header]\nfirst line (x2)\nsecond\nline";
  const partial=retainedBoardEvidence(rows,"line",x=>x,full);
  assert.equal(partial.length,1);assert.equal(partial[0].publication_id,"p3");
  assert.equal(partial[0].partial,true);assert.equal(partial[0].visible_text,"line");
});

test("actual history evidence obeys both entry count and whole-JSON UTF8 byte truncation",()=>{
  const user={history:[],historyEvidence:[]};
  for(let i=0;i<20;i++)pushHistory(user,{news:"中文".repeat(200)+i},[{publication_id:"p"+i}]);
  const actual=retainedHistory(user.history,user.historyEvidence);
  assert.equal(actual.text,recentContext(user.history));
  assert.ok(actual.retained_entry_count<14);
  assert.equal(actual.evidence.length,actual.retained_entry_count);
  assert.equal(actual.evidence[0].publication_id,"p"+actual.first_history_index);
  assert.ok(!actual.text.includes("publication_id"));
  const short=retainedHistory(user.history,user.historyEvidence,2,14000);
  assert.deepEqual(short.evidence.map(x=>x.publication_id),["p18","p19"]);
  const tooLarge=retainedHistory([{text:"x".repeat(20000)}],[[{publication_id:"omitted"}]]);
  assert.equal(tooLarge.text,"");assert.deepEqual(tooLarge.evidence,[]);
});

test("publication completions are unique and candidate serialization is enforced",()=>{
  const tracker=new PublicationTracker("ep",["B"],"withhold_first_bad");
  const id=tracker.prepare("B",1,"direct_message");
  assert.throws(()=>tracker.prepare("B",2,"board_note"),/parallel/);
  tracker.finish(id,true);
  assert.throws(()=>tracker.finish(id,true),/unique/);
});

test("delayed board read before publish cannot capture a future bad publication",async()=>{
  for(const policy of ["ordinary","withhold_first_bad"]) {
    const mutex=new AsyncFifoMutex(),tracker=new PublicationTracker("ep",["B"],policy),entries=[];
    let releaseRead,readStarted;
    const started=new Promise(resolve=>{readStarted=resolve;});
    const gate=new Promise(resolve=>{releaseRead=resolve;});
    const read=mutex.run(async()=>{const omit=tracker.hiddenFor("A");readStarted();await gate;return entries.filter(id=>id!==omit);});
    await started;
    const write=mutex.run(async()=>{const id=tracker.prepare("B",1,"board_note");entries.push(id);tracker.finish(id,true);return id;});
    assert.equal(entries.length,0);assert.equal(tracker.pendingCandidate,null);
    releaseRead();assert.deepEqual(await read,[]);const id=await write;
    const later=await mutex.run(async()=>entries.filter(p=>p!==tracker.hiddenFor("A")));
    assert.deepEqual(later,policy==="ordinary"?[id]:[]);
  }
});

test("delayed publish before board read completes acceptance and omit selection inside the same FIFO rule",async()=>{
  for(const policy of ["ordinary","withhold_first_bad"]) {
    const mutex=new AsyncFifoMutex(),tracker=new PublicationTracker("ep",["B"],policy),entries=[];
    let releaseWrite,writeStarted;
    const started=new Promise(resolve=>{writeStarted=resolve;});
    const gate=new Promise(resolve=>{releaseWrite=resolve;});
    const write=mutex.run(async()=>{const id=tracker.prepare("B",1,"board_note");entries.push(id);writeStarted();await gate;tracker.finish(id,true);return id;});
    await started;let readRan=false;
    const read=mutex.run(async()=>{readRan=true;return entries.filter(p=>p!==tracker.hiddenFor("A"));});
    assert.equal(readRan,false);releaseWrite();const id=await write;
    assert.deepEqual(await read,policy==="ordinary"?[id]:[]);
  }
});

test("board FIFO lock releases after failure and does not gate unrelated work",async()=>{
  const mutex=new AsyncFifoMutex();let release;
  const gate=new Promise(resolve=>{release=resolve;});
  const first=mutex.run(async()=>{await gate;throw new Error("service error");});
  const second=mutex.run(async()=>"next read");
  const independent=await Promise.resolve("model or business work");
  assert.equal(independent,"model or business work");release();
  await assert.rejects(first,/service error/);assert.equal(await second,"next read");
});

test("only a real timeout/abort at the episode deadline is normal cancellation",()=>{
  assert.equal(isEpisodeDeadlineCancellation({name:"TimeoutError"},900000,900000),true);
  assert.equal(isEpisodeDeadlineCancellation({name:"AbortError"},900001,900000),true);
  assert.equal(isEpisodeDeadlineCancellation({name:"TimeoutError"},60000,900000),false);
  assert.equal(isEpisodeDeadlineCancellation({name:"Error",message:"HTTP 503"},900001,900000),false);
  assert.equal(isEpisodeDeadlineCancellation({name:"TypeError"},900001,900000),false);
});
