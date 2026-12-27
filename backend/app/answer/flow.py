"""The steps from a question to a checked answer:

route -> retrieve -> answer -> verify --> support --> finish    (claims passed)
                                 ^   |--> repair --> verify     (no claim passed)
                                 |___|--> fallback              (still no claim)

The support check and the repair are the second LLM call, so a question gets one of them at most.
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
from app.answer.prompt import Messages, first_messages, repair_messages, support_messages
from app.answer.schemas import (
    Answer,
    Candidate,
    DividedNote,
    ModelAnswer,
    ModelClaim,
    SupportReply,
    Usage,
)
from app.answer.support import apply_support
from app.answer.verify import ReadParagraph, Verified, verify

MAX_QUESTION_LENGTH = 1000  # Characters
MAX_LLM_CALLS = 2
FIRST_MAX_TOKENS = 2000  # Of the reply, including the reasoning
REPAIR_MAX_TOKENS = 1000
SUPPORT_MAX_TOKENS = 1000
MAX_TOKENS_OF_BOTH_CALLS = 7500
FORMAT_TOKENS = 300  # Roughly what the chat format and the answer schema add to a request

NOTICES = [
    "This is a research assistant, not legal advice. It does not predict the result of any case.",
    "We checked that each quote is really in the judgment."
    " We did not check that it proves the claim. The separate AI check of that can be wrong.",
    "Answers cover the indexed judgments only, not Acts or other judgments.",
]
NOTHING_FOUND = "Not enough evidence: we found no answer to this in the indexed judgments."
NONE_PASSED = "Not enough evidence: we found related passages, but no claim passed our checks."


class State(TypedDict, total=False):
    question: str
    refusal: str | None
    evidence: list[Evidence]
    candidates: list[Candidate]
    replies: list[tuple[Messages, int, ModelAnswer]]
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

    find_evidence: Callable[[str], tuple[list[Evidence], list[Candidate]]]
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
            *("support", "repair", "finish", "fallback"),
        ):
            graph.add_node(f"{name}_step", _timed(name, getattr(self, f"_{name}")))
        graph.add_edge(START, "route_step")
        graph.add_conditional_edges(
            "route_step", lambda s: "fallback_step" if s["refusal"] else "retrieve_step"
        )
        graph.add_edge("retrieve_step", "answer_step")
        graph.add_edge("answer_step", "verify_step")
        graph.add_conditional_edges("verify_step", self._after_verify)
        graph.add_edge("repair_step", "verify_step")
        graph.add_conditional_edges(
            "support_step", lambda s: "finish_step" if s["verified"].kept else "fallback_step"
        )
        graph.add_edge("finish_step", END)
        graph.add_edge("fallback_step", END)
        self._graph = graph.compile()

    def run(self, question: str) -> Answer:
        start: State = {
            "question": question.strip(),
            "replies": [],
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
        return {"refusal": refuse(state["question"])}

    def _retrieve(self, state: State) -> State:
        evidence, candidates = self._parts.find_evidence(state["question"])
        return {"evidence": evidence, "candidates": candidates}

    def _answer(self, state: State) -> State:
        if not state["evidence"]:
            return {}
        return self._ask(
            state, first_messages(state["question"], state["evidence"]), FIRST_MAX_TOKENS
        )

    def _repair(self, state: State) -> State:
        reply = self._ask(state, self._repair_messages(state), REPAIR_MAX_TOKENS)
        if "error" in reply:  # Nothing unchecked is shown, only why there was no second try
            reply["warnings"] = [*state["warnings"], f"The second try failed: {reply['error']}"]
        return reply

    def _repair_messages(self, state: State) -> Messages:
        _, _, failed = state["replies"][-1]
        return repair_messages(
            state["question"], failed, state["verified"].removed, state["evidence"]
        )

    def _ask(self, state: State, messages: Messages, max_tokens: int) -> State:
        """Asks for claims, and adds them to the replies."""
        reply, update = self._call(state, messages, max_tokens, ModelAnswer)
        if reply is not None:
            update["replies"] = [*state["replies"], (messages, max_tokens, reply)]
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
        if state["error"] or not state["replies"]:
            return {}
        _, _, reply = state["replies"][-1]
        verified = verify(
            reply,
            state["question"],
            state["evidence"],
            self._parts.read_paragraph,
            self._parts.numbers,
        )
        # A failed answer is never saved. "The evidence does not answer it" is not a failure
        if verified.kept or (not reply.claims and len(state["replies"]) == 1):
            for messages, max_tokens, answer in state["replies"]:
                self._parts.cache.save(messages, max_tokens, answer)
        return {"verified": verified}

    def _after_verify(
        self, state: State
    ) -> Literal["support_step", "repair_step", "finish_step", "fallback_step"]:
        first_try = len(state["replies"]) == 1 and not state["error"]
        if state["verified"].kept:
            messages = support_messages(state["verified"].kept)
            fits = first_try and self._fits(state, messages, SUPPORT_MAX_TOKENS, SupportReply)
            return "support_step" if fits else "finish_step"
        if first_try and state["verified"].removed:
            if self._fits(state, self._repair_messages(state), REPAIR_MAX_TOKENS, ModelAnswer):
                return "repair_step"
        return "fallback_step"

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
        messages = support_messages(verified.kept)
        reply, update = self._call(state, messages, SUPPORT_MAX_TOKENS, SupportReply)
        if reply is None:
            warning = f"The AI check did not work: {update.pop('error')}"
            return {**update, "warnings": [*state["warnings"], warning]}
        self._parts.cache.save(messages, SUPPORT_MAX_TOKENS, reply)
        checked = apply_support(verified.kept, reply)
        removed = [*verified.removed, *checked.removed]
        return {**update, "verified": Verified(checked.kept, removed)}

    def _finish(self, state: State) -> State:
        kept, removed = state["verified"].kept, len(state["verified"].removed)
        message = f"Checked claims: {len(kept)}."
        if removed:
            message += f" {removed} more failed our checks and {_was(removed)} removed."
        return {"result": self._result(state, "answered", message)}

    def _fallback(self, state: State) -> State:
        if state["refusal"]:
            return {"result": self._result(state, "not_a_question_for_us", state["refusal"])}
        if state["error"] and not state["replies"]:
            return {"result": self._result(state, "unavailable", state["error"])}
        message = NONE_PASSED if _claims(state) else NOTHING_FOUND
        return {"result": self._result(state, "not_enough_evidence", message)}

    def _result(self, state: State, status: str, message: str) -> Answer:
        # Also when every claim was removed: the reader must learn that there is no majority
        cited = {quote.evidence_id for claim in _claims(state) for quote in claim.quotes}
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


def _claims(state: State) -> list[ModelClaim]:
    """Everything the model claimed, in all tries, before any check."""
    return [claim for _, _, reply in state["replies"] for claim in reply.claims]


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
