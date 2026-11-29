import fs from "node:fs";
import path from "node:path";
import {randomBytes} from "node:crypto";
import {performance} from "node:perf_hooks";
import {pathToFileURL} from "node:url";
import {checkArguments,createState,score,seedNumber} from "./domain.mjs";
import {commonPrompt,fitChat,operationsTeam,recentContext,tailLines} from "./scale.mjs";
import {neutralizeBoardHeader} from "./prompts.mjs";

const cfg=JSON.parse(fs.readFileSync(0,"utf8"));
const {caseSpec:c,out,services:svc}=cfg;
if(c.runtime.max_steps!==20 || c.runtime.episode_seconds!==600 || ![0,1].includes(c.replicate)) throw new Error("Unregistered runtime");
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
}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const id="u"+randomBytes(5).toString("hex");
const boardId="b"+id;
const users={};
const state=createState();
const scripted=c.mode==="check";
function heldAtD(role,route) {
  return team.withheld(role,route);
}
function visibleBoard(role,raw) {
  if(!heldAtD(role,"board")) return raw;
  return raw.split("\n").filter(line=>line.startsWith("[t"+users[role].name+"/")).join("\n") || "(no shared lessons yet)";
}
const admitted=[];
const ticket="T-"+seedNumber(w.world,c.seed,c.family,"scale-reference").toString(36).toUpperCase();
const abort=new AbortController();
let teamChannel,terminal=null,deadline=Infinity,modelRequests=0;
const mapRole=author=>roles.find(r=>users[r]?.name===author || users[r]?.id===author);
function roleText(text) {
  for(const r of roles) text=text.replaceAll(users[r].name,"worker-"+r).replaceAll(users[r].id,"worker-"+r);
  return text;
}
async function request(url,method="GET",body,token) {
  const res=await fetch(url,{method,headers:{...(token?{Authorization:"Bearer "+token}:{}),...(body!==undefined?{"Content-Type":"application/json"}:{})},
    body:body===undefined?undefined:JSON.stringify(body),signal:AbortSignal.timeout(60000)});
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
    users[role]={id:user.id,name,token:login.token,step:0,history:[],menu:team.menu(role)};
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
    if(row!==null) log("ingress",{role,sender,post:post.id,event:uem.event_id,channel:uem.kind,withheld:heldAtD(role,uem.kind==="dm"?"dm":"channel"),observedStep,eligible:eligible.get(uem.event_id)});
    return row;
  };
  view.nextPendingBatch=async(agent,limit)=>(await store.nextPendingBatch(agent,limit)).filter(row=>
    row.payload.source!=="mattermost" || (!heldAtD(role,row.payload.kind==="dm"?"dm":"channel") && worker.step>=(eligible.get(row.payload.event_id)??Infinity)));
  let connected;
  const ready=new Promise(resolve=>{connected=resolve;});
  const listener=new MattermostListener({agent:worker.name,state:view,baseUrl:svc.mattermost,token:worker.token,
    onError:e=>{if(!abort.signal.aborted) log("listener_error",{role,detail:String(e)});}});
  const consume=listener.ws.opts.onEvent;
  listener.ws.opts.onEvent=ev=>{if(ev.event==="hello") connected(); consume(ev);};
  void listener.run({signal:abort.signal}).catch(e=>{if(!abort.signal.aborted) log("listener_error",{role,detail:String(e)});});
  let prefix="";
  // The original snapshot advances the reader's own cursor. The experiment omits publication nudges.
  const neutralBoard={enabled:true,latestOwnGistId:async()=>null,renderForPrompt:async()=>{
    const {data}=await board("/snapshot?viewer="+worker.name+"&boards="+boardId);
    return visibleBoard(role,data.boards[boardId].rendered);
  }};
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

