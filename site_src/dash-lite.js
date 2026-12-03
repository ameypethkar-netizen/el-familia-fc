/* dash-lite: the small runtime the dashboard page needs, so it runs as a plain static site.
   It loads each dataset from data/<id>.json ({rows, meta}), then runs every registered drawing
   on the elements marked data-draw="<name>", again whenever the data arrives or the window resizes. */
(function () {
  const DATASETS = ['club', 'matches', 'match_players', 'team_vs_opp', 'players', 'gk_matches', 'keeper_recent',
    'keeper_split', 'opp_players', 'opponents', 'seasons', 'club_split', 'shapes', 'player_positions', 'forfeits', 'dropouts', 'forfeit_summary', 'weeks', 'week_players', 'team_of_week'];
  const store = {};
  DATASETS.forEach((id) => { store[id] = { status: 'loading', data: [], meta: [] }; });
  const draws = new Map();
  const listeners = [];
  let started = false;

  const safe = (fn, label) => { try { fn(); } catch (e) { console.error('[dashboard] ' + label, e); } };

  function run(name) {
    const def = draws.get(name);
    if (!def) return;
    document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => {
      if (el.closest('[hidden]')) return;
      safe(() => {
        if (typeof def === 'function') { def(el); return; }
        if (!el.__dashMade) el.__dashMade = def.mount ? def.mount(el) : undefined;
        if (def.update) def.update(el, el.__dashMade);
      }, 'drawing ' + name);
    });
  }
  function runAll() {
    if (!started) return;
    listeners.forEach((fn) => safe(fn, 'onData'));
    draws.forEach((_, name) => run(name));
  }

  window.dash = {
    colors: ['var(--efc-pitch)', 'var(--efc-rival)', 'var(--efc-gold)'],
    data: (id) => {
      if (!store[id]) { store[id] = { status: 'loading', data: [], meta: [] }; if (started) load(id).then(runAll); }
      return store[id];
    },
    onData(fn) { listeners.push(fn); if (started) safe(fn, 'onData'); },
    draw(name, def) { if (def) { draws.set(name, def); if (started) run(name); } else run(name); },
    calc() {}, loader() {}, refresh() {},
    setLink(name) { try { history.replaceState(null, '', name ? '#' + name : location.pathname); } catch (e) { /* ignore */ } },
    params: () => ({}), setParams() {}, resetParams() {},
  };

  async function load(id) {
    try {
      const r = await fetch('data/' + id + '.json', { cache: 'no-cache' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const j = await r.json();
      store[id] = { status: 'ok', data: Array.isArray(j) ? j : j.rows || [], meta: j.meta || [] };
    } catch (e) {
      console.error('[dashboard] could not load ' + id, e);
      store[id] = { status: 'error', data: [], meta: [], message: String(e) };
    }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    started = true;
    runAll();
    // load every dataset asked for so far, including any requested before the page finished starting
    await Promise.all(Object.keys(store).map(load));
    runAll();
    let w = window.innerWidth, t;
    window.addEventListener('resize', () => {
      if (window.innerWidth === w) return;
      w = window.innerWidth; clearTimeout(t); t = setTimeout(runAll, 150);
    });
  });
})();
