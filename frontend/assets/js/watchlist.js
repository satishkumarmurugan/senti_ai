// watchlist.js — Watchlist tab: ranked list, institution detail, ask-the-evidence.
import { api } from "./api.js";
import { BANDS, AGENTS, SUGGEST, state, $, esc, lvColor } from "./ui.js";

export async function loadWatchlist(){
  const d = await api.watchlist();
  const rows = $("#rows"); rows.innerHTML = "";
  (d.watchlist || []).forEach(w => {
    const el = document.createElement("div");
    el.className = "row" + (state.selected===w.entity_id ? " sel" : "");
    el.style.setProperty("--b", BANDS[w.band]); el.tabIndex = 0; el.setAttribute("role","button");
    el.innerHTML =
      `<div class="rank num">${w.rank}</div>`+
      `<div class="who"><div class="nm">${esc(w.entity_name)}</div><div class="sub">${esc(w.entity_type)} · ${esc(w.regional_office)}</div></div>`+
      `<div class="right"><div class="bars">${AGENTS.map(([k])=>{
        const val = ({FinRisk:w.fin,Fraud:w.fraud,Cyber:w.cyber,Audit:w.audit,Compliance:w.compliance})[k];
        return `<div class="b" title="${k} ${val}"><i style="height:${val*10}%"></i></div>`;}).join("")}</div>`+
      `<div class="score"><div class="v num">${w.composite.toFixed(1)}<small>/10</small></div><div class="pill">${w.band}</div></div></div>`;
    const sel = ()=>select(w.entity_id, el);
    el.addEventListener("click", sel);
    el.addEventListener("keydown", e=>{ if(e.key==="Enter"||e.key===" "){ e.preventDefault(); sel(); }});
    rows.appendChild(el);
  });
}

export function selectFirst(){
  const first = document.querySelector(".row");
  if (first) first.click();
}

function select(eid, el){
  state.selected = eid;
  document.querySelectorAll(".row").forEach(r=>r.classList.remove("sel"));
  if (el) el.classList.add("sel");
  loadDetail(eid, true);
}

export async function loadDetail(eid, scroll){
  const d = await api.entity(eid); if (d.error) return;
  const s=d.score_row, e=d.entity, cot=d.cot, sig=d.signals, band=s.risk_band;
  const signalHtml = Object.entries(cot.signal_list).map(([n,v])=>
    `<div class="sig"><span class="a">${n}</span><span class="s" style="color:${lvColor(v.level)}">${v.score}</span><span class="lv" style="color:${lvColor(v.level)}">${v.level}</span></div>`).join("");
  const corrHtml = (cot.correlation&&cot.correlation.length)
    ? cot.correlation.map(c=>`<div class="corr">${esc(c)}</div>`).join("")
    : `<div class="corr" style="color:var(--muted-2)">No cross-domain correlation</div>`;
  const agentsHtml = Object.entries(sig).map(([n,a])=>{
    const ok = (a.level==="OK"||a.level==="NO DATA");
    return `<div class="agent ${ok?'ok':''}"><div class="ah">${n}<span class="lv-tag" style="background:${lvColor(a.level)}">${a.level}</span><span class="num" style="margin-left:auto;color:var(--muted)">${a.score}</span></div><ul>${a.findings.map(f=>`<li>${esc(f)}</li>`).join("")}</ul></div>`;
  }).join("");
  $("#detail").innerHTML =
    `<div class="dhead"><div class="nm">${esc(e.entity_name)}</div><div class="sub">${esc(e.entity_type)} · ${esc(e.regional_office)} · ${e.entity_id}</div>`+
      `<div class="big"><span class="v num" style="--b:${BANDS[band]}">${s.composite_score.toFixed(1)}</span><span class="pill" style="--b:${BANDS[band]}">${band}</span></div></div>`+
    `<div class="sect"><div class="lbl">Reasoning · signal → correlation → hypothesis</div><div class="signals">${signalHtml}</div>`+
      `<div style="margin-top:12px">${corrHtml}</div>`+
      `<div style="margin-top:12px;font-size:12px;color:var(--muted)">Confidence<div class="conf"><i style="width:${Math.round((cot.confidence||0)*100)}%"></i></div></div></div>`+
    `<div class="sect"><div class="lbl">Evidence by domain</div>${agentsHtml}</div>`+
    `<div class="sect"><div class="lbl">Supervisory brief</div><div class="brief">${esc((d.brief||"").trim())}</div></div>`;
  if (scroll && window.innerWidth<=980) $("#detail").scrollIntoView({behavior:"smooth"});
}

export async function ask(q){
  if (!q.trim()) return;
  $("#answer").classList.add("show"); $("#answerTxt").textContent="Retrieving evidence…"; $("#sources").innerHTML="";
  const r = await api.ask(q);
  $("#answerTxt").textContent = r.answer || r.error || "No answer.";
  $("#sourcesWrap").querySelector("summary").textContent = `Sources (${(r.sources||[]).length})${r.used_llm?" · generated":" · grounded"}`;
  $("#sources").innerHTML = (r.sources||[]).map(s=>`<div class="src"><span class="id">${s.id}</span><span class="st">${esc(s.text)}</span></div>`).join("");
}

export function initWatchlist(){
  $("#suggest").innerHTML = SUGGEST.map(q=>`<button>${q}</button>`).join("");
  $("#suggest").querySelectorAll("button").forEach(btn=>btn.addEventListener("click",()=>{ $("#q").value=btn.textContent; ask(btn.textContent); }));
  $("#askBtn").addEventListener("click",()=>ask($("#q").value));
  $("#q").addEventListener("keydown",e=>{ if(e.key==="Enter") ask($("#q").value); });
}
