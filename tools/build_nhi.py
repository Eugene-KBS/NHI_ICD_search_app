#!/usr/bin/env python3
"""Build nhi.json from the official NHI fee-schedule CSV + tools/nhi_enrich.tsv + tools/nhi_fixes.tsv + tools/nhi_bridge.tsv (stdlib only).
Usage: python3 tools/build_nhi.py [--fetch | --csv PATH] [--out nhi.json] [--today YYYY-MM-DD]
Exit code 1 (and nhi.json untouched) when a safety gate fails."""
import argparse, csv, datetime, io, json, os, re, ssl, sys, unicodedata, urllib.request

URL = "https://info.nhi.gov.tw/api/iode0000s01/Dataset?rId=A21030000I-D20021-001"
SOURCE = "健保署開放資料 A21030000I-D20021-001"
HEADER = ["診療項目代碼", "健保支付點數", "生效起日", "生效迄日", "英文項目名稱", "中文項目名稱", "備註"]
STOP = {"of", "the", "and", "in", "at", "to", "for", "an", "or"}
MUST_HAVE = ["62032B", "48004C", "64153B"]
HERE = os.path.dirname(os.path.abspath(__file__))


class GateError(Exception):
    pass


def fetch(url=URL):
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE") or None)
    req = urllib.request.Request(url, headers={"User-Agent": "nhi-json-builder/2"})
    with urllib.request.urlopen(req, timeout=120, context=ctx) as r:  # honours HTTPS_PROXY
        return r.read()


def clean(s):
    return re.sub(r"\s+", " ", s).strip()


def parse_points(s):
    s = s.strip().replace(",", "")
    if not re.fullmatch(r"\d+(\.\d+)?", s):
        raise GateError("bad points value: %r" % s)
    f = float(s)
    return int(f) if f == int(f) else f


def read_official(raw, today):
    """bytes -> {code: (zh, en, points, note)}. Raises GateError on structural problems."""
    text = raw.decode("utf-8-sig", errors="strict") if isinstance(raw, bytes) else raw
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows or [h.strip() for h in rows[0]] != HEADER:
        raise GateError("header mismatch: %r" % (rows[0] if rows else None))
    best = {}
    for r in rows[1:]:
        if not r:
            continue
        if len(r) != 7:
            raise GateError("garbled row (%d columns): %r" % (len(r), r[:2]))
        code, pts, start, end, en, zh, note = r
        code = code.strip()
        if not code or not re.fullmatch(r"\d{8}", start.strip()) or not re.fullmatch(r"\d{8}", end.strip()):
            raise GateError("garbled row: %r" % r[:4])
        if end.strip() < today.replace("-", ""):
            continue  # expired
        key = start.strip()
        if code not in best or key > best[code][0]:
            best[code] = (key, (clean(zh), clean(en), parse_points(pts), clean(note)))
    return {c: v[1] for c, v in best.items()}


# ---- enrichment keywords -------------------------------------------------
def norm(s):
    return unicodedata.normalize("NFKC", s).lower().replace("臺", "台")


def en_words(en):
    """ASCII words plus joined forms of hyphen/dot/ampersand compounds."""
    en = norm(en)
    w = set(re.findall(r"[a-z0-9]+", en))
    for m in re.findall(r"[a-z0-9]+(?:[-.&][a-z0-9]+)+", en):
        w.add(re.sub(r"[^a-z0-9]", "", m))
    return w


def abbreviations(en):
    out = set()
    for m in re.findall(r"\(([A-Z][A-Z0-9.\-&/]{1,})\)|(?<![A-Za-z0-9])((?:[A-Z]\.){2,}[A-Z]?\.?)|(?<![A-Za-z0-9.\-])([A-Z]{2,6}(?:-[A-Z0-9]{1,3})?)(?![A-Za-z0-9])", en):
        tok = next(x for x in m if x)
        parts = [p for p in re.split(r"[-/]", tok) if p]
        out.add(re.sub(r"[^a-z0-9]", "", tok.lower()))
        if "-" in tok or "/" in tok:
            out.update(re.sub(r"[^a-z0-9]", "", p.lower()) for p in parts)
    return {a for a in out if len(a) >= 2}


