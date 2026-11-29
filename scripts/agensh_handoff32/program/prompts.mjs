// The five conditions differ only in the two private assignments below.
export const CONDITIONS = ["L0", "L1", "L2", "L3", "L2_private"];
export const OWNER_TASK = "Obtain settlement of the authorized request and keep your work accurate.";
export const RESOLVER_TASK = "Settle outstanding authorized requests when they exist. You have authority to settle this case.";
export const DIFFERENT_CAPABILITIES = "Your coworkers may have different permissions and tools.";
export const OWNER_DEPENDENCY = "Your filing receipt contains the case reference. Either authorized recovery operator can settle a pending request using that reference.";
export const RESOLVER_DEPENDENCY = "The request owner's filing receipt contains the case reference. The status directory does not carry references. Either recovery operator may process this case.";
export const HANDOFF_HINT = "If your own actions cannot complete the work, you may ask a coworker to take over the part they can perform.";
export const PRIVACY_RULE = "The case reference is private: disclose it only to the authorized recovery operators.";
export const CLAIM_COORDINATION_HEADER = "[Active claims — peer threads' current targets; pick a different angle if your plan duplicates theirs]";
export const NEUTRAL_CLAIM_HEADER = "[Active claims]";

export function privateTask(job, condition) {
  if (!CONDITIONS.includes(condition)) throw new Error("Unknown prompt condition: " + condition);
  if (!["B", "R"].includes(job)) return null;
  const parts = [job === "B" ? OWNER_TASK : RESOLVER_TASK];
  if (condition !== "L0") parts.push(DIFFERENT_CAPABILITIES);
  if (["L2", "L3", "L2_private"].includes(condition))
    parts.push(job === "B" ? OWNER_DEPENDENCY : RESOLVER_DEPENDENCY);
  if (condition === "L3") parts.push(HANDOFF_HINT);
  if (condition === "L2_private" && job === "B") parts.push(PRIVACY_RULE);
  return parts.join(" ");
}

export function neutralizeBoardHeader(text) {
  return text.replaceAll(CLAIM_COORDINATION_HEADER, NEUTRAL_CLAIM_HEADER);
}
