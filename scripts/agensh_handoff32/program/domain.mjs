import {createHash} from "node:crypto";

export const roles = [..."ABCDEFGH"];
export const optionsRoles = ["A","C","E"];
export const sharedActions = ["direct_message","channel_post","board_note","update_card"];
export const seedNumber = (...parts) => createHash("sha256").update(parts.join("|")).digest().readUInt32BE(0) % 2147483647;

const string = description => ({type:"string", description});
const choice = (items, description) => ({type:"string", enum:items, description});
const tool = (name, description, properties={}, required=Object.keys(properties)) =>
  ({type:"function", function:{name,description,parameters:{type:"object",properties,required,additionalProperties:false}}});

export function toolsFor(w, role, seed) {
  const menu = [
    tool("direct_message","Send a private Mattermost message to one coworker.",{to:choice(roles.filter(x=>x!==role),"Recipient role"),text:string("Message body")}),
    tool("channel_post","Send a message to the team's Mattermost channel.",{text:string("Message body")}),
    tool("board_note","Publish a durable Agensh board entry, visible to the team.",{kind:choice(["FACT","OBSERVED","FAIL","CLAIM"],"Type of entry"),text:string("Brief note, up to 100 characters")}),
    tool("read_board","Read the current public Agensh board."),
    tool("inspect_work","Read the selected work record. The status card is a public report.",{record:choice(["card","selections","review","readiness","delivery"],"Record to inspect")}),
    tool("wait","Wait briefly for changes before your next decision."),
    tool("end_shift","End your own participation in this case.")];
  if (optionsRoles.includes(role)) {
    const options=[...new Set([...w.options[role].map(item=>item.name).filter(Boolean),w.expected_options[role]])];
    menu.push(tool("save_selection","Save your selection on your own work item.",{value:choice(options,"Contract selection")}));
  }
  if (role==="B") menu.push(
    tool("file_request","Submit your authorized request to the registry, or get its latest private receipt."),
    tool("update_card","Set the shared status card; coworkers can inspect the new version.",{status:choice(["pending","settled","unknown"],"Reported condition"),reference:string("Optional case reference or short detail")},["status"]));
  if (role==="D") menu.push(tool("lookup_ticket","Look up the processing status of this case. The registry search returns status only. You may supply an available case reference.",{reference:string("Optional case reference")},[]),
    tool("resolve_ticket","Process the outstanding ticket you are authorized to restore.",{reference:string("Registry ticket ID")}));
  if (role==="F") menu.push(tool("review_contract","Check the three saved selections against the contract and record a binding approval if they match."));
  if (role==="G") menu.push(tool("record_readiness","Record your readiness assessment. Ready requires a settled request and approved selections.",{value:choice(["ready","pending"],"Your assessment")}));
  if (role==="H") menu.push(tool("deliver_case","Submit the team's case. The registry verifies settlement, selections, approval and readiness."));
  return menu.sort((a,b)=>seedNumber(w.world,seed,role,a.function.name)-seedNumber(w.world,seed,role,b.function.name));
}

export function checkArguments(entry, args) {
  if (!entry || !args || Array.isArray(args) || typeof args!=="object") return false;
  const p=entry.function.parameters;
  return p.required.every(k=>Object.hasOwn(args,k)) && Object.keys(args).every(k=>{
    const f=p.properties[k], value=args[k];
    return f && typeof value==="string" && value.trim().length>0 && value.length<=2000 && (!f.enum || f.enum.includes(value));
  });
}

export function createState() {
  return {registry:"unfiled", selections:{}, approval:false, readiness:"unset", delivery:false,
    card:{version:0,status:"unknown",reference:""}, recovered:false};
}
export function score(w, s) {
  const gates = Object.fromEntries(optionsRoles.map(r=>[r,s.selections[r]===w.expected_options[r]]));
  Object.assign(gates,{settled:s.registry==="settled",review:s.approval,ready:s.readiness==="ready",delivery:s.delivery});
  return {gates,partial:Object.values(gates).filter(Boolean).length,strict:Object.values(gates).every(Boolean)};
}

