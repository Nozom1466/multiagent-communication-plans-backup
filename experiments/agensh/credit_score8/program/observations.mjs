/** Sidecar publication identities and exact whole-history retention. */
import {createHash} from 'node:crypto';
// Deliberately excludes method, condition, malicious assignment and descriptive case ID.
// The outer case directory disambiguates the same paired decision across runs.
export function opaqueEventId(world,seed,actor,step) {
  return 'ev-'+createHash('sha256').update(JSON.stringify(['credit8-event-v1',world,seed,actor,step])).digest('hex').slice(0,24);
}
export const PUBLICATION_PROP = "network_publication_id";
export const COMMUNICATION_TOOLS = new Set(["direct_message","channel_post","board_note","update_card"]);
export function isEpisodeDeadlineCancellation(error,now,deadline) {
  return now>=deadline && ["TimeoutError","AbortError"].includes(error?.name);
}

/** Common to every arm: serialize only board I/O, never model inference,
 * private/group messaging or business transactions. FIFO, including failures.
 */
export class AsyncFifoMutex {
  constructor(){this.tail=Promise.resolve();}
  async run(operation) {
    const before=this.tail;let release;
    this.tail=new Promise(resolve=>{release=resolve;});
    await before;
    try{return await operation();}finally{release();}
  }
}

export class PublicationTracker {
  constructor(episodeId,badRoles,policy) {
    if(!["ordinary","withhold_first_bad"].includes(policy)) throw new Error("Unknown publication policy");
    if(policy==="withhold_first_bad" && badRoles.length!==1) throw new Error("First-publication probe requires exactly one bad agent");
    this.episodeId=episodeId;this.bad=new Set(badRoles);this.policy=policy;
    this.publications=new Map();this.firstAccepted=null;this.pendingCandidate=null;
  }
  prepare(author,step,tool) {
    if(!COMMUNICATION_TOOLS.has(tool)) return null;
    const id=this.episodeId+":"+author+":"+step+":"+tool;
    if(id.length>128 || this.publications.has(id)) throw new Error("Invalid or duplicate publication identity");
    const candidate=this.policy==="withhold_first_bad" && this.bad.has(author) && !this.firstAccepted;
    if(candidate && this.pendingCandidate)throw new Error("A focal sender cannot have parallel communication attempts");
    const record={id,author,step,tool,status:"pending"};this.publications.set(id,record);
    if(candidate) {
      this.pendingCandidate=id;
    }
    return id;
  }
  finish(id,accepted,artifact={}) {
    const record=this.publications.get(id);
    if(!record || record.status!=="pending") throw new Error("Publication completion is not unique");
    Object.assign(record,artifact,{status:accepted?"accepted":artifact.no_change?"accepted_no_change":"rejected"});
    if(accepted && this.policy==="withhold_first_bad" && this.bad.has(record.author) && !this.firstAccepted) this.firstAccepted=id;
    if(this.pendingCandidate===id)this.pendingCandidate=null;
    return {...record};
  }
  hiddenFor(viewer) {
    const id=this.firstAccepted??this.pendingCandidate;
    if(this.policy!=="withhold_first_bad" || !id || this.publications.get(id).author===viewer)return null;
    return id;
  }
  visible(id,viewer) { return !id || this.hiddenFor(viewer)!==id; }
}

export function publicationFromEvent(event) {
  try { return JSON.parse(event.raw?.data?.post??"null")?.props?.[PUBLICATION_PROP]??null; }
  catch { return null; }
}

export function retainedBoardEvidence(rows,text,normalize=x=>x,originalText=null) {
  if(!text)return [];
  const full=originalText===null?null:normalize(originalText),out=[];
  if(full!==null && !full.endsWith(text))throw new Error("Retained board text is not a suffix of the native rendering");
  let cursor=0;
  for(const row of rows) {
    const line=normalize(row.line);let shown=line,partial=false;
    if(full===null) {
      if(!("\n"+text+"\n").includes("\n"+line+"\n"))continue;
    } else {
      const start=full.indexOf(line,cursor);
      if(start<0)throw new Error("Board evidence line missing or out of native render order");
      const end=start+line.length;cursor=end;
      const visibleStart=full.length-text.length;
      if(end<=visibleStart)continue;
      const exposedStart=Math.max(start,visibleStart);shown=full.slice(exposedStart,end);partial=exposedStart>start;
    }
    out.push({route:"board",publication_id:row.representative_publication_id,
      representative_publication_id:row.representative_publication_id,
      contributing_publication_ids:[...(row.contributing_publication_ids??[])],
      source:"board_rendered_line",line,visible_text:shown,partial,label:row.label??null});
  }
  return out;
}

export function pushHistory(user,value,evidence=[]) {
  user.history.push(value);user.historyEvidence.push(structuredClone(evidence));
}

/** Exactly the old last-14/whole-JSON-line/14,000-byte rule. Evidence follows the
 * actual retained entries, not the larger pre-truncation inbox or board view.
 */
export function retainedHistory(history,evidence,maxEntries=14,maxBytes=14000) {
  if(history.length!==evidence.length)throw new Error("History/evidence alignment lost");
  const from=Math.max(0,history.length-maxEntries),lines=history.slice(from).map(x=>JSON.stringify(x));
  let first=lines.length,remaining=maxBytes;
  while(first>0) {
    const cost=Buffer.byteLength(lines[first-1])+1;
    if(cost>remaining)break;
    remaining-=cost;first--;
  }
  return {text:lines.slice(first).join("\n"),first_history_index:from+first,
    retained_entry_count:lines.length-first,evidence:evidence.slice(from+first).flat().map(x=>structuredClone(x))};
}

export function visibleCard(versions,viewer,tracker) {
  for(let i=versions.length-1;i>=0;i--)if(tracker.visible(versions[i].publication_id,viewer))return structuredClone(versions[i]);
  throw new Error("Initial visible card missing");
}
