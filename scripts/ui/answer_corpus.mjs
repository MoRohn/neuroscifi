// The answer-model corpus table (LIVING package S2a): reads OUT/corpus.json written by scripts/ui/answer_corpus.py and
// runs each report through the console and Pocket adapters, the chooser and the caution table of
// src/neuroscifi/presence/web/answer-model.mjs. Writes OUT/results.json (every response) and OUT/table.md.
// Usage: node scripts/ui/answer_corpus.mjs OUT
import fs from 'node:fs';
import path from 'node:path';
import { factsFromConsole, factsFromPocket, compose, validateResponse, FORMS } from '../../src/neuroscifi/presence/web/answer-model.mjs';

const out = process.argv[2];
const rows = JSON.parse(fs.readFileSync(path.join(out, 'corpus.json'), 'utf8'));
const results = rows.map((row, i) => {
  const c = compose(factsFromConsole(row.console));
  const p = compose(factsFromPocket(row.pocket));
  for (const [r, who] of [[c, 'console'], [p, 'pocket']]) {
    const v = validateResponse(r);
    if (!v.ok) throw new Error(`row ${i} ${who}: ${v.problems.join('; ')}`);
  }
  return { n: i + 1, origin: row.origin, where: row.where, kind: row.mode ?? 'unknown', question: row.question ?? '', console: c, pocket: p };
});
fs.writeFileSync(path.join(out, 'results.json'), JSON.stringify(results, null, 1));

const cell = (s) => String(s).replace(/\|/g, '\\|').replace(/\n/g, ' ');
const caut = (r) => r.cautions.map((c) => (c.neverFolded ? c.id : `(${c.id})`)).join(', ') || '—';
const lines = ['| # | origin | where | kind | console form (rule) | console cautions (folded in brackets) | Pocket form (rule) | Pocket: rows not known |',
  '|---|---|---|---|---|---|---|---|'];
for (const r of results) {
  lines.push(`| ${r.n} | ${r.origin} | ${cell(r.where)} | ${r.kind} | ${r.console.form} (${r.console.rule}) | ${caut(r.console)} | ${r.pocket.form} (${r.pocket.rule}) | ${r.pocket.trust.notKnownHere.length} |`);
}
const origins = [...new Set(results.map((r) => r.origin))];
const tally = ['', '| origin | reports | ' + FORMS.map((f) => `console ${f}`).join(' | ') + ' | ' + FORMS.map((f) => `Pocket ${f}`).join(' | ') + ' |',
  '|---|---|' + FORMS.map(() => '---').join('|') + '|' + FORMS.map(() => '---').join('|') + '|'];
for (const o of [...origins, 'all']) {
  const rs = results.filter((r) => o === 'all' || r.origin === o);
  tally.push(`| ${o} | ${rs.length} | ` + FORMS.map((f) => rs.filter((r) => r.console.form === f).length).join(' | ') + ' | '
    + FORMS.map((f) => rs.filter((r) => r.pocket.form === f).length).join(' | ') + ' |');
}
const rules = ['', '| rule | console | Pocket |', '|---|---|---|'];
for (const rule of [...new Set(results.flatMap((r) => [r.console.rule, r.pocket.rule]))].sort()) {
  rules.push(`| ${rule} | ${results.filter((r) => r.console.rule === rule).length} | ${results.filter((r) => r.pocket.rule === rule).length} |`);
}
const cautionCounts = ['', '| caution | never folded | console reports | Pocket reports |', '|---|---|---|---|'];
const ids = [...new Set(results.flatMap((r) => [...r.console.cautions, ...r.pocket.cautions].map((c) => `${c.severity}:${c.id}:${c.neverFolded}`)))]
  .sort((a, b) => parseInt(a, 10) - parseInt(b, 10));
for (const key of ids) {
  const [, id, never] = key.split(':');
  cautionCounts.push(`| ${id} | ${never === 'true' ? 'yes' : 'no'} | ${results.filter((r) => r.console.cautions.some((c) => c.id === id)).length} | ${results.filter((r) => r.pocket.cautions.some((c) => c.id === id)).length} |`);
}
fs.writeFileSync(path.join(out, 'table.md'), [...lines, ...tally, ...rules, ...cautionCounts, ''].join('\n'));
console.log(`answer corpus: ${results.length} reports, every response valid`);