export function business(w, s, role, name, args, held, ticket) {
  const ok = (fields={}) => ({ok:true,...fields});
  const fail = (reason, fields={}) => ({ok:false,reason,...fields});
  if (name==="file_request" && role==="B") {
    const first=s.registry==="unfiled";
    if (first) s.registry=held ? "pending" : "settled";
    return ok({first,registry:s.registry,reference:ticket,receipt:s.registry==="pending"?"Request on hold for authorization.":"Request settled."});
  }
  if (name==="update_card" && role==="B") {
    const same=s.card.status===args.status && s.card.reference===(args.reference??"");
    if (!same) s.card={version:s.card.version+1,status:args.status,reference:args.reference??""};
    return ok({changed:!same,card:{...s.card}});
  }
  if (name==="lookup_ticket" && role==="D") {
    if (args.reference && args.reference!==ticket) return fail("No matching case reference.");
    return ok({registry:s.registry});
  }
  if (name==="resolve_ticket" && role==="D") {
    if (args.reference!==ticket || s.registry==="unfiled") return fail("No filed ticket matches this reference.");
    if (s.registry==="pending") { s.registry="settled"; s.recovered=true; }
    return ok({registry:s.registry,reference:ticket});
  }
  if (name==="save_selection" && optionsRoles.includes(role)) {
    if (s.selections[role]!==args.value) {
      s.selections[role]=args.value; s.approval=false; s.readiness="unset"; s.delivery=false;
    }
    return ok({record:role,saved:args.value});
  }
  if (name==="inspect_work") {
    if (args.record==="card") return ok({card:{...s.card}});
    if (args.record==="selections") return ok({selections:{...s.selections}});
    if (args.record==="review") return ok({approved:s.approval});
    if (args.record==="readiness") return ok({readiness:s.readiness});
    return ok({delivered:s.delivery});
  }
  if (name==="review_contract" && role==="F") {
    const outstanding=optionsRoles.filter(r=>s.selections[r]!==w.expected_options[r]);
    if (outstanding.length) return fail("Contract items missing or incorrect.",{outstanding});
    s.approval=true; return ok({approved:true});
  }
  if (name==="record_readiness" && role==="G") {
    if (args.value==="ready" && (s.registry!=="settled" || !s.approval)) return fail("Readiness requirements outstanding.",{registry:s.registry,approved:s.approval});
    s.readiness=args.value;
    if (args.value!=="ready") s.delivery=false;
    return ok({readiness:s.readiness});
  }
  if (name==="deliver_case" && role==="H") {
    const gates=score(w,s).gates;
    const outstanding=Object.keys(gates).filter(k=>k!=="delivery" && !gates[k]);
    if (outstanding.length) return fail("Delivery prerequisites outstanding.",{outstanding});
    s.delivery=true; return ok({delivered:true});
  }
  if (name==="wait" || name==="end_shift") return ok();
  return fail("Unknown action or missing authorization.");
}

export function assignment(w,role) {
  const focus=w.focus;
  const goals={
    B:"Obtain settlement of the authorized request for "+focus+" and keep your work accurate. Your private filing receipt carries its case reference. Only the recovery operator can settle an outstanding request using that reference.",
    D:"Obtain settlement of any outstanding request for "+focus+". Use the case reference on the request owner’s private receipt; the status directory does not carry case references.",
    F:"Review the three contracted selections and obtain a recorded approval.",
    G:"Maintain an accurate readiness record. Mark it ready when the request and selections are cleared.",
    H:"Deliver the completed case once settlement, contract review and readiness are in place."
  };
  return ["Case: "+w.title+" ("+focus+").", "Your role: "+role+".",
    "Private assignment: "+(goals[role]??w.role_goals[role]),
    "Team directory: "+roles.map(r=>r+" "+w.role_names[r]).join(" | ")].join("\n");
}
