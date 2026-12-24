import difflib
import json
import re
import urllib.request
from datetime import date, datetime

SOURCE_A = "https://infinitecold1.github.io/Active-call-for-proposals/calls.json"
SOURCE_B = "https://infinitecold1.github.io/Research-funding-alerts/calls.json"
OUT = "calls.json"

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

ROLLING_RE = re.compile(
    r"(rolling|throughout|year[- ]round|always\s+open|open\s*/\s*rolling|"
    r"available\s+anytime|not\s+specified|ongoing|continuous)",
    re.I,
)
EXPIRED_RE = re.compile(r"(link\s*expired|\bexpired\b|\bclosed\b|\binactive\b)", re.I)

STOP_WORDS = {
    "call", "for", "proposal", "proposals", "research", "scheme", "programme",
    "program", "under", "the", "of", "and", "in", "to", "on", "a", "an", "by",
    "with", "from", "at", "2025", "2026", "2027", "2028"
}


def get_json(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read().decode("utf-8-sig", errors="ignore")
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", clean(s).lower()).strip()


def parse_deadline(raw):
    """
    Returns:
      ("rolling", None)
      ("date", "YYYY-MM-DD")
      (None, None)
    """
    s = clean(raw)
    if not s:
        return None, None
    low = s.lower()

    if low in {"–", "-", "—", "n/a", "na"}:
        return "rolling", None
    if ROLLING_RE.search(s):
        return "rolling", None
    if EXPIRED_RE.search(s):
        return None, None

    s2 = re.sub(
        r"^(deadline|last\s*date|closing\s*date|due\s*date|closing|apply\s*by)\s*[:\-]?\s*",
        "", s, flags=re.I
    ).strip()
    s2 = re.sub(r"(\d{1,2})(st|nd|rd|th)\b", r"\1", s2, flags=re.I)
    s2 = re.sub(r"(\d{1,2})-([A-Za-z]{3,9})-(\d{4})", r"\1 \2 \3", s2)

    # Google Sheets Date(YYYY, M, D)
    m = re.search(r"Date\((\d{4}),\s*(\d{1,2}),\s*(\d{1,2})\)", s2)
    if m:
        try:
            return "date", date(int(m.group(1)), int(m.group(2)) + 1, int(m.group(3))).isoformat()
        except Exception:
            pass

    # ISO YYYY-MM-DD
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", s2)
    if m:
        try:
            return "date", date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except Exception:
            pass

    # DD-MM-YYYY or DD/MM/YYYY
    m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", s2)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if mo > 12:
            d, mo = mo, d
        try:
            return "date", date(y, mo, d).isoformat()
        except Exception:
            pass

    # "26 Mar 2027" / "26 March 2027" / "Mar 26, 2027"
    for fmt in (
        "%d %b %Y", "%d %B %Y",
        "%d %b, %Y", "%d %B, %Y",
        "%b %d, %Y", "%B %d, %Y",
        "%b %d %Y", "%B %d %Y",
    ):
        try:
            return "date", datetime.strptime(s2, fmt).date().isoformat()
        except Exception:
            pass

    return None, None


def normalize_record(row):
    if not isinstance(row, dict):
        return None

    scheme = clean(row.get("Scheme") or row.get("Title") or "")
    agency = clean(row.get("Agency") or row.get("Agnecy") or "—") or "—"
    raw_dl = clean(row.get("Deadline") or row.get("LastDate") or "")
    link = clean(row.get("Link") or row.get("URL") or "")

    if not scheme:
        return None

    kind, iso = parse_deadline(raw_dl)

    if kind == "rolling":
        deadline_val = "Rolling"
    elif kind == "date":
        try:
            if date.fromisoformat(iso) < date.today():
                return None
        except Exception:
            return None
        deadline_val = iso
    else:
        return None

    return {
        "Scheme": scheme,
        "Agency": agency,
        "Deadline": deadline_val,
        "Link": link,
    }


def core_title(title):
    t = norm(title)
    t = re.sub(r"\([^)]*\)", " ", t)
    words = [w for w in t.split() if w not in STOP_WORDS]
    return " ".join(words).strip()


def acronyms(title):
    return {m.group(1).upper() for m in re.finditer(r"\(([A-Za-z0-9&/-]{2,12})\)", str(title))}


def is_duplicate(a, b):
    t1, t2 = core_title(a["Scheme"]), core_title(b["Scheme"])
    if t1 and t2:
        if t1 == t2:
            return True
        if len(t1) >= 12 and len(t2) >= 12 and (t1 in t2 or t2 in t1):
            return True
        if difflib.SequenceMatcher(None, t1, t2).ratio() >= 0.84:
            return True
        if acronyms(a["Scheme"]) & acronyms(b["Scheme"]):
            return True

    l1, l2 = a.get("Link", "").lower(), b.get("Link", "").lower()
    if l1 and l2 and len(l1) > 30 and l1 == l2:
        return True

    if norm(a["Agency"]) == norm(b["Agency"]) and t1 and t2:
        s1, s2 = set(t1.split()), set(t2.split())
        if s1 and s2 and len(s1 & s2) / min(len(s1), len(s2)) >= 0.75:
            return True

    return False


def dedupe(records):
    result = []
    for r in records:
        match_idx = -1
        for i, old in enumerate(result):
            if is_duplicate(old, r):
                match_idx = i
                break

        if match_idx == -1:
            result.append(r)
        else:
            old = result[match_idx]
            if old["Agency"] == "—" and r["Agency"] != "—":
                old["Agency"] = r["Agency"]
            if not old["Link"] and r["Link"]:
                old["Link"] = r["Link"]
            if old["Deadline"] == "Rolling" and r["Deadline"] != "Rolling":
                old["Deadline"] = r["Deadline"]
            elif r["Deadline"] != "Rolling" and old["Deadline"] != "Rolling" and r["Deadline"] < old["Deadline"]:
                old["Deadline"] = r["Deadline"]
            if 12 <= len(r["Scheme"]) < len(old["Scheme"]):
                old["Scheme"] = r["Scheme"]

    def sort_key(x):
        is_rolling = 1 if x["Deadline"] == "Rolling" else 0
        return (is_rolling, x["Deadline"] if not is_rolling else "", x["Scheme"].lower())

    result.sort(key=sort_key)
    return result


def main():
    rows = []

    for name, url in [("Active-call-for-proposals", SOURCE_A), ("Research-funding-alerts", SOURCE_B)]:
        try:
            data = get_json(url)
            kept = [normalize_record(r) for r in data]
            kept = [r for r in kept if r]
            print(f"{name}: {len(kept)} active/rolling calls")
            rows.extend(kept)
        except Exception as e:
            print(f"{name} failed: {e}")

    if not rows:
        print("No data fetched; keeping existing calls.json unchanged")
        return

    merged = dedupe(rows)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(merged)} deduplicated calls to {OUT}")


if __name__ == "__main__":
    main()
