import Alert from "@mui/material/Alert";
import Container from "@mui/material/Container";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

import { getHealth } from "./api";

type ApiState =
  | { kind: "checking" }
  | { kind: "ready"; version: string }
  | { kind: "unreachable" };

export default function App() {
  const [api, setApi] = useState<ApiState>({ kind: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then(({ version }) => setApi({ kind: "ready", version }))
      .catch(() => {
        // Leaving the page cancels the request; that is not a failure.
        if (!controller.signal.aborted) setApi({ kind: "unreachable" });
      });
    return () => controller.abort();
  }, []);

  return (
    <Container component="main" maxWidth="md" sx={{ py: 4 }}>
      <Stack spacing={2}>
        <Typography variant="h4" component="h1">
          NyayaLens
        </Typography>
        <Typography>Research assistant for Indian Supreme Court judgments.</Typography>
        <Alert severity="info">
          In development: no judgments are indexed yet, so questions cannot be answered.
          NyayaLens is a research tool, not a substitute for qualified legal advice.
        </Alert>
        {api.kind === "checking" && <Alert severity="info">Checking the API…</Alert>}
        {api.kind === "ready" && (
          <Alert severity="success">API is running (version {api.version}).</Alert>
        )}
        {api.kind === "unreachable" && (
          <Alert severity="error">
            Cannot reach the API. Check that the backend is running on port 8000.
          </Alert>
        )}
      </Stack>
    </Container>
  );
}
