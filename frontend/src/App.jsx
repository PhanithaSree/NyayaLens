import ErrorBoundary from "./components/ErrorBoundary";
import Footer from "./components/Footer";
import TopBar from "./components/TopBar";
import Results from "./features/answer/Results";
import AskSection from "./features/ask/AskSection";
import { STATUS } from "./features/ask/status";
import { useAskQuestion } from "./features/ask/useAskQuestion";

export default function App() {
  const { state, ask } = useAskQuestion();
  const hasResult = state.status !== STATUS.IDLE && state.status !== STATUS.LOADING;

  return (
    <>
      <TopBar />
      <main>
        <AskSection state={state} onAsk={ask} />
        {hasResult && (
          // The key gives each question a fresh result: closed panels, no old demo
          <ErrorBoundary key={state.run} message="This answer could not be shown. Please ask again.">
            <Results state={state} onRetry={() => ask(state.question)} />
          </ErrorBoundary>
        )}
      </main>
      <Footer />
    </>
  );
}
