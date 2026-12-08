#!/usr/bin/env python3
"""Run from repo root: python3 -I tests/test_build.py  (exit 0 = pass)."""
import csv, io, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_nhi as B  # noqa: E402

OFFICIAL = os.environ.get("NHI_OFFICIAL_CSV", "/home/claude/dl_nhi_official/nhi_official.csv")
fails = []


def check(name, ok, info=""):
    print(("PASS " if ok else "FAIL ") + name + (" -- " + str(info) if info and not ok else ""))
    if not ok:
        fails.append(name)


doc = json.load(open(os.path.join(ROOT, "nhi.json"), encoding="utf-8"))
rows = doc["rows"]
codes = [r[0] for r in rows]
check("nhi.json header", doc["v"] == 2 and doc["count"] == len(rows) and re.fullmatch(r"\d{4}-\d\d-\d\d", doc["date"]))
check("nhi.json row schema (6 elements; optional 7th = fx; optional 8th = text before correction)",
      all(len(r) in (6, 7, 8) and isinstance(r[3], (int, float)) and not isinstance(r[3], bool)
          and all(isinstance(r[i], str) for i in (0, 1, 2, 4, 5)) and (len(r) < 7 or isinstance(r[6], str))
          and (len(r) < 8 or (isinstance(r[7], dict) and r[7] and set(r[7]) <= {"zh", "en"})) and (len(r) != 7 or r[6]) for r in rows))
check("fx is lowercase, space separated, no duplicates", all(r[6] == r[6].lower() and r[6] == " ".join(r[6].split()) and len(r[6].split()) == len(set(r[6].split()))
                                                              for r in rows if len(r) > 6))
check("nhi.json sorted + unique", codes == sorted(set(codes)))
check("kw is lowercase, space separated", all(r[5] == r[5].lower() and r[5] == " ".join(r[5].split()) for r in rows))
check("whitespace collapsed in zh/en/note", all(r[i] == " ".join(r[i].split()) for r in rows for i in (1, 2, 4)))
if len(rows) < 5000:
    check("row count", False, len(rows))
else:
    print("PASS row count %d" % len(rows))

if os.path.exists(OFFICIAL):
    off = B.read_official(open(OFFICIAL, "rb").read(), doc["date"])
    check("same code set as official CSV", set(off) == set(codes), (len(off), len(codes)))
    def official_zh(r): return r[7].get("zh", r[1]) if len(r) > 7 else r[1]
    def official_en(r): return r[7].get("en", r[2]) if len(r) > 7 else r[2]
    bad = [r[0] for r in rows if r[0] in off and (official_zh(r), r[3], r[4]) != (off[r[0]][0], off[r[0]][2], off[r[0]][3])]
    check("points/note equal official for every code; zh equals official unless corrected (original kept in orig)", not bad, bad[:5])
    enrich = B.load_enrich(os.path.join(os.path.dirname(B.__file__), "nhi_enrich.tsv"))
    # English name: official when present; when the official one is blank, the old hand-curated name (or blank)
    bad = [r[0] for r in rows if r[0] in off and official_en(r) != (off[r[0]][1] or enrich.get(r[0], ("", ""))[1])]
    check("en equals official (or the old curated name where official is blank) unless corrected (original kept in orig)", not bad, bad[:5])
    check("rows without orig are exactly the official text", all((r[1], r[2]) == (off[r[0]][0], off[r[0]][1] or enrich.get(r[0], ("", ""))[1]) for r in rows if r[0] in off and len(r) < 8))
    raw = {}
    for r in list(csv.reader(io.StringIO(open(OFFICIAL, encoding="utf-8-sig", newline="").read())))[1:]:
        raw[r[0]] = r
    check("points numerically equal raw CSV column", all(float(raw[r[0]][1]) == r[3] for r in rows))
else:
    print("NOTICE: %s not found, skipping official-CSV comparison" % OFFICIAL)

# abbreviations searchable in the old data survive
index = {r[0]: r for r in rows}
def searchable(code, tok):
    r = index[code]
    words = B.en_words(r[2]) | set(re.findall(r"[a-z0-9]+", B.norm(r[1]))) | set(r[5].split()) | set((r[6] if len(r) > 6 else "").split())
    return tok in words
