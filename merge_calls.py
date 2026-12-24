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

MANUAL_CALLS = [
    {
        "Scheme": "Indo-German Joint Call on Bioeconomy 2028",
        "Agency": "DBT",
        "Deadline": "2027-03-26",
        "Link": "https://drive.google.com/file/d/1CDlxuC_wclHhiLybaf8f_NKXz_IVdkyq/view",
    },
]

EXPIRED_RE = re.compile(
    r"(link\s*expired|\bexpired\b|\bclosed\b|\binactive\b|\bcompleted\b)",
    re.I,
)

STOP_WORDS = {
    "call", "for", "proposal", "proposals", "research", "scheme", "programme",
    "program", "under", "the", "of", "and", "in", "to", "on", "a", "an", "by",
    "with", "from", "at", "2024", "2025", "2026", "2027", "2028", "2029",
}

AGENCY_ACRONYMS = {
    "DST", "DBT", "ICMR", "ICSSR", "ANRF", "BIRAC", "DRDO", "CSIR",
    "EMBO", "IGSTC", "NBHM", "BRNS", "MSPI", "MOSPI", "MEITY", "MNRE",
    "ADBI", "SNSF", "CEFIPRA", "UGC", "AICTE", "ISRO", "MHA", "MOES",
    "NCPOR", "NIDM", "OPCW", "PDF",
}

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    "deecmber": 12,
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


def is_true_rolling(s):
    low = clean(s).lower()
    if low in {
        "rolling", "rolling call", "rolling basis",
        "open throughout the year", "throughout the year", "throughout",
        "always open", "year round", "year-round", "available anytime",
        "no deadline", "open / rolling", "-", "–", "—"
    }:
        return True

    if len(low) <= 35 and re.search(
        r"\b(rolling|throughout\s+the\s+year|always\s+open|year[- ]round|no\s+deadline)\b",
        low
    ):
        return True

    return False


def extract_date_anywhere(s):
    """
    Find any calendar date inside a string and return ISO YYYY-MM-DD or None.
    """
    t = clean(s)
    if not t:
        return None

    t = re.sub(r"(\d{1,2})(st|nd|rd|th)\b", r"\1", t, flags=re.I)

    # Google Sheets Date(YYYY, M, D)
    m = re.search(r"Date\((\d{4}),\s*(\d{1,2}),\s*(\d{1,2})\)", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)) + 1, int(m.group(3))).isoformat()
        except Exception:
            pass

    # ISO YYYY-MM-DD
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", t)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except Exception:
            pass

    # DD-MM-YYYY or DD/MM/YYYY
    m = re.search(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", t)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if mo > 12:
            d, mo = mo, d
        try:
            return date(y, mo, d).isoformat()
        except Exception:
            pass

    # 30 Dec 2026 / 30th December 2026
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3,9}),?\s+(\d{4})", t)
    if m:
        mo = MONTHS.get(m.group(2).lower())
        if mo:
            try:
                return date(int(m.group(3)), mo, int(m.group(1))).isoformat()
            except Exception:
                pass

    # Dec 30, 2026 / December 30 2026
    m = re.search(r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})", t)
    if m:
        mo = MONTHS.get(m.group(1).lower())
        if mo:
            try:
                return date(int(m.group(3)), mo, int(m.group(2))).isoformat()
            except Exception:
                pass

    # DD-Mon-YYYY like 30-Dec-2026
    m = re.search(r"(\d{1,2})-([A-Za-z]{3,9})-(\d{4})", t)
    if m:
        mo = MONTHS.get(m.group(2).lower())
        if mo:
            try:
                return date(int(m.group(3)), mo, int(m.group(1))).isoformat()
            except Exception:
                pass

    return None


def parse_deadline(raw):
    s = clean(raw)
    if not s:
        return None, None

    if EXPIRED_RE.search(s):
        return None, None

    if is_true_rolling(s):
        return "rolling", None

    iso = extract_date_anywhere(s)
    if iso:
        try:
            if date.fromisoformat(iso) < date.today():
                return None, None  # past date -> drop completely
        except Exception:
            return None, None
        return "date", iso

    # If no exact date, drop anything containing an obviously past year
    cur_year = date.today().year
    for y in re.findall(r"\b(20\d{2})\b", s):
        yi = int(y)
        if yi < cur_year:
            return None, None

    # Keep conditional / custom deadlines only if no past date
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
        if len(t1) >= 12 and len(t2) >= 12 and (t1 in t2 or t2 in t1):
            return True
        if difflib.SequenceMatcher(None, t1, t2).ratio() >= 0.82:
            return True

    a1, a2 = scheme_acronyms(a["Scheme"]), scheme_acronyms(b["Scheme"])
    if a1 & a2:
        return True

    l1, l2 = a.get("Link", "").lower().strip(), b.get("Link", "").lower().strip()
    if l1 and l2 and len(l1) > 30 and l1 == l2:
        return True

    if norm(a["Agency"]) == norm(b["Agency"]) and t1 and t2:
        s1, s2 = set(t1.split()), set(t2.split())
        if s1 and s2 and len(s1 & s2) / min(len(s1), len(s2)) >= 0.72:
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


def deadline_rank(dl):
    if re.match(r"^\d{4}-\d{2}-\d{2}$", dl):
        return 2
    if dl.lower() != "rolling":
        return 1
    return 0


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

            if old["Agency"] in ("—", "") and r["Agency"] not in ("—", ""):
                old["Agency"] = r["Agency"]
            elif r["Agency"] != "—" and len(r["Agency"]) < len(old["Agency"]):
                old["Agency"] = r["Agency"]

            if not old["Link"] and r["Link"]:
                old["Link"] = r["Link"]
            elif r["Link"] and len(r["Link"]) > len(old["Link"]) and "http" in r["Link"]:
                old["Link"] = r["Link"]

            ro = deadline_rank(old["Deadline"])
            rn = deadline_rank(r["Deadline"])
            if rn > ro:
                old["Deadline"] = r["Deadline"]
            elif ro == rn == 2 and r["Deadline"] < old["Deadline"]:
                old["Deadline"] = r["Deadline"]

            if 12 <= len(r["Scheme"]) < len(old["Scheme"]):
                old["Scheme"] = r["Scheme"]

    def sort_key(x):
        dl = x["Deadline"]
        if re.match(r"^\d{4}-\d{2}-\d{2}$", dl):
            return (0, dl, x["Scheme"].lower())
        if dl.lower() != "rolling":
            return (1, dl.lower(), x["Scheme"].lower())
        return (2, "", x["Scheme"].lower())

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
            print(f"{name}: {len(kept)} valid calls")
            rows.extend(kept)
        except Exception as e:
            print(f"{name} failed: {e}")

    for manual in MANUAL_CALLS:
        rows.append(manual)

    if not rows:
        print("No data fetched; keeping existing calls.json unchanged")
        return

    for r in rows:
        r["Agency"] = normalize_agency_code(r["Agency"], r["Scheme"], r["Link"])

    merged = dedupe(rows)
    merged = dedupe(merged)

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(merged)} unique active calls to {OUT}")


if __name__ == "__main__":
    main()
