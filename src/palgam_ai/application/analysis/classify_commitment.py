"""Deterministic commitment-signal classification for accepted exact quotes."""

from __future__ import annotations

import re

from palgam_ai.domain.analysis.scoring import CommitmentSignal

_SIGNAL_PATTERNS = (
    (
        CommitmentSignal.VERIFIED_TRANSACTION,
        re.compile(r"(구매 인증|결제 내역|주문 영수증|verified purchase|order receipt|transaction record)", re.I),
    ),
    (
        CommitmentSignal.SELF_REPORTED_PURCHASE_OR_USE,
        re.compile(
            r"(구매했|구매해서|구입했|직접 구매|샀|사용 중|사용하고|쓰고 있|사용해보|써보|내돈내산|재구매|"
            r"(?:i|we)(?:'ve| have) (?:used|had)|(?:i|we) own|(?:i|we) (?:bought|purchased|used|had)|"
            # Present and continuous first-person use is ownership evidence, unlike
            # "would use" or "plan to use", which stay purchase intent.
            r"(?:i|we) (?:still |also |now )?use[sd]? |"
            r"(?:i|we) (?:am|'m|are|'re|have been|'ve been|had been) (?:been )?using)",
            re.I,
        ),
    ),
    (
        CommitmentSignal.TRANSACTION_PROXY,
        re.compile(r"(예약 주문|선주문|판매량|주문량|pre[- ]?orders?|sales volume|units sold)", re.I),
    ),
    (
        CommitmentSignal.PURCHASE_INTENT,
        re.compile(r"(구매할 (?:생각|의향|예정)|사고 싶|would buy|plan to buy|intend to buy)", re.I),
    ),
)


def classify_commitment_signal(quote: str) -> CommitmentSignal | None:
    """Return a scoreable class; price, views, and search volume remain unclassified."""

    for signal, pattern in _SIGNAL_PATTERNS:
        if pattern.search(quote):
            return signal
    return None