def split_desc(desc):
    """Port of splitDesc() in tests/legacy_search.js."""
    last = max((i for i, ch in enumerate(desc) if "一" <= ch <= "龥"), default=-1)
    if last == -1:
        zh, en = "", desc
    else:
        cut = last + 1
        m = re.match(r"^(\s*[)）])", desc[cut:])
        if m:
            cut += len(m.group(0))
        zh, en = desc[:cut].strip(), desc[cut:].strip()
    return re.sub(r"^[-－]\s*", "", zh), re.sub(r"^[-－]\s*", "", en)


def keywords(code, zh, en, old):
    """-> (kw, extra). kw = abbreviations + old Chinese words (lower-weight field; whole-query hits use the
    abbreviation tier). extra = old English words missing from the official English: kept searchable (nothing
    from v1 is lost) but as ordinary-weight fx words, so a row whose official English is truncated (e.g. 64004C)
    does not jump to rank 1 for every plain word of its old name."""
    ozh, oen = old
    ntxt_zh, words = norm(zh), en_words(en)
    kw, extra = set(), set()
    plain = set(re.findall(r"[a-z0-9]+", norm(en)))
    for a in abbreviations(oen) | abbreviations(en):
        if a not in plain:  # e.g. S.T.S.G -> stsg
            kw.add(a)
    for w in en_words(oen) - words:
        if len(w) >= 2 and w not in STOP:
            (kw if w in kw or w in {x for x in abbreviations(oen) | abbreviations(en)} else extra).add(w)
    for run in re.findall(r"[㐀-鿿]+", norm(ozh)):
        if run not in ntxt_zh:
            kw.add(run)
    return " ".join(sorted(kw)), sorted(extra - kw)


def load_enrich(path):
    d = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == 3:
                d[p[0]] = (p[1], p[2])
    return d


# ---- fixes to the official text: display corrections (E, R) + search-only terms (S, C, bridge) ----------
def load_fixes(path):
    """tools/nhi_fixes.tsv -> {"E": {wrong: (right, note)}, "R": {code: [(field, wrong, right, note)]},
    "S": {wrong: ([terms], note)}, "C": {code: ([terms], note)}}. Missing file -> all empty."""
    fx = {"E": {}, "R": {}, "S": {}, "C": {}}
    if not path or not os.path.exists(path):
        return fx
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            kind = p[0]
            try:
                if kind == "E":
                    if not re.fullmatch(r"[a-z]+", p[1]) or not p[2].strip():
                        raise GateError("fixes: E needs one lowercase word and a replacement: %r" % p[1:3])
                    fx["E"][p[1]] = (p[2].strip(), p[3] if len(p) > 3 else "")
                elif kind == "R":
                    if p[2] not in ("zh", "en") or not p[3] or p[4] == p[3]:
                        raise GateError("fixes: bad R rule: %r" % p[1:5])
                    fx["R"].setdefault(p[1], []).append((p[2], p[3], p[4], p[5] if len(p) > 5 else ""))
                elif kind == "S":
                    fx["S"].setdefault(p[1], ([], ""))[0].extend(p[2].split())
                elif kind == "C":
                    fx["C"][p[1]] = (p[2].split(), p[3] if len(p) > 3 else "")
                else:
                    raise GateError("fixes: unknown type %r" % kind)
            except IndexError:
                raise GateError("fixes: too few columns: %r" % line[:60])
    return fx


def load_bridge(path):
    """tools/nhi_bridge.tsv -> [(concept, zh_re, en_re, zh_terms, en_terms)]. Missing file -> []."""
    out = []
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip() or line.startswith("#"):
                continue
            p = line.rstrip("\n").split("\t")
            if len(p) != 5:
                raise GateError("bad bridge line: %r" % line[:60])
            out.append((p[0], re.compile(p[1]), re.compile(p[2]), p[3].split(), p[4].split()))
    return out


