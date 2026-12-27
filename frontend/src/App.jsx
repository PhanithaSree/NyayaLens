import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Container from "@mui/material/Container";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useRef, useState } from "react";

import { askQuestion, describeError } from "./api";
import AnswerView from "./components/AnswerView";
import Failure from "./components/Failure";
import QuestionForm from "./components/QuestionForm";

export default function App() {
  const [question, setQuestion] = useState("");
  // kind is "start", "loading", "answered" (with an answer) or "failed" (with a failure)
  const [state, setState] = useState({ kind: "start" });
  const request = useRef(null);

  // Leaving the page cancels the request
  useEffect(() => () => request.current?.abort(), []);

  const ask = async (text) => {
    const asked = text.trim();
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setState({ kind: "loading", asked });
    try {
      const answer = await askQuestion(asked, controller.signal);
      if (!controller.signal.aborted) setState({ kind: "answered", asked, answer });
    } catch (error) {
      if (!controller.signal.aborted) {
        setState({ kind: "failed", asked, failure: describeError(error) });
      }
    }
  };

  return (
    <>
      <Box component="header" sx={{ bgcolor: "primary.main", color: "primary.contrastText" }}>
        <Container maxWidth="md" sx={{ py: 2 }}>
          <Typography variant="h1">NyayaLens</Typography>
          <Typography variant="body2" sx={{ opacity: 0.9 }}>
            Quotes from Indian Supreme Court judgments, checked against the source
          </Typography>
        </Container>
      </Box>
      <Box
        role="note"
        sx={{
          position: "sticky",
          top: 0,
          zIndex: "appBar",
          bgcolor: "#fff6e0",
          borderBottom: 1,
          borderColor: "divider",
        }}
      >
        <Container maxWidth="md" sx={{ py: 1 }}>
          <Typography variant="body2">
            <strong>Research assistant, not legal advice.</strong> Answers cover 50 sample judgments
            only, not Acts or other judgments.
          </Typography>
        </Container>
      </Box>
      <Container component="main" maxWidth="md" sx={{ py: { xs: 2, sm: 4 } }}>
        <Stack spacing={3}>
          <QuestionForm
            question={question}
            onChange={setQuestion}
            onAsk={ask}
            busy={state.kind === "loading"}
          />
          <Box aria-live="polite">
            {state.kind === "loading" && (
              <Stack direction="row" spacing={2} sx={{ alignItems: "center", py: 2 }}>
                <CircularProgress size={28} />
                <Typography>
                  Searching the judgments and checking the quotes. The first question can take
                  longer.
                </Typography>
              </Stack>
            )}
            {state.kind === "failed" && (
              <Failure failure={state.failure} onRetry={() => ask(state.asked)} />
            )}
            {state.kind === "answered" && (
              <AnswerView question={state.asked} answer={state.answer} />
            )}
          </Box>
        </Stack>
      </Container>
    </>
  );
}
