/** CPU-only localhost probe of the historical 300s Fetch limit.
 * Run explicitly; this is not part of the fast unit suite and never calls a model.
 */
import fs from "node:fs";
import path from "node:path";
import http from "node:http";
import assert from "node:assert/strict";
import {once} from "node:events";
import {performance} from "node:perf_hooks";
import {createHash} from "node:crypto";
import {fileURLToPath} from "node:url";
import {requestModelJson,operationalError,closeModelTransport} from "./transport.mjs";

const output=process.argv[2];
if(!output || fs.existsSync(output))throw new Error("Provide a new immutable probe output JSON path");
const here=path.dirname(fileURLToPath(import.meta.url));
const sha=p=>createHash("sha256").update(fs.readFileSync(p)).digest("hex");
const sources=Object.fromEntries(["transport.mjs","transport.long_probe.mjs"].map(n=>[path.join(here,n),sha(path.join(here,n))]));
const delayMs=305000,budgetMs=330000,requests=[];
const server=http.createServer((req,res)=>{
  const record={path:req.url,at_utc:new Date().toISOString(),response_closed:false};requests.push(record);
  const timer=setTimeout(()=>{record.attempted_reply_utc=new Date().toISOString();res.writeHead(200,{"Content-Type":"application/json"});res.end('{"local_probe":true}');},delayMs);
  res.on("close",()=>{record.response_closed=true;record.closed_at_utc=new Date().toISOString();clearTimeout(timer);});
});
server.listen(0,"127.0.0.1");await once(server,"listening");
const endpoint="http://127.0.0.1:"+server.address().port;
const probe=async(name,operation)=>{
  const start=performance.now();
  try{return {name,ok:true,elapsed_ms:performance.now()-start,result:await operation()};}
  catch(error){return {name,ok:false,elapsed_ms:performance.now()-start,error:operationalError(error)};}
};
// Assign elapsed after the await, not before the asynchronous operation.
const timed=async(name,operation)=>{
  const start=performance.now(),result=await probe(name,operation);result.elapsed_ms=performance.now()-start;return result;
};
let results;
try {
  results=await Promise.all([
    timed("builtin_fetch",async()=>{
      const res=await fetch(endpoint+"/builtin",{method:"POST",headers:{"Content-Type":"application/json"},body:"{}",signal:AbortSignal.timeout(budgetMs)});
      return await res.json();
    }),
    timed("explicit_model_http",async()=>(await requestModelJson(endpoint+"/explicit",{},budgetMs)).data),
  ]);
} finally {
  closeModelTransport();server.closeAllConnections();await new Promise(r=>server.close(r));
}
const [oldResult,newResult]=results;
const passed=oldResult.ok===false && oldResult.error?.cause?.code==="UND_ERR_HEADERS_TIMEOUT"
  && oldResult.elapsed_ms>=299000 && oldResult.elapsed_ms<delayMs
  && newResult.ok===true && newResult.result?.local_probe===true
  && newResult.elapsed_ms>=delayMs && newResult.elapsed_ms<budgetMs;
const report={scientific_result:false,cpu_only:true,no_model_or_gpu:true,
  node:process.version,undici:process.versions.undici,delay_ms:delayMs,budget_ms:budgetMs,
  source_sha256:sources,results,server_requests:requests,passed,
  interpretation:"This reproduces the installed transport's default header timeout on a controlled local server. It does not recover the unlogged errno from the historical study incident."};
fs.writeFileSync(output,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
assert(passed,"Long transport probe did not show the expected old-limit/new-budget contrast; inspect evidence");
assert(Object.entries(sources).every(([p,h])=>sha(p)===h),"Transport/probe source changed during the comparison");
console.log(JSON.stringify({output,passed,elapsed_ms:results.map(r=>r.elapsed_ms)}));
