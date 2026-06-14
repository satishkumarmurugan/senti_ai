// api.js — REST client for the Sentinel backend.
// Same-origin by default; set window.SENTINEL_API_BASE to point elsewhere.
const BASE = (typeof window !== "undefined" && window.SENTINEL_API_BASE) || "";

async function get(path) {
  const r = await fetch(BASE + path);
  return r.json();
}
async function post(path, body) {
  const r = await fetch(BASE + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  return r.json();
}

export const api = {
  status:    () => get("/api/status"),
  watchlist: () => get("/api/watchlist"),
  entities:  () => get("/api/entities"),
  entity:    (id) => get("/api/entity?id=" + encodeURIComponent(id)),
  ask:       (question) => post("/api/ask", { question }),
  run:       (entity_id) => post("/api/run", { entity_id }),
  refresh:   () => post("/api/refresh", {}),
  setInterval: (seconds) => post("/api/interval", { seconds }),
};
