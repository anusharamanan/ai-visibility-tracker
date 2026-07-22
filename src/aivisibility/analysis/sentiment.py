"""LLM-based sentiment classification for brand mentions.

Reuses the Anthropic client (cheap model, e.g. Haiku) instead of adding a
separate ML dependency. Only called for mentions with mentioned=True.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import anthropic

VALID_LABELS = {"positive", "neutral", "negative"}

SENTIMENT_PROMPT = """You are labeling how a specific brand is portrayed in an AI assistant's answer.

Brand: {brand_name}

Answer text:
\"\"\"
{text}
\"\"\"

Respond with ONLY a JSON object, no other text, in this exact shape:
{{"sentiment": "positive" | "neutral" | "negative", "score": <float from -1.0 (very negative) to 1.0 (very positive)>}}
"""

MAX_TEXT_CHARS = 4000


@dataclass
class SentimentClient:
    client: anthropic.Anthropic
    model_name: str


def build_client(api_key: str, model_name: str) -> SentimentClient:
    return SentimentClient(client=anthropic.Anthropic(api_key=api_key), model_name=model_name)


def classify_sentiment(sentiment_client: SentimentClient, brand_name: str, text: str) -> tuple[str, float]:
    prompt = SENTIMENT_PROMPT.format(brand_name=brand_name, text=text[:MAX_TEXT_CHARS])
    try:
        response = sentiment_client.client.messages.create(
            model=sentiment_client.model_name,
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = "".join(block.text for block in response.content if block.type == "text")
        data = json.loads(raw.strip())
        label = data["sentiment"]
        score = float(data["score"])
        if label not in VALID_LABELS:
            raise ValueError(f"unexpected sentiment label: {label}")
        return label, score
    except Exception:  # noqa: BLE001 -- a bad/unparseable classification shouldn't fail the run
        return "unknown", 0.0
