// Run in a browser tab on https://playsafa.com (any page) to read El Familia FC's SAFA player stats:
// every squad player's profile totals, and the player lines and team stats of every played SAFA match.
// The full result is written into the page as text; save it as safa_stats.json, then check it with
//   python3 check_safa_stats.py safa_stats.json <checksum>
// using the checksum this returns. build_data.py reads safa_stats.json.
const CLUB_ID = 195, CLUB = "El Familia FC";
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
let lastHtml = "";   // the raw page behind the last render(), for the hidden per-player detail rows
const render = async (path) => {
  await pause(250);   // be gentle with SAFA's server; quick bursts of requests can come back incomplete
  const html = await (await fetch(path, { credentials: "include" })).text(); lastHtml = html;
  const box = document.createElement("div"); box.style.cssText = "position:absolute;left:-99999px;top:0;width:1200px";
  box.innerHTML = html.replace(/<script[\s\S]*?<\/script>/gi, ""); document.body.append(box);
  const t = (box.querySelector("main") || box).innerText.replace(/\n+/g, "\n"); box.remove();
  return t.split("\n").map((s) => s.replace(/\t+/g, " ").replace(/\s+/g, " ").trim()).filter(Boolean);
};
// squad
const sqHtml = await (await fetch(`/teams/${CLUB_ID}/tab/squad?season=`, { credentials: "include", headers: { "X-Requested-With": "XMLHttpRequest" } })).text();
const sqDoc = new DOMParser().parseFromString(sqHtml, "text/html");
const squad = {};
[...sqDoc.querySelectorAll("a[href]")].forEach((a) => {
  const h = a.getAttribute("href"); if (!/\/players\/[^/?#]+$/.test(h)) return;
  const n = decodeURIComponent(h.split("/players/")[1]); const t = a.textContent.replace(/\s+/g, " ").trim();
  if (!squad[n] || t.length > squad[n].length) squad[n] = t;
});
// player profiles
const between = (L, a, b) => { const i = L.indexOf(a); if (i < 0) return []; const j = L.findIndex((x, k) => k > i && x.startsWith(b)); return L.slice(i + 1, j < 0 ? i + 40 : j); };
const players = [];
for (const name of Object.keys(squad)) {
  const L = await render("/players/" + encodeURIComponent(name));
  const so = {}; const s = L.indexOf("STATS OVERVIEW");
  if (s >= 0) for (let k = s + 1; k < s + 26; k += 2) { if (L[k] === "Compare with another player") break; so[L[k]] = L[k + 1]; }
  const top = {}; ["GAMES", "AVG RATING", "MOTMS", "ASSISTS", "PASS %", "GOALS/GAME", "ASSISTS/GAME", "G+A/GAME"].forEach((lb) => { const i = L.indexOf(lb); if (i > 0) top[lb] = L[i - 1]; });
  const recIdx = L.indexOf("VIEW ALL →"); const rec = [];
  if (recIdx > 0) for (let k = recIdx + 1; k < L.length && L[k].startsWith("vs "); k += 5) rec.push([L[k].slice(3), L[k + 1].replace("• ", ""), L[k + 2], L[k + 3], L[k + 4]].join("~"));
  const hdrPos = L.find((x) => /^[A-Z]{2,3}( \/ [A-Z]{2,3})+$/.test(x)) || ((squad[name].match(/ ([A-Z]{2,3}(?: \/ [A-Z]{2,3})*) /) || [, ""])[1]);
  const ri = L.indexOf("RANK");
  players.push({ n: name, p: hdrPos, r: ri >= 0 ? L[ri + 1] : "", top, so, pos: between(L, "POSITION PERCENTAGE", "Based on").join("~"), arch: between(L, "GK", "Based on").join("~"), rec });
}
// played matches: Match Centre links on El Familia rows marked FT on the fixtures page
const fxDoc = new DOMParser().parseFromString(await (await fetch("/fixtures", { credentials: "include" })).text(), "text/html");
const dateRe = /(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{2}, \d{2}:\d{2}/;
const okRow = (e) => e.textContent.includes(CLUB) && dateRe.test(e.textContent) && e.textContent.length < 600 && e.querySelector('a[href*="/matches/"]');
const mids = [...new Set([...fxDoc.querySelectorAll("*")].filter(okRow).filter((e) => ![...e.children].some(okRow))
  .filter((e) => /\bFT\b/.test(e.textContent)).map((e) => e.querySelector('a[href*="/matches/"]').getAttribute("href").match(/matches\/(\d+)/)[1]))].sort();
const matches = [];
for (const id of mids) {
  // retry a match page that comes back without its player tables (usually a throttled response)
  let L = await render("/matches/" + id);
  for (let tries = 0; tries < 3 && L.filter((x) => x === "PLAYER POS ARCH RATING MPS G A").length < 2; tries++) { await pause(1500); L = await render("/matches/" + id); }
  const hdr = L.find((x) => /MATCHDAY \d+/.test(x)) || "";
  const iT = L.indexOf("← BACK TO FIXTURES");
  const st = {}; const iS = L.indexOf("MATCH STATISTICS");
  if (iS > 0) for (let k = iS + 1; k < iS + 20 && L[k] !== "PLAYER PERFORMANCE"; k += 3) st[L[k + 1]] = [L[k], L[k + 2]];
  const iM = L.indexOf("MAN OF THE MATCH"); const motm = iM > 0 ? [L[iM + 1], L[iM + 2]].join(" · ") : "";
  const iP = L.indexOf("PLAYER PERFORMANCE"); const secs = []; let cur = null;
  for (let k = iP + 1; k < L.length && L[k] !== "MATCH DISCUSSION"; k++) {
    if (L[k] === "PLAYER POS ARCH RATING MPS G A") { cur = { team: L[k - 1], rows: [], pending: [] }; secs.push(cur); continue; }
    if (L[k + 1] === "PLAYER POS ARCH RATING MPS G A" || !cur) continue;
    const m = L[k].match(/^(?:([A-Z]{2,3}) )?(?:— )?(\d+(?:\.\d+)?) (\d+(?:\.\d+)?|-) (\d+) (\d+)$/);
    if (m) { cur.rows.push([cur.pending[0], m[1] || (cur.pending[1] || "").replace(/ —$/, ""), m[2], m[3], m[4], m[5]].join("~")); cur.pending = []; continue; }
    cur.pending.push(L[k]);
  }
  const ours = secs.find((x) => x.team.toLowerCase().includes("el familia"));
  // full player lines from the hidden detail rows: each player has a summary <tr> then <tr id="home-N"|"away-N">
  const doc = new DOMParser().parseFromString(lastHtml, "text/html");
  const side = L[iT + 2] && L[iT + 2].toLowerCase().includes("el familia") ? "home" : "away";
  const detail = [...doc.querySelectorAll(`tr[id^="${side}-"]`)].map((det) => {
    const row = det.previousElementSibling; if (!row) return null;
    const td = [...row.children].map((c) => c.textContent.replace(/\s+/g, " ").trim());
    const arch = (row.querySelector("img[title]") || { title: "" }).title;
    const v = {}; det.querySelectorAll("div").forEach((dv) => { const sp = [...dv.children].filter((c) => c.tagName === "SPAN").map((c) => c.textContent.trim());
      if (sp.length >= 2) v[sp[1].toLowerCase()] = [sp[0], sp[2] || ""]; });
    const g = (k, i = 0) => ((v[k] || [])[i] || "").replace(/[^\d.]/g, "");
    return [td[0], td[1], td[3], td[4], td[5], td[6], g("shots"), g("passes"), g("passes", 1), g("tackles"), g("tackles", 1),
      g("red cards"), g("saves"), g("conceded"), g("minutes"), arch].join("~");
  }).filter(Boolean);
  matches.push({ id, hdr, home: L[iT + 2], away: L[iT + 6], score: L[iT + 3] + "-" + L[iT + 5], motm, st, ours: ours ? ours.rows : [], detail });
}
const all = { source: "https://playsafa.com", club: CLUB, clubId: CLUB_ID, fetchedAt: new Date().toISOString(),
  detailFormat: "name~pos~rating~mps~goals~assists~shots~passes~passesCompleted~tackles~tacklesWon~reds~saves~conceded~minutes~archetype", squad, players, matches };
const text = JSON.stringify(all);
document.body.innerHTML = '<pre id="d"></pre>'; document.getElementById("d").textContent = text;
let h = 0; for (const c of text) h = (h * 31 + c.charCodeAt(0)) >>> 0;
JSON.stringify({ bytes: text.length, checksum: h, players: players.length, matches: matches.length, linesPerMatch: matches.map((x) => x.ours.length).join(","),
  incomplete: matches.filter((x) => x.ours.length < 7).map((x) => x.id), detailLines: matches.map((x) => x.detail.length).join(","),
  noDetail: matches.flatMap((x) => x.detail).filter((r) => r.split("~")[14] === "").length });
