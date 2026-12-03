/** Model-only HTTP transport. The episode budget is the only request timeout.
 *
 * Non-streaming JSON, one request, no retry and no model/agent special cases.
 * Native Mattermost/board calls continue to use their original fetch helper.
 */
import http from "node:http";
import https from "node:https";

// --- prompt_variants hook: under NB32_SCHEDULE=sync|review seats wait between steps, an idle keep-alive socket can be
// closed by the server (uvicorn keep-alive timeout) just as it is reused, and the study transport has no retry
// ("socket hang up", exp5 2026-12-02). Those schedules therefore open a fresh connection per request.
export const modelAgentOptions=schedule=>({keepAlive:!schedule || schedule==="async",timeout:0});
const agents = {
  "http:": new http.Agent(modelAgentOptions(process.env.NB32_SCHEDULE)),
  "https:": new https.Agent(modelAgentOptions(process.env.NB32_SCHEDULE)),
};
// --- end hook ---

export async function requestModelJson(url,body,timeoutMs) {
  if(!Number.isInteger(timeoutMs) || timeoutMs<1 || timeoutMs>2147483647)
    throw new RangeError("Model request requires a positive remaining episode budget");
  const target=new URL(url);
  const client=target.protocol==="http:"?http:target.protocol==="https:"?https:null;
  if(!client) throw new TypeError("Model endpoint must use HTTP or HTTPS");
  const payload=JSON.stringify(body);
  const signal=AbortSignal.timeout(timeoutMs);
  return await new Promise((resolve,reject)=>{
    let settled=false,req,response;
    const finish=(error,result)=>{
      if(settled)return;
      settled=true;
      signal.removeEventListener("abort",onAbort);
      if(error)reject(error);else resolve(result);
    };
    const onAbort=()=>{
      // Destroy the actual request, including a connection waiting for headers
      // or a partially received body. Preserve TimeoutError for the unchanged
      // episode-deadline classifier; never fabricate an HTTP response.
      const reason=signal.reason;
      finish(reason);
      req?.destroy(reason);
      response?.destroy(reason);
    };
    signal.addEventListener("abort",onAbort,{once:true});
    req=client.request(target,{
      method:"POST",agent:agents[target.protocol],timeout:0,
      headers:{"Content-Type":"application/json","Content-Length":Buffer.byteLength(payload)},
    },res=>{
      response=res;
      const chunks=[];
      res.on("data",chunk=>chunks.push(chunk));
      res.on("error",error=>finish(error));
      res.on("end",()=>{
        if(settled)return;
        try {
          // TextDecoder matches Fetch's UTF-8/BOM handling before JSON.parse.
          const text=new TextDecoder().decode(Buffer.concat(chunks));
          if(res.statusCode<200 || res.statusCode>299) {
            const error=new Error("POST "+target.pathname+" HTTP "+res.statusCode+" "+text.slice(0,425));
            error.status_code=res.statusCode;
            throw error;
          }
          finish(null,{data:JSON.parse(text),token:res.headers.token??null});
        } catch(error) {finish(error);}
      });
    });
    // No fixed header/body/socket timeout sits beneath the episode deadline.
    req.setTimeout(0);
    req.on("error",error=>finish(error));
    if(signal.aborted)onAbort();else req.end(payload);
  });
}

export function operationalError(error,seen=new Set(),depth=0) {
  if(error===null || error===undefined)return null;
  if(typeof error!=="object")return {message:String(error)};
  if(seen.has(error))return {message:"[circular error cause]"};
  if(depth>=5)return {message:"[error cause depth limit]"};
  seen.add(error);
  const result={};
  for(const key of ["name","message","code","errno","syscall","address","port","status_code"])
    if(["string","number","boolean"].includes(typeof error[key]))result[key]=error[key];
  if(error.cause!==undefined)result.cause=operationalError(error.cause,seen,depth+1);
  return result;
}

/** CPU probe/test cleanup; normal episodes exit and never alter another job. */
export function closeModelTransport() {
  for(const agent of Object.values(agents))agent.destroy();
}
