"""W0 gate check (Plan 46 §13 W0 row): every citation resolves (Crossref/arXiv); every PDF
passes `%PDF` magic and `pdfinfo` >= 1 page. Live network queries; results written raw.

  python3 -m world.library_check PROJECT_ROOT OUT_JSON
"""
from __future__ import annotations

import csv
import datetime as _dt
import glob
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "ALife-W0-library-check/0.1 (Grok Bot ALife Project - Andreeva; read-only)"
TAIPEI = _dt.timezone(_dt.timedelta(hours=8))
CITE_RE = re.compile(r"\[([A-Z][^\[\]\n]{1,40}? \d{4}[a-z]?)\]")


def http_get(url: str, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(2 * (attempt + 1))
                continue
            return e.code, b""
        except Exception as e:  # network error
            if attempt < 3:
                time.sleep(2 * (attempt + 1))
                continue
            return -1, str(e).encode()
    return -1, b""


def crossref(doi: str) -> dict:
    st, body = http_get("https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="/:;()"))
    ok, got = False, None
    if st == 200:
        try:
            got = json.loads(body)["message"]["DOI"]
            ok = got.lower() == doi.lower()
        except Exception:
            ok = False
    return {"resolver": "crossref", "http": st, "returned_doi": got, "resolves": ok}


def arxiv(aid: str) -> dict:
    st, body = http_get("http://export.arxiv.org/api/query?id_list=" + urllib.parse.quote(aid))
    txt = body.decode("utf-8", "replace")
    ok = st == 200 and "<entry>" in txt and "<title>Error</title>" not in txt
    return {"resolver": "arxiv", "http": st, "resolves": ok}


def pdf_check(path: str) -> dict:
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
    except OSError as e:
        return {"path": path, "exists": False, "error": str(e), "pass": False}
    pages = None
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60).stdout
        m = re.search(r"^Pages:\s+(\d+)", out, re.M)
        pages = int(m.group(1)) if m else None
    except Exception as e:
        out = str(e)
    ok = magic == b"%PDF" and pages is not None and pages >= 1
    return {"path": path, "exists": True, "magic_ok": magic == b"%PDF", "pages": pages, "pass": ok}


def main(root: str, out_path: str) -> dict:
    t0 = _dt.datetime.now(TAIPEI).isoformat(timespec="seconds")
    rows = list(csv.DictReader(open(os.path.join(root, "docs/PDF/World/CATALOG.csv"), encoding="utf-8")))
    cites = []
    for r in rows:
        doi, ax = (r.get("doi") or "").strip(), (r.get("arxiv") or "").strip()
        res = {"world_id": r["world_id"], "key": r["key"], "status": r["status"], "doi": doi, "arxiv": ax}
        checks = []
        if doi:
            checks.append(crossref(doi))
            time.sleep(0.15)
        if ax:
            checks.append(arxiv(ax))
            time.sleep(3.0)  # arXiv API etiquette
        res["checks"] = checks
        res["resolves"] = any(c["resolves"] for c in checks)
        res["reason"] = None if res["resolves"] else ("no DOI or arXiv id" if not checks else "resolver did not confirm")
        cites.append(res)
    # in-text citations in the spec (Plan 46-48)
    keys = {r["key"] for r in rows}
    intext = {}
    for p in sorted(glob.glob(os.path.join(root, "docs/PLAN/4[678]_*.md"))):
        txt = open(p, encoding="utf-8").read()
        body = txt.split("References / 參考文獻")[0]
        for m in CITE_RE.finditer(body):
            k = m.group(1)
            intext.setdefault(k, set()).add(os.path.basename(p))
    unmapped = sorted(k for k in intext if k not in keys)
    # PDFs
    pdfs = sorted(set(glob.glob(os.path.join(root, "docs/PDF/World/**/*.pdf"), recursive=True)))
    for r in rows:
        for col in ("path", "library_path"):
            v = (r.get(col) or "").strip()
            if v and v.lower().endswith(".pdf"):
                pdfs.append(os.path.join(root, v))
    pdf_res = [pdf_check(p) for p in sorted(set(pdfs))]
    for x in pdf_res:
        x["path"] = os.path.relpath(x["path"], root)
    n_res = sum(c["resolves"] for c in cites)
    n_pdf = sum(x["pass"] for x in pdf_res)
    summary = {
        "checked_at_taipei_start": t0, "checked_at_taipei_end": _dt.datetime.now(TAIPEI).isoformat(timespec="seconds"),
        "author": "Grok Bot ALife Project - Andreeva",
        "catalog_rows": len(rows), "catalog_rows_resolving": n_res,
        "catalog_rows_without_doi_or_arxiv": sum(1 for c in cites if not c["checks"]),
        "intext_citation_keys": len(intext), "intext_keys_unmapped_to_catalog": unmapped,
        "pdfs_checked": len(pdf_res), "pdfs_passing": n_pdf,
        "W0_G2_verdict": "PASS" if (n_res == len(rows) and not unmapped) else "FAIL",
        "W0_G3_verdict": "PASS" if (pdf_res and n_pdf == len(pdf_res)) else "FAIL",
    }
    doc = {"summary": summary, "citations": cites, "unresolved": [c for c in cites if not c["resolves"]],
           "intext": {k: sorted(v) for k, v in sorted(intext.items())}, "pdfs": pdf_res}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    return summary


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2]), indent=1, ensure_ascii=False))
