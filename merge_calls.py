import difflib
import json
import re
import urllib.request
from datetime import date, datetime

SOURCE_A = "https://infinitecold1.github.io/Active-call-for-proposals/calls.json"
SOURCE_B = "https://infinitecold1.github.io/Research-funding-alerts/calls.json"
OUT = "calls.json"

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Cache-Control": "no-cache",
}

# Guaranteed entries so key calls never disappear if a source is temporarily stale
MANUAL_CALLS = [
    {
        "Scheme": "Indo-German Joint Call on Bioeconomy 2028",
        "Agency": "DBT",
        "Deadline": "2027-03-26",
        "Link": "https://drive.google.com/file/d/1CDlxuC_wclHhiLybaf8f_NKXz_IVdkyq/view",
    },
]

ROLLING_RE = re.compile(
    r"(rolling|throughout|year[- ]round|always\s+open|open\s*/\s*rolling|"
    r"available\s+anytime|not\s+specified|ongoing|continuous|phase[- ]?1)",
    re.I,
)
EXPIRED_RE = re.compile(r"(link\s*expired|\bexpired\b|\bclosed\b|\binactive\b)", re.I)

STOP_WORDS = {
    "call", "for", "proposal", "proposals", "research", "scheme", "programme",
    "program", "under", "the", "of", "and", "in", "to", "on", "a", "an", "by",
    "with", "from", "at", "2024", "2025", "2026", "2027", "2028", "2029",
}

# Generic agency acronyms should NOT be used alone as duplicate proof
AGENCY_ACRONYMS = {
    "DST", "DBT", "ICMR", "ICSSR", "ANRF", "BIRAC", "DRDO", "CSIR",
    "EMBO", "IGSTC", "NBHM", "BRNS", "MSPI", "MOSPI", "MEITY", "MNRE",
    "ADBI", "SNSF", "CEFIPRA", "UGC", "AICTE", "ISRO", "MHA", "MOES",
    "NCPOR", "NIDM", "OPCW", "PDF",
}


