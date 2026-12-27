import { useCallback, useEffect, useReducer, useRef } from "react";

import { askQuestion, describeError } from "../../api/client";
import { STATUS, statusOf } from "./status";

const START = {
  status: STATUS.IDLE,
  question: "",
  answer: null,
  failure: null,
  run: 0, // Counts the questions
  hadResult: false, // After the first result, the page shows the examples closed
};

export function reducer(state, action) {
  switch (action.type) {
    case "asked":
      return {
        ...START,
        status: STATUS.LOADING,
        question: action.question,
        run: state.run + 1,
        hadResult: state.hadResult,
      };
    case "arrived":
      return {
        ...state,
        status: statusOf(action.answer),
        answer: action.answer,
        hadResult: true,
      };
    case "failed": {
      const limited = action.failure.waitSeconds !== null;
      const status = limited ? STATUS.RATE_LIMITED : STATUS.ERROR;
      return { ...state, status, failure: action.failure, hadResult: true };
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
      const answer = await askQuestion(question, controller.signal);
      if (!controller.signal.aborted) dispatch({ type: "arrived", answer });
    } catch (error) {
      if (!controller.signal.aborted) dispatch({ type: "failed", failure: describeError(error) });
    }
  }, []);

  return { state, ask };
}
