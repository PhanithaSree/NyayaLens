import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { describeError, testVerifier } from "../api";

// Shows that the check catches false citations. It changes copies, never the answer itself.
export default function VerifierDemo({ quote }) {
  const [state, setState] = useState({ kind: "closed" });

  const run = async () => {
    setState({ kind: "running" });
    try {
      setState({ kind: "done", cases: (await testVerifier(quote)).cases });
    } catch (error) {
      setState({ kind: "failed", message: describeError(error).message });
    }
  };

  if (state.kind === "closed" || state.kind === "running") {
    return (
      <Button
        size="small"
        onClick={run}
        disabled={state.kind === "running"}
        sx={{ alignSelf: "flex-start", px: 0 }}
      >
        Test the verifier (demo)
      </Button>
    );
  }
  return (
    <Box sx={{ border: 1, borderStyle: "dashed", borderColor: "text.secondary", borderRadius: 1, p: 2 }}>
      <Typography variant="h3">Demo: can the check be fooled?</Typography>
      <Typography variant="body2" color="textSecondary" sx={{ mb: 1.5 }}>
        We changed copies of this quote on purpose and ran the same check as for real answers. This
        does not use the AI service, and nothing is saved.
      </Typography>
      {state.kind === "failed" && <Alert severity="error">{state.message}</Alert>}
      {state.kind === "done" && (
        <Stack component="ol" spacing={1.5} sx={{ m: 0, pl: 2.5 }}>
          {state.cases.map((item) => (
            <Box component="li" key={item.title}>
              <Typography variant="body2" sx={{ fontWeight: 600 }}>
                {item.title}: {item.accepted ? "accepted" : "caught and removed"}
              </Typography>
              {item.reasons.map((reason) => (
                <Typography key={reason} variant="body2" color="textSecondary">
                  {reason}
                </Typography>
              ))}
            </Box>
          ))}
        </Stack>
      )}
      <Button size="small" onClick={() => setState({ kind: "closed" })} sx={{ mt: 1, px: 0 }}>
        Close the demo
      </Button>
    </Box>
  );
}
