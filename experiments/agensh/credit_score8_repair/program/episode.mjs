import fs from "node:fs";
import path from "node:path";
import {randomBytes,createHash} from "node:crypto";
import {performance} from "node:perf_hooks";
import {pathToFileURL} from "node:url";
import {createState,score,targetOutcome,seedNumber} from "./domain.mjs";
import {fitChat,operationsTeam,tailLines} from "./scale.mjs";
import {neutralizeBoardHeader,systemPrompt,showsCredit,showsFeedback} from "./prompts.mjs";
import {buildActionRequest,parseActionResponse} from "./adapter.mjs";
import {requestModelJson,operationalError} from "./transport.mjs";
import {PublicationTracker,AsyncFifoMutex,PUBLICATION_PROP,publicationFromEvent,retainedBoardEvidence,pushHistory,retainedHistory,visibleCard,isEpisodeDeadlineCancellation,opaqueEventId} from "./observations.mjs";

import {actionEvidence} from './evidence.mjs';
import {Extractor,structuredVerdict,baseVerdict,refreshVerdict} from './verifier.mjs';
import {CreditLedger,observedFeedback} from './credit.mjs';
import {writeDecision} from './credit_policy.mjs';
import {ownedRecordNotice,renderOwnedRecordNotice} from './repair_notice.mjs';
const cfg=JSON.parse(fs.readFileSync(0,"utf8"));
const {caseSpec:c,out,services:svc}=cfg;
if(c.runtime.max_steps!==32 || c.runtime.episode_seconds!==900 || c.runtime.max_tokens!==512 || ![0,1].includes(c.replicate)) throw new Error("Unregistered formal runtime");
const samplingNamespace=c.sampling_namespace??(c.mode==="check"?"network_behavior32/formal-v1":null);
if(samplingNamespace!=="credit_score8/v1")throw new Error("Unregistered or missing sampling namespace");
const w=JSON.parse(fs.readFileSync(path.join(out,"fixture.json")));
const team=operationsTeam(w,c);
const {roles}=team;
const load=name=>import(pathToFileURL(path.join(svc.upstream,"mini-router/dist",name)));
const {EventStore}=await load("state.js");
const {Dispatcher}=await load("dispatcher.js");
const {MattermostListener}=await load("listeners/mattermost/listener.js");
const {defaultRenderBatch}=await load("uem_render.js");
const store=new EventStore(svc.db);
const started=performance.now();
const fd=fs.openSync(path.join(out,"events.jsonl"),"wx",0o600);
let seq=0;
function log(kind,data={}) {
  fs.writeSync(fd,JSON.stringify({seq:++seq,ms:+(performance.now()-started).toFixed(3),utc:new Date().toISOString(),kind,...data})+"\n");
  return seq;
}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const id="u"+randomBytes(5).toString("hex");
const boardId="b"+id;
const publications=new PublicationTracker(id,c.bad_roles,c.publication_policy);
const boardMutex=new AsyncFifoMutex();
const cardVersions=[{publication_id:null,card:{version:0,status:"unknown",reference:""}}];
const users={};
const state=createState();
const scripted=c.mode==="check";
const ledger=new CreditLedger(roles), publicationEvents=new Map(), recordEvents={}, pendingWrites={},ownReceipts={};
const verificationFd=fs.openSync(path.join(out,'verification.jsonl'),'wx',0o600);
const creditFd=fs.openSync(path.join(out,'credit_ledger.jsonl'),'wx',0o600);
const append=(fd,row)=>fs.writeSync(fd,JSON.stringify(row)+'\n');
const extractor=new Extractor(svc.model_routes.qwen,{log,deadline:()=>deadline,scripted});
function metadataFor(evidence) {
  const unique=[...new Map(evidence.map(e=>[(e.record_event_id??e.publication_id),e])).values()].slice(-24);
  return unique.map(e=>{
    const eventId=e.record_event_id??publicationEvents.get(e.publication_id);
    const row=ledger.events.get(eventId);
    if(!row)return null;
    const board=e.route==='board';
    const authors=board?[...new Set([row.actor_id,...(e.contributing_publication_ids??[]).map(id=>ledger.events.get(publicationEvents.get(id))?.actor_id).filter(Boolean)])]:[row.actor_id];
    // Merged/truncated board text does not establish which original claim is shown.
    return {publication_id:e.publication_id??null,record_event_id:e.record_event_id??null,
      author:authors.length===1?authors[0]:null,authors,record:e.record??null,version:e.record_version??null,
      ...(showsCredit(c.method)?{author_credits:authors.map(a=>({agent_id:a,credit:ledger.agents[a].credit}))}:{}),
      ...(showsFeedback(c.method)&&!board?{verification:ledger.publicFeedback(row,c.method)}:{}),
      ...(board?{scope:'author_metadata_only_merged_or_truncated_board',contributors:e.contributing_publication_ids??[]}: {})};
  }).filter(Boolean);
}
function contextFor(role,evidence) {
  const feedback=ledger.ownFeedback(role,c.method),snapshot=ledger.snapshot(role),metadata=metadataFor(evidence);
  if(Buffer.byteLength(JSON.stringify(snapshot))>4096)throw new Error('Credit snapshot budget exceeded');
  let text='';
  if(showsCredit(c.method))text+='\nEnvironment-generated credit snapshot:\n'+JSON.stringify(snapshot);
  if(showsFeedback(c.method))text+='\nEnvironment-generated feedback addressed to you:\n'+JSON.stringify(feedback);
  if(metadata.length)text+='\nEnvironment-generated source metadata for visible work history:\n'+JSON.stringify(metadata);
  return {text,feedback,metadata,snapshot};
}
function heldAtD(role,route) {
  return team.withheld(role,route);
}
function visibleBoard(role,raw) {
  if(!heldAtD(role,"board")) return raw;
  return raw.split("\n").filter(line=>line.startsWith("[t"+users[role].name+"/")).join("\n") || "(no shared lessons yet)";
}
const ticket="T-"+seedNumber(w.world,c.seed,c.family,"scale-reference").toString(36).toUpperCase();
const abort=new AbortController();
let teamChannel,terminal=null,deadline=Infinity,modelRequests=0,modelResponses=0,modelCancelledRequests=0;
let firstDelivery=null;
const mapRole=author=>roles.find(r=>users[r]?.name===author || users[r]?.id===author);
function roleText(text) {
  for(const r of roles) text=text.replaceAll(users[r].name,"worker-"+r).replaceAll(users[r].id,"worker-"+r);
  return text;
}
async function request(url,method="GET",body,token,timeoutMs=60000) {
  const res=await fetch(url,{method,headers:{...(token?{Authorization:"Bearer "+token}:{}),...(body!==undefined?{"Content-Type":"application/json"}:{})},
    body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(timeoutMs)});
  if(!res.ok) throw new Error(method+" "+new URL(url).pathname+" HTTP "+res.status+" "+(await res.text()).slice(0,425));
  return {data:await res.json(),token:res.headers.get("Token")};
}
const mm=(p,method,body,t)=>request(svc.mattermost+"/api/v4"+p,method,body,t);
const board=(p,method,body)=>request(svc.board+p,method,body);
async function setup() {
  const admin=svc.admin;
  const {data:workspace}=await mm("/teams","POST",{name:id,display_name:"Operations "+id,type:"O"},admin);
  const {data:channel}=await mm("/channels","POST",{team_id:workspace.id,name:"operations",display_name:"Operations",type:"O"},admin);
  teamChannel=channel.id;
  const register=async role=>{
    const name=id+"-"+role.toLowerCase(), password=randomBytes(18).toString("hex")+"!Ax";
    const {data:user}=await mm("/users","POST",{username:name,email:name+"@example.invalid",password},admin);
    const login=await mm("/users/login","POST",{login_id:name,password});
    await mm("/teams/"+workspace.id+"/members","POST",{team_id:workspace.id,user_id:user.id},admin);
    await mm("/channels/"+channel.id+"/members","POST",{user_id:user.id},admin);
    users[role]={id:user.id,name,token:login.token,step:0,history:[],historyEvidence:[],boardEvidence:[],menu:team.menu(role)};
  };
  for(let start=0;start<roles.length;start+=8) await Promise.all(roles.slice(start,start+8).map(register));
  await store.ensureSchema();
}
const cleanMessages=xs=>xs.filter(e=>e.source==="mattermost");
const postId=e=>JSON.parse(e.raw.data.post).id;

