from __future__ import annotations

import re

from prism_intelligence.representation import DocumentType

_TITLE_INVOICE = re.compile(r"\bTAX\s*INVOICE\b", re.I)
_TITLE_PO = re.compile(r"\bPURCHASE\s*ORDER\b", re.I)
_TITLE_GRN = re.compile(r"\bGOODS\s*RECEIPT\b", re.I)
_INVOICE = re.compile(r"\binvoice\b|\bbill to\b", re.I)
_PO = re.compile(r"\bpo\s*number\b|\bpo-\d+", re.I)
_GRN = re.compile(r"\bgrn\s*#\b|\breceiving\s+note\b", re.I)


def classify_document(text: str) -> tuple[DocumentType, float]:
    if not text or len(text.strip()) < 12:
        return DocumentType.UNKNOWN, 0.0
    head = "\n".join(text.splitlines()[:12])
    if _TITLE_INVOICE.search(head):
        return DocumentType.INVOICE, 0.94
    if _TITLE_PO.search(head):
        return DocumentType.PURCHASE_ORDER, 0.94
    if _TITLE_GRN.search(head):
        return DocumentType.GOODS_RECEIPT, 0.94

    scores = {
        DocumentType.INVOICE: len(_INVOICE.findall(text)) + len(_TITLE_INVOICE.findall(text)) * 2,
        DocumentType.PURCHASE_ORDER: len(_PO.findall(text)) + len(_TITLE_PO.findall(text)) * 2,
        DocumentType.GOODS_RECEIPT: len(_GRN.findall(text)) + len(_TITLE_GRN.findall(text)) * 2,
    }
    best = max(scores, key=scores.get)
    best_score = scores[best]
    if best_score == 0:
        return DocumentType.AMBIGUOUS, 0.25
    total = sum(scores.values()) or 1
    confidence = min(0.92, 0.45 + (best_score / total) * 0.47)
    runners = sorted(scores.values(), reverse=True)
    if len(runners) > 1 and runners[0] == runners[1]:
        return DocumentType.AMBIGUOUS, 0.4
    return best, confidence