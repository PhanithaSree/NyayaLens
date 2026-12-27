"""The steps from a question to a checked answer:

route -> retrieve -> answer -> verify -> support -> finish
  |                               |         |
  |-------------------------------|---------|--> fallback    (nothing to show)

The second LLM call is the support check, and nothing else. A failed claim is not written again.
"""

import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.answer.cache import ReplyCache
from app.answer.evidence import Evidence, ParagraphNumbers
from app.answer.groq import TOKENS_PER_MINUTE, ModelError, ModelReply, NoKey, RateLimited, ReplyForm
from app.answer.named_case import NamedCases
from app.answer.prompt import Messages, first_messages, support_messages
from app.answer.schemas import (
    Answer,
    Candidate,
    DividedNote,
    ModelAnswer,
    PickedAnswer,
    ShownClaim,
    SupportReply,
    Usage,
)
from app.answer.sentences import insert_quotes
from app.answer.support import apply_support
from app.answer.verify import ReadParagraph, Verified, tidy, verify

MAX_QUESTION_LENGTH = 1000  # Characters
MAX_LLM_CALLS = 2
FIRST_MAX_TOKENS = 2000  # Of the reply, including the reasoning
SUPPORT_MAX_TOKENS = 1000
MAX_TOKENS_OF_BOTH_CALLS = 7500
CONCLUSIONS = (2, 1, 0)  # For each claim. Fewer, if the check would not fit into the limit
FORMAT_TOKENS = 300  # Roughly what the chat format and the answer schema add to a request

NOTICES = [
    "This is a research assistant, not legal advice. It does not predict the result of any case.",
    "We checked that each quote is really in the judgment."
    " We did not check that it proves the claim. The separate AI check of that can be wrong.",
    "Answers cover the indexed judgments only, not Acts or other judgments.",
]
FEWER_CONCLUSIONS = (
    "The free limit left little room, so the AI check compared fewer of the court's conclusions."
)
NOTHING_FOUND = "Not enough evidence: we found no answer to this in the indexed judgments."
NONE_PASSED = "Not enough evidence: we found related passages, but no answer passed our checks."
NOT_OURS = "We do not have {} in our database, so we do not answer from another case."


class State(TypedDict, total=False):
    question: str
    refusal: str | None
    evidence: list[Evidence]
    candidates: list[Candidate]
    cases: NamedCases
    picked: PickedAnswer  # The model's reply, for the cache
    answer: ModelAnswer | None  # What the model claimed, with the text of its sentences
    verified: Verified
    error: str | None
    llm_calls: int
    from_cache: bool
    usage: Usage
    remaining_tokens: int
    warnings: list[str]
    retry_after: int | None
    seconds: dict[str, float]
    result: Answer


@dataclass(frozen=True)
class Parts:
    """Everything the flow needs from outside, so tests can use small replacements."""

    find_cases: Callable[[str], NamedCases]
    find_evidence: Callable[[str, frozenset[str]], tuple[list[Evidence], list[Candidate]]]
    find_conclusions: Callable[[str, str], list[str]]  # Of the court, by CNR and claim
    ask_model: Callable[[Messages, int, ReplyForm], ModelReply]
    count_tokens: Callable[[str], int]
    read_paragraph: ReadParagraph
    numbers: ParagraphNumbers
    cache: ReplyCache
    notes: Mapping[str, DividedNote]  # By CNR: judgments without a majority


# --- Routing ---

GREETING = re.compile(
    r"(?:hi|hello|hey|namaste|thanks|thank you|good (?:morning|afternoon|evening|night)|bye|ok|okay"
    r"|how are you|who are you|test)(?: there)?"
)
OTHER_TASK = re.compile(
    r"(?:write|tell|sing|compose)(?: me)? (?:a |an )?(?:poem|joke|story|song)\b"
    r"|(?:what is|what's|how is) the weather\b"
    r"|(?:give me )?(?:a |the )?recipe (?:for|of)\b"
    r"|who won the (?:match|game|world cup|ipl)\b"
    r"|[\d\s+*/().=-]+"
)


def refuse(question: str) -> str | None:
    """Why this input is not searched. None: go on. In doubt, go on, also for personal questions."""
    text = " ".join(re.sub(r"[^\w\s'+*/().=-]", " ", question.lower()).split())
    if not any(character.isalnum() for character in text):
        return "Please type a question."
    if len(question) > MAX_QUESTION_LENGTH:
        return f"The question is too long. Please use at most {MAX_QUESTION_LENGTH} characters."
    plain = text.rstrip(". ")
    if GREETING.fullmatch(plain) or OTHER_TASK.fullmatch(plain):
        return "This assistant only answers legal questions."
    # A longer text that starts like another task, but not if it could still be about the law
    if OTHER_TASK.match(plain) and not re.search(r"\b(?:law|legal|court|copyright|act)\b", plain):
        return "This assistant only answers legal questions."
    return None