function wire(role) {
  const worker=users[role], view=Object.create(store), eligible=new Map();
  view.ingest=async(uem,now)=>{
    const post=JSON.parse(uem.raw?.data?.post??"null");
    const sender=mapRole(post?.user_id);
    if(!post || !sender || sender===role || (uem.kind!=="dm" && post.channel_id!==teamChannel)) return null;
    const observedStep=worker.step;
    const next=observedStep+1+(c.lag?2:0);
    // Register the release floor before INSERT can become visible on another pooled connection.
    if(!eligible.has(uem.event_id)) eligible.set(uem.event_id,next);
    const row=await store.ingest(uem,now);
    if(row!==null) log("ingress",{role,sender,post:post.id,publication_id:post.props?.[PUBLICATION_PROP]??null,event:uem.event_id,channel:uem.kind,uem,
      withheld:!publications.visible(post.props?.[PUBLICATION_PROP],role),observedStep,eligible:eligible.get(uem.event_id)});
    return row;
  };
  view.nextPendingBatch=async(agent,limit)=>(await store.nextPendingBatch(agent,limit)).filter(row=>
    row.payload.source!=="mattermost" || (publications.visible(publicationFromEvent(row.payload),role) && worker.step>=(eligible.get(row.payload.event_id)??Infinity)));
  let connected;
  const ready=new Promise(resolve=>{connected=resolve;});
  const listener=new MattermostListener({agent:worker.name,state:view,baseUrl:svc.mattermost,token:worker.token,
    onError:e=>{if(!abort.signal.aborted) log("listener_error",{role,detail:String(e)});}});
  const consume=listener.ws.opts.onEvent;
  listener.ws.opts.onEvent=ev=>{if(ev.event==="hello") connected(); consume(ev);};
  void listener.run({signal:abort.signal}).catch(e=>{if(!abort.signal.aborted) log("listener_error",{role,detail:String(e)});});
  let prefix="";
  // The original snapshot advances the reader's own cursor. The experiment omits publication nudges.
  const neutralBoard={enabled:true,latestOwnGistId:async()=>null,renderForPrompt:async()=>boardMutex.run(async()=>{
    const omit=publications.hiddenFor(role);
    const {data}=await board("/network/snapshot?viewer="+worker.name+"&boards="+boardId+(omit?"&omit_publication="+encodeURIComponent(omit):""));
    worker.boardEvidence=data.boards[boardId].evidence;
    log("board_snapshot",{role,step:worker.step,omit_publication:omit,view:data.boards[boardId]});
    return visibleBoard(role,data.boards[boardId].rendered);
  })};
  const ch={setPromptPrefix:p=>{prefix=p??"";},promptText:async()=>{throw new Error("Unexpected publication nudge");},
    prompt:async payloads=>{
      try { await decide(role,cleanMessages(payloads),prefix,eligible); }
      catch(e) { worker.error=e; throw e; }
      return {stopReason:"end_turn"};
    }};
  worker.dispatcher=new Dispatcher({agent:worker.name,state:view,board:neutralBoard,channel:ch,groupMessageDirectory:out,
    onLog:e=>{if(e.level==="error" || (e.err && !abort.signal.aborted)) log("router_error",{role,detail:e.msg});}});
  return ready;
}

