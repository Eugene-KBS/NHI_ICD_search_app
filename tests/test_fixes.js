'use strict';
// Behaviour tests for the official-data fixes (fx): typos in the official English, zh<->en body-part bridge,
// no abbreviation-tier hijack. Real data. usage: node tests/test_fixes.js
const assert = require('assert');
const { loadEngine } = require('./common.js');
const { eng } = loadEngine();
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); pass++; } catch (e) { fail++; console.error('FAIL ' + name + '\n  ' + e.message); } };
const S = (q) => eng.search('nhi', q, { limit: 300 });
const codes = (q, n) => S(q).rows.slice(0, n || 300).map(r => r.rec.code);
const top = (q) => S(q).rows[0];

t('64003C: correct spelling finds it, ranked with its siblings (official says Sequestretomy)', () => {
  const c = codes('sequestrectomy', 4);
  for (const k of ['64003C', '64004C', '64005B']) assert.ok(c.includes(k), k + ' in top 4: ' + c);
  assert.ok(codes('sequestrectomy osteomyelitis').includes('64003C'));
});
t('64003C: the official (misspelled) wording still works', () => assert.ok(codes('sequestretomy').includes('64003C')));
t('64003C: displayed English stays verbatim', () => assert.ok(eng.get('nhi', '64003C').en.startsWith('Sequestretomy')));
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
t('fx never leaks into the displayed text and every fixed row still has its official zh/en', () => {
  for (const code of ['64003C', '64004C', '52011C', '62054B']) { const r = eng.get('nhi', code); assert.ok(r.zh && r.en && !r.en.includes('sequestrectomy') || code !== '64003C'); }
  assert.strictEqual(eng.get('nhi', '64004C').en, 'radius ulna humerus');
});
console.log(`test_fixes: ${pass} passed${fail ? ', ' + fail + ' FAILED' : ''}`);
process.exit(fail ? 1 : 0);
