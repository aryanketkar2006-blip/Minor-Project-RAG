from app import rules
from app.catalog import split_sections

NOTE = """Lado Lakshmi, Govt of Haryana
Source note: x.

Benefit: Rs 2,100 per month.
Paid by DBT.
Eligibility: Woman, 23+.
Documents: Aadhaar.
How to apply: Online.
Related: none
Common questions in plain words:
Q: Who? A: Women.
"""


def test_split_sections():
    s = split_sections(NOTE)
    assert s["benefit"].startswith("Rs 2,100") and "DBT" in s["benefit"]
    assert s["eligibility"] == "Woman, 23+."
    assert s["how_to_apply"] == "Online."
    assert "Q: Who?" in s["faq"]
    assert "about" not in s


def _r(**kw):
    base = {"min_age": None, "max_age": None, "gender": None, "max_income": None, "categories": set()}
    base.update(kw)
    return base


def test_check_fail_and_likely():
    r = _r(min_age=60)
    assert rules.check(r, {"age": 30}) == "fail"
    assert rules.check(r, {"age": 65}) == "likely"
    r = _r(gender="female", min_age=23, max_income=100000)
    p = {"age": 30, "gender": "Female", "annual_income": 80000}
    assert rules.check(r, p) == "likely"
    assert rules.check(r, {**p, "annual_income": "150000"}) == "fail"
    assert rules.check(r, {**p, "gender": "male"}) == "fail"


def test_check_unknown_is_never_fail():
    r = _r(min_age=60, gender="female")
    assert rules.check(r, {}) == "check"
    assert rules.check(r, {"age": 70}) == "check"
    assert rules.check(None, {"age": 5}) == "check"
    assert rules.check(_r(), {"age": 5}) == "check"


def test_category():
    r = _r(categories={"SC", "ST"})
    assert rules.check(r, {"category": "obc"}) == "fail"
    assert rules.check(r, {"category": "sc"}) == "likely"


def test_rules_file_loads_and_matches_notes():
    rs = rules.load_rules()
    assert len(rs) > 50
    r = rules.rule_for("raw/haryana/haryana_lado_lakshmi.txt")
    assert r["gender"] == "female" and r["min_age"] == 23 and r["max_income"] == 100000
    old = rules.rule_for("raw/haryana/haryana_old_age_samman_allowance.txt")
    assert rules.check(old, {"age": 30}) == "fail"
    assert rules.rule_for("raw/does_not_exist.txt") is None


def test_split_sections_other_layouts():
    caps = "1. OBJECTIVE\nHelp.\n\nBENEFIT\nRs 5,000.\n\nELIGIBILITY\n- Age 18 to 35.\n\nHOW TO APPLY\nOnline.\n\nOFFICIAL SOURCES\nhttps://x"
    s = split_sections(caps)
    assert s["about"] == "Help." and s["benefit"] == "Rs 5,000."
    assert "Age 18" in s["eligibility"] and s["how_to_apply"] == "Online."
    older = "What it is: A scheme.\nBenefit (older reports): Rs 1.\nWho can get it: Girls.\nSource note: x"
    s = split_sections(older)
    assert s["about"] == "A scheme." and s["benefit"] == "Rs 1." and s["eligibility"] == "Girls."


def test_tags_cover_every_rule_file():
    tags = rules.load_tags()
    assert len(tags) >= 101
    for k in rules.load_rules():
        assert k in tags
    assert rules.tags_for("raw/rajasthan/pm_kisan_rajasthan.txt")["govt_type"] == "Central"


def test_passes_filters():
    lado = "raw/haryana/haryana_lado_lakshmi.txt"
    assert rules.passes_filters(lado, category="Women & Child")
    assert not rules.passes_filters(lado, category="Agriculture")
    assert not rules.passes_filters(lado, govt_type="Central")
    assert rules.passes_filters(lado, gender="female", max_income=50000)
    assert not rules.passes_filters(lado, gender="male")
    assert not rules.passes_filters(lado, max_income=500000)
    farm = "raw/haryana/haryana_bhavantar_bharpai.txt"
    assert rules.passes_filters(farm, employment="Farmer")
    assert not rules.passes_filters(farm, employment="Student")
    assert rules.passes_filters(lado, employment="Student")  # "Any" schemes fit every employment
    assert rules.passes_filters(farm, gender="male", max_income=999999)  # no rules = never hidden


def test_status_groups():
    w = "raw/haryana/haryana_widow_pension.txt"
    assert rules.statuses_needed(w) == {"widow"}
    assert rules.status_verdict({"widow"}, {"gender": "female", "age": 30}) == "unknown"
    assert rules.status_verdict({"widow"}, {"marital_status": "widow"}) == "ok"
    assert rules.status_verdict({"widow"}, {"marital_status": "married"}) == "fail"
    assert rules.statuses_needed("raw/haryana/haryana_bhavantar_bharpai.txt") == {"farmer"}
    assert rules.status_verdict({"farmer"}, {"occupation": "Farmer"}) == "ok"
    assert rules.status_verdict({"student"}, {}) == "unknown"
    assert rules.statuses_needed("raw/haryana/haryana_lado_lakshmi.txt") == set()