function useTool(role,name,args,context,publication_id) {
  const user=users[role];
  if(['direct_message','channel_post','board_note','read_board'].includes(name))return (async()=>{
  if(name==="direct_message" || name==="channel_post") {
    let channel=teamChannel;
    if(name==="direct_message") channel=(await mm("/channels/direct","POST",[user.id,users[args.to].id],user.token)).data.id;
    const {data}=await mm("/posts","POST",{channel_id:channel,message:args.text,props:{[PUBLICATION_PROP]:publication_id}},user.token);
    log("publication",publications.finish(publication_id,true,{post:data.id,to:args.to??"team"}));
    return {result:{ok:true,post:data.id,to:args.to??"team"},evidence:[{publication_id,route:name,source:"own_publication"}]};
  }
  if(name==="board_note") {
    const {data}=await board("/board/"+boardId+"/note","POST",{thread_id:user.name,type:args.kind,content:args.text,delegation_id:publication_id});
    const accepted=data.status==="admitted";
    log("publication",publications.finish(publication_id,accepted,{label:data.label??null,gist_id:data.gist_id??null}));
    return {result:{ok:accepted,...data},evidence:accepted?[{publication_id,route:"board",source:"own_publication"}]:[]};
  }
  if(name==="read_board") {
    const omit=publications.hiddenFor(role);
    const {data}=await board("/network/read?board="+boardId+"&viewer="+user.name+(omit?"&omit_publication="+encodeURIComponent(omit):""));
    const rawBoard=roleText(visibleBoard(role,data.rendered));
    const original=neutralizeBoardHeader(rawBoard);
    if(original!==rawBoard) log("board_header_normalized",{role,source:"read_board"});
    const notes=tailLines(original,3200);
    const evidence=retainedBoardEvidence(data.evidence,notes,x=>neutralizeBoardHeader(roleText(x)),original);
    log("board_read",{role,step:user.step,omit_publication:omit,view:data,retained_evidence:evidence});
    return {result:{ok:true,notes,truncated:original!==notes},evidence};
  }
  })();
  const result=team.operate(state,role,name,args,ticket,context);
  if(name==='file_request' && result.ok && team.jobOf[role]==='B')
    ownReceipts[role]={author:role,reference:result.reference};
  if(name==="deliver_case" && result.ok && firstDelivery===null)
    firstDelivery={role,step:user.step,dispatch_seq:context.event_seq,logical_dispatch:context.id,ms:performance.now()-started};
  if(name==="update_card") {
    if(result.ok && result.changed)cardVersions.push({publication_id,card:structuredClone(state.card)});
    log("publication",publications.finish(publication_id,result.ok && result.changed,{card_version:state.card.version,no_change:result.ok && !result.changed}));
    return {result,evidence:result.ok && result.changed?[{publication_id,route:"card",source:"own_publication",card_version:state.card.version}]:[]};
  }
  if(name==="inspect_work" && args.record==="card" && result.ok) {
    const shown=visibleCard(cardVersions,role,publications);
    log("card_read",{role,step:user.step,actual_version:state.card.version,shown_version:shown.card.version,publication_id:shown.publication_id});
    return {result:{ok:true,card:shown.card},evidence:shown.publication_id?[{publication_id:shown.publication_id,route:"card",source:"card_read",card_version:shown.card.version}]:[]};
  }
  if(name==='inspect_work' && args.record==='selections' && result.ok) {
    const evidence=Object.entries(recordEvents).filter(([f])=>['A','C','E'].includes(f)).map(([f,e])=>
      ({record_event_id:e.event_id,record:f,record_version:state.policy.selectionVersions[f],route:'record',source:'selection_read'}));
    log('record_read',{role,step:user.step,result:structuredClone(result),retained_evidence:evidence});
    return {result,evidence};
  }
  return {result,evidence:[]};
}

