"""Pull every item published in the window from four public sources into data/docs.json.

    python scripts/fetch.py            # needs network (runs in GitHub Actions)

Sources: the Internal Revenue Bulletin (every Rev. Proc., Notice, Rev. Rul., T.D., REG and
Announcement, full text), the Federal Register's IRS documents, IRS news releases, and New York
State's technical memoranda (TSB-M). A Federal Register rule that also appears in the bulletin is
kept once, under the bulletin, with the earlier of the two dates.
"""
import gzip
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from watcher import config as C  # noqa: E402

S = requests.Session()
S.headers["User-Agent"] = C.UA
ITEM = re.compile(r"^(Rev\. ?Proc\.|Rev\. ?Rul\.|Notice|T\.? ?D\.?|Announcement|REG)[\s-]*\d[\d-]*$")
ITEM_IN = re.compile(r"(Rev\. ?Proc\.|Rev\. ?Rul\.|Notice|T\.? ?D\.?|Announcement|REG)[\s-]*\d{4,6}(-\d+)*")
BACK_MATTER = {"Definition of Terms", "Definition of Terms and Abbreviations", "Numerical Finding List",
               "Finding List of Current Actions on Previously Published Items", "Abbreviations"}


def dash(s):
    return s.replace("\u2013", "-").replace("\u2014", "-").replace("\u2011", "-")


def canon(s):
    s = re.sub(r"\s+", " ", dash(s).strip())
    s = re.sub(r"^Rev\. ?Proc\.", "Rev. Proc.", s)
    s = re.sub(r"^Rev\. ?Rul\.", "Rev. Rul.", s)
    s = re.sub(r"^T\.? ?D\.? ?", "T.D. ", s)
    s = re.sub(r"^REG[\s-]*", "REG-", s)
    return s
LOG = []


def get(url, **kw):
    for attempt in range(4):
        try:
            r = S.get(url, timeout=60, **kw)
            if r.status_code == 200:
                return r
            LOG.append(f"{r.status_code} {url}")
            if r.status_code in (403, 404):
                return None
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", "0") or 0) or 20 * (attempt + 1))
                continue
        except requests.RequestException as e:
            LOG.append(f"error {url}: {e}")
        time.sleep(2 + 3 * attempt)
    return None


def in_window(d):
    return C.START <= d <= C.END


INLINE = ["a", "span", "em", "strong", "b", "i", "u", "sup", "sub", "abbr", "cite", "small", "code"]


def lines_of(soup):
    """Page text, one line per block element; links and other inline tags stay inside their sentence."""
    for t in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        t.decompose()
    for t in soup.find_all(INLINE):
        t.unwrap()
    soup.smooth()
    text = soup.get_text("\n")
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


# ---------- Internal Revenue Bulletin ----------
def irb():
    r = get(C.IRB_INDEX)
    if not r:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        m = re.search(r"/irb/(2026-\d\d)_irb", a["href"], re.I)
        if m and m.group(1) not in [x[0] for x in links]:
            links.append((m.group(1), "https://www.irs.gov" + a["href"] if a["href"].startswith("/") else a["href"]))
    out = []
    for num, url in sorted(links):
        if int(num.split("-")[1]) < 34:
            continue
        p = get(url)
        if not p:
            continue
        raw = ROOT / "data/raw/irb"
        raw.mkdir(parents=True, exist_ok=True)
        (raw / f"{num}.html.gz").write_bytes(gzip.compress((url + "\n" + p.text).encode()))
    return parse_irb()


def parse_irb():
    """Split each saved bulletin into its items (data/raw/irb/<number>.txt)."""
    out = []
    for path in sorted((ROOT / "data/raw/irb").glob("*.html.gz")):
        num = path.name.split(".")[0]
        url, html = gzip.decompress(path.read_bytes()).decode().split("\n", 1)
        out += irb_items(num, url, lines_of(BeautifulSoup(html, "html.parser")))
    best = {}
    for d in out:
        if d["number"] not in best or d["chars"] > best[d["number"]]["chars"]:
            best[d["number"]] = d
    return list(best.values())


