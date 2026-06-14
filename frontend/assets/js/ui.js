// ui.js — shared constants, helpers and app state.
export const BANDS = { Critical:"var(--critical)", High:"var(--high)", Medium:"var(--medium)", Low:"var(--low)" };
export const AGENTS = [["FinRisk","Fin"],["Fraud","Frd"],["Cyber","Cyb"],["Audit","Aud"],["Compliance","Cmp"]];
export const ORDER = ["FinRisk","Fraud","Cyber","Audit","Compliance"];
export const SUGGEST = [
  "Why is Meridian rated Critical?",
  "Which institutions share a fraudulent third party?",
  "What evidence links a cyber breach to fraud at Trinity?",
  "What is SMA-2?",
];

export const state = {
  generated:null, interval:3600, nextRun:null, selected:null,
  rescanning:false, running:false, entsLoaded:false,
};

export const $ = (s) => document.querySelector(s);
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export function esc(s){ return (s==null?"":String(s)).replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c])); }
export function flash(t){ const f=$("#flash"); f.textContent=t; f.classList.add("show"); setTimeout(()=>f.classList.remove("show"),1800); }
export function lvColor(lv){
  return {ALERT:"var(--critical)",ESCALATE:"var(--critical)",WATCH:"var(--high)",
          OK:"var(--low)","NO DATA":"var(--muted-2)"}[lv] || "var(--muted-2)";
}