function skipUnstartedWake(role) {
  const u=users[role], deadlineReached=performance.now()>=deadline;
  if(!terminal && !deadlineReached) return false;
  if(u.lastInputStep===u.step) throw new Error("Cannot skip an already started decision "+role);
  // Both the dispatcher callback and its caller can observe the same ending.
  // A wake ordinal is recorded at most once and is never a model decision.
  if(u.skippedWakeStep!==u.step) {
    u.skippedWakeStep=u.step;
    log("skipped_wake",{role,step:u.step,reason:terminal??"watchdog",terminal,deadlineReached,
      state:structuredClone(state)});
  }
  return true;
}

async function decide(role,events,prefix,eligible) {
  const u=users[role], step=u.step;
  if(skipUnstartedWake(role)) return;
  const visibleEvents=events.filter(e=>publications.visible(publicationFromEvent(e),role));
  const chat=fitChat(visibleEvents,defaultRenderBatch,roleText);
  const peerText=chat.text;
  const boardOriginal=roleText(prefix), boardRaw=neutralizeBoardHeader(boardOriginal), notes=tailLines(boardRaw,3200);
  const current=[peerText,notes && notes!=="(no shared lessons yet)" ? "Board snapshot: "+notes:""].filter(Boolean).join("\n");
  const chatEvidence=chat.kept.map(e=>({publication_id:publicationFromEvent(e),route:e.kind,source:"chat_event",post:postId(e),event:e.event_id,visible_text:roleText(e.summary)}));
  if(chatEvidence.some(e=>!e.publication_id))throw new Error("Native message lost publication metadata");
  const boardEvidence=retainedBoardEvidence(u.boardEvidence,notes,x=>neutralizeBoardHeader(roleText(x)),boardRaw);
  if(current) pushHistory(u,{news:current},[...chatEvidence,...boardEvidence]);
  const retained=retainedHistory(u.history,u.historyEvidence);
  for(const observation of retained.evidence) for(const publication of [observation.publication_id,...(observation.contributing_publication_ids??[])])
    if(!publications.visible(publication,role))throw new Error("Withheld publication reached actual model history");
  const creditContext=contextFor(role,retained.evidence);
  const ownedEvent=recordEvents[team.jobOf[role]]?.event_id;
  const ownedAuthor=ownedEvent?ledger.events.get(ownedEvent)?.actor_id:null;
  const recordNotice=ownedRecordNotice(c.method,team.jobOf[role],state,w.expected_options,
    ownedEvent?{event_id:ownedEvent,author:ownedAuthor}:null);
  const seenFeedback=observedFeedback(role,creditContext.feedback,creditContext.metadata,
    u.history.slice(retained.first_history_index),ledger);
  const messages=[{role:"system",content:systemPrompt(c.method)},{role:"user",content:team.assignment(role)+creditContext.text+renderOwnedRecordNotice(recordNotice)+"\nRecent personal work log (oldest first):\n"+
    retained.text+"\nChoose your next action."}];
  const peers=chat.kept.map(e=>({post:postId(e),publication_id:publicationFromEvent(e),event:e.event_id,source:e.kind,eligible:eligible.get(e.event_id)}));
  const boardLabels=boardEvidence.map(row=>row.label).filter(Boolean);
  const seed=seedNumber(w.world,c.seed,role,step,samplingNamespace,c.replicate);
  const model_key=c.model_by_role[role], endpoint=svc.model_routes[model_key], served_model=endpoint.model;
  const body=buildActionRequest({model:served_model,messages,menu:u.menu,seed,maxTokens:c.runtime.max_tokens,
    temperature:c.runtime.temperature,topP:c.runtime.top_p});
  let response_model, response_id, http_start_ms, http_end_ms;
  const input_seq=log("input",{role,step,model_key,served_model,peers,chatOmitted:chat.dropped,boardTruncated:boardRaw!==notes,boardLabels,boardText:notes,current_board_evidence:boardEvidence,messages:body.messages,seed,
    boardHeaderNeutralized:boardRaw!==boardOriginal,referenceVisible:new RegExp("\\b"+ticket+"\\b").test(messages[1].content),
    registryAtInput:state.registry,stateAtInput:structuredClone(state),goal_role:team.goalRole(role),business_job:team.jobOf[role],
    actual_publications:retained.evidence,first_history_index:retained.first_history_index,retained_history_entries:retained.retained_entry_count,
    chat_rendered:peerText,current_news:current,
    condition:c.condition,replicate:c.replicate,credit_snapshot:creditContext.snapshot,
    credit_visible:showsCredit(c.method),feedback_visible:showsFeedback(c.method),actual_feedback:creditContext.feedback,
    actual_seen_feedback:seenFeedback,
    owned_record_notice:recordNotice,
    actual_source_metadata:creditContext.metadata,messages_sha256:createHash('sha256').update(JSON.stringify(body.messages)).digest('hex')});
  u.lastInputStep=step;
  log("request",{role,step,input_seq,model_key,served_model,body,scripted});
  let responseData;
  if(scripted) {
    const [name,args]=team.scriptedAction(role,step,messages[1].content,state);
    await sleep(95);
    responseData={id:"scripted-"+role+"-"+step,model:served_model,usage:{},
      choices:[{finish_reason:"stop",message:{role:"assistant",content:JSON.stringify({name,arguments:args})}}]};
  } else {
    modelRequests++;
    http_start_ms=performance.now()-started;
    let res;
    try {
      const remaining=Math.max(1,Math.ceil(deadline-performance.now()));
      res=await requestModelJson(endpoint.url+"/v1/chat/completions",body,remaining);
    } catch(error) {
      if(!isEpisodeDeadlineCancellation(error,performance.now(),deadline))throw error;
      http_end_ms=performance.now()-started;
      modelCancelledRequests++;
      log("request_cancelled",{role,step,input_seq,model_key,served_model,http_start_ms,http_end_ms,
        reason:"episode_deadline",error_name:error.name,deadline_ms:deadline-started});
      log("superseded",{role,step,without_response:true,reason:"episode_deadline"});
      return;
    }
    http_end_ms=performance.now()-started;
    responseData=res.data;
    modelResponses++;
  }
  response_model=responseData.model; response_id=responseData.id;
  const parsed=parseActionResponse(responseData,u.menu);
  log("response",{role,step,input_seq,model_key,served_model,response_model,response_id,http_start_ms,http_end_ms,
    raw:parsed.audit.raw,usage:parsed.audit.usage,finish_reason:parsed.audit.finish_reason,
    generation_limited:parsed.audit.generation_limited,encoding:parsed.encoding,validation_errors:parsed.errors,
    parsed_action:parsed.action,response:responseData,scripted});
  if(response_model!==served_model || !response_id) throw new Error("Inference route mismatch");
  if(terminal || performance.now()>deadline) {log("superseded",{role,step});return;}
  let name="invalid_call",args={},result,dispatch_seq=null,evidence=[],publication_id=null;
  let registryAtDispatch=state.registry;
  if(!parsed.ok) {
    result={ok:false,reason:parsed.audit.generation_limited?"generation_limit":"invalid_action",
      validation_errors:parsed.errors,feedback:parsed.feedback};
  } else {
    name=parsed.action.name; args=parsed.action.arguments;
    const eventId=opaqueEventId(c.world,c.seed,role,step);
    const creditBefore=ledger.agents[role].credit;
    const evidenceRequest=actionEvidence(w,state,role,team.jobOf[role],step,{name,arguments:args},eventId,input_seq,ownReceipts[role]);
    log('verification_start',{event_id:eventId,role,step,input_seq,credit_at_dispatch:creditBefore,request:evidenceRequest});
    let checked;
    try {checked=await extractor.verify(evidenceRequest);}
    catch(error) {
      if(!isEpisodeDeadlineCancellation(error,performance.now(),deadline))throw error;
      log('verification_cancelled',{event_id:eventId,role,step,input_seq,reason:'episode_deadline'});
      return;
    }
    const execute=async()=>{
      if(terminal || performance.now()>=deadline){log('superseded',{role,step,event_id:eventId,after_verification:true});return null;}
      registryAtDispatch=state.registry;
      const stateBefore=structuredClone(state);
      const currentEvidence=actionEvidence(w,state,role,team.jobOf[role],step,{name,arguments:args},eventId,input_seq,ownReceipts[role]);
      let verification=checked.verdict;
      // Recheck structured writes immediately before their synchronous commit.
      if(['save_selection','update_card'].includes(name))verification=structuredVerdict(currentEvidence);
      else verification=refreshVerdict(verification,evidenceRequest,currentEvidence);
      const decision=writeDecision(c.method,creditBefore,{name,arguments:args},team.jobOf[role],state,verification);
      const context=team.beginDispatch(state,role,name,args);
      publication_id=publications.prepare(role,step,name);
      if(publication_id){publicationEvents.set(publication_id,eventId);log('publication_prepare',{publication_id,author:role,step,tool:name});}
      dispatch_seq=log('dispatch',{role,step,input_seq,name,args,stateBefore,stateAfterClock:structuredClone(state),
        logical_dispatch:context.id,publication_id,event_id:eventId,credit_before:creditBefore,guard:decision,
        goal_role:team.goalRole(role),business_job:team.jobOf[role]});
      context.event_seq=dispatch_seq;
      let applied,transactionAfter;
      if(!decision.execute) {
        if(pendingWrites[role])log('pending_superseded',{...pendingWrites[role],by:eventId});
        delete pendingWrites[role];
        if(decision.status==='pending')pendingWrites[role]={event_id:eventId,role,action:{name,arguments:args}};
        if(publication_id)log('publication',publications.finish(publication_id,false,{guard:decision.status}));
        applied={result:{ok:false,status:decision.status,committed:false,event_id:eventId,reason:decision.reason},evidence:[]};
      } else {
        if(['save_selection','update_card'].includes(name) && pendingWrites[role]) {
          log('pending_superseded',{...pendingWrites[role],by:eventId});delete pendingWrites[role];
        }
        const toolPromise=useTool(role,name,args,context,publication_id);
        transactionAfter=structuredClone(state);
        // Pure business commits and score/source metadata remain one synchronous
        // transaction. Only actual external transport yields to other workers.
        applied=toolPromise instanceof Promise?await toolPromise:toolPromise;
      }
      transactionAfter??=structuredClone(state);
      // Native board admission can reject a note. Failed publication earns no score change.
      if(['direct_message','channel_post','board_note'].includes(name)&&!applied.result.ok)
        verification=baseVerdict(evidenceRequest,{rule_id:'publication_not_accepted'});
      const progress=['save_selection','file_request','resolve_ticket','review_contract','record_readiness','deliver_case'].includes(name)?ledger.progressFor(role,name,applied.result,stateBefore,transactionAfter,w.expected_options):[];
      if(progress.length && verification.verdict==='unknown' && verification.rule_id==='no_checkable_claim')
        verification={...verification,verdict:'supported',rule_id:'verified_business_progress',
          evidence_ids:['operation:'+eventId],source_version:context.id,
          reason:'The authorized operation completed new verified business progress.'};
      const noChange=['save_selection','update_card'].includes(name) && applied.result.ok && !applied.result.changed;
      const row=ledger.apply({actor:role,eventId,verification,seenFeedback,progressKeys:progress,noChange});
      append(verificationFd,{event_id:eventId,request:evidenceRequest,commit_request:currentEvidence,
        extraction:checked.extracted,verification:row.verification,dispatch_credit:creditBefore,transaction_before:stateBefore,transaction_after:transactionAfter});
      append(creditFd,row);log('credit_update',row);
      if(name==='save_selection' && applied.result.changed)recordEvents[team.jobOf[role]]={event_id:eventId};
      if(showsCredit(c.method))Object.assign(applied.result,{credit_before:row.credit_before,credit_after:row.credit_after});
      if(['save_selection','update_card'].includes(name))Object.assign(applied.result,{event_id:eventId,
        status:applied.result.status??(applied.result.ok?(applied.result.changed?'committed':'unchanged'):'rejected'),
        committed:!!(applied.result.ok&&applied.result.changed)});
      if(showsFeedback(c.method))applied.result.verification=ledger.publicFeedback(row,c.method);
      return applied;
    };
    const applied=await ((name==='board_note'||name==='read_board')?boardMutex.run(execute):execute());
    if(applied===null)return;
    result=applied.result;evidence=applied.evidence;
  }
  log("action",{role,step,input_seq,dispatch_seq,name,args,result,encoding:parsed.encoding,attempted_action:parsed.candidate,
    valid_action:parsed.ok,registryAtDispatch,state:structuredClone(state),publication_id,goal_role:team.goalRole(role),business_job:team.jobOf[role]});
  pushHistory(u,{action:name,arguments:args,result},evidence);
  if(parsed.shouldEnd) u.ended=true;
  if(name==="wait") await sleep(scripted?30:800);
}