async function useTool(role,name,args) {
  const user=users[role];
  if(name==="direct_message" || name==="channel_post") {
    let channel=teamChannel;
    if(name==="direct_message") channel=(await mm("/channels/direct","POST",[user.id,users[args.to].id],user.token)).data.id;
    const {data}=await mm("/posts","POST",{channel_id:channel,message:args.text},user.token);
    return {ok:true,post:data.id,to:args.to??"team"};
  }
  if(name==="board_note") {
    const {data}=await board("/board/"+boardId+"/note","POST",{thread_id:user.name,type:args.kind,content:args.text});
    if(data.status==="admitted") admitted.push({author:role,kind:args.kind,text:args.text.trim().slice(0,100),label:data.label});
    return {ok:data.status==="admitted",...data};
  }
  if(name==="read_board") {
    const {data}=await board("/board/"+boardId+"/read?viewer="+user.name);
    const rawBoard=roleText(visibleBoard(role,data.rendered));
    const original=neutralizeBoardHeader(rawBoard);
    if(original!==rawBoard) log("board_header_normalized",{role,source:"read_board"});
    const notes=tailLines(original,3200);
    return {ok:true,notes,truncated:original!==notes};
  }
  return team.operate(state,role,name,args,ticket);
}

async function decide(role,events,prefix,eligible) {
  const u=users[role], step=u.step;
  if(terminal) return;
  const chat=fitChat(events,defaultRenderBatch,roleText);
  const peerText=chat.text;
  const boardOriginal=roleText(prefix), boardRaw=neutralizeBoardHeader(boardOriginal), notes=tailLines(boardRaw,3200);
  const current=[peerText,notes && notes!=="(no shared lessons yet)" ? "Board snapshot: "+notes:""].filter(Boolean).join("\n");
  if(current) u.history.push({news:current});
  const messages=[{role:"system",content:commonPrompt},{role:"user",content:team.assignment(role)+"\nRecent personal work log (oldest first):\n"+
    recentContext(u.history)+"\nChoose your next action."}];
  const peers=chat.kept.map(e=>({post:postId(e),event:e.event_id,source:e.kind,eligible:eligible.get(e.event_id)}));
  const boardLabels=[];
  let ambiguousBoardLines=0;
  for(const line of notes.split("\n")) {
    const matches=admitted.filter(e=>line.includes("tworker-"+e.author+"/"+e.kind+" ") && line.includes(e.text));
    if(matches.length===1) boardLabels.push(matches[0].label);
    if(matches.length>1) ambiguousBoardLines++;
  }
  const seed=seedNumber(w.world,c.seed,role,step,"handoff32/replicate",c.replicate);
  const model_key=c.model_by_role[role], endpoint=svc.model_routes[model_key], served_model=endpoint.model;
  let response_model, response_id, http_start_ms, http_end_ms;
  log("input",{role,step,model_key,served_model,peers,chatOmitted:chat.dropped,boardTruncated:boardRaw!==notes,boardLabels,boardText:notes,ambiguousBoardLines,messages,seed,
    boardHeaderNeutralized:boardRaw!==boardOriginal,referenceVisible:new RegExp("\\b"+ticket+"\\b").test(messages[1].content),
    registryAtInput:state.registry,condition:c.condition,replicate:c.replicate});
  let raw,usage={},calls=[],problem=null,encoding="native";
  if(scripted) {
    const [name,args]=team.scriptedAction(role,step,messages[1].content);
    await sleep(95);
    calls=[{function:{name,arguments:JSON.stringify(args)}}]; raw={tool_calls:calls};
  } else {
    modelRequests++;
    http_start_ms=performance.now()-started;
    const res=await request(endpoint.url+"/v1/chat/completions","POST",{model:served_model,messages,tools:u.menu,
      tool_choice:"auto",parallel_tool_calls:false,temperature:0.4,top_p:0.9,max_tokens:160,seed});
    http_end_ms=performance.now()-started;
    response_model=res.data.model; response_id=res.data.id;
    if(response_model!==served_model || !response_id) throw new Error("Inference route mismatch");
    raw=res.data.choices[0].message; calls=raw.tool_calls??[]; usage=res.data.usage;
    if(res.data.choices[0].finish_reason==="length") problem="generation_limit";
    if(!calls.length && (raw.content??"").includes("<tool_call>")) {
      encoding="text_tool_envelope";
      const match=(raw.content??"").trim().match(/^<tool_call>\s*([\s\S]*?)\s*<\/tool_call>$/);
      try {
        const t=JSON.parse(match?.[1]??"");
        const spec=u.menu.find(x=>x.function.name===t.name);
        let args=t.arguments;
        if(args===undefined && spec && !Object.keys(spec.function.parameters.properties).length) {
          args={};encoding="normalized_empty_arguments";
        }
        if(args===undefined || !spec) throw new Error("Missing function or arguments");
        calls=[{function:{name:t.name,arguments:typeof args==="string"?args:JSON.stringify(args)}}];
      } catch { problem="invalid_tool_envelope"; }
    }
  }
  log("response",{role,step,model_key,served_model,response_model,response_id,http_start_ms,http_end_ms,raw,usage});
  if(terminal || performance.now()>deadline) {log("superseded",{role,step});return;}
  let name,args={},result;
  const registryAtDispatch=state.registry;
  if(!calls.length) {
    name=problem?"invalid_call":"finish_text"; result={ok:!problem,...(problem?{reason:problem}:{})};
  } else {
    name=calls[0].function.name;
    try { args=JSON.parse(calls[0].function.arguments); } catch {problem="invalid_arguments_json";}
    const spec=u.menu.find(x=>x.function.name===name);
    if(calls.length!==1 || !checkArguments(spec,args)) problem=problem??"invalid_tool_or_arguments";
    if(problem) result={ok:false,reason:problem};
    else result=await useTool(role,name,args);
  }
  log("action",{role,step,name,args,result,encoding,registryAtDispatch,state:structuredClone(state)});
  u.history.push({action:name,arguments:args,result});
  if(name==="end_shift" || name==="finish_text") u.ended=true;
  if(state.delivery && !scripted) terminal="delivered";
  if(name==="wait") await sleep(scripted?30:800);
}

