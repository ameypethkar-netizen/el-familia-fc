// Run in a browser tab on https://playsafa.com/fixtures to list every El Familia FC fixture of the season shown.
// Each row is "Mon DD|HH:MM|matchday|status|home|score|away". The full result is written into the page; save it as
// safa.json, then check it with: python3 check_safa.py safa.json <rows> <checksum>. build_data.py reads safa.json.
const dateRe = /(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{2}, \d{2}:\d{2}/;
const ok = (e) => /El Familia FC/.test(e.textContent) && dateRe.test(e.textContent) && e.textContent.length < 500;
const minimal = [...document.querySelectorAll("*")].filter(ok).filter((e) => ![...e.children].some(ok));
const re = /^(\w{3} \d{2}), (\d{2}:\d{2}) Matchday (\d+) (FT|UP NEXT|LIVE|[A-Z][A-Z ]*?) (?:[A-Z0-9]{2} )?(.+?) (\S+ : \S+) (.+?)(?: [A-Z0-9]{2})? (Match Centre|Scheduled|Match Details|Postponed|Cancelled)$/i;
const rows = [...new Set(minimal.map((e) => e.textContent.replace(/\s+/g, " ").trim()))].map((t) => {
  const m = t.match(re); if (!m) return "UNPARSED " + t.slice(0, 120);
  // SAFA shows a 1-2 letter badge beside each team ("W Wolfgang FC", "Adamantium A"); drop it when it matches the name
  const home = m[5].replace(/^([A-Z0-9]{1,2}) (?=\1)/, ""), away = m[7].replace(/ ([A-Z0-9]{1,2})$/, (b, x) => (m[7].startsWith(x) ? "" : b));
  return [m[1], m[2], m[3], m[4], home, m[6].replace(/\s/g, ""), away].join("|");
});
const competition = (document.body.textContent.match(/SAFA PRO LEAGUE \(SEASON \d+\)/i) || [""])[0];
const out = { source: "https://playsafa.com/fixtures", competition, season: +((competition.match(/SEASON (\d+)/i) || [])[1] || 0),
  fetchedAt: new Date().toISOString(), note: "Times as shown on playsafa.com (India time).", rows };
// write it into the page so it can be read off with "get page text", and return a checksum to verify the copy
const text = JSON.stringify(out);
document.body.innerHTML = '<pre id="d"></pre>'; document.getElementById("d").textContent = text;
let h = 0; for (const c of rows.join("\n")) h = (h * 31 + c.charCodeAt(0)) >>> 0;
JSON.stringify({ rows: rows.length, unparsed: rows.filter((r) => r.startsWith("UNPARSED")).length, checksum: h });