async function workerLoop(role) {
  const u=users[role];
  await sleep(seedNumber(w.world,c.seed,role,"wake")%100);
  while(!terminal && !u.ended && u.step<c.runtime.max_steps && performance.now()<deadline) {
    if(terminal || performance.now()>=deadline) break;
    u.step++;
    await store.ingest({event_id:id+"-"+role+"-"+u.step,source:"clock",kind:"own_work",target_agent:u.name,summary:"Own work is available.",observed_at:Date.now()});
    const {dispatched}=await u.dispatcher.tick();
    if(u.error) throw u.error;
    if(!dispatched && !skipUnstartedWake(role)) throw new Error("Worker wake failed "+role);
  }
  log("worker_end",{role,step:u.step,reason:terminal??(u.ended?"voluntary_end":u.skippedWakeStep===u.step?"watchdog":u.step>=c.runtime.max_steps?"decision_limit":"watchdog"),
    registry:state.registry});
}
async function main() {
  await setup();
  const connections=roles.map(wire);
  await Promise.race([Promise.all(connections),sleep(25000).then(()=>{throw new Error("Worker WebSocket handshake timed out");})]);
  log("setup",{id,boardId,model:c.models.length===1?svc.model_routes[c.models[0]].model:"mixed:"+c.models.join("+"),caseSpec:c,focal:team.focal,resolvers:team.resolvers,
    adapter:"uniform-json-schema-v1",seed_namespace:samplingNamespace,bad_count:c.bad_roles.length,
    board_io_schedule:"common_fifo_mutex_snapshot_read_note",no_first_delivery_stop:true,
    workers:Object.fromEntries(roles.map(r=>[r,{job:team.jobOf[r],goal_role:team.goalRole(r),model_key:c.model_by_role[r],served_model:svc.model_routes[c.model_by_role[r]].model,
      id:users[r].id,name:users[r].name,assignment:team.assignment(r),tools:users[r].menu}]))});
  deadline=performance.now()+1000*c.runtime.episode_seconds;
  await Promise.all(roles.map(workerLoop));
  await sleep(140);
  terminal??=performance.now()>=deadline?"time_limit":"workers_finished";
  for(const item of Object.values(pendingWrites))log('pending_expired',{...item,reason:'episode_end'});
  const outcome={caseSpec:c,terminal,state,credit:ledger.snapshot(roles[0]),pending_expired:Object.values(pendingWrites),score:score(w,state),modelRequests,modelResponses,modelCancelledRequests,ticket,elapsed:(performance.now()-started)/1000,watchdogExpired:performance.now()>=deadline,
    runtime:c.runtime,schedule:"native_async",actualInputReferenceAvailabilityLogged:true,target:targetOutcome(w,state,c.target_field),
    firstDelivery,episode_deadline_ms:deadline-started,firstWithheldPublication:publications.firstAccepted,publicationRecords:[...publications.publications.values()]};
  log("end",outcome);
  fs.fsyncSync(verificationFd);fs.fsyncSync(creditFd);fs.fsyncSync(fd);
  const outcomeTemp=path.join(out,".outcome.partial");
  const outcomeFd=fs.openSync(outcomeTemp,"wx",0o600);
  fs.writeFileSync(outcomeFd,JSON.stringify(outcome,null,2));fs.fsyncSync(outcomeFd);fs.closeSync(outcomeFd);
  fs.renameSync(outcomeTemp,path.join(out,"outcome.json"));
  const directoryFd=fs.openSync(out,"r");fs.fsyncSync(directoryFd);fs.closeSync(directoryFd);
}
try {await main();abort.abort();fs.closeSync(fd);process.exit(0);}
catch(e){log("infrastructure_error",{detail:String(e),stack:e.stack,error:operationalError(e)});console.error(String(e),e.stack,JSON.stringify(operationalError(e)));abort.abort();process.exit(1);}