def get_json(url):
    sep = "&" if "?" in url else "?"
    full_url = f"{url}{sep}t={int(datetime.now().timestamp())}"
    req = urllib.request.Request(full_url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read().decode("utf-8-sig", errors="ignore")
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", clean(s).lower()).strip()


def balance_brackets(s):
    out = []
    depth = 0
    for ch in s:
        if ch == "(":
            depth += 1
            out.append(ch)
        elif ch == ")":
            if depth > 0:
                depth -= 1
                out.append(ch)
        else:
            out.append(ch)
    if depth > 0:
        out.append(")" * depth)
    return "".join(out)


def clean_title(raw):
    t = clean(raw)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = t.replace("**", "").replace("__", "").replace("`", "")
    t = re.sub(r"\s*(Active|Expired|Apply Now|View Official.*)$", "", t, flags=re.I)
    t = t.strip(" -|•>.")
    t = balance_brackets(t)
    return clean(t)


def parse_deadline(raw):
    """
    Returns:
      ("rolling", None)
      ("date", "YYYY-MM-DD")
      ("text", original_deadline_text)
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

    # 26 Mar 2027 / 26 March 2027 / Mar 26, 2027 / March 26, 2027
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

    return "text", s


def normalize_record(row):
    if not isinstance(row, dict):
        return None

    scheme = clean_title(row.get("Scheme") or row.get("Title") or "")
    agency = clean(row.get("Agency") or row.get("Agnecy") or "—") or "—"
    raw_dl = clean(row.get("Deadline") or row.get("LastDate") or "")
    link = clean(row.get("Link") or row.get("URL") or "")

    if not scheme:
        return None

    kind, val = parse_deadline(raw_dl)

    if kind == "rolling":
        deadline_val = "Rolling"
    elif kind == "date":
        try:
            if date.fromisoformat(val) < date.today():
                return None
        except Exception:
            return None
        deadline_val = val
    elif kind == "text":
        deadline_val = val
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


def scheme_acronyms(title):
    found = set()
    for m in re.finditer(r"\(([A-Za-z0-9&/._-]{2,18})\)", str(title)):
        token = m.group(1).upper()
        if token not in AGENCY_ACRONYMS and len(token) >= 3:
            found.add(token)
    return found


def is_duplicate(a, b):
    t1, t2 = core_title(a["Scheme"]), core_title(b["Scheme"])

    if t1 and t2:
        if t1 == t2:
            return True

        # Containment (e.g. "Scientific Exchange Grants" inside longer title)
        if len(t1) >= 12 and len(t2) >= 12 and (t1 in t2 or t2 in t1):
            return True

        # High fuzzy similarity
        ratio = difflib.SequenceMatcher(None, t1, t2).ratio()
        if ratio >= 0.82:
            return True

    # Shared specific scheme acronym (e.g. CSRI-PDF, SING, ACE, IRTG, PCP)
    a1, a2 = scheme_acronyms(a["Scheme"]), scheme_acronyms(b["Scheme"])
    if a1 & a2:
        return True

    # Same deep link
    l1, l2 = a.get("Link", "").lower().strip(), b.get("Link", "").lower().strip()
    if l1 and l2 and len(l1) > 30 and l1 == l2:
        return True

    # Same agency + strong token overlap
    if norm(a["Agency"]) == norm(b["Agency"]) and t1 and t2:
        s1 = set(t1.split())
        s2 = set(t2.split())
        if s1 and s2:
            overlap = len(s1 & s2) / min(len(s1), len(s2))
            if overlap >= 0.72:
                return True

    return False


def normalize_agency_code(agency, scheme="", link=""):
    blob = f"{agency} {scheme} {link}".lower()
    if ("icssr" in blob or "social science" in blob) and ("adbi" in blob or "asian development bank" in blob):
        return "ICSSR & ADBI"
    if ("icssr" in blob or "social science" in blob) and ("dfg" in blob or "german research" in blob):
        return "ICSSR-DFG"
    if ("dst" in blob or "science" in blob) and ("snsf" in blob or "swiss" in blob):
        return "DST-SNSF"
    for key, val in [
        ("birac", "BIRAC"), ("icmr", "ICMR"), ("icssr", "ICSSR"),
        ("anrf", "ANRF"), ("igstc", "IGSTC"), ("embo", "EMBO"),
        ("drdo", "DRDO"), ("nbhm", "NBHM"), ("brns", "BRNS"),
        ("dbt", "DBT"), ("dst", "DST"), ("csir", "CSIR"),
        ("indiaai", "IndiaAI"), ("moes", "MoES"), ("ncpor", "NCPOR"),
        ("meity", "MeitY"), ("mnre", "MNRE"), ("cefipra", "CEFIPRA"),
        ("ugc", "UGC"), ("steel", "Ministry of Steel"),
    ]:
        if key in blob:
            return val
    return clean(agency) or "—"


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

            # Prefer stronger agency code
            if old["Agency"] in ("—", "") and r["Agency"] not in ("—", ""):
                old["Agency"] = r["Agency"]
            elif len(r["Agency"]) < len(old["Agency"]) and r["Agency"] != "—":
                old["Agency"] = r["Agency"]

            # Prefer specific link over empty/generic
            if not old["Link"] and r["Link"]:
                old["Link"] = r["Link"]
            elif r["Link"] and len(r["Link"]) > len(old["Link"]) and "http" in r["Link"]:
                old["Link"] = r["Link"]

            # Prefer active ISO date over Rolling/text
            old_is_iso = bool(re.match(r"^\d{4}-\d{2}-\d{2}$", old["Deadline"]))
            new_is_iso = bool(re.match(r"^\d{4}-\d{2}-\d{2}$", r["Deadline"]))
            if not old_is_iso and new_is_iso:
                old["Deadline"] = r["Deadline"]
            elif old_is_iso and new_is_iso and r["Deadline"] < old["Deadline"]:
                old["Deadline"] = r["Deadline"]

            # Prefer cleaner shorter title if still descriptive
            if 12 <= len(r["Scheme"]) < len(old["Scheme"]):
                old["Scheme"] = r["Scheme"]

    def sort_key(x):
        dl = x["Deadline"]
        if re.match(r"^\d{4}-\d{2}-\d{2}$", dl):
            return (0, dl, x["Scheme"].lower())
        if dl.lower() == "rolling":
            return (2, "", x["Scheme"].lower())
        return (1, dl.lower(), x["Scheme"].lower())

    result.sort(key=sort_key)
    return result


def main():
    rows = []

    for name, url in [
        ("Active-call-for-proposals", SOURCE_A),
        ("Research-funding-alerts", SOURCE_B),
    ]:
        try:
            data = get_json(url)
            kept = [normalize_record(r) for r in data]
            kept = [r for r in kept if r]
            print(f"{name}: {len(kept)} calls")
            rows.extend(kept)
        except Exception as e:
            print(f"{name} failed: {e}")

    # Guarantee manual entries
    for manual in MANUAL_CALLS:
        rows.append(manual)

    if not rows:
        print("No data fetched; keeping existing calls.json unchanged")
        return

    # Normalize agency codes before dedupe
    for r in rows:
        r["Agency"] = normalize_agency_code(r["Agency"], r["Scheme"], r["Link"])

    # Run dedupe twice to ensure transitive merges are clean
    merged = dedupe(rows)
    merged = dedupe(merged)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(merged)} unique calls to {OUT}")


if __name__ == "__main__":
    main()