def irb_items(num, url, ls):
    ls = [dash(ln) for ln in ls]
    date = None
    for ln in ls[:80]:
        m = re.match(r"^([A-Z][a-z]+ \d{1,2}, 2026)$", ln)
        if m:
            date = datetime.strptime(m.group(1), "%B %d, %Y").strftime("%Y-%m-%d")
            break
    if not date or not in_window(date):
        LOG.append(f"irb {num}: date {date} outside window or missing")
        return []
    end = next((i for i, ln in enumerate(ls) if i > 200 and ln in BACK_MATTER), len(ls))
    toc = set()
    for ln in ls[:end]:
        for m in ITEM_IN.finditer(ln):
            toc.add(canon(m.group(0)))
    heads = [i for i, ln in enumerate(ls[:end]) if ITEM.match(ln)]
    segs = {}
    for k, i in enumerate(heads):
        j = heads[k + 1] if k + 1 < len(heads) else end
        name = canon(ls[i])
        body = "\n".join(ls[i + 1:j])
        if len(body) > len(segs.get(name, "")):
            segs[name] = body
    out = []
    for name, body in segs.items():
        if len(body) < 400:
            continue
        title = next((ln for ln in body.splitlines()[:8] if len(ln) > 25 and "Internal Revenue Service" not in ln), name)
        out.append({"id": f"irb:{name}", "source": "irb", "number": name, "title": title[:200],
                    "date": date, "url": url, "bulletin": num,
                    "text": body[:C.MAX_DOC_CHARS], "chars": len(body)})
    LOG.append(f"irb {num} ({date}): {len(out)} items")
    return out
    return out


# ---------- Federal Register ----------
def federal_register():
    out, page = [], 1
    fields = ["document_number", "title", "type", "abstract", "publication_date", "html_url",
              "raw_text_url", "action", "dates", "effective_on"]
    while True:
        params = [("conditions[agencies][]", C.FR_AGENCY),
                  ("conditions[publication_date][gte]", C.START),
                  ("conditions[publication_date][lte]", C.END),
                  ("per_page", "100"), ("page", str(page)), ("order", "oldest")]
        params += [("fields[]", f) for f in fields]
        r = get(C.FR_API, params=params)
        if not r:
            break
        js = r.json()
        for d in js.get("results", []):
            time.sleep(1.5)
            t = get(d["raw_text_url"]) if d.get("raw_text_url") else None
            text = t.text if t else (d.get("abstract") or "")
            if "<pre" in text[:2000] or "<html" in text[:200]:
                text = BeautifulSoup(text, "html.parser").get_text()
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            out.append({"id": f"fr:{d['document_number']}", "source": "federal_register",
                        "number": d["document_number"], "title": d["title"], "type": d.get("type"),
                        "action": d.get("action"), "date": d["publication_date"], "url": d["html_url"],
                        "text": text[:C.MAX_DOC_CHARS], "chars": len(text)})
        if page >= js.get("total_pages", 1):
            break
        page += 1
    LOG.append(f"federal register: {len(out)} documents")
    return out