check("62007C has ftsg", searchable("62007C", "ftsg"))
check("62014C has stsg", searchable("62014C", "stsg"))
check("18022B has cag", searchable("18022B", "cag"))
lost = []
for line in open(os.path.join(ROOT, "tests", "legacy_nhi.txt"), encoding="utf-8"):
    p = line.strip().split("|")
    if len(p) < 3 or p[0] not in index:
        continue
    zh, en = B.split_desc(" ".join(p[1:-1]).strip())
    r = index[p[0]]
    for a in B.abbreviations(en):
        if not searchable(p[0], a):
            lost.append((p[0], a))
check("every old abbreviation still searchable", not lost, lost[:5])

# safety gates refuse bad input
def run_build(text, out=None, today="2026-11-18"):
    d = tempfile.mkdtemp()
    src = os.path.join(d, "in.csv")
    open(src, "wb").write(text if isinstance(text, bytes) else text.encode("utf-8"))
    dst = out or os.path.join(d, "out.json")
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "build_nhi.py"), "--csv", src, "--out", dst, "--today", today],
                       capture_output=True, text=True)
    return p.returncode, dst, p.stderr

HEAD = ",".join(B.HEADER) + "\n"
def fake(n, extra=()):
    lines = ["%05dB,%d,20210301,29101231,en,zh,note" % (i, 100 + i) for i in range(n)]
    lines += list(extra)
    return HEAD + "\n".join(lines) + "\n"
must = ["62032B,10,20210301,29101231,a,b,", "48004C,10,20210301,29101231,a,b,", "64153B,10,20210301,29101231,a,b,"]

rc, dst, err = run_build(fake(5200, must)); check("gate sanity: valid fake input builds", rc == 0, err)
rc, dst, err = run_build(fake(4000, must)); check("gate: < 5000 rows refused", rc != 0 and not os.path.exists(dst))
rc, dst, err = run_build(HEAD.replace("健保支付點數", "點數") + fake(5200, must)[len(HEAD):]); check("gate: header mismatch refused", rc != 0 and not os.path.exists(dst))
rc, dst, err = run_build(fake(5200, must[:2])); check("gate: required code missing refused", rc != 0 and not os.path.exists(dst))
rc, dst, err = run_build(fake(5200, must) + "00001B,12\n"); check("gate: garbled row refused", rc != 0 and not os.path.exists(dst))
rc, dst, err = run_build(fake(5200, must).replace("100,20210301", "abc,20210301", 1)); check("gate: non-numeric points refused", rc != 0)
rc, dst, err = run_build(b"\xff\xfe\x00garbage"); check("gate: non-UTF8 garbage refused", rc != 0)
rc, dst, err = run_build(fake(5200, must)[:3000]); check("gate: truncated file refused", rc != 0)
# vs previous data: disappearing codes / changed points leave the old file untouched
prev = os.path.join(tempfile.mkdtemp(), "nhi.json")
rc, _, _ = run_build(fake(5200, must), out=prev); before = open(prev, "rb").read()
rc, _, err = run_build(fake(5200 - 900, must), out=prev, today="2026-12-01")
check("gate: > 15% codes disappearing refused, file untouched", rc != 0 and open(prev, "rb").read() == before, err)
changed = HEAD + "\n".join("%05dB,%d,20210301,29101231,en,zh,note" % (i, 100 + i + (7 if i % 2 else 0)) for i in range(5200)) + "\n" + "\n".join(must) + "\n"
rc, _, err = run_build(changed, out=prev, today="2026-12-01")
check("gate: > 30% points changing refused, file untouched", rc != 0 and open(prev, "rb").read() == before, err)

