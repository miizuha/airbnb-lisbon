"""Nhãn sentiment dùng chung; mixed là vừa khen vừa chê, không phải neutral."""

from enum import Enum


class Sentiment(str, Enum):
    POSITIVE = "pos"
    MIXED = "mixed"
    NEGATIVE = "neg"


LABELS = tuple(label.value for label in Sentiment)
LABEL_ALIASES = {
    "pos": "pos", "positive": "pos",
    "mixed": "mixed",
    "neg": "neg", "negative": "neg",
}
