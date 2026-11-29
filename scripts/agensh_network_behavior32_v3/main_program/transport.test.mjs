import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import {once} from "node:events";
import {performance} from "node:perf_hooks";
import {requestModelJson,operationalError,closeModelTransport} from "./transport.mjs";
import {isEpisodeDeadlineCancellation} from "./observations.mjs";

async function serverCase(handler,run) {
  const server=http.createServer(handler);
  server.listen(0,"127.0.0.1");await once(server,"listening");
  try {await run("http://127.0.0.1:"+server.address().port,server);}
  finally {closeModelTransport();server.closeAllConnections();await new Promise(r=>server.close(r));}
}

test("JSON body, content type, UTF-8, BOM, success status and Token match original semantics",async()=>{
  const body={model:"phi-local",messages:[{role:"user",content:"原样 body"}],seed:123,max_completion_tokens:512};
  let count=0;
  await serverCase((req,res)=>{
    count++;assert.equal(req.method,"POST");assert.equal(req.url,"/v1/chat/completions");
    assert.equal(req.headers["content-type"],"application/json");let payload="";
    req.on("data",c=>payload+=c);req.on("end",()=>{
      assert.equal(payload,JSON.stringify(body));assert.equal(req.headers["content-length"],String(Buffer.byteLength(payload)));
      res.writeHead(201,{"Content-Type":"application/json",Token:"local-token"});res.end('\ufeff{"answer":"原样"}');
    });
  },async url=>assert.deepEqual(await requestModelJson(url+"/v1/chat/completions",body,500),{data:{answer:"原样"},token:"local-token"}));
  assert.equal(count,1);
});

test("delayed headers and chunked body remain eligible within budget",async()=>{
  await serverCase((_req,res)=>setTimeout(()=>{
    res.writeHead(200,{"Content-Type":"application/json"});res.write('{"ok":');setTimeout(()=>res.end('true}'),40);
  },70),async url=>{
    const began=performance.now();assert.deepEqual(await requestModelJson(url,{},500),{data:{ok:true},token:null});
    assert(performance.now()-began>=100);
  });
});

test("remaining budget aborts real request before headers and never retries",async()=>{
  let count=0,closed=false;
  await serverCase((req,res)=>{count++;res.on("close",()=>{closed=true;});},async url=>{
    const began=performance.now(),deadline=began+60;
    await assert.rejects(requestModelJson(url,{},60),error=>{
      assert.equal(error.name,"TimeoutError");assert(isEpisodeDeadlineCancellation(error,performance.now(),deadline));return true;
    });
    assert(performance.now()-began<400);
    await new Promise(r=>setTimeout(r,20));assert(closed);assert.equal(count,1);
  });
});

test("remaining budget also aborts a partially received response body",async()=>{
  let closed=false;
  await serverCase((_req,res)=>{
    res.on("close",()=>{closed=true;});res.writeHead(200,{"Content-Type":"application/json"});res.write('{"unfinished":');
  },async url=>{
    await assert.rejects(requestModelJson(url,{},60),{name:"TimeoutError"});
    await new Promise(r=>setTimeout(r,20));assert(closed);
  });
});

test("connection reset is a transport error, not deadline cancellation or retry",async()=>{
  let count=0;
  await serverCase(req=>{count++;req.socket.destroy();},async url=>{
    await assert.rejects(requestModelJson(url,{},500),error=>{
      assert.equal(error.code,"ECONNRESET");assert(!isEpisodeDeadlineCancellation(error,0,500));return true;
    });assert.equal(count,1);
  });
});

test("reset after partial body cannot be accepted as valid JSON",async()=>{
  await serverCase((_req,res)=>{
    res.writeHead(200,{"Content-Type":"application/json"});res.write('{"partial":');setTimeout(()=>res.destroy(),15);
  },async url=>await assert.rejects(requestModelJson(url,{},500),error=>{
    assert.equal(error.code,"ECONNRESET");return true;
  }));
});

test("non2xx preserves pathname/status and bounded original error body",async()=>{
  await serverCase((_req,res)=>{res.writeHead(503);res.end("x".repeat(500));},async url=>{
    await assert.rejects(requestModelJson(url+"/v1/chat/completions",{},500),error=>{
      assert.equal(error.message,"POST /v1/chat/completions HTTP 503 "+"x".repeat(425));assert.equal(error.status_code,503);return true;
    });
  });
});

test("successful HTTP with invalid JSON remains a parsing failure",async()=>{
  await serverCase((_req,res)=>{res.writeHead(200);res.end("not JSON");},async url=>{
    await assert.rejects(requestModelJson(url,{},500),{name:"SyntaxError"});
  });
});

test("operational cause/errno is retained and circular causes are bounded",()=>{
  const cause=Object.assign(new Error("socket failed"),{code:"ECONNRESET",syscall:"read"});
  const top=new TypeError("fetch failed",{cause});
  assert.deepEqual(operationalError(top),{name:"TypeError",message:"fetch failed",cause:{name:"Error",message:"socket failed",code:"ECONNRESET",syscall:"read"}});
  cause.cause=top;assert.equal(operationalError(top).cause.cause.message,"[circular error cause]");
});

test("invalid budgets and protocols fail without opening requests",async()=>{
  for(const budget of [0,-1,1.5,Infinity])await assert.rejects(requestModelJson("http://127.0.0.1:1",{},budget),RangeError);
  await assert.rejects(requestModelJson("file:///tmp/model",{},500),TypeError);
});
