"""Which case a question names, and whether it is one of ours. Plain code, before any AI call.

Ours: a name from the titles of our judgments. Not ours: something written like a case name, such
as "A v. B", with a word that looks like a person's or company's name. In doubt, no case is named,
and the question is searched as usual.
"""

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from app.answer.verify import NAMED_CASE, VERSUS

# Words before a name that the patterns can take along: "What did Ram v. Shyam decide"
LEADING = set(
    "in did does do was is are were can could may must should would has have had why what how who"
    " whom when where which and or but explain tell summarise summarize according compare please"
    " after before since under about the of from per see also both unlike like with whether if"
    " then than so as by for on to that this case cases supreme court".split()
)
# Written in many ways, or left out
IGNORED = set(
    "of the and in on for a an or ors anr others another ltd limited pvt private llp inc co ms"
    " mr mrs dr smt shri sri kum md mohd etc v vs versus dead lrs through re matter case".split()
)
SAME = {  # One spelling for names that are often shortened
    r"\bunion of india\b": "uoi",
    r"\bandhra pradesh\b": "ap",
    r"\bmadhya pradesh\b": "mp",
    r"\buttar pradesh\b": "up",
}
# Names, but not of a party. They would turn "the Delhi case" into a case name
NOT_A_PARTY = set(
    "hindu muslim islamic christian sikh parsi buddhist jain english british american indian india"
    " bharat delhi mumbai bombay calcutta kolkata madras chennai bengaluru bangalore hyderabad"
    " allahabad andhra pradesh telangana assam bihar chhattisgarh goa gujarat haryana himachal"
    " jharkhand karnataka kerala madhya maharashtra manipur meghalaya mizoram nagaland odisha"
    " orissa punjab rajasthan sikkim tamil nadu tripura uttar uttarakhand bengal jammu kashmir"
    " ladakh puducherry january february march april may june july august september october"
    " november december monday friday uoi ap mp up".split()
)
VERSUS_ANY_CASE = re.compile(
    r"((?:[\w.&'’()-]+[ ]){1,6})(?:v|vs|versus)\.?[ ]((?:[\w.&'’()-]+[ ,?]*){1,6})", re.I
)
STATE = re.compile(r"(?:state of|union of india)\b", re.I)
NOT_A_CASE_NAME = re.compile(r"\b(?:my|our|his|her|their|named|called|mr|mrs)\s+(?:\w+\s+)?$", re.I)


@dataclass(frozen=True)
class NamedCases:
    cnrs: frozenset[str] = frozenset()  # Ours. Empty: search everything
    missing: tuple[str, ...] = ()  # Names that we do not have


@dataclass(frozen=True)
class _Title:
    words: frozenset[str]
    initials: str
    sides: tuple[tuple[str, ...], ...]


