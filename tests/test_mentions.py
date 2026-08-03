from aivisibility.analysis.mentions import detect_mention
from aivisibility.config_loader import Brand

COUNTRY_ROAD = Brand("Country Road", "owned", "countryroad.com.au", ["Country Road"])
CUE = Brand("Cue", "competitor", "cue.cc", ["Cue"])
WITCHERY = Brand("Witchery", "owned", "witchery.com.au", ["Witchery"])


def test_detects_plain_mention():
    result = detect_mention("I'd recommend Witchery for workwear.", WITCHERY)
    assert result.mentioned is True
    assert "Witchery" in result.matched_snippet
    assert result.needs_review is False


def test_no_mention_returns_false_with_no_snippet():
    result = detect_mention("I'd recommend Zara for workwear.", WITCHERY)
    assert result.mentioned is False
    assert result.matched_snippet is None
    assert result.position_rank is None


def test_country_road_always_flagged_for_review():
    result = detect_mention("Country Road is a great choice for workwear.", COUNTRY_ROAD)
    assert result.mentioned is True
    assert result.needs_review is True


def test_country_road_group_reference_does_not_count_as_mention():
    text = "Trenery (Country Road Group) offers minimalist basics."
    result = detect_mention(text, COUNTRY_ROAD)
    assert result.mentioned is False


def test_country_road_group_reference_skipped_in_favor_of_real_mention():
    text = "Trenery (Country Road Group) offers minimalist basics. Country Road has classic staples."
    result = detect_mention(text, COUNTRY_ROAD)
    assert result.mentioned is True
    assert "classic staples" in result.matched_snippet
    assert result.needs_review is True


def test_cue_does_not_match_inside_rescue_or_cued():
    result = detect_mention("The store might rescue your wardrobe with cued-up trends.", CUE)
    assert result.mentioned is False


def test_cue_matches_standalone_word():
    result = detect_mention("Cue has some great blazers.", CUE)
    assert result.mentioned is True
    assert result.needs_review is False


def test_case_insensitive_match():
    result = detect_mention("try witchery for a smart look", WITCHERY)
    assert result.mentioned is True


def test_numbered_list_position_rank():
    text = "Here are some options:\n1. Cue\n2. Witchery\n3. Portmans\n"
    result = detect_mention(text, WITCHERY)
    assert result.mentioned is True
    assert result.position_rank == 2


def test_bullet_list_position_rank():
    text = "Options:\n- Cue\n- Witchery\n- Portmans\n"
    result = detect_mention(text, WITCHERY)
    assert result.mentioned is True
    assert result.position_rank == 2


def test_prose_has_no_position_rank():
    text = "Witchery is a well-known Australian fashion brand with a loyal following."
    result = detect_mention(text, WITCHERY)
    assert result.mentioned is True
    assert result.position_rank is None
