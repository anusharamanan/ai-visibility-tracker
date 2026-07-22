from types import SimpleNamespace

from aivisibility.analysis.sentiment import build_client, classify_sentiment


def test_classify_sentiment_parses_json_response(monkeypatch):
    sentiment_client = build_client(api_key="test", model_name="claude-haiku-4-5-20251001")

    fake_response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text='{"sentiment": "positive", "score": 0.8}')]
    )
    monkeypatch.setattr(sentiment_client.client.messages, "create", lambda **kwargs: fake_response)

    label, score = classify_sentiment(sentiment_client, "Witchery", "Witchery is fantastic.")

    assert label == "positive"
    assert score == 0.8


def test_classify_sentiment_falls_back_to_unknown_on_bad_json(monkeypatch):
    sentiment_client = build_client(api_key="test", model_name="claude-haiku-4-5-20251001")

    fake_response = SimpleNamespace(content=[SimpleNamespace(type="text", text="not json")])
    monkeypatch.setattr(sentiment_client.client.messages, "create", lambda **kwargs: fake_response)

    label, score = classify_sentiment(sentiment_client, "Witchery", "Witchery is fantastic.")

    assert label == "unknown"
    assert score == 0.0


def test_classify_sentiment_falls_back_on_api_error(monkeypatch):
    sentiment_client = build_client(api_key="test", model_name="claude-haiku-4-5-20251001")

    def raise_error(**kwargs):
        raise RuntimeError("rate limited")

    monkeypatch.setattr(sentiment_client.client.messages, "create", raise_error)

    label, score = classify_sentiment(sentiment_client, "Witchery", "Witchery is fantastic.")

    assert label == "unknown"
    assert score == 0.0