# ---- fixes to the official text: tools/nhi_fixes.tsv + tools/nhi_bridge.tsv -------------------------------
# Specific-code checks look at the OUTCOME (so they still pass when the official file fixes its own typo)
# and skip with a NOTICE when a code has disappeared: these checks must never break the monthly update.
TOOLS = os.path.dirname(B.__file__)
fixes = B.load_fixes(os.path.join(TOOLS, "nhi_fixes.tsv"))
bridge = B.load_bridge(os.path.join(TOOLS, "nhi_bridge.tsv"))
fxof = {r[0]: (r[6].split() if len(r) > 6 else []) for r in rows}
WORD = r"(?<![A-Za-z0-9])[A-Za-z]+(?![A-Za-z0-9])"
def words_of(text): return [w.lower() for w in re.findall(WORD, text)]
def with_code(code, fn, label):
    if code in index:
        check(label, fn(index[code]))
    else:
        print("NOTICE: %s not in this nhi.json, skipped: %s" % (code, label))

gone = sorted(set(list(fixes["C"]) + list(fixes["R"])) - set(index))
if gone:
    print("NOTICE: per-code fixes for codes no longer in the official file: %s" % " ".join(gone))
unused = [w for w in fixes["E"] if not any(w in fxof[r[0]] for r in rows)]
if unused:
    print("NOTICE: typo rules no longer matching any row (official may have fixed them): %s" % " ".join(unused))
check("no corrected typo is still displayed", not [(r[0], w) for r in rows for w in words_of(r[2]) if w in fixes["E"]])
check("a corrected typo stays searchable (the old wording is in fx)", not [(r[0], w) for r in rows if len(r) > 7 and "en" in r[7] for w in words_of(r[7]["en"]) if w in fixes["E"] and w not in fxof[r[0]]])
check("every search-only (S) rule is applied where its word appears",
      not [(r[0], w, t) for r in rows for w in set(words_of(r[2])) | set(fxof[r[0]]) if w in fixes["S"] for t in fixes["S"][w][0]
           if t not in fxof[r[0]] and t not in words_of(r[2])])
check("typo rule keys are lowercase words with a non-empty replacement", all(re.fullmatch(r"[a-z]+", w) and v[0] for w, v in fixes["E"].items()))
check("every orig differs from the displayed text of its field (nothing recorded for no reason)", all(r[7][k] != r[1 if k == "zh" else 2] for r in rows if len(r) > 7 for k in r[7]))

with_code("64003C", lambda r: "sequestrectomy" in r[2].lower() and "sequestretomy" not in r[2].lower()
          and ("sequestretomy" not in (r[7].get("en", "").lower() if len(r) > 7 else "") or "sequestretomy" in fxof["64003C"]),
          "64003C: English shows the correct spelling; the official misspelling still searchable")
with_code("64004C", lambda r: "肱骨" in r[1] and "膝骨" not in r[1] and "humerus" in r[2].lower() and "tibia" in r[2].lower(),
          "64004C: 膝骨 shown as 肱骨, full English name restored")
with_code("64004C", lambda r: not (set(r[5].split()) & {"debridement", "pelvis", "tibia", "fibula", "osteomyelitis"}),
          "64004C: the abbreviation field holds no plain English words")
with_code("52011C", lambda r: "subclavian" not in r[2].lower() and "clavic" in r[2].lower(), "52011C: Subclavian shown as Clavicle")
with_code("09001C", lambda r: "cholesterol" in r[2].lower() and not re.search(r"cholesterol\d", r[2].lower()), "09001C: Cholestero1 shown as Cholesterol (no stray digit)")
with_code("64136B", lambda r: "carpal bone" in r[2].lower() and "掌骨" in r[1] and {"腕骨", "metacarpal"} <= set(fxof["64136B"]),
          "64136B: contradictory official zh/en left as published, both wordings searchable")

