from aivisibility.analysis.citations import is_domain_cited
from aivisibility.config_loader import Brand

WITCHERY = Brand("Witchery", "owned", "witchery.com.au", ["Witchery"])


def test_matches_exact_citation_url():
    assert is_domain_cited(WITCHERY, ["https://www.witchery.com.au/product/1"], "") is True


def test_matches_citation_without_www():
    assert is_domain_cited(WITCHERY, ["https://witchery.com.au/"], "") is True


def test_no_match_for_unrelated_citation():
    assert is_domain_cited(WITCHERY, ["https://cue.cc/product/1"], "") is False


def test_falls_back_to_scanning_raw_text_for_domain():
    text = "You could check witchery.com.au for their latest range."
    assert is_domain_cited(WITCHERY, [], text) is True


def test_no_citations_and_no_domain_in_text_returns_false():
    assert is_domain_cited(WITCHERY, [], "Witchery is a great brand.") is False


def test_handles_empty_citations_list_and_none_text():
    assert is_domain_cited(WITCHERY, None, None) is False