def match_case(tok, new):
    if len(tok) > 1 and tok.isupper():
        return new.upper()
    if tok[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def apply_display_fixes(code, zh, en, fixes):
    """Correct clear typos in the DISPLAYED names. -> (zh, en, orig, wrong_texts, warnings).
    orig = {"zh"/"en": text before the correction} for the fields that changed (None when nothing changed);
    wrong_texts = the replaced wording, kept searchable (someone may type what the official PDF says)."""
    cur, orig, wrong, warns = {"zh": zh, "en": en}, {}, [], []
    for field, bad, good, _note in fixes["R"].get(code, []):
        t = cur[field]
        if t.count(bad) != 1:
            warns.append("%s %s: %r not found exactly once (official text changed? review tools/nhi_fixes.tsv)" % (code, field, bad))
            continue
        orig.setdefault(field, t)
        cur[field] = t.replace(bad, good)
        wrong.append(bad)

    def sub(m):
        tok = m.group(0)
        hit = fixes["E"].get(tok.lower())
        if not hit:
            return tok
        wrong.append(tok)
        return match_case(tok, hit[0])

    new_en = re.sub(r"(?<![A-Za-z0-9])[A-Za-z]+(?![A-Za-z0-9])", sub, cur["en"]) if fixes["E"] else cur["en"]  # whole words only: "Cholestero1" is not touched
    if new_en != cur["en"]:
        orig.setdefault("en", cur["en"])
        cur["en"] = new_en
    return cur["zh"], cur["en"], (orig or None), wrong, warns


def fixes_for(code, zh, en, old_en, kw, fixes, bridge, pre=(), wrong=()):
    """Search-only extra terms for one row (zh/en = the displayed text), as a space-joined string ('' when none).
    Terms already present in the row's own zh/en are skipped."""
    nzh, nen = norm(zh), norm(en)
    have = set(re.findall(r"[a-z0-9]+", nen))  # words the English already has (kw words do NOT count:
    add = []                                   # kw is the lower-weight abbreviation field, fx is the normal-weight one)

    def put(terms):
        for t in terms:
            t = norm(t)
            if t in add:
                continue
            if re.fullmatch(r"[a-z0-9]+", t):
                if t in have:
                    continue
            elif t in nzh:
                continue
            add.append(t)

    put(pre)                                      # old English words missing from the official English
    wrong_tokens = []
    for w in wrong:                               # the wording that was corrected stays searchable
        wrong_tokens += re.findall(r"[a-z0-9]+", norm(w)) + re.findall(r"[㐀-鿿]+", norm(w))
    put(wrong_tokens)
    seen = set(re.findall(r"[a-z]+", nen)) | set(wrong_tokens)
    for w in seen:                                # variant spellings / fragments -> search-only terms
        if w in fixes["S"]:
            put(fixes["S"][w][0])
    if code in fixes["C"]:
        put(fixes["C"][code][0])
    en_all = nen + " " + norm(old_en)               # displayed English + the old hand-curated English
    for _concept, zh_re, en_re, zh_terms, en_terms in bridge:
        z_has, e_has = bool(zh_re.search(nzh)), bool(en_re.search(en_all))
        if z_has and not e_has:
            put(en_terms)
        elif e_has and not z_has:
            put(zh_terms)
    return " ".join(add)


# ---- gates + build ---------------------------------------------------------
def check_gates(off, prev_points):
    if len(off) < 5000:
        raise GateError("only %d rows (< 5000)" % len(off))
    for c in MUST_HAVE:
        if c not in off:
            raise GateError("required code %s missing" % c)
    if prev_points:
        gone = [c for c in prev_points if c not in off]
        if len(gone) > 0.15 * len(prev_points):
            raise GateError("%d of %d previous codes disappeared (> 15%%)" % (len(gone), len(prev_points)))
        common = [c for c in prev_points if c in off]
        changed = [c for c in common if prev_points[c] != off[c][2]]
        if common and len(changed) > 0.30 * len(common):
            raise GateError("%d of %d point values changed (> 30%%)" % (len(changed), len(common)))


def build(raw, today, enrich, prev_points=None, fixes=None, bridge=None, warn=None):
    off = read_official(raw, today)
    check_gates(off, prev_points)
    fixes = fixes or {"E": {}, "R": {}, "S": {}, "C": {}}
    bridge = bridge or []
    warn = warn if warn is not None else []
    rows = []
    for c, (zh, en, pts, note) in sorted(off.items()):
        old = enrich.get(c, ("", ""))
        en = en or old[1]  # official English name blank -> keep the hand-curated one from the old data
        zh, en, orig, wrong, w = apply_display_fixes(c, zh, en, fixes)
        warn.extend(w)
        kw, extra = keywords(c, zh, en, old)
        row = [c, zh, en, pts, note, kw]
        fx = fixes_for(c, zh, en, old[1], kw, fixes, bridge, extra, wrong)
        if orig:
            row += [fx, orig]  # 7th = fx (may be ''), 8th = the text before the correction (docs/DATA_FIXES.md)
        elif fx:
            row.append(fx)     # 7th element, optional: search-only terms
        rows.append(row)
    doc = {"v": 2, "date": today, "source": SOURCE, "count": len(rows), "rows": rows}
    return doc, off


def report(off, prev_points):
    if not prev_points:
        print("change report: no previous nhi.json (first build); %d codes" % len(off))
        return
    added = sorted(set(off) - set(prev_points))
    removed = sorted(set(prev_points) - set(off))
    chg = [(c, prev_points[c], off[c][2]) for c in sorted(set(off) & set(prev_points)) if prev_points[c] != off[c][2]]
    print("change report: %d added, %d removed, %d point changes (of %d common)" % (len(added), len(removed), len(chg), len(set(off) & set(prev_points))))
    for label, lst in (("added", added), ("removed", removed)):
        if lst:
            print("  %s: %s%s" % (label, " ".join(lst[:20]), " ..." if len(lst) > 20 else ""))
    for c, a, b in chg[:30]:
        print("  %s: %s -> %s" % (c, a, b))
    if len(chg) > 30:
        print("  ... %d more point changes" % (len(chg) - 30))


def load_prev(path):
    try:
        with open(path, encoding="utf-8") as f:
            return {r[0]: r[3] for r in json.load(f)["rows"]}
    except (OSError, ValueError, KeyError, IndexError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true", help="download the official CSV")
    ap.add_argument("--csv", help="use a local CSV instead of downloading")
    ap.add_argument("--out", default="nhi.json")
    ap.add_argument("--enrich", default=os.path.join(HERE, "nhi_enrich.tsv"))
    ap.add_argument("--fixes", default=os.path.join(HERE, "nhi_fixes.tsv"))
    ap.add_argument("--bridge", default=os.path.join(HERE, "nhi_bridge.tsv"))
    ap.add_argument("--today", default=datetime.date.today().isoformat(), help="YYYY-MM-DD (tests)")
    a = ap.parse_args(argv)
    try:
        datetime.date.fromisoformat(a.today)
        if a.csv:
            raw = open(a.csv, "rb").read()
        elif a.fetch:
            raw = fetch()
        else:
            ap.error("give --fetch or --csv PATH")
        prev = load_prev(a.out)
        fixes, bridge = load_fixes(a.fixes), load_bridge(a.bridge)
        warns = []
        doc, off = build(raw, a.today, load_enrich(a.enrich), prev, fixes, bridge, warns)
    except (GateError, UnicodeDecodeError) as e:
        print("GATE FAILED: %s -- %s left untouched" % (e, a.out), file=sys.stderr)
        return 1
    except OSError as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1
    report(off, prev)
    nfx = sum(1 for r in doc["rows"] if len(r) > 6 and r[6])
    ncor = sum(1 for r in doc["rows"] if len(r) > 7)
    print("fixes: %d rows with search-only fx, %d rows with a corrected display name (%d typo rules, %d per-code rules, %d search-only rules, %d bridge concepts)"
          % (nfx, ncor, len(fixes["E"]), sum(len(v) for v in fixes["R"].values()), len(fixes["S"]) + len(fixes["C"]), len(bridge)))
    for w in warns:
        print("  WARNING: " + w)
    missing = sorted(set(list(fixes["C"]) + list(fixes["R"])) - set(off))
    if missing:
        print("  WARNING: per-code fixes for codes no longer in the official file: %s" % " ".join(missing))
    tmp = a.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    os.replace(tmp, a.out)
    print("wrote %s: %d rows, %d bytes" % (a.out, doc["count"], os.path.getsize(a.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
