import { useCallback, useEffect, useReducer, useRef } from "react";

import { askQuestion, describeError } from "../../api/client";
import { STATUS, statusOf } from "./status";
import { atLeast, MIN_LOADING_MS } from "./timing";

const START = {
  status: STATUS.IDLE,
  question: "",
  answer: null,
  failure: null,
  savedOn: null, // The date of a saved answer. null: a live one
  run: 0, // Counts the questions
};

export function reducer(state, action) {
  switch (action.type) {
    case "asked":
      return { ...START, status: STATUS.LOADING, question: action.question, run: state.run + 1 };
    case "saved":
      return {
        ...START,
        status: statusOf(action.item.answer),
        question: action.item.question,
        answer: action.item.answer,
        savedOn: action.item.date,
        run: state.run + 1,
      };
    case "arrived":
      return { ...state, status: statusOf(action.answer), answer: action.answer };
    case "failed": {
      const limited = action.failure.waitSeconds !== null;
      const status = limited ? STATUS.RATE_LIMITED : STATUS.ERROR;
      return { ...state, status, failure: action.failure };
    }
    default:
      return state;
  }
}

/** Runs one question at a time. A new question cancels the old one, and its reply is ignored. */
export function useAskQuestion() {
  const [state, dispatch] = useReducer(reducer, START);
  const request = useRef(null);

  useEffect(() => () => request.current?.abort(), []);

  const ask = useCallback(async (text) => {
    const question = text.trim();
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    dispatch({ type: "asked", question });
    try {
      const answer = await atLeast(MIN_LOADING_MS, askQuestion(question, controller.signal));
      if (!controller.signal.aborted) dispatch({ type: "arrived", answer });
    } catch (error) {
      if (!controller.signal.aborted) dispatch({ type: "failed", failure: describeError(error) });
    }
  }, []);

  /** Needs no server. A live question that is still running is cancelled. */
  const showSaved = useCallback((item) => {
    request.current?.abort();
    dispatch({ type: "saved", item });
  }, []);

  return { state, ask, showSaved };
}
