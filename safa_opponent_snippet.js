// Run in a browser tab on https://playsafa.com (any page) to read one opponent's SAFA scouting data:
// their club overview (latest formation, form, table), club stats, squad, and every played SAFA match this
// season with both teams' full player lines (shots, passes, tackles, saves, minutes) and team stats.
// Set TEAM_ID / TEAM below (team ids are in the /teams/<id> links). The result is written into the page;
// save it as safa_opponents/<team id>.json, then check it with
//   python3 check_safa_opponent.py safa_opponents/<team id>.json <checksum>
const TEAM_ID = 8, TEAM = "VFC Infernal";
const pause = (ms) => new Promise((r) => setTimeout(r, ms));
const lines = (html) => {
  const box = document.createElement("div"); box.style.cssText = "position:absolute;left:-99999px;top:0;width:1200px";
  box.innerHTML = html.replace(/<script[\s\S]*?<\/script>/gi, ""); document.body.append(box);
  const t = (box.querySelector("main") || box).innerText.replace(/\n+/g, "\n"); box.remove();
  return t.split("\n").map((s) => s.replace(/\t+/g, " ").replace(/\s+/g, " ").trim()).filter(Boolean);
};
const get = async (path, xhr) => { await pause(250);
  return (await fetch(path, { credentials: "include", headers: xhr ? { "X-Requested-With": "XMLHttpRequest" } : {} })).text(); };
const overview = lines(await get(`/teams/${TEAM_ID}`));
const stats = lines(await get(`/teams/${TEAM_ID}/tab/stats?season=`, true));
// squad: player name -> card text (positions)
const sqDoc = new DOMParser().parseFromString(await get(`/teams/${TEAM_ID}/tab/squad?season=`, true), "text/html");
const squad = {};
[...sqDoc.querySelectorAll("a[href]")].forEach((a) => {
  const h = a.getAttribute("href"); if (!/\/players\/[^/?#]+$/.test(h)) return;
  const n = decodeURIComponent(h.split("/players/")[1]); const t = a.textContent.replace(/\s+/g, " ").trim();
  if (!squad[n] || t.length > squad[n].length) squad[n] = t;
});
// played matches this season
const fxDoc = new DOMParser().parseFromString(await get("/fixtures"), "text/html");
const dateRe = /(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{2}, \d{2}:\d{2}/;
const okRow = (e) => e.textContent.includes(TEAM) && dateRe.test(e.textContent) && e.textContent.length < 600 && e.querySelector('a[href*="/matches/"]');
const rowEls = [...fxDoc.querySelectorAll("*")].filter(okRow).filter((e) => ![...e.children].some(okRow));
const fixtures = [...new Set(rowEls.map((e) => e.textContent.replace(/\s+/g, " ").trim()))];
const mids = [...new Set(rowEls.filter((e) => /\bFT\b/.test(e.textContent))
  .map((e) => e.querySelector('a[href*="/matches/"]').getAttribute("href").match(/matches\/(\d+)/)[1]))].sort();
const matches = [];
for (const id of mids) {
  let html = await get("/matches/" + id), doc = new DOMParser().parseFromString(html, "text/html");
  for (let t = 0; t < 3 && !doc.querySelector('tr[id^="away-"]'); t++) { await pause(1500); html = await get("/matches/" + id); doc = new DOMParser().parseFromString(html, "text/html"); }
  const L = lines(html);
  const iB = L.findIndex((x) => /back to fixtures/i.test(x));
  const hdr = L[iB + 1] || "", home = L[iB + 2], away = L[iB + 6], score = L[iB + 3] + "-" + L[iB + 5], when = L[iB + 7];
  const st = {}; const iS = L.findIndex((x) => /^match statistics$/i.test(x));
  if (iS > 0) for (let k = iS + 1; k < iS + 20 && !/^player performance$/i.test(L[k]); k += 3) st[L[k + 1].toUpperCase()] = [L[k], L[k + 2]];
  const iM = L.findIndex((x) => /^man of the match$/i.test(x));
  const motm = iM > 0 ? L.slice(iM + 1, iM + 4).join(" · ") : "";
  // each player: a summary <tr> followed by a detail <tr id="home-N"|"away-N">
  const teams = { home: { team: home, rows: [] }, away: { team: away, rows: [] } };
  doc.querySelectorAll('tr[id^="home-"],tr[id^="away-"]').forEach((det) => {
    const row = det.previousElementSibling; if (!row) return;
    const td = [...row.children].map((c) => c.textContent.replace(/\s+/g, " ").trim());
    const arch = (row.querySelector("img[title]") || { title: "" }).title;
    const v = {}; det.querySelectorAll("div").forEach((dv) => { const sp = [...dv.children].filter((c) => c.tagName === "SPAN").map((c) => c.textContent.trim());
      if (sp.length >= 2) v[sp[1]] = [sp[0], sp[2] || ""]; });
    const g = (k, i = 0) => ((v[k] || [])[i] || "").replace(/[^\d.]/g, "");
    teams[det.id.split("-")[0]].rows.push([td[0], td[1], td[3], td[4], td[5], td[6], g("Shots"), g("Passes"), g("Passes", 1), g("Tackles"), g("Tackles", 1),
      g("Red Cards"), g("Saves"), g("Conceded"), g("Minutes"), arch].join("~"));
  });
  matches.push({ id, hdr, when, home, away, score, motm, st, teams: [teams.home, teams.away] });
}
const all = { source: "https://playsafa.com", team: TEAM, teamId: TEAM_ID, fetchedAt: new Date().toISOString(),
  rowFormat: "name~pos~rating~mps~goals~assists~shots~passes~passesCompleted~tackles~tacklesWon~reds~saves~conceded~minutes~archetype",
  overview, stats, squad, fixtures, matches };
const text = JSON.stringify(all);
document.body.innerHTML = '<pre id="d"></pre>'; document.getElementById("d").textContent = text;
let h = 0; for (const c of text) h = (h * 31 + c.charCodeAt(0)) >>> 0;
JSON.stringify({ bytes: text.length, checksum: h, squad: Object.keys(squad).length, matches: matches.length,
  rows: matches.map((x) => x.teams.map((t) => t.rows.length).join("/")).join(","),
  noDetail: matches.flatMap((x) => x.teams.flatMap((t) => t.rows)).filter((r) => r.split("~")[14] === "").length });
