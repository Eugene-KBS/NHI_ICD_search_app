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

---

# 臨床句子：長的診斷句、口述錯字、多部位（2026-12-13）

起因：Eugene 匯出的使用紀錄（搜尋失敗紀錄 35 筆）與 PRS Doctor 裡他自己寫的 353 句診斷。這類句子很長（例如「right lateral heel full thickness skin defect with bone exposure」）、常帶尺寸與病史（「2 x 1 cm」「s/p I&D at 5/12」）、會有語音輸入的錯字（love → left），而 ICD 的寫法不同（eschar → gangrene／non-pressure chronic ulcer）。下列各層都疊在原本的搜尋之上；一般的短查詢（輸入原字就全部命中）不經過這些路徑，結果不變。

## 一句話怎麼處理（`search.js` 的 `search()`）
1. **照打的字搜**（含複合句拆開）。完整命中、沒有修正、沒有拆開、不是部分符合 → 直接用。
2. **語音輸入錯字改寫**（詞庫 `rewrite`，整個字或片語）：love → left、the stove → distal、for our → forearm、mail → nail、acceleration → laceration、deployment → debridement…。改寫後比較好才採用，畫面顯示「已修正：love → left」。
3. **清理**：去掉括號、尺寸（`3 x 1 cm`、`~ 9 cm`）、目的子句（`for skin graft`、`secondary to …`、`r/o …`，到句尾），以及病史：`s/p`、`post`、`after`、`post-op` 後面的**手術字**（I&D、debridement、-ectomy、-otomy、-plasty、ORIF、STSG…）與日期（`at 03/06`）。手術字之後的字保留：`right axilla post excision abscess` → `right axilla abscess`；`post` 後面不是手術字時（可能是 posterior 的縮寫）只拿掉 `post` 本身。清理後至少一樣好就採用（說的是同一件事、雜訊較少）。
4. 選哪個版本（`betterThan`）：有結果 > 完整命中 > **第一筆保留較多診斷字** > 拆開的各段較少部分符合 > 不需要猜錯字 > 第一筆少掉的字較少；同分取改寫／清理後的版本。

## 字的種類（`unitClass`）
| 種類 | 例子 | 用在哪裡 |
|---|---|---|
| 側別 lat | right、lt、bilateral、左、右 | 部分符合的權重 ×0.6 |
| 部位 site | finger、calf、PIPJ、4th toe、occipital（→ scalp）、below knee（→ lower leg） | 部分符合 ×0.6；複合句「只有部位」的段落會借診斷字 |
| 修飾 soft | dorsal、deep、chronic、injury、formation、oblique、full thickness、數字與單位 | 部分符合 ×0.4，最先被捨棄（詞庫 `soft`，可放片語） |
| 診斷 core | cellulitis、laceration、epidermoid cyst、gangrene | 部分符合時每命中一個 +`coreHit`（300） |

## 部分符合（沒有一筆同時有全部的字時）
- **哪些資料算**：除了「只少一個字」（E7，原本的規則；4～7 個字時也可少兩個），只要命中**任一個診斷字**也算。部位寫不進 ICD 的碼（I96 壞疽、L72.0 表皮囊腫、M72.6 壞死性筋膜炎、T81.4 術後感染）因此找得到：`left elbow epidermoid cyst` → L72.0。
- **怎麼排**：每個命中的字加「品質 × 種類權重 ＋ 100 × 種類權重 × 罕見度（IDF）」，診斷字再加 `coreHit`。所以命中診斷字的排在只命中部位的前面，而一串部位字（left middle finger PIPJ）不會因為字多就蓋過診斷（ganglion cyst）。
- 先前強制做的打錯字比對（每個 ≥ 4 字母的字都找近似字）在部分符合時不用：`amputation` 不會被當成 `mutation`、`hand` 不會被當成 `and`。
- **鄰近加分只算有命中的字**：`right upper back abscess` 不會因為「right upper」相鄰而把 right upper limb 排在 back 前面。
- **區域（詞庫 `region`，只在部分符合時用）**：手指 → finger → hand → upper limb（依序遞減），腳趾 → foot → lower limb。ICD 索引把手指的 ganglion 放在 hand（M67.44-）、手指的腫塊放在 upper limb（R22.3-）；但完整命中時不用，所以 `right ring finger cellulitis` 仍是 L03.011（finger），不是 right upper limb。
- 畫面註記「找不到完全符合…（未含：…）」列的是**第一筆**沒有的字（`topDropped`）；`dropped` 仍是所有列出結果少掉的字的聯集（E7）。

