"""Hard eligibility rules (age, gender, income, category) read from data/rules.csv.
A blank cell means "no rule / not confirmed", so we never exclude a scheme on a guess."""
import csv
from functools import lru_cache
from pathlib import Path

RULES_PATH = Path(__file__).resolve().parent.parent / "data" / "rules.csv"


def _num(v):
    v = (v or "").strip()
    return float(v) if v else None


@lru_cache(maxsize=1)
def load_rules() -> dict[tuple[str, str], dict]:
    out: dict[tuple[str, str], dict] = {}
    if not RULES_PATH.exists():
        return out
    with open(RULES_PATH, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            cats = {c.strip().upper() for c in (r.get("categories") or "").split("|") if c.strip()}
            out[r["file"].strip().replace("\\", "/").lower()] = {
                "min_age": _num(r.get("min_age")),
                "max_age": _num(r.get("max_age")),
                "gender": (r.get("gender") or "").strip().lower() or None,
                "max_income": _num(r.get("max_income")),
                "categories": cats,
            }
    return out


def norm_gender(v) -> str | None:
    v = str(v or "").strip().lower()
    if v in ("female", "woman", "women", "f", "girl"):
        return "female"
    if v in ("male", "man", "men", "m", "boy"):
        return "male"
    return None


def _to_float(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def check(rule: dict | None, profile: dict) -> str:
    """Returns "fail", "likely" or "check"."""
    if not rule or not any((rule["min_age"], rule["max_age"], rule["gender"], rule["max_income"], rule["categories"])):
        return "check"
    complete = True
    age, income = _to_float(profile.get("age")), _to_float(profile.get("annual_income"))
    gender = norm_gender(profile.get("gender"))
    cat = str(profile.get("category") or "").strip().upper() or None

    if rule["min_age"] is not None or rule["max_age"] is not None:
        if age is None:
            complete = False
        elif (rule["min_age"] is not None and age < rule["min_age"]) or (
            rule["max_age"] is not None and age > rule["max_age"]
        ):
            return "fail"
    if rule["gender"]:
        if gender is None:
            complete = False
        elif gender != rule["gender"]:
            return "fail"
    if rule["max_income"] is not None:
        if income is None:
            complete = False
        elif income > rule["max_income"]:
            return "fail"
    if rule["categories"]:
        if cat is None:
            complete = False
        elif cat not in rule["categories"]:
            return "fail"
    return "likely" if complete else "check"


def rule_for(doc_key: str) -> dict | None:
    """doc_key is the note's path as stored in the database, e.g. raw/haryana/haryana_lado_lakshmi.txt"""
    return load_rules().get((doc_key or "").replace("\\", "/").lower())


TAGS_PATH = Path(__file__).resolve().parent.parent / "data" / "scheme_tags.csv"


@lru_cache(maxsize=1)
def load_tags() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not TAGS_PATH.exists():
        return out
    with open(TAGS_PATH, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out[r["file"].strip().replace("\\", "/").lower()] = {
                "govt_type": r["govt_type"].strip() or None,
                "category": r["category"].strip() or None,
                "employment": r["employment"].strip() or None,
            }
    return out


def tags_for(doc_key: str) -> dict:
    return load_tags().get((doc_key or "").replace("\\", "/").lower(), {})


def passes_filters(doc_key: str, govt_type=None, category=None, employment=None, gender=None, max_income=None) -> bool:
    """Filters for the Browse page. Unknown tags or rules are never used to hide a scheme,
    except govt_type and category, which must match when asked for."""
    t = tags_for(doc_key)
    if govt_type and (t.get("govt_type") or "").lower() != govt_type.strip().lower():
        return False
    if category and (t.get("category") or "").lower() != category.strip().lower():
        return False
    if employment and (t.get("employment") or "Any").lower() not in (employment.strip().lower(), "any"):
        return False
    rule = rule_for(doc_key)
    if rule:
        g = norm_gender(gender)
        if g and rule["gender"] and rule["gender"] != g:
            return False
        inc = _to_float(max_income)
        if inc is not None and rule["max_income"] is not None and inc > rule["max_income"]:
            return False
    return True


# Schemes for a special group. The profile must say the person is in that group, or the scheme is only "check".
_STATUS_FILES = {
    "widow": ["delhi/delhi_widow_pension", "delhi/delhi_widow_daughter_marriage", "haryana/haryana_widow_pension",
              "uttarakhand/uk_widow_pension", "uttar_pradesh/nirashrit_mahila_pension", "gujarat/ganga_swarupa"],
    "disability": ["delhi/delhi_disability_pension", "haryana/haryana_divyang_pension",
                   "uttarakhand/uk_divyang_pension"],
}
_EMP_STATUS = {"farmer": "farmer", "student": "student", "unemployed": "unemployed"}


def statuses_needed(doc_key: str) -> set[str]:
    key = (doc_key or "").replace("\\", "/").lower()
    need = {s for s, files in _STATUS_FILES.items() if any(key == f"raw/{f}.txt" for f in files)}
    emp = (tags_for(doc_key).get("employment") or "").lower()
    if emp in _EMP_STATUS:
        need.add(_EMP_STATUS[emp])
    return need


def _status_known(status: str, p: dict):
    """True / False / None (unknown) for one group, from whatever the profile contains."""
    occ = str(p.get("occupation") or "").strip().lower()
    if status == "widow":
        ms = str(p.get("marital_status") or "").strip().lower()
        if p.get("widow") is not None:
            return bool(p["widow"])
        return ms.startswith("widow") if ms else None
    if status == "disability":
        if p.get("disability") is not None:
            return bool(p["disability"])
        pct = _to_float(p.get("disability_percent"))
        return pct >= 40 if pct is not None else None
    if p.get(status) is not None:
        return bool(p[status])
    return occ == status if occ else None


def status_verdict(needed: set[str], profile: dict) -> str:
    """"fail" if the profile clearly says no, "ok" if all confirmed, else "unknown"."""
    out = "ok"
    for s in needed:
        v = _status_known(s, profile)
        if v is False and (s in ("widow", "disability") or profile.get(s) is False):
            return "fail"
        if v is not True:
            out = "unknown"
    return out
