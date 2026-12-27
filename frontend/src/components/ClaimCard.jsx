import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

import { QUOTE_FONT } from "../theme";
import VerifierDemo from "./VerifierDemo";

// An opinion of the AI: never green, and never called verified.
const SUPPORT = {
  full: { label: "AI thinks this supports the summary", color: "default" },
  partly: { label: "AI thinks this only partly supports the summary", color: "warning" },
};
const wrapping = { height: "auto", "& .MuiChip-label": { whiteSpace: "normal", py: 0.5 } };

function Quote({ quote }) {
  const support = SUPPORT[quote.support] ?? { label: "Support not checked", color: "default" };
  return (
    <Box>
      <Typography
        component="blockquote"
        sx={{
          m: 0,
          pl: 2,
          borderLeft: 4,
          borderColor: "primary.main",
          fontFamily: QUOTE_FONT,
          fontSize: { xs: "1.2rem", sm: "1.35rem" },
          lineHeight: 1.55,
          overflowWrap: "anywhere",
        }}
      >
        “{quote.quote}”
      </Typography>
      <Stack spacing={1} sx={{ mt: 1.5, pl: 2.5 }}>
        <Box>
          <Typography sx={{ fontWeight: 600, overflowWrap: "anywhere" }}>
            {quote.judgment_title}
          </Typography>
          <Typography variant="body2" color="textSecondary">
            {quote.citation} · {quote.place} ·{" "}
            <Link href={quote.source_url} target="_blank" rel="noopener noreferrer">
              Open the PDF
            </Link>
          </Typography>
        </Box>
        {quote.opinion_label && (
          <Typography variant="body2" color="warning" sx={{ fontWeight: 600 }}>
            {quote.opinion_label}
          </Typography>
        )}
        <Typography variant="body2">
          <strong>Who is speaking:</strong> {quote.speaker_note}
        </Typography>
        <Stack direction="row" useFlexGap spacing={1} sx={{ flexWrap: "wrap" }}>
          <Chip size="small" color="primary" label="✓ Quote found in judgment" sx={wrapping} />
          <Chip
            size="small"
            variant="outlined"
            color={support.color}
            label={support.label}
            sx={{ ...wrapping, borderStyle: "dashed" }}
          />
        </Stack>
        {quote.support_reason && (
          <Typography variant="body2" color="textSecondary">
            AI’s reason, can be wrong: {quote.support_reason}
          </Typography>
        )}
        <VerifierDemo quote={quote} />
      </Stack>
    </Box>
  );
}

export default function ClaimCard({ claim, number }) {
  return (
    <Paper component="article" aria-label={`Result ${number}`} sx={{ p: { xs: 2, sm: 3 } }}>
      <Stack spacing={3}>
        {claim.quotes.map((quote, index) => (
          <Quote key={index} quote={quote} />
        ))}
        <Box sx={{ bgcolor: "background.default", borderRadius: 1, px: 2, py: 1.5 }}>
          <Typography variant="overline" color="textSecondary" sx={{ lineHeight: 1.6 }}>
            AI summary
          </Typography>
          <Typography>{claim.claim}</Typography>
        </Box>
      </Stack>
    </Paper>
  );
}
