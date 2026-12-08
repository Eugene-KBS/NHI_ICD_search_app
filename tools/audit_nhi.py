#!/usr/bin/env python3
"""Audit nhi.json for NEW suspected errors in the official data (read-only, stdlib only).
Usage: python3 -I tools/audit_nhi.py [--nhi nhi.json] [--all]

Prints, for human review (nothing is changed):
  1. English words that look like typos (rare in the fee schedule, absent from ICD-10 vocabulary, one or two
     edits away from a common word) and are not yet handled by tools/nhi_fixes.tsv or reviewed in
     tools/nhi_audit_ignore.txt.
  2. Rows whose Chinese and English name DISAGREE about a body part (each names one the other lacks), per
     tools/nhi_bridge.tsv, not yet reviewed.
  3. Counts of rows with no / very short English, by section.
Decide each candidate once: a clear typo -> add an `E` line (or `R` for a multi-word / one-code fix) to
tools/nhi_fixes.tsv; a Chinese/English conflict you cannot resolve -> a `C` line (search only); fine as is -> add the
word (or `code:<CODE>`) to tools/nhi_audit_ignore.txt.
--all also lists candidates that were already reviewed."""
import argparse, collections, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_nhi as B  # noqa: E402


def words(s):
    return re.findall(r"[a-z]+", s.lower())


def osa(a, b, k):
    """Optimal-string-alignment distance, early exit above k."""
    la, lb = len(a), len(b)
    if abs(la - lb) > k:
        return k + 1
    prev2, prev = None, list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        mn = cur[0]
        for j in range(1, lb + 1):
            c = 0 if a[i - 1] == b[j - 1] else 1
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + c)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, prev2[j - 2] + 1)
            cur[j] = v
            mn = min(mn, v)
        if mn > k:
            return k + 1
        prev2, prev = prev, cur
    return prev[lb]


def load_ignore(path):
    out = set()
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.split("#", 1)[0].strip()
            if line:
                out.add(line)
    return out


def typo_candidates(rows, root):
    icd = collections.Counter()
    for line in open(os.path.join(root, "icd.txt"), encoding="utf-8"):
        p = line.rstrip("\n").split("|")
        if len(p) >= 3:
            icd.update(set(words(p[2])))
    p = os.path.join(root, "icd_alias.txt")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            q = line.rstrip("\n").split("|", 1)
            if len(q) == 2:
                icd.update(set(words(q[1])))
    df = collections.Counter()
    where = collections.defaultdict(list)
    for r in rows:
        for w in set(words(r[2])):
            df[w] += 1
            where[w].append(r[0])
    good = [w for w in set(icd) | {w for w, c in df.items() if c >= 4} if len(w) >= 5]
    byfirst = collections.defaultdict(list)
    for w in good:
        byfirst[w[0]].append(w)
    out = []
    for w, c in sorted(df.items()):
        if len(w) < 6 or c > 3 or w in icd:
            continue
        k = 1 if len(w) <= 8 else 2
        best = []
        for g in byfirst[w[0]]:
            if g != w and abs(len(g) - len(w)) <= k and osa(w, g, k) <= k:
                best.append((-(icd.get(g, 0) + df.get(g, 0)), g))
        if best:
            best.sort()
            out.append((w, c, [b[1] for b in best[:3]], where[w][:4]))
    return out


def disagreements(rows, enrich, bridge):
    out = []
    for r in rows:
        code, zh, en, kw = r[0], B.norm(r[1]), B.norm(r[2]), r[5]
        en_all = en + " " + B.norm(enrich.get(code, ("", ""))[1])
        if not r[2].strip() and code not in enrich:
            continue
        zc = {b[0] for b in bridge if b[1].search(zh)}
        ec = {b[0] for b in bridge if b[2].search(en_all)}
        if zc - ec and ec - zc:
            out.append((code, sorted(zc - ec), sorted(ec - zc), r[1][:40], r[2][:50]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nhi", default=os.path.join(ROOT, "nhi.json"))
    ap.add_argument("--all", action="store_true", help="also show candidates already reviewed")
    a = ap.parse_args(argv)
    rows = json.load(open(a.nhi, encoding="utf-8"))["rows"]
    ignore = load_ignore(os.path.join(HERE, "nhi_audit_ignore.txt"))
    fixes = B.load_fixes(os.path.join(HERE, "nhi_fixes.tsv"))
    bridge = B.load_bridge(os.path.join(HERE, "nhi_bridge.tsv"))
    enrich = B.load_enrich(os.path.join(HERE, "nhi_enrich.tsv"))

    cands = typo_candidates(rows, ROOT)
    new = [c for c in cands if c[0] not in fixes["E"] and c[0] not in fixes["S"] and c[0] not in ignore]
    print("1. English typo candidates in the displayed names (already-corrected typos no longer appear): %d total, %d reviewed (nhi_fixes.tsv / nhi_audit_ignore.txt), %d NEW"
          % (len(cands), len(cands) - len(new), len(new)))
    for w, c, g, codes in (cands if a.all else new):
        print("   %-22s rows=%d  maybe: %-34s %s" % (w, c, ",".join(g), ",".join(codes)))
    dis = disagreements(rows, enrich, bridge)
    newd = [d for d in dis if d[0] not in fixes["C"] and d[0] not in fixes["R"] and ("code:" + d[0]) not in ignore]
    print("2. Chinese/English body-part disagreements: %d total, %d NEW" % (len(dis), len(newd)))
    for d in (dis if a.all else newd):
        print("   %s  zh-only=%s en-only=%s | %s | %s" % d)
    noen = [r for r in rows if not r[2].strip()]
    sect = collections.Counter()
    for r in noen:
        m = re.match(r"^(\d\d)\d{3}[A-Z]$", r[0])
        sect[("letter/other" if not m else "digits " + m.group(1)[0] + "x")] += 1
    print("3. Rows with no English name: %d of %d (%s)" % (len(noen), len(rows), ", ".join("%s: %d" % kv for kv in sect.most_common(6))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
