from app.catalog import _benefit, _summary, profile_to_query, shorten


def test_shorten():
    assert shorten("a b c", 10) == "a b c"
    assert shorten("word " * 100, 20).endswith("...")


def test_profile_to_query():
    q = profile_to_query({"state": "Haryana", "age": 35, "gender": "female",
                          "occupation": "farmer", "disability": False, "bpl": True})
    assert "female" in q and "aged 35" in q and "farmer" in q and "BPL" in q
    assert "Haryana" not in q and "disability" not in q


def test_card_text():
    text = "Delhi Lakshmi Yojana, Dept.\nSource note: x.\n\nBenefit: Rs 2,500 per month. Next."
    assert _summary(text).startswith("Delhi Lakshmi")
    assert _benefit(text).startswith("Rs 2,500")