# ---------- IRS news releases ----------
def irs_news():
    seen, out = set(), []
    pages = [C.IRS_NEWS_MONTH_URL.format(month=m) for m in C.IRS_NEWS_MONTHS] + [C.IRS_NEWS_CURRENT]
    for page in pages:
        r = get(page)
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            h = a["href"]
            if not h.startswith("/newsroom/") or h in seen or "news-releases-for" in h:
                continue
            if h.rstrip("/") in ("/newsroom", "/newsroom/news-releases"):
                continue
            seen.add(h)
            p = get("https://www.irs.gov" + h)
            if not p:
                continue
            ls = lines_of(BeautifulSoup(p.text, "html.parser"))
            ir = next((ln for ln in ls if re.match(r"^(IR|COVID Tax Tip|Tax Tip)-?\s?2026-\d+", ln)), None)
            mline = next((ln for ln in ls if re.search(r"(IR-2026-\d+),?\s+([A-Z][a-z]+\.? \d{1,2}, 2026)", ln)), None)
            if not mline:
                continue
            m = re.search(r"(IR-2026-\d+),?\s+([A-Z][a-z]+)\.? (\d{1,2}), 2026", mline)
            mon = m.group(2)[:3]
            date = datetime.strptime(f"{mon} {m.group(3)} 2026", "%b %d %Y").strftime("%Y-%m-%d")
            if not in_window(date):
                continue
            start = ls.index(mline)
            title = ls[start - 1] if start > 0 else a.get_text(strip=True)
            end = next((i for i, ln in enumerate(ls) if i > start and ln.startswith("Page Last Reviewed")), len(ls))
            body = "\n".join(ls[start:end])
            out.append({"id": f"news:{m.group(1)}", "source": "irs_news", "number": m.group(1),
                        "title": (a.get_text(strip=True) or title)[:200], "date": date,
                        "url": "https://www.irs.gov" + h, "text": body[:C.MAX_DOC_CHARS], "chars": len(body)})
    LOG.append(f"irs news: {len(out)} releases")
    return out


# ---------- New York State TSB-M ----------
def ny():
    out, seen = [], set()
    for page in C.NY_MEMO_PAGES:
        r = get(page)
        if not r:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for row in soup.find_all("tr"):
            txt = " ".join(row.get_text(" ").split())
            m = re.search(r"(TSB-M-26[\w()-]*)", txt)
            dm = re.search(r"([A-Z][a-z]+ \d{1,2}, 2026)", txt)
            a = row.find("a", href=True)
            if not (m and dm and a) or m.group(1) in seen:
                continue
            date = datetime.strptime(dm.group(1), "%B %d, %Y").strftime("%Y-%m-%d")
            if not in_window(date):
                continue
            seen.add(m.group(1))
            url = requests.compat.urljoin(page, a["href"])
            p = get(url)
            body = "\n".join(lines_of(BeautifulSoup(p.text, "html.parser"))) if p else txt
            out.append({"id": f"ny:{m.group(1)}", "source": "ny_dtf", "number": m.group(1), "title": txt[:200],
                        "date": date, "url": url, "text": body[:C.MAX_DOC_CHARS], "chars": len(body)})
    LOG.append(f"ny dtf: {len(out)} memos")
    return out


def main():
    if "--parse-irb" in sys.argv:          # re-split saved bulletins without fetching anything
        docs = [d for d in json.loads((ROOT / "data/docs.json").read_text()) if d["source"] != "irb"]
        docs += parse_irb()
        docs.sort(key=lambda d: (d["date"], d["id"]))
        (ROOT / "data/docs.json").write_text(json.dumps(docs, indent=1))
        print(f"{len(docs)} documents; " + "; ".join(LOG))
        return
    docs = irb()
    fr = federal_register()
    have = {d["number"] for d in docs}
    for d in fr:
        head = d["text"][:6000] + " " + d["title"]
        ids = ["T.D. " + x for x in re.findall(r"\bT\.? ?D\.? (\d{5})\b", head)] + re.findall(r"\bREG-\d+-\d+\b", head)
        twin_id = next((x for x in ids if x in have), None)
        if twin_id:
            twin = next(x for x in docs if x["number"] == twin_id)
            twin["fr_url"], twin["date"] = d["url"], min(twin["date"], d["date"])
            continue
        docs.append(d)
    docs += irs_news() + ny()
    docs.sort(key=lambda d: (d["date"], d["id"]))
    (ROOT / "data").mkdir(exist_ok=True)
    (ROOT / "data/docs.json").write_text(json.dumps(docs, indent=1))
    (ROOT / "data/fetch_log.txt").write_text("\n".join(LOG) + "\n")
    by = {}
    for d in docs:
        by[d["source"]] = by.get(d["source"], 0) + 1
    print(f"{len(docs)} documents {by}")
    print("\n".join(LOG[-40:]))


if __name__ == "__main__":
    main()
