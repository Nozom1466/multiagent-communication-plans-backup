// prompt_variants addition: coordinated schedules leave sockets idle between steps, so they must not reuse connections.
import test from "node:test";
import assert from "node:assert/strict";
import {modelAgentOptions} from "./transport.mjs";

test("the study schedule keeps the study's keep-alive agent",()=>{
  assert.deepEqual(modelAgentOptions(undefined),{keepAlive:true,timeout:0});
  assert.deepEqual(modelAgentOptions("async"),{keepAlive:true,timeout:0});
});
test("sync and review open a fresh connection per model request",()=>{
  assert.deepEqual(modelAgentOptions("sync"),{keepAlive:false,timeout:0});
  assert.deepEqual(modelAgentOptions("review"),{keepAlive:false,timeout:0});
});
