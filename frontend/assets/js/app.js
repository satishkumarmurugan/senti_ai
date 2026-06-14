// app.js — bootstrap: tabs, header status/countdown, scheduler controls, polling.
import { api } from "./api.js";
import { BANDS, state, $, flash } from "./ui.js";
import { initWatchlist, loadWatchlist, loadDetail, selectFirst } from "./watchlist.js";
import { initRunner, loadEntities } from "./runner.js";

function switchTab(which){
  $("#tab-watch").classList.toggle("active", which==="watch");
  $("#tab-run").classList.toggle("active", which==="run");
  $("#view-watchlist").hidden = which!=="watch";
  $("#view-runner").hidden = which!=="run";
  if (which==="run" && !state.entsLoaded) loadEntities();
}

function renderTallies(c){
  $("#tallies").innerHTML = ["Critical","High","Medium","Low"].map(b=>
    `<div class="chip"><span class="dot" style="background:${BANDS[b]}"></span><span>${b}</span><b>${c[b]||0}</b></div>`).join("");
}

async function loadStatus(){
  const s = await api.status();
  state.interval = s.interval_sec;
  state.nextRun = s.next_run ? new Date(s.next_run.replace(" ","T")) : null;
  const sel = $("#intervalSel");
  if ([...sel.options].some(o=>+o.value===s.interval_sec)) sel.value = s.interval_sec;
  if (s.generated_at && s.generated_at !== state.generated){
    if (state.generated) flash("Watchlist updated");
    state.generated = s.generated_at;
    await loadWatchlist();
    if (state.selected) loadDetail(state.selected, false);
  }
  renderTallies(s.counts || {});
  $("#wmeta").textContent = s.generated_at ? ("scan " + s.generated_at) : "";
}

function tick(){
  if (!state.nextRun) return;
  const rem = Math.max(0, (state.nextRun - new Date())/1000);
  const frac = state.interval ? rem/state.interval : 0, C = 119.4;
  $("#ring").setAttribute("stroke-dashoffset", (C*(1-frac)).toFixed(1));
  $("#countdown").textContent =
    String(Math.floor(rem/60)).padStart(2,"0") + ":" + String(Math.floor(rem%60)).padStart(2,"0");
}

async function rescan(){
  if (state.rescanning) return;
  state.rescanning = true; const b = $("#rescan"); b.disabled = true; b.textContent = "Scanning…";
  const before = state.generated; await api.refresh();
  const poll = setInterval(async ()=>{
    const s = await api.status();
    if (s.generated_at && s.generated_at !== before){
      clearInterval(poll); state.rescanning = false; b.disabled = false; b.textContent = "Re-scan now"; await loadStatus();
    }
  }, 1000);
}

async function setScanInterval(secs){
  const s = await api.setInterval(secs);
  state.interval = s.interval_sec;
  state.nextRun = s.next_run ? new Date(s.next_run.replace(" ","T")) : state.nextRun;
  flash("Scan cadence updated"); tick();
}

async function init(){
  initWatchlist();
  initRunner();
  $("#tab-watch").addEventListener("click", ()=>switchTab("watch"));
  $("#tab-run").addEventListener("click", ()=>switchTab("run"));
  $("#rescan").addEventListener("click", rescan);
  $("#intervalSel").addEventListener("change", e=>setScanInterval(+e.target.value));
  await loadStatus();
  selectFirst();
  setInterval(tick, 1000); tick();
  setInterval(loadStatus, 5000);
}
init();
