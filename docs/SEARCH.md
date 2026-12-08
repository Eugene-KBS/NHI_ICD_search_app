# 搜尋演算法：詞形、拼法、同義字、錯字（SEARCH）

2026-12-08 起（Eugene：輸入 `Humeral` 不會秀出 `humerus`；希望把類似錯字、詞性、同義字都放進演算法）。補充 `docs/SPEC.md` §3（SPEC 本文不改；既有行為與 §3.6 的不變量都照舊，有測試守著）。

## 一個查詢字怎麼比對（Latin 字，≥ 4 個字母）
每個字按下表由強到弱找，**取每一筆資料命中的最高分**；一筆資料要同時命中所有查詢字（AND）。

| 層 | 例子 | 分數 | 什麼時候用 |
|---|---|---|---|
| 原字（完全一樣、字首） | humeral → humeral | 60／40 | 一律 |
| 詞庫同義字（人工審過，`lexicon.json`） | femoral → femur、heart → cardiac、STSG → 植皮 | 58／35 | 一律 |
| **詞形（新）：單複數、英美拼法** | fractures → fracture、phalanges → phalanx、oedema → edema、tumour → tumor | 55 | 一律 |
| **詞形（新）：形容詞 ↔ 名詞** | humeral → humerus、mandibular → mandible、traumatic → trauma、ovarian → ovary | 48 | 一律 |
| **詞形（新）：動詞 ↔ 名詞** | amputated → amputation、excised → excision、reconstructive → reconstruction | 42 | 一律 |
| 打錯字（編輯距離） | fracure → fracture、humerous → humeral（→ humerus） | 15 | 只有前面全都沒命中才用 |

- 打字的原字永遠排在它的其他詞形前面（60 > 55 > 48 > 42）。
- 詞形是**候選字產生器 + 資料驗證**：先用規則產生可能的字，只保留「真的出現在資料詞彙裡」的；所以不會產生不存在的字，也不需要為每個字寫一筆。
- 兩次機會：先拼法變體，再對每個變體套單複數與詞性（`oedematous` → `edematous` → `edema`）。

## 詞形規則（`search.js` 的 `morphForms`）
| 類型 | 規則 | 防誤判 |
|---|---|---|
| 單複數 | `-s/-es/-ies`、`-ae↔-a`、`-i↔-us`（radii→radius）、`-ices↔-ix/-ex`、`-anges↔-anx` | 候選必須在資料裡 |
| 英美拼法 | 26 組子字串（edema/oedema、hemo/haemo、tumor/tumour、-ize/-ise、ph/f…），雙向 | 同上 |
| 形容詞 ↔ 名詞 | 去掉形容詞詞尾（-al -ar -ic -ical -ular -ial -eal -ary -ory -ous -ian -atic -otic -etic -ytic）、換上名詞詞尾（-us -um -a -e -y -is -ix -ex -ia -ium -le -osis -ysis -ism -ery -es…），**字根 ≥ 4 個字母** | 字根長度、資料驗證 |
| 動詞 ↔ 名詞 | -ate/-ated/-ation/-ion/-ing/-ed/-ive/-ication/-ied/-ment/-or 互換，**字根 ≥ 5 個字母**（radiation 不會變成 radi- → radius） | 字根長度、資料驗證；刻意不含 -ure（fraction ≠ fracture） |

## 字根不同的詞（詞庫，人工審過）
規則連不到的（字根不一樣）放在 `tools/lexicon_src.js`「word forms whose root differs」一節：femoral↔femur、ulnar↔ulna、clavicular↔clavicle、cardiac↔heart、renal↔kidney、hepatic↔liver、gastric↔stomach、ocular↔eye、dental↔tooth、venous→vein、neural→nerve、vascular→blood vessel、dermal→skin、tendinous→tendon、surgical→surgery 等。改完執行 `node tools/lexicon_src.js` 重新產生 `lexicon.json`，再跑 `node tools/validate_lexicon.js`。注意：詞庫的「群組」要求每個成員都真的出現在資料裡；資料裡根本沒有的字（tendinous）只能用單向 `O(…)`。

## 打錯字
- 只有一個查詢字「完全沒命中任何層」才會做；編輯距離 1（4～7 個字母）或 2（≥ 8 個字母，2026-12-08 從 ≥ 9 放寬），取最近的 3 個，畫面註記「已修正」。
- 與詞形可以疊加：`humerous`（打錯）→ `humeral`（修正）→ `humerus`（詞形）。
- 以前 `Humeral` 在 ICD 被修成 `humoral`（體液性）：因為資料裡沒有 humeral、而 humoral 只差 1 個字母，humerus 差 2 個字母。現在詞形先找到 humerus，就不會走到打錯字修正。

## 已知限制
- 詞形只對**單一、純英文、≥ 4 個字母**的查詢字作用；中文、縮寫、代碼不受影響。
- 少數詞形規則會連到近似但不同的字（例如 radial → radium）；這些排在原字與較強的詞形之後，不影響前幾名。已封掉的誤判有測試（fraction／fracture、radiation／radius）。
- 速度：NAS 上 ICD 搜尋 p95 約多 2～4 ms（原約 40 ms，上限 30 ms 是依作者的電腦訂的，NAS 本來就超過）；NHI 不變（約 3 ms）。

## 要擴充時
1. 規則連得到的：不用做事。連不到（字根不同）：加進 `tools/lexicon_src.js`、重新產生詞庫。
2. 新的拼法對照：加進 `search.js` 的 `SPELL_PAIRS`。新的詞尾：`ADJ_SUF`、`NOUN_SUF`、`VERB_IN`、`VERB_OUT`。
3. 每次都要在 `tests/test_morph.js` 加例子（要連的和不能連的各一），並跑 `node tests/test_search.js; node tests/test_morph.js; node tests/run_bench.js`。
4. 找還缺哪些詞：手機匯出的「搜尋失敗紀錄」（SPEC 8.4），或把常見的形容詞列出來看哪些連不到名詞（見 2026-12-08 做法：`morphForms` 對資料詞彙逐字產生候選，列出沒有任何命中的）。
