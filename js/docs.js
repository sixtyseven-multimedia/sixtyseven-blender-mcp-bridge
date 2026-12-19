/* Progressive enhancement of generated documentation. No network required. */
(() => {
  'use strict';
  const sections = [...document.querySelectorAll('.doc-section')];
  const groups = [...document.querySelectorAll('.doc-group')];
  const input = document.querySelector('#doc-search');
  const status = document.querySelector('#search-status');
  const entries = sections.map(section => ({section, text: section.textContent.toLowerCase()}));
  const groupStates = groups.map((group, i) => {
    const heading = group.querySelector('h2');
    const links = [...group.querySelectorAll('a')];
    const list = document.createElement('div'); list.id = `doc-nav-group-${i}`;
    links.forEach(link => list.append(link)); group.append(list);
    const button = document.createElement('button'); button.type = 'button'; button.className = 'doc-group-toggle'; button.textContent = heading.textContent; button.setAttribute('aria-controls', list.id); heading.replaceChildren(button);
    const set = open => { list.hidden = !open; button.setAttribute('aria-expanded', String(open)); };
    const state = {group, links, set, open: i < 2 || links.some(a => a.hash === location.hash)};
    set(state.open); button.addEventListener('click', () => { const open = list.hidden; if (!input?.value.trim()) state.open = open; set(open); });
    return state;
  });
  const links = groupStates.flatMap(g => g.links);
  function active() {
    for (const link of links) { if (location.hash && link.hash === location.hash) link.setAttribute('aria-current','location'); else link.removeAttribute('aria-current'); }
    for (const g of groupStates) if (g.links.some(a => location.hash && a.hash === location.hash)) { g.open = true; g.set(true); }
  }
  window.addEventListener('hashchange', active); active();
  // Long types remain complete, but no longer dominate table height.
  for (const table of document.querySelectorAll('.doc-section table')) {
    const headers = [...table.querySelectorAll('thead th')].map(th => th.textContent.trim());
    if (headers.join('|') !== 'Parameter|Type|Required|Default|Limits|Description') continue;
    for (const row of table.querySelectorAll('tbody tr')) {
      const cell = row.cells[1]; const code = cell?.querySelector('code'); if (!code) continue;
      const value = code.textContent; if (value.length < 65) continue;
      const details = document.createElement('details'); details.className = 'param-type-details';
      const summary = document.createElement('summary'); summary.textContent = value.trim().startsWith('{') ? 'Object fields' : value.includes('|') ? 'Allowed types / values' : 'Full type';
      details.append(summary, code); cell.append(details);
    }
  }
  for (const pre of document.querySelectorAll('.doc-section pre')) {
    const wrap = document.createElement('div'); wrap.className = 'code-wrap'; pre.before(wrap); wrap.append(pre);
    const button = document.createElement('button'); button.type = 'button'; button.className = 'copy-code'; button.textContent = 'Copy'; wrap.append(button);
    button.addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(pre.textContent); button.textContent = 'Copied'; }
      catch { const range = document.createRange(); range.selectNodeContents(pre); const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range); button.textContent = 'Selected — Ctrl+C'; }
      setTimeout(() => {button.textContent = 'Copy';}, 1800);
    });
  }
  if (!input || !status) return;
  document.querySelector('#search-controls').hidden = false;
  input.addEventListener('input', () => {
    const terms = input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const matches = new Set();
    for (const {section,text} of entries) { const match = terms.every(t => text.includes(t)); section.hidden = !match; if (match) matches.add('#'+section.id); }
    for (const g of groupStates) { for (const link of g.links) link.hidden = !matches.has(link.hash); g.group.hidden = !g.links.some(a => !a.hidden); g.set(terms.length ? !g.group.hidden : g.open); }
    status.textContent = terms.length ? `${matches.size} matching topics` : '';
  });
})();
