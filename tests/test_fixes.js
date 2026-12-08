'use strict';
// Behaviour tests for the fixes to the official data: typos corrected on screen (original kept in orig and still
// searchable), zh<->en body-part bridge (fx), no abbreviation-tier hijack. Real data. usage: node tests/test_fixes.js
const assert = require('assert');
const { loadEngine } = require('./common.js');
const { eng, MedSearch } = loadEngine();
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); pass++; } catch (e) { fail++; console.error('FAIL ' + name + '\n  ' + e.message); } };
const S = (q) => eng.search('nhi', q, { limit: 300 });
const codes = (q, n) => S(q).rows.slice(0, n || 300).map(r => r.rec.code);
const top = (q) => S(q).rows[0];

t('64003C: correct spelling finds it, ranked with its siblings (the official file says Sequestretomy)', () => {
  const c = codes('sequestrectomy', 4);
  for (const k of ['64003C', '64004C', '64005B']) assert.ok(c.includes(k), k + ' in top 4: ' + c);
  assert.ok(codes('sequestrectomy osteomyelitis').includes('64003C'));
});
t('64003C: the official (misspelled) wording still finds it', () => assert.ok(codes('sequestretomy').includes('64003C')));
t('64003C: screen shows the corrected English, the official wording is kept in orig', () => {
  const r = eng.get('nhi', '64003C');
  assert.ok(r.en.startsWith('Sequestrectomy'), r.en);
  assert.ok(r.orig && r.orig.en.startsWith('Sequestretomy'), JSON.stringify(r.orig));
});
t('a corrected word is highlighted in the result (it is really in the displayed text now)', () => {
  const row = S('sequestrectomy').rows.find(x => x.rec.code === '64003C');
  assert.ok(/<mark>sequestrectomy<\/mark>/i.test(MedSearch.highlight(row.rec.en, row.terms)), MedSearch.highlight(row.rec.en, row.terms));
});
t('typo rows found by the correct spelling', () => {
  const cases = { 'stitches': '48025C', 'punch biopsy': '51002C', 'rotation flap': '62054B', 'lymphadenectomy': '64149B',
    'arthroplasty': '64186B', 'dressing': '51012C', 'debridement': '47073B', 'increase': '62016B', 'reconstruction': '80026B', 'acetabular': '61012C' };
  for (const [q, c] of Object.entries(cases)) assert.ok(codes(q).includes(c), q + ' -> ' + c);
});
t('zh/en conflict rows: both languages find them', () => {
  assert.ok(codes('肱骨').includes('64004C'), '肱骨 -> 64004C (official zh says 膝骨)');
  assert.ok(codes('clavicle fixation').includes('52011C'), 'clavicle fixation -> 52011C (official English says Subclavian)');
  assert.ok(codes('鎖骨固定').includes('52011C'));
  assert.ok(codes('腕骨').includes('64136B') && codes('metacarpal').includes('64136B'), '64136B findable as carpal and as metacarpal');
});
t('body-part bridge: a part named in one language only is searchable in the other', () => {
  assert.ok(codes('指骨').includes('64057B'), '指骨 -> 64057B (English says phalanges)');
  assert.ok(codes('pelvis').includes('64148B'), 'pelvis -> 64148B (zh says 骨盤)');
});
t('no abbreviation-tier hijack by the truncated English of 64004C', () => {
  for (const q of ['debridement', 'pelvis', 'tibia', 'fibula', 'osteomyelitis', 'saucerization']) {
    const r = top(q);
    assert.ok(!(r.rec.code === '64004C' && r.via === 'abbr'), q + ' top1 is 64004C via abbr');
  }
});
t('64004C: screen shows 肱骨 and the full English name; official wording kept in orig', () => {
  const r = eng.get('nhi', '64004C');
  assert.ok(r.zh.includes('肱骨') && !r.zh.includes('膝骨'), r.zh);
  assert.ok(/humerus/i.test(r.en) && /tibia/i.test(r.en) && r.en.startsWith('Sequestrectomy'), r.en);
  assert.strictEqual(r.orig.en, 'radius ulna humerus'); assert.ok(r.orig.zh.includes('膝骨'));
  assert.ok(codes('膝骨').includes('64004C'), 'the official wording 膝骨 still finds it');
});
t('contradiction we cannot resolve stays as published (64136B), both wordings searchable', () => {
  const r = eng.get('nhi', '64136B');
  assert.ok(r.zh.includes('掌骨') && /carpal bone/i.test(r.en) && !r.orig);
});
t('search-only terms never appear in the displayed text', () => {
  for (const code of ['64136B', '64123B', '62054B']) assert.ok(!/彈響髖|腕骨/.test(eng.get('nhi', code).zh), code);
  assert.ok(!/lymphedema/i.test(eng.get('nhi', '47091B').en), 'lymphoedema stays as published (British spelling, not a typo)');
});
console.log(`test_fixes: ${pass} passed${fail ? ', ' + fail + ' FAILED' : ''}`);
process.exit(fail ? 1 : 0);