## 複合句（逗號、and、with）
- 一段只有側別／部位、沒有診斷字時，借最近一段的診斷字（同距離取後面那段）：`right wrist, forearm and elbow cellulitis` → right wrist cellulitis／right forearm cellulitis／right elbow cellulitis → L03.113。

## 否定
- 資料裡出現在 without 之後的字（「…without damage to nail」）若是查詢字，該筆扣分（每字 −120），也不拿 prefer／favor 加分：`asbestos` → J92.0（with presence of asbestos）在 J92.9（without asbestos）前面；NHI `contrast` → 有造影劑在前。查詢本身有 without／no／無 時不扣。

## 排序提示 favor（不是編碼決定）
- 詞庫 `favor` 與 `prefer`（SPEC 8.2，Eugene 對 rupture 的編碼決定，維持原樣）同一機制、加分較小（150 vs 250）：
  - `laceration` → laceration without foreign body（皮膚撕裂傷 S*1.x 在血管、肌腱列前面）
  - `skin tumor` → benign neoplasm of skin（病理前：良性 D23 在 C44 前）
  - `epidermoid cyst`／`inclusion cyst` → epidermal cyst（L72.0 在眼瞼、口腔囊腫前）
  - `diabetic foot ulcer`／`DM foot` → diabetes mellitus with foot ulcer（E1x.621 在 Z86.31 病史前）
  - `verruca` → viral wart（B07 在 A18.4 前）、`phalanx` → transphalangeal（截斷：S68.6 在 S68.1 前）
  - `4th toe` 等 → lesser toe、`1st toe` → great toe

## 詞庫新增（`tools/lexicon_src.js`「dev-set review」一節）
eschar、skin necrosis → gangrene／non-pressure chronic ulcer；hepatoma → liver cell carcinoma；PEComa；port-A → vascular access device；pyomyositis；pyogenic flexor tenosynovitis；diabetic foot ulcer；upper back → back；ALT → thigh；verruca；ganglion cyst；epidermoid／inclusion cyst；near total amputation → partial amputation；phalanx／PIPJ → transphalangeal；metal debris → retained metal fragments；poor healing／dehiscence → disruption of wound；flap site／donor site → postprocedural／following a procedure；flame／scald／contact burn → burn；EAC → auditory canal；temporal region → face；pretibial → lower leg；EHL／FHL／EHB／tibialis anterior／peroneus；`FDP-4`、`EDC-2`（肌腱＋手指號碼）取肌腱的詞庫；1st～5th → thumb～little finger；NHI 中文：脫臼 → 脫位、栓子 → 栓塞物、血管成形 → 血管整形、血管縫合 → 血管修補、Ilizarov → 外固定、compartment syndrome → 筋膜切開、fem-pop bypass → 周邊動靜脈血管繞道。

## 評估（考題與成績只放私人資料夾，不進這個公開 repo）
- 考題：`醫療碼搜尋/資料/評估/`（`gold_miss.json` 搜尋失敗紀錄 30 題；`gold_prs.json` PRS 診斷句 344 題，人工判定可接受的碼）。PRS 題分兩半：第 1–3 批是**開發組**（只根據它設計改進），第 4–6 批是**測試組**（判完就封存，不拿來找改進方向）。工具：`醫療碼搜尋/工具/評估/eval_prs.js`、`eval_search.js`。
- 2026-12-13 結果（第一名／前三名）：

| | 12/08 線上版 | 只修失敗紀錄後 | 這次改版後 |
|---|---|---|---|
| 開發組（186 題） | 36%／42% | 52%／60% | 84%／92% |
| **測試組（158 題，沒用來設計）** | **27%／38%** | **39%／55%** | **58%／75%** |
| 搜尋失敗紀錄（30 題） | 30%／50% | 87%／100% | 87%／100% |

（測試組的限制：標註第 5 批時注意到「post 之後的診斷被切掉」這個一般性錯誤，修法也用開發組的例子驗證過；另有一句測試組的句子被當成功能測試的例子看過一次。其餘測試組的句子沒有用來調整。）

- 守住舊行為：隨機 1,150 個查詢（NHI、ICD 的單字、兩字、中文）和 12/08 版比，第一名只有 8 個改變（都是否定與 laceration 的預期改變），沒有任何查詢少掉結果或變成沒結果；bench 100%。
- 速度（NAS，輪流量）：NHI p95 3.0 → 2.5 ms；ICD 逐字輸入 p95 40.5 → 37.4 ms；長診斷句 p95 222 → 210 ms（加了子查詢快取與打錯字候選快取）。ICD 索引建立約多 4%（否定字）。