# unit tests of the correction logic
check("match_case keeps capitalisation", (B.match_case("Stiches", "stitches"), B.match_case("STICHES", "stitches"), B.match_case("stiches", "stitches")) == ("Stitches", "STITCHES", "stitches"))
tz, te, to, tw, tn = B.apply_display_fixes("X1", "骨折", "Stiches and Cholestero1, total", {"E": {"stiches": ("stitches", ""), "cholestero": ("cholesterol", "")}, "R": {}, "S": {}, "C": {}})
check("correction: whole words only (Cholestero1 untouched), original kept", te == "Stitches and Cholestero1, total" and to == {"en": "Stiches and Cholestero1, total"} and tw == ["Stiches"], (te, to, tw))
tz, te, to, tw, tn = B.apply_display_fixes("X2", "骨折", "A b", {"E": {}, "R": {"X2": [("en", "zzz", "y", "")]}, "S": {}, "C": {}})
check("R rule that no longer matches is skipped with a warning, not an error", te == "A b" and to is None and len(tn) == 1)
tz, te, to, tw, tn = B.apply_display_fixes("X3", "膝骨", "radius ulna humerus", {"E": {}, "R": {"X3": [("zh", "膝骨", "肱骨", ""), ("en", "radius ulna humerus", "Radius, ulna, humerus", "")]}, "S": {}, "C": {}})
check("R rules change zh and en and keep both originals", (tz, te, to) == ("肱骨", "Radius, ulna, humerus", {"zh": "膝骨", "en": "radius ulna humerus"}), (tz, te, to))

def fxrow(zh, en, code="99999B"):
    kw, extra = B.keywords(code, zh, en, ("", ""))
    return B.fixes_for(code, zh, en, "", kw, fixes, bridge, extra).split()
check("bridge: English-only humerus -> 肱骨", "肱骨" in fxrow("骨折復位術", "Reduction of humerus fracture"))
check("bridge: Chinese-only 肱骨 -> humerus", "humerus" in fxrow("肱骨骨折復位術", "Reduction of arm fracture"))
check("bridge: both sides agree -> nothing added", fxrow("肱骨骨折復位術", "Reduction of humerus fracture") == [])
check("bridge: metacarpal is not carpal", "腕骨" not in fxrow("骨折復位術", "Metacarpal fracture fixation") and "掌骨" in fxrow("骨折復位術", "Metacarpal fracture fixation"))
check("bridge: carpal tunnel is not 腕骨", "腕骨" not in fxrow("腕隧道鬆解術", "Carpal tunnel release"))
check("bridge: 膝蓋骨 / 膝骨 do not add knee", "knee" not in fxrow("膝蓋骨骨折", "Patella fracture") and "knee" not in fxrow("膝骨", ""))
check("S rule: lymphoedema also searchable as lymphedema, display untouched", "lymphedema" in fxrow("淋巴水腫", "Lymphoedema surgery"))

rc, dst, err = run_build(fake(5200, must + ["64003C,10,20210301,29101231,Sequestretomy test,骨髓炎測試,"]))
if rc == 0:
    built = {r[0]: r for r in json.load(open(dst, encoding="utf-8"))["rows"]}
    r = built["64003C"]
    check("pipeline output: typo corrected on screen, original kept, old spelling searchable",
          r[2] == "Sequestrectomy test" and r[1] == "骨髓炎測試" and len(r) == 8 and r[7] == {"en": "Sequestretomy test"} and "sequestretomy" in r[6].split(), r)
else:
    check("pipeline build with fixes", False, err)
rc, dst, err = run_build(fake(5200, must + ["64004C,10,20210301,29101231,x,沒有那兩個字,"]))
check("pipeline: a per-code rule that no longer matches does not fail the build", rc == 0, err)

# icd_alias.txt format
icd = {}
for line in open(os.path.join(ROOT, "icd.txt"), encoding="utf-8"):
    p = line.rstrip("\n").split("|")
    if len(p) >= 3:
        icd[p[0]] = p[2]
path = os.path.join(ROOT, "icd_alias.txt")
size = os.path.getsize(path)
ok_fmt, last, n = True, "", 0
for line in open(path, encoding="utf-8"):
    n += 1
    code, sep, rest = line.rstrip("\n").partition("|")
    terms = rest.split("; ")
    ok_fmt &= bool(sep) and code in icd and code > last and "|" not in rest and all(t and ";" not in t for t in terms)
    last = code
check("icd_alias.txt format (codes exist, sorted, no | or ; in terms)", ok_fmt)
check("icd_alias.txt size <= 2.5 MB (%d bytes, %d codes)" % (size, n), size <= 2_500_000 and n > 5000)

print("\n%s: %d check(s) failed" % ("FAILED" if fails else "OK", len(fails)) if fails else "\nALL CHECKS PASSED")
sys.exit(1 if fails else 0)
