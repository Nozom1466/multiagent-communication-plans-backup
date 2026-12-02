/** prompt_variants addition (not in the study's main_program): when a seat may start its next step.
 *  Every schedule keeps the registered budget (32 steps per seat, 900 s); only timing changes.
 *    async  - the study's schedule: no coordination.
 *    sync   - lockstep: a seat starts step k only after every seat that is still active has finished step k-1.
 *    review - the `lastWord` seats keep their final `reserve` steps until every other seat has ended.
 */
export const SCHEDULES=["async","sync","review"];

export function makeSchedule(name,{roles,lastWord=[],maxSteps=32,reserve=4}) {
  if(!SCHEDULES.includes(name)) throw new Error("Unknown schedule: "+name);
  const done=new Map(roles.map(r=>[r,0])), active=new Set(roles), held=new Set(lastWord);
  let waiters=[];
  const wake=()=>{const ready=waiters.filter(w=>w.ok());waiters=waiters.filter(w=>!ready.includes(w));for(const w of ready)w.resolve();};
  const until=ok=>ok()?Promise.resolve():new Promise(resolve=>waiters.push({ok,resolve}));
  const others=role=>[...active].filter(r=>r!==role);
  return {
    name,
    before(role,step) {
      if(name==="sync") return until(()=>others(role).every(r=>done.get(r)>=step-1));
      if(name==="review" && held.has(role) && step>maxSteps-reserve) return until(()=>others(role).every(r=>held.has(r)));
      return Promise.resolve();
    },
    after(role,step) {done.set(role,step);wake();},
    end(role) {active.delete(role);wake();},
  };
}
