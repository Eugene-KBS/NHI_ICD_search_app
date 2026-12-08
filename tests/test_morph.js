'use strict';
// Word forms, spelling variants, irregular adjective/noun pairs and typos (docs/SEARCH.md). Real data.
// usage: node tests/test_morph.js
const assert = require('assert');
const { loadEngine, MedSearch } = require('./common.js');
const { eng } = loadEngine();
let pass = 0, fail = 0;
const t = (name, fn) => { try { fn(); pass++; } catch (e) { fail++; console.error('FAIL ' + name + '\n  ' + e.message); } };
const rows = (kind, q, limit) => eng.search(kind, q, { limit: limit || 20000 }).rows.filter(r => r.via !== 'partial');
const set = (kind, q) => new Set(rows(kind, q).map(r => r.rec.code));
const recall = (kind, from, to) => { const n = set(kind, to), a = set(kind, from); if (n.size < 2) return null; let h = 0; for (const c of n) if (a.has(c)) h++; return h / n.size; };
// typed `from` reaches the rows of `to`: judged on the dataset (NHI or ICD) where `to` has the fewest-but-enough rows (>= 2)
const reaches = (from, to, min) => {
  const rs = ['nhi', 'icd'].map(k => recall(k, from, to)).filter(r => r !== null);
  assert.ok(rs.length, `${to} has fewer than 2 rows in both datasets`);
  assert.ok(Math.min(...rs) >= (min || 0.9), `${from} -> ${to}: recall ${rs.map(r => Math.round(r * 100) + '%').join('/')}`);
};
const forms = w => MedSearch._morphForms(w).map(m => m.w);