@dataclass
class CaseFinder:
    """Knows the titles of our judgments, and the words that our judgments write in lowercase."""

    titles: Mapping[str, str]
    ordinary: set[str]
    _titles: dict[str, _Title] = field(init=False)

    def __post_init__(self) -> None:
        self._titles = {cnr: _read_title(title) for cnr, title in self.titles.items()}

    def find(self, question: str) -> NamedCases:
        question = " ".join(re.sub(r"\bM/s\b\.?", " ", question, flags=re.I).split())
        found: set[str] = set()
        missing: list[str] = []
        for name, sides in self._versus(question):
            ours = self._ours(sides)
            found |= ours
            if not ours and self._are_parties(sides):
                missing.append(name)
        for match in NAMED_CASE.finditer(question):
            name = _without_leading(match[1])
            ours = self._ours([name]) if self._tells_apart(name) else set()
            found |= ours
            if not ours and self._is_party(name) and not VERSUS.search(match[0]):
                missing.append(name)
        found |= self._by_party(question)
        # With one of ours, the question can be answered from it. It may also mention another case
        return NamedCases(frozenset(found), () if found else tuple(dict.fromkeys(missing)))

    def _versus(self, question: str) -> Iterable[tuple[str, tuple[str, str]]]:
        exact = [(_without_leading(m[1]), m[2]) for m in VERSUS.finditer(question)]
        if exact:
            for left, right in exact:
                yield f"{left} v. {right}", (left, right)
            return
        # Without capital letters the end of a name is unknown, so only words near "v" are compared
        for match in VERSUS_ANY_CASE.finditer(question):
            left = _without_leading(match[1])
            right = re.split(r"[,?]", match[2])[0].strip()
            yield f"{left} v. {right}", self._trimmed(left, right)

    def _trimmed(self, left: str, right: str) -> tuple[str, str]:
        """Cuts words off the outer ends until one of our titles fits."""
        lefts, rights = left.split(), right.split()
        for a in range(len(lefts)):
            for b in range(len(rights), 0, -1):
                sides = (" ".join(lefts[a:]), " ".join(rights[:b]))
                if self._ours(sides):
                    return sides
        return left, right

    def _ours(self, sides: Iterable[str]) -> set[str]:
        """Titles that hold every word of the name. Initials count: ONGC, BSNL."""
        wanted = [word for side in sides for word in _words(side)]
        if not any(self._is_name(word) for word in wanted) and not (
            len(wanted) > 1 and any(word not in NOT_A_PARTY for word in wanted)
        ):
            return set()
        return {
            cnr
            for cnr, title in self._titles.items()
            if all(
                word in title.words or (3 <= len(word) <= 6 and word in title.initials)
                for word in wanted
            )
        }

    def _by_party(self, question: str) -> set[str]:
        """A party alone, "Why was Pyare Lal sent ...": two words in a row, one of them a name."""
        text = " ".join(_words(question, keep_all=True))
        found = set()
        for cnr, title in self._titles.items():
            for side in title.sides:
                first_two = side[:2]
                if len(first_two) < 2 or not any(self._is_name(word) for word in first_two):
                    continue
                match = re.search(rf"\b{re.escape(' '.join(first_two))}\b", text)
                # "My brother Vinod Kumar" is not a case
                if match and not NOT_A_CASE_NAME.search(text[: match.start()]):
                    found.add(cnr)
        return found

    def _is_name(self, word: str) -> bool:
        return len(word) > 1 and word not in self.ordinary and word not in NOT_A_PARTY

    def _are_parties(self, sides: tuple[str, str]) -> bool:
        parties = [self._is_party(side) for side in sides]
        # "murder vs culpable homicide": without capital letters, one unusual word is not enough
        written_small = "".join(sides).islower() and not any(STATE.match(side) for side in sides)
        return all(parties) if written_small else any(parties)

    def _tells_apart(self, name: str) -> bool:
        return any(self._is_name(word) for word in _words(name))

    def _is_party(self, side: str) -> bool:
        """Does it look like a party? "IPC" and "Murder" do not, "Shreya Singhal" does."""
        if STATE.match(side):
            return True
        originals = [word.strip(".,;:?!()'’\"“”") for word in side.split()]
        return any(
            word.isalpha()
            and len(word) > 2
            and not (word.isupper() and len(word) <= 7)
            and self._is_name(word.lower())
            and word.lower() not in IGNORED
            for word in originals
        )


def make_finder(titles: Mapping[str, str], texts: Iterable[str]) -> CaseFinder:
    counts = Counter(word for text in texts for word in re.findall(r"\b[a-z]{2,}\b", text))
    return CaseFinder(titles, {word for word, count in counts.items() if count > 1})


def _read_title(title: str) -> _Title:
    sides = [_words(side) for side in re.split(r"\bversus\b", title, flags=re.I)]
    every = [w for w in re.findall(r"[a-z]+", title.lower()) if w not in {"and", "of", "the"}]
    words = {word for side in sides for word in side}
    words |= {part for word in words for part in word.split("-")}
    return _Title(frozenset(words), "".join(w[0] for w in every), tuple(map(tuple, sides)))


def _words(text: str, keep_all: bool = False) -> list[str]:
    text = re.sub(r"\bm/s\b\.?", " ", text.lower())
    words = [word.strip(".,;:()'’\"“”?!") for word in re.split(r"[\s/&]+", text)]
    text = " ".join(re.sub(r"['’]s$", "", word).replace(".", "") for word in words)
    for long, short in SAME.items():
        text = re.sub(long, short, text)
    words = text.split()
    return [word for word in words if word and (keep_all or word not in IGNORED)]


def _without_leading(name: str) -> str:
    words = name.split()
    while words and words[0].lower().strip(".,") in LEADING:
        words.pop(0)
    return " ".join(words)
