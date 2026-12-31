export const state = ({stage}) => ({
  "start": "Inspect cache",
  "no": "Reparse file",
  "yes": "Match path and stat",
  "work": "Read stored data",
  "check": "Construct record",
  "done": "Reuse cached article",
  "failed": "Check unsuccessful"
})[stage];
export const group = ({stage}) => stage === "done" ? "Complete" :
  ["no","failed"].includes(stage) ? "Other path" : "In progress";
export const colors = {"In progress":"blue","Other path":"orange",Complete:"teal"};
export const step = (action, from, to) => ({
  Invalidate: "File changed",
  Gate: to.statMatches ? "statMatches" : "otherwise",
  Work: "proceed", Check: "check result",
  Finish: to.checked ? "pass" : "fail", Stop: "end",
})[action];