# --- The flow ---


class AnswerFlow:
    def __init__(self, parts: Parts) -> None:
        self._parts = parts
        graph = StateGraph(State)
        for name in (
            *("route", "retrieve", "answer", "verify"),
            *("support", "finish", "fallback"),
        ):
            graph.add_node(f"{name}_step", _timed(name, getattr(self, f"_{name}")))
        graph.add_edge(START, "route_step")
        graph.add_conditional_edges(
            "route_step",
            lambda s: "fallback_step" if s["refusal"] or s["cases"].missing else "retrieve_step",
        )
        graph.add_edge("retrieve_step", "answer_step")
        graph.add_edge("answer_step", "verify_step")
        graph.add_conditional_edges("verify_step", self._after_verify)
        graph.add_conditional_edges(
            "support_step", lambda s: "finish_step" if s["verified"].kept else "fallback_step"
        )
        graph.add_edge("finish_step", END)
        graph.add_edge("fallback_step", END)
        self._graph = graph.compile()

    def run(self, question: str) -> Answer:
        start: State = {
            "question": question.strip(),
            "cases": NamedCases(),
            "answer": None,
            "verified": Verified([], []),
            "error": None,
            "llm_calls": 0,
            "from_cache": False,
            "usage": Usage(),
            "remaining_tokens": TOKENS_PER_MINUTE,
            "warnings": [],
            "seconds": {},
        }
        # Otherwise a setting on this computer could send questions to LangSmith
        with tracing_context(enabled=False):
            state = self._graph.invoke(start)
        return state["result"].model_copy(update={"seconds": state["seconds"]})

    def _route(self, state: State) -> State:
        refusal = refuse(state["question"])
        if refusal:
            return {"refusal": refusal}
        return {"refusal": None, "cases": self._parts.find_cases(state["question"])}

    def _retrieve(self, state: State) -> State:
        evidence, candidates = self._parts.find_evidence(state["question"], state["cases"].cnrs)
        return {"evidence": evidence, "candidates": candidates}

    def _answer(self, state: State) -> State:
        if not state["evidence"]:
            return {}
        messages = first_messages(state["question"], state["evidence"])
        reply, update = self._call(state, messages, FIRST_MAX_TOKENS, PickedAnswer)
        if reply is not None:
            update["answer"] = insert_quotes(reply, state["evidence"])
            update["picked"] = reply
        return update

    def _call(self, state: State, messages: Messages, max_tokens: int, form: ReplyForm):
        """The model's reply, or None and an error. The only place that calls the model."""
        cached = self._parts.cache.get(messages, max_tokens, form)
        if cached is not None:
            return cached, {"from_cache": True}
        calls = state["llm_calls"] + 1
        if calls > MAX_LLM_CALLS:
            raise RuntimeError(f"More than {MAX_LLM_CALLS} LLM calls for one question")
        try:
            reply = self._parts.ask_model(messages, max_tokens, form)
        except NoKey as error:
            return None, {"error": str(error)}
        except ModelError as error:
            seconds = error.seconds if isinstance(error, RateLimited) else None
            return None, {"llm_calls": calls, "error": str(error), "retry_after": seconds}
        remaining = reply.remaining_tokens
        if remaining is None:
            remaining = state["remaining_tokens"] - reply.usage.total
        return reply.answer, {
            "llm_calls": calls,
            "usage": state["usage"] + reply.usage,
            "remaining_tokens": remaining,
            "warnings": list(dict.fromkeys([*state["warnings"], *reply.warnings])),
        }

    def _verify(self, state: State) -> State:
        answer = state["answer"]
        if answer is None:
            return {}
        verified = verify(
            answer,
            state["question"],
            state["evidence"],
            self._parts.read_paragraph,
            self._parts.numbers,
            state["cases"].cnrs,
        )
        # A failed answer is never saved. "The evidence does not answer it" is not a failure
        if verified.kept or not answer.claims:
            messages = first_messages(state["question"], state["evidence"])
            self._parts.cache.save(messages, FIRST_MAX_TOKENS, state["picked"])
        return {"verified": verified}

    def _after_verify(
        self, state: State
    ) -> Literal["support_step", "finish_step", "fallback_step"]:
        if not state["verified"].kept:
            return "fallback_step"
        return "support_step" if self._support_messages(state) else "finish_step"

    def _support_messages(self, state: State) -> tuple[Messages, bool] | None:
        """The request for the AI check, and whether it has all conclusions. None: no room left."""
        for most in CONCLUSIONS:
            messages = support_messages(
                state["verified"].kept, lambda claim, most=most: self._conclusions(claim)[:most]
            )
            if self._fits(state, messages, SUPPORT_MAX_TOKENS, SupportReply):
                return messages, most == CONCLUSIONS[0]
        return None

    def _conclusions(self, claim: ShownClaim) -> list[str]:
        # A separate opinion may differ from the court, so there is nothing to compare
        if any(quote.opinion_label for quote in claim.quotes):
            return []
        cnrs = dict.fromkeys(quote.cnr for quote in claim.quotes)
        return [s for cnr in cnrs for s in self._parts.find_conclusions(cnr, claim.claim)]

    def _fits(self, state: State, messages: Messages, max_tokens: int, form: ReplyForm) -> bool:
        """Does a second call fit into this minute's limit, and into the limit per question?"""
        if self._parts.cache.get(messages, max_tokens, form) is not None:
            return True
        text = "".join(message["content"] for message in messages)
        needed = self._parts.count_tokens(text) + FORMAT_TOKENS + max_tokens
        fits_question = state["usage"].total + needed <= MAX_TOKENS_OF_BOTH_CALLS
        return fits_question and needed <= state["remaining_tokens"]

    def _support(self, state: State) -> State:
        """The AI check. If it fails, the claims stay and are shown as "support not checked"."""
        verified = state["verified"]
        messages, complete = self._support_messages(state)
        if not complete:
            state = {**state, "warnings": [*state["warnings"], FEWER_CONCLUSIONS]}
        reply, update = self._call(state, messages, SUPPORT_MAX_TOKENS, SupportReply)
        if reply is None:
            warning = f"The AI check did not work: {update.pop('error')}"
            return {**update, "warnings": [*state["warnings"], warning]}
        self._parts.cache.save(messages, SUPPORT_MAX_TOKENS, reply)
        checked = apply_support(verified.kept, reply)
        removed = [*verified.removed, *checked.removed]
        update.setdefault("warnings", state["warnings"])
        return {**update, "verified": Verified(checked.kept, removed)}

    def _finish(self, state: State) -> State:
        state = {**state, "verified": tidy(state["verified"])}
        kept, removed = state["verified"].kept, len(state["verified"].removed)
        message = f"Checked claims: {len(kept)}."
        if removed:
            message += f" {removed} more {_was(removed)} removed."
        return {"result": self._result(state, "answered", message)}

    def _fallback(self, state: State) -> State:
        if state["refusal"]:
            return {"result": self._result(state, "not_a_question_for_us", state["refusal"])}
        if state["cases"].missing:
            names = " and ".join(f"“{name}”" for name in state["cases"].missing)
            return {"result": self._result(state, "case_not_indexed", NOT_OURS.format(names))}
        if state["error"] and state["answer"] is None:
            return {"result": self._result(state, "unavailable", state["error"])}
        claimed = state["answer"] is not None and state["answer"].claims
        message = NONE_PASSED if claimed else NOTHING_FOUND
        return {"result": self._result(state, "not_enough_evidence", message)}

    def _result(self, state: State, status: str, message: str) -> Answer:
        # Also when every claim was removed: the reader must learn that there is no majority
        claims = state["answer"].claims if state["answer"] else []
        cited = {quote.evidence_id for claim in claims for quote in claim.quotes}
        cnrs = {e.judgment.cnr for e in state.get("evidence", []) if e.id in cited}
        return Answer(
            status=status,
            message=message,
            claims=state["verified"].kept,
            notes=[note for cnr, note in self._parts.notes.items() if cnr in cnrs],
            removed=state["verified"].removed,
            notices=NOTICES,
            warnings=state["warnings"],
            candidates=state.get("candidates", []),
            retry_after=state.get("retry_after"),
            llm_calls=state["llm_calls"],
            from_cache=state["from_cache"],
            usage=state["usage"],
        )


def _was(count: int) -> str:
    return "was" if count == 1 else "were"


def _timed(name: str, step: Callable[[State], State]) -> Callable[[State], State]:
    def run(state: State) -> State:
        start = time.perf_counter()
        update = step(state)
        seconds = dict(state["seconds"])
        seconds[name] = round(seconds.get(name, 0) + time.perf_counter() - start, 3)
        return {**update, "seconds": seconds}

    return run
