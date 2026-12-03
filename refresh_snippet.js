// Run in a browser tab on www.ea.com (signed-in Chrome) to pull a full EL Familia FC extract.
// It writes the extract as text into the page, so it can be read off with "get page text".
// merge_extract.py then adds any new matches to history.json and updates latest.json.
const B = "https://proclubs.ea.com/api/fc", P = "platform=common-gen5", id = "679640", NAME = "El Familia FC";
const j = async (u) => { const r = await fetch(u); if (!r.ok) throw new Error("status " + r.status); return r.json(); };
const num = (v) => (v === undefined ? null : isNaN(+v) ? v : +v);
const PH = ["pid","playername","pos","goals","assists","shots","passattempts","passesmade","tackleattempts","tacklesmade","rating","mom","redcards","saves","goalsconceded","cleansheetsany","secondsPlayed","cleansheetsgk","ballDiveSaves","crossSaves","goodDirectionSaves","parrySaves","punchSaves","reflexSaves"];
const AH = ["goals","assists","shots","passattempts","passesmade","tackleattempts","tacklesmade","rating","redcards","saves"];
const OH = ["playername","pos","goals","assists","shots","passattempts","passesmade","tackleattempts","tacklesmade","rating","mom","redcards","saves","secondsPlayed"];
const MH = ["name","proPos","favoritePosition","proOverall","gamesPlayed","winRate","goals","assists","cleanSheetsDef","cleanSheetsGK","shotSuccessRate","passesMade","passSuccessRate","ratingAve","tacklesMade","tackleSuccessRate","manOfTheMatch","redCards","proStyle","proHeight","proNationality","prevGoals"];
const CH = ["name","gamesPlayed","goals","assists","manOfTheMatch","ratingAve"];
const [info, overall, members, career, search, ach, ...lists] = await Promise.all([
  j(`${B}/clubs/info?${P}&clubIds=${id}`), j(`${B}/clubs/overallStats?${P}&clubIds=${id}`),
  j(`${B}/members/stats?${P}&clubId=${id}`), j(`${B}/members/career/stats?${P}&clubId=${id}`),
  j(`${B}/allTimeLeaderboard/search?${P}&clubName=${encodeURIComponent(NAME)}`), j(`${B}/club/playoffAchievements?${P}&clubId=${id}`),
  ...["leagueMatch","playoffMatch","friendlyMatch"].map((t) => j(`${B}/clubs/matches?${P}&clubIds=${id}&matchType=${t}&maxResultCount=100`))]);
const seen = new Set();
const matches = lists.flatMap((l, i) => l.map((m) => [["league","playoff","friendly"][i], m])).filter(([, m]) => !seen.has(m.matchId) && seen.add(m.matchId)).map(([t, m]) => {
  const opp = Object.keys(m.clubs).find((k) => k !== id); const us = m.clubs[id], th = m.clubs[opp] || {};
  return [m.matchId, t, m.timestamp, +us.goals, +us.goalsAgainst, +us.result, th.details?.name,
    AH.map((k) => num(m.aggregate[id]?.[k])), AH.map((k) => num(m.aggregate[opp]?.[k])),
    Object.entries(m.players[id] || {}).map(([pid, p]) => PH.map((k) => (k === "pid" ? +pid : num(p[k])))),
    opp, Object.values(m.players[opp] || {}).map((p) => OH.map((k) => num(p[k]))),
    // EA's own flags: [we won by forfeit, they won by forfeit, our result code, their result code]
    [+us.winnerByDnf || 0, +th.winnerByDnf || 0, +us.result || 0, +th.result || 0]];
});
const oppIds = [...new Set(matches.map((m) => m[10]))];
const oppClubs = await Promise.all(oppIds.map(async (i) => { try { const c = (await j(`${B}/clubs/overallStats?${P}&clubIds=${i}`))[0] || {};
  return { clubId: +i, skillRating: num(c.skillRating), bestDivision: num(c.bestDivision), gamesPlayed: num(c.gamesPlayed), wins: num(c.wins), ties: num(c.ties), losses: num(c.losses), goals: num(c.goals), goalsAgainst: num(c.goalsAgainst) }; } catch (e) { return { clubId: +i }; } }));
const out = { fetchedAt: new Date().toISOString(), clubId: id,
  info: { name: info[id].name, regionId: info[id].regionId, stadium: info[id].customKit?.stadName },
  overall: Object.fromEntries(Object.entries(overall[0]).filter(([k]) => !/^(finishesIn|lastOpponent|lastMatch[5-9])/.test(k)).map(([k, v]) => [k, num(v)])),
  lb: Object.fromEntries(Object.entries(search[0]).filter(([k]) => k !== "clubInfo").map(([k, v]) => [k, num(v)])),
  positionCount: members.positionCount, MH, members: members.members.map((m) => MH.map((k) => num(m[k]))),
  careerH: CH, career: career.members.map((m) => CH.map((k) => num(m[k]))), PH, AH, OH,
  MCOLS: ["matchId","type","timestamp","goalsFor","goalsAgainst","resultCode","opponent","aggUs","aggOpp","players","oppClubId","oppPlayers","forfeit"],
  matches, oppClubs, playoffAchievements: ach };
const text = JSON.stringify(out);
document.body.innerHTML = '<pre id="d"></pre>'; document.getElementById("d").textContent = text;
// Fingerprint, checked by check_extract.py after the text is saved, so a bad copy is caught.
let fp = 0, n = 0;
matches.forEach((m) => [...m[9], ...m[11]].forEach((p) => { n++; p.forEach((v) => { if (typeof v === "number") fp += v; }); }));
JSON.stringify({ bytes: text.length, matches: matches.length, lines: n, fingerprint: Math.round(fp * 10) / 10 });