t('Humeral finds humerus (NHI: every row; ICD: syn note, no humoral typo fix)', () => {
  const n = set('nhi', 'humerus'), a = set('nhi', 'Humeral');
  assert.ok(n.size >= 5); for (const c of n) assert.ok(a.has(c), 'NHI row ' + c + ' missing for Humeral');
  const r = eng.search('icd', 'Humeral', { limit: 50 });
  assert.ok(r.total > 1000, 'ICD total ' + r.total);
  assert.ok(r.notes.some(x => x.type === 'syn' && x.to === 'humerus'), JSON.stringify(r.notes));
  assert.ok(!r.notes.some(x => x.type === 'fix'), 'humeral must not be "corrected" to humoral');
  assert.ok(/humer/i.test(r.rows[0].rec.en), r.rows[0].rec.en);
});
t('the typed word itself ranks above its other forms', () => {
  assert.ok(/humeral/i.test(eng.search('nhi', 'humeral', { limit: 3 }).rows[0].rec.en), 'literal humeral first');
  for (const r of eng.search('nhi', 'humerus', { limit: 4 }).rows) assert.ok(/humerus/i.test(r.rec.en) || /肱骨/.test(r.rec.zh), r.rec.code + ' ' + r.rec.en + ' ' + r.rec.zh);
});
t('regular adjective <-> noun (generated, not listed)', () => {
  for (const [a, n] of [['humeral', 'humerus'], ['radial', 'radius'], ['tibial', 'tibia'], ['scapular', 'scapula'], ['mandibular', 'mandible'], ['maxillary', 'maxilla'],
    ['pelvic', 'pelvis'], ['laryngeal', 'larynx'], ['tracheal', 'trachea'], ['esophageal', 'esophagus'], ['gluteal', 'gluteus'], ['dorsal', 'dorsum'],
    ['traumatic', 'trauma'], ['diabetic', 'diabetes'], ['fibrotic', 'fibrosis'], ['psychotic', 'psychosis'], ['necrotic', 'necrosis'], ['paralytic', 'paralysis'],
    ['ovarian', 'ovary'], ['axillary', 'axilla'], ['diaphragmatic', 'diaphragm'], ['dermal', 'dermis'], ['anatomical', 'anatomy'], ['metabolic', 'metabolism']]) reaches(a, n);
});
t('verb <-> noun', () => { for (const [a, n] of [['amputated', 'amputation'], ['excised', 'excision'], ['reconstructive', 'reconstruction'], ['inflammatory', 'inflammation']]) reaches(a, n); });
t('plural <-> singular (incl. Latin plurals)', () => {
  for (const [a, n] of [['fractures', 'fracture'], ['carpals', 'carpal'], ['phalanges', 'phalanx'], ['vertebrae', 'vertebra'], ['metacarpals', 'metacarpal']]) reaches(a, n, 0.55);
  assert.ok(forms('radii').includes('radius') && forms('indices').includes('index') && forms('arteries').includes('artery'));
});
t('British / American spelling', () => {
  for (const [a, n] of [['tumour', 'tumor'], ['oedema', 'edema'], ['haemorrhage', 'hemorrhage'], ['leucocyte', 'leukocyte']]) reaches(a, n);
  assert.ok(forms('oedematous').some(w => /^edemat/.test(w)) && forms('haemoglobin').includes('hemoglobin'));
});
t('irregular adjective <-> noun (lexicon, reviewed)', () => {
  for (const [a, n] of [['femoral', 'femur'], ['ulnar', 'ulna'], ['venous', 'vein'], ['gastric', 'stomach'], ['dental', 'tooth'], ['hepatic', 'liver'], ['renal', 'kidney'],
    ['cardiac', 'heart'], ['pulmonary', 'lung'], ['cerebral', 'brain'], ['pancreatic', 'pancreas'], ['surgical', 'surgery'], ['tendinous', 'tendon'], ['dermal', 'skin']]) reaches(a, n);
});
t('typos are still corrected, and typo + word form combine', () => {
  assert.ok(set('nhi', 'humerous').has('61013C'), 'humerous -> humeral -> humerus');
  assert.ok(set('nhi', 'sequestrectomey').has('64003C'));
  const r = eng.search('nhi', 'humeral fracure', { limit: 10 });
  assert.ok(r.notes.some(x => x.type === 'fix' && x.to === 'fracture') && r.rows.some(x => x.rec.code === '61013C'), JSON.stringify(r.notes));
});
t('no junk: radiation is not radius, radial is not radium-first', () => {
  const f = forms('radiation'); assert.ok(!f.includes('radius') && !f.includes('radial'), f.join());
  for (const r of eng.search('nhi', 'radial', { limit: 4 }).rows) assert.ok(/radi/i.test(r.rec.en + r.rec.zh) || /橈/.test(r.rec.zh), r.rec.code + ' ' + r.rec.en);
});
t('known false friends are not linked (fraction/fracture)', () => {
  assert.ok(!forms('fraction').includes('fracture') && !forms('fracture').includes('fraction'));
  assert.ok(!eng.search('nhi', 'fraction', { limit: 20 }).rows.some(r => /fracture/i.test(r.rec.en) && !/fraction/i.test(r.rec.en)));
});
t('morphForms generates nothing for short words and never the word itself', () => {
  assert.deepStrictEqual(forms('arm').filter(w => w.length < 3), []);
  for (const w of ['humeral', 'fractures', 'oedema', 'amputated']) assert.ok(!forms(w).includes(w));
});
t('speed: 60 word-form queries average under 40 ms (NAS is ~3x slower than the SPEC machine)', () => {
  const qs = ['humeral', 'tibial fractures', 'amputated finger', 'oedema', 'femoral', 'ulnar nerve', 'dermal graft', 'reconstructive'];
  const t0 = Date.now(); for (let i = 0; i < 60; i++) { eng.search('icd', qs[i % qs.length], { limit: 50 }); eng.search('nhi', qs[i % qs.length], { limit: 50 }); }
  const avg = (Date.now() - t0) / 120; assert.ok(avg < 40, 'avg ' + avg.toFixed(1) + ' ms');
});
console.log(`test_morph: ${pass} passed${fail ? ', ' + fail + ' FAILED' : ''}`);
process.exit(fail ? 1 : 0);
