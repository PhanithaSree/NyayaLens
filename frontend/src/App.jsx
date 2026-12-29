import { useEffect } from "react";

import Footer from "./components/Footer";
import TopBar from "./components/TopBar";
import Results from "./features/answer/Results";
import AskSection from "./features/ask/AskSection";
import { STATUS } from "./features/ask/status";
import { useAskQuestion } from "./features/ask/useAskQuestion";
import { useServer } from "./features/ask/useServer";

export default function App() {
  const { state, ask, showSaved } = useAskQuestion();
  const { server, wakeAgain } = useServer();
  const { failure } = state;

  useEffect(() => {
    if (failure?.unreachable) wakeAgain();
  }, [failure, wakeAgain]);

  return (
    <>
      <TopBar />
      <main>
        <AskSection state={state} server={server} onAsk={ask} onSaved={showSaved} />
        {/* Always there, because screen readers only notice changes inside it */}
        <p role="status" className="visually-hidden">
          {state.status === STATUS.LOADING && "Searching the judgments"}
        </p>
        {state.status !== STATUS.IDLE && (
          // The key gives each question a fresh result: closed panels, no old demo
          <Results key={state.run} state={state} onRetry={() => ask(state.question)} />
        )}
      </main>
      <Footer />
    </>
  );
}
