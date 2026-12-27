"""The AI check: does a quote support its claim? An opinion of the model, kept apart from the
citation check in code."""

from collections.abc import Sequence

from app.answer.prompt import quote_id
from app.answer.schemas import RemovedClaim, ShownClaim, Support, SupportReply
from app.answer.verify import CITATION, NUMBER_OR_PAGE, Verified, case_names

MAX_REASON = 200  # Characters


def apply_support(claims: Sequence[ShownClaim], reply: SupportReply) -> Verified:
    """Removes quotes without support, and a claim when none of its quotes is left.

    A claim that says the opposite of a quote, or of the court's conclusion, is removed at once.

    A quote with a missing or repeated result counts as not checked.
    """
    ids = [result.id for result in reply.results]
    results = {result.id: result for result in reply.results if ids.count(result.id) == 1}
    kept, removed = [], []
    for c, claim in enumerate(claims, start=1):
        quotes, reasons, opposite = [], [], False
        for q, quote in enumerate(claim.quotes, start=1):
            result = results.get(quote_id(c, q))
            if result is None:
                quotes.append(quote)
                continue
            reason = _safe(result.reason)
            if result.support == Support.OPPOSITE:
                opposite = True
                reasons.append(
                    f"AI check: the claim says the opposite of the source. {reason}".strip()
                )
                continue
            if result.support == Support.NONE:
                reasons.append(f"AI check: the quote does not support the claim. {reason}".strip())
                continue
            update = {"support": result.support, "support_reason": reason}
            quotes.append(quote.model_copy(update=update))
        if quotes and not opposite:
            kept.append(claim.model_copy(update={"quotes": quotes}))
        else:
            removed.append(RemovedClaim(claim=claim.claim, reasons=reasons))
    return Verified(kept, removed)


def _safe(reason: str) -> str:
    """The model may not write source details here either."""
    if NUMBER_OR_PAGE.search(reason) or CITATION.search(reason) or case_names(reason):
        return ""
    reason = " ".join(reason.split())
    return reason if len(reason) <= MAX_REASON else reason[:MAX_REASON].rsplit(" ", 1)[0] + " …"
