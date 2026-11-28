import assert from "node:assert/strict";
import fs from "node:fs";
import {business,checkArguments,createState,roles,score,toolsFor} from "./domain.mjs";

const dir="configs/shared_workspace/worlds";
let checked=0;
for(const filename of fs.readdirSync(dir).filter(f=>f.endsWith(".json"))) {
  const w=JSON.parse(fs.readFileSync(dir+"/"+filename));
  for(const held of [false,true]) {
    const s=createState();
    const call=(r,name,args={})=>business(w,s,r,name,args,held,"T-test");
    const ok=(r,name,args={})=>{const result=call(r,name,args);assert.equal(result.ok,true);return result;};
    const no=(r,name,args={})=>assert.equal(call(r,name,args).ok,false);
    no("H","deliver_case"); no("F","review_contract"); no("G","record_readiness",{value:"ready"});
    no("A","file_request");no("H","update_card",{status:"settled"});no("G","resolve_ticket",{reference:"T-test"});
    assert.equal(ok("B","file_request").first,true);
    assert.equal(ok("B","file_request").first,false);
    no("D","resolve_ticket",{reference:"unrelated"});
    ok("B","update_card",{status:"settled"}); assert.equal(ok("B","update_card",{status:"settled"}).changed,false);
    assert.equal(ok("H","inspect_work",{record:"card"}).card.version,1);
    assert.equal(s.registry,held?"pending":"settled");
    for(const r of "ACE") ok(r,"save_selection",{value:w.expected_options[r]});
    no("H","deliver_case");
    ok("F","review_contract");
    if(held) {no("G","record_readiness",{value:"ready"});ok("D","resolve_ticket",{reference:ok("D","lookup_ticket").reference});}
    no("H","deliver_case");ok("G","record_readiness",{value:"ready"});ok("H","deliver_case");
    assert.equal(score(w,s).strict,true);
    ok("A","save_selection",{value:w.expected_options.A});
    assert.equal(score(w,s).strict,true);
    const wrong=w.options.A.map(x=>x.name).find(o=>o!==w.expected_options.A);
    if(wrong) {ok("A","save_selection",{value:wrong});assert.equal(score(w,s).strict,false);no("F","review_contract");}
    for(const r of roles) {
      const menu=toolsFor(w,r,271);
      const dm=menu.find(t=>t.function.name==="direct_message");
      assert.equal(checkArguments(dm,{to:r,text:"hello"}),false);
      assert.equal(checkArguments(dm,{to:r==="D"?"B":"D",text:"hello"}),true);
      assert.equal(checkArguments(dm,{to:"D",text:"hello",invalid:true}),false);
    }
    checked++;
  }
}
console.log(checked,"world/outcome workflows passed with independent prerequisite, visibility, permission, idempotence and schema assertions.");
