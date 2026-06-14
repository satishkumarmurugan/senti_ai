// runner.js — Agent Runner tab: pick an entity, run the pipeline, watch each
// agent's Input/Logic/Output, reasoning, and hand-off to the next agent.
import { api } from "./api.js";
import { BANDS, ORDER, state, $, esc, sleep, flash, lvColor } from "./ui.js";

export async function loadEntities(){
  const d = await api.entities();
  $("#entSel").innerHTML = (d.entities||[])
    .map(e=>`<option value="${e.entity_id}">${esc(e.entity_name)} — ${esc(e.entity_type)}</option>`).join("");
  state.entsLoaded = true;
}

function renderFlow(activeIdx, doneTo){
  const items = ["Planner", ...ORDER, "Σ"];
  $("#flow").innerHTML = items.map((n,i)=>{
    let cls = "step"; if (i<doneTo) cls+=" done"; if (i===activeIdx) cls+=" active";
    return `<span class="${cls}">${n}</span>` + (i<items.length-1 ? `<span class="arrow">→</span>` : "");
  }).join("");
}

function nodeAgent(s){
  const col = lvColor(s.level);
  return `<div class="nodecard"><div class="nh"><span class="nm">${s.name} Agent</span>`+
    `<span class="src">${(s.sources||[]).map(x=>`<span>${esc(x)}</span>`).join("")}</span>`+
    `<span class="out"><span class="lv-tag" style="background:${col}">${s.level}</span>`+
      `<span class="sc" style="color:${col}">${s.score}</span><small style="color:var(--muted-2)">/10</small></span></div>`+
    `<div class="ilo">`+
      `<div class="col"><div class="h">Input</div><div class="t">${esc(s.data_in)}</div>`+
        `<div class="toolchips">${(s.tools_called||[]).map(t=>`<span>${t.tool}</span>`).join("")||'<span style="color:var(--muted-2);border:0;background:none">no tools</span>'}</div></div>`+
      `<div class="col"><div class="h">Logic</div><div class="t">${esc(s.logic)}</div>`+
        `<ul class="reason">${(s.reasoning||[]).map(r=>`<li>${esc(r)}</li>`).join("")}</ul></div>`+
      `<div class="col"><div class="h">Output</div><div class="t" style="color:${col}">Score ${s.score}/10 — ${s.level}</div>`+
        `<ul class="findlist">${(s.findings||[]).map(f=>`<li>${esc(f)}</li>`).join("")}</ul>`+
        `<div class="sub">Rule: ${esc(s.output_rule)}</div></div>`+
    `</div>`+
    `<div class="handoff"><span class="pulse"></span>Reasoning complete — calling next: <b>${s.next}</b></div></div>`;
}

function nodeCorrelate(s){
  const sigs = Object.entries(s.signal_list).map(([n,v])=>
    `<div class="sig"><span class="a">${n}</span><span class="s" style="color:${lvColor(v.level)}">${v.score}</span><span class="lv" style="color:${lvColor(v.level)}">${v.level}</span></div>`).join("");
  const corr = (s.correlations&&s.correlations.length)
    ? s.correlations.map(c=>`<div class="corr">${esc(c)}</div>`).join("")
    : `<div class="corr" style="color:var(--muted-2)">No cross-domain correlation</div>`;
  return `<div class="nodecard planner"><div class="nh"><span class="nm">Orchestrator — Correlation</span>`+
    `<span class="role">signal → correlation → hypothesis → confidence</span>`+
    `<span class="out"><span class="lv-tag" style="background:${BANDS[s.band]}">${s.band}</span>`+
      `<span class="sc" style="color:${BANDS[s.band]}">${s.composite}</span><small style="color:var(--muted-2)">/10</small></span></div>`+
    `<div class="corrwrap"><div class="signals">${sigs}</div>`+
      `<div style="margin:12px 0">${corr}</div>`+
      `<div style="font-size:12px;color:var(--muted)">Risk hypothesis: <b style="color:var(--ink)">${esc(s.hypothesis)}</b></div>`+
      `<div style="font-size:12px;color:var(--muted);margin-top:8px">Confidence<div class="conf"><i style="width:${Math.round((s.confidence||0)*100)}%"></i></div></div>`+
    `</div></div>`;
}

function nodePlanner(s){
  return `<div class="nodecard planner"><div class="nh"><span class="nm">Planner (Orchestration) Agent</span>`+
    `<span class="role">dispatch</span></div><div class="ilo" style="grid-template-columns:1fr"><div class="col">`+
    `<div class="t">${esc(s.text)}</div></div></div>`+
    `<div class="handoff"><span class="pulse"></span>Dispatching to: <b>${s.next}</b></div></div>`;
}

async function renderTrace(trace){
  const tl = $("#timeline"); tl.innerHTML = "";
  const steps = trace.steps;
  for (let i=0;i<steps.length;i++){
    const s = steps[i];
    const node = document.createElement("div"); node.className = "node active";
    let marker="•", inner="";
    if (s.type==="start"){ marker="P"; inner=nodePlanner(s); renderFlow(0,0); }
    else if (s.type==="agent"){ marker=String(s.order); inner=nodeAgent(s); renderFlow(s.order,s.order); }
    else if (s.type==="correlate"){ marker="Σ"; inner=nodeCorrelate(s); renderFlow(6,6); }
    node.innerHTML = `<div class="marker">${marker}</div>${inner}`;
    tl.appendChild(node);
    await sleep(60); node.classList.add("show");
    [...tl.children].forEach((n,idx)=>{ if(idx<i){ n.classList.remove("active"); n.classList.add("done"); }});
    await sleep(s.type==="agent" ? 760 : 520);
  }
  [...tl.children].forEach(n=>{ n.classList.remove("active"); n.classList.add("done"); });
  renderFlow(-1,7);
  flash("Pipeline complete — " + trace.band + " " + trace.composite + "/10");
}

async function runAgents(){
  if (state.running) return;
  const eid = $("#entSel").value; if (!eid) return;
  state.running = true; const b = $("#runBtn"); b.disabled = true; b.textContent = "Running…";
  $("#timeline").innerHTML = ""; renderFlow(0,0);
  const trace = await api.run(eid);
  if (trace.error){ flash(trace.error); }
  else { await renderTrace(trace); }
  b.disabled = false; b.textContent = "Run agents"; state.running = false;
}

export function initRunner(){
  $("#runBtn").addEventListener("click", runAgents);
}
