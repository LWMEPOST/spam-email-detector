from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, List


_LEET_MAP = str.maketrans(
    {
        "0": "o",
        "1": "i",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "@": "a",
        "$": "s",
    }
)


@dataclass
class CleanConfig:
    min_token_len: int = 2
    max_text_len: int = 10000
    normalize_repeated_chars: bool = True
    normalize_fullwidth: bool = True
    remove_control_chars: bool = True
    cjk_ngram: int = 2


def normalize_obfuscation(text: str) -> str:
    text = text.translate(_LEET_MAP)
    return re.sub(r"(.)\1{2,}", r"\1\1", text)


def _normalize_unicode(text: str, cfg: CleanConfig) -> str:
    normalized = text
    if cfg.normalize_fullwidth:
        normalized = unicodedata.normalize("NFKC", normalized)
    if cfg.remove_control_chars:
        normalized = "".join(ch for ch in normalized if unicodedata.category(ch) not in {"Cc", "Cf"})
    return normalized


def _tokenize_mixed_text(text: str, cfg: CleanConfig) -> List[str]:
    tokens: List[str] = []
    for raw in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]+", text):
        if re.fullmatch(r"[\u4e00-\u9fff]+", raw):
            n = max(1, int(cfg.cjk_ngram))
            if len(raw) <= n:
                tokens.append(raw)
            else:
                tokens.extend(raw[i : i + n] for i in range(0, len(raw) - n + 1))
            continue
        if len(raw) >= cfg.min_token_len:
            tokens.append(raw)
    return tokens


def clean_text(text: str, cfg: CleanConfig) -> str:
    text = (text or "").strip().lower()[: cfg.max_text_len]
    text = _normalize_unicode(text, cfg)
    text = text.translate(_LEET_MAP)
    if cfg.normalize_repeated_chars:
        text = re.sub(r"(.)\1{2,}", r"\1\1", text)
    text = re.sub(r"https?://\S+", " urltoken ", text)
    text = re.sub(r"\S+@\S+", " emailtoken ", text)
    text = re.sub(r"\d+", " numtoken ", text)
    text = re.sub(r"[^\w\s\u4e00-\u9fff]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return " ".join(_tokenize_mixed_text(text, cfg))


def clean_corpus(texts: Iterable[str], cfg: CleanConfig) -> List[str]:
    return [clean_text(t, cfg) for t in texts]
