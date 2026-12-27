"""Signs that a sentence is a lawyer's argument and not the court's own words.

Code cannot be sure who is speaking. It only finds the usual words, so the model's label is used
too, and either of them is enough to remove a claim.
"""

import re

from app.chunking.sentences import split_sentences

_LAWYER = r"(?:counsels?|advocates?|solicitor\s+general|attorney\s+general|advocate\s+general|ASG)"
_PARTY = (
    r"(?:(?:appellant|respondent|petitioner|claimant|applicant|plaintiff|defendant|complainant"
    r"|assessee|insurer|prosecution|defence|revenue|state|union|he|she|they)(?:s|\(s\))?)"
)
_ARGUES = r"(?:submit(?:s|ted)?|contend(?:s|ed)?|argue[sd]?|urge[sd]?|plead(?:s|ed)?)"
_FILLER = r"(?:\s+(?:further|also|then|has|have|had|vehemently|strongly|next|thus|therefore)){0,3}"
ARGUMENT = re.compile(
    # "Learned counsel for the appellant, relying on ..., submitted"
    rf"\b{_LAWYER}\b[^.;]{{0,250}}\b(?:{_ARGUES}|submissions?|contentions?|arguments?|supporting"
    r"|refuting)\b"
    # "The respondent also contends", "He further submits"
    rf"|\b{_PARTY}{_FILLER}\s+{_ARGUES}\b"
    # "It is submitted that", "It could be argued"
    r"|\bit\s+(?:is|was|has\s+been|had\s+been|could\s+be|may\s+be|might\s+be|can\s+be)"
    r"(?:\s+(?:further|also|then|next|therefore|thus|vehemently|strongly)){0,2}"
    r"\s+(?:submitted|contended|argued|urged|pleaded)\b"
    r"|\baccording\s+to\s+(?:the\s+)?(?:learned\s+)?"
    rf"(?:{_LAWYER}|appellant|respondent|petitioner|claimant|plaintiff|defendant|complainant)s?\b",
    re.I,
)
# The court speaks, also when it mentions an argument: "We are not impressed by the submission"
COURT = re.compile(
    r"\b(?:we|our)\b|\bin\s+my\s+(?:view|opinion)\b"
    r"|\b(?:submission|contention|argument|plea)s?\b[^.]*?\b(?:cannot|can\s?not|no\s+(?:merit|force"
    r"|substance)|not\s+(?:tenable|acceptable|correct|sustainable)|misconceived|untenable|rejected"
    r"|misplaced|fallacious|erroneous|devoid)\b",
    re.I,
)


def is_argument(text: str, start: int) -> bool:
    """Is the sentence at `start` of a paragraph a lawyer's argument?

    Its own words count first. Otherwise, a paragraph that opens with a lawyer's argument goes on
    with it until the court speaks.
    """
    sentences = [span for block in split_sentences(text) for span in block]
    at = next((n for n, (_, end) in enumerate(sentences) if start < end), None)
    if at is None:
        return False
    words = [" ".join(text[a:b].split()) for a, b in sentences[: at + 1]]
    if COURT.search(words[at]):
        return False
    if ARGUMENT.search(words[at]):
        return True
    if at and words[at - 1].endswith(":") and re.search(rf"\b{_LAWYER}\b", words[at - 1], re.I):
        return True  # "Learned Solicitor General has explained this by giving an example:"
    opening = next((n for n, sentence in enumerate(words) if len(sentence.split()) > 2), at)
    return bool(ARGUMENT.search(words[opening])) and not any(
        COURT.search(sentence) for sentence in words[opening:at]
    )


def reports_an_argument(claim: str) -> bool:
    """A claim worded as "It was argued that ..." is not an answer, whoever is quoted."""
    return bool(ARGUMENT.search(claim))