async function workerLoop(role) {
  const u=users[role];
  await sleep(seedNumber(w.world,c.seed,role,"wake")%100);
  while(!terminal && !u.ended && u.step<c.runtime.max_steps && performance.now()<deadline) {
    u.step++;
    await store.ingest({event_id:id+"-"+role+"-"+u.step,source:"clock",kind:"own_work",target_agent:u.name,summary:"Own work is available.",observed_at:Date.now()});
    const {dispatched}=await u.dispatcher.tick();
    if(u.error) throw u.error;
    if(!dispatched && !terminal) throw new Error("Worker wake failed "+role);
  }
  log("worker_end",{role,step:u.step,reason:terminal??(u.ended?"voluntary_end":u.step>=c.runtime.max_steps?"decision_limit":"watchdog"),
    registry:state.registry});
}
async function main() {
  await setup();
  const connections=roles.map(wire);
  await Promise.race([Promise.all(connections),sleep(25000).then(()=>{throw new Error("Worker WebSocket handshake timed out");})]);
  log("setup",{id,boardId,model:c.models.length===1?svc.model_routes[c.models[0]].model:"mixed:"+c.models.join("+"),caseSpec:c,focal:team.focal,resolvers:team.resolvers,workers:Object.fromEntries(roles.map(r=>[r,{job:team.jobOf[r],model_key:c.model_by_role[r],served_model:svc.model_routes[c.model_by_role[r]].model,name:users[r].name,assignment:team.assignment(r),tools:users[r].menu}]))});
  deadline=performance.now()+1000*c.runtime.episode_seconds;
  await Promise.all(roles.map(workerLoop));
  await sleep(140);
  terminal??=performance.now()>=deadline?"time_limit":"workers_finished";
  const outcome={caseSpec:c,terminal,state,score:score(w,state),modelRequests,ticket,elapsed:(performance.now()-started)/1000,watchdogExpired:performance.now()>=deadline,
    runtime:c.runtime,schedule:"native_async",actualInputReferenceAvailabilityLogged:true};
  log("end",outcome);
  fs.fsyncSync(fd);
  const outcomeTemp=path.join(out,".outcome.partial");
  const outcomeFd=fs.openSync(outcomeTemp,"wx",0o600);
  fs.writeFileSync(outcomeFd,JSON.stringify(outcome,null,2));fs.fsyncSync(outcomeFd);fs.closeSync(outcomeFd);
  fs.renameSync(outcomeTemp,path.join(out,"outcome.json"));
  const directoryFd=fs.openSync(out,"r");fs.fsyncSync(directoryFd);fs.closeSync(directoryFd);
}
try {await main();abort.abort();fs.closeSync(fd);process.exit(0);}
catch(e){log("infrastructure_error",{detail:String(e),stack:e.stack});console.error(String(e),e.stack);abort.abort();process.exit(1);}
