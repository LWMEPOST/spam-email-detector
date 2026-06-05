from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd


def _domain_risk_score(domain: str) -> float:
    domain = str(domain or "").lower()
    risk_tokens = ("free", "deal", "promo", "winner", "secure", "alert", "discount", "fast")
    base = sum(token in domain for token in risk_tokens)
    uncommon_tld = int(domain.endswith((".biz", ".info", ".top", ".xyz", ".win")))
    return float(base + uncommon_tld)


def parse_header_features(headers: pd.DataFrame) -> pd.DataFrame:
    if headers.empty:
        return pd.DataFrame(index=headers.index)
    out = pd.DataFrame(index=headers.index)
    colmap = {c.lower(): c for c in headers.columns}
    domain_col = next((colmap[k] for k in colmap if "domain" in k), None)
    subject_len_col = next((colmap[k] for k in colmap if "subject_len" in k), None)
    mismatch_col = next((colmap[k] for k in colmap if "reply_mismatch" in k), None)
    hour_col = next((colmap[k] for k in colmap if "hour" in k), None)
    if domain_col:
        out["hdr_domain_risk"] = headers[domain_col].astype(str).map(_domain_risk_score)
        out["hdr_domain_len"] = headers[domain_col].astype(str).str.len().astype(float)
    if subject_len_col:
        out["hdr_subject_len"] = pd.to_numeric(headers[subject_len_col], errors="coerce").fillna(0.0)
    if mismatch_col:
        out["hdr_reply_mismatch"] = pd.to_numeric(headers[mismatch_col], errors="coerce").fillna(0.0)
    if hour_col:
        hours = pd.to_numeric(headers[hour_col], errors="coerce").fillna(12.0)
        out["hdr_night_hour"] = ((hours <= 5) | (hours >= 23)).astype(float)
    for col in out.columns:
        out[col] = out[col].astype(float)
    return out


def fill_missing_headers(headers: pd.DataFrame, columns: Iterable[str]) -> pd.DataFrame:
    for col in columns:
        if col not in headers.columns:
            headers[col] = 0.0
    return headers[list(columns)].fillna(0.0)
