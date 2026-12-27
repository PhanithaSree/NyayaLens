import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

import ClaimCard from "./ClaimCard";
import FoundPanel from "./FoundPanel";
import NoteCard from "./NoteCard";

// Only the reasons: a removed sentence can hold an invented number or name
function Removed({ claims }) {
  const count = claims.length === 1 ? "1 claim was" : `${claims.length} claims were`;
  return (
    <Accordion disableGutters>
      <AccordionSummary expandIcon={<span aria-hidden="true">▾</span>}>
        <Typography>{count} removed because our checks failed. See why</Typography>
      </AccordionSummary>
      <AccordionDetails>
        <Stack component="ul" spacing={1} sx={{ m: 0, pl: 2.5 }}>
          {claims.map((claim, index) => (
            <Typography component="li" variant="body2" key={index}>
              {claim.reasons.join(" ")}
            </Typography>
          ))}
        </Stack>
      </AccordionDetails>
    </Accordion>
  );
}

function NoAnswer({ answer }) {
  const otherInput = answer.status === "not_a_question_for_us";
  return (
    <Paper sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="h2" gutterBottom>
        {otherInput ? "This cannot be answered here" : "No answer found"}
      </Typography>
      <Typography>{answer.message}</Typography>
      {!otherInput && (
        <Typography variant="body2" color="textSecondary" sx={{ mt: 1 }}>
          Only 50 sample judgments are indexed, so many questions have no answer here. That does not
          mean the law has no answer.
        </Typography>
      )}
    </Paper>
  );
}

export default function AnswerView({ question, answer }) {
  return (
    <Stack spacing={2.5}>
      <Box>
        <Typography variant="body2" color="textSecondary">
          Your question
        </Typography>
        <Typography variant="h2" component="h2" sx={{ overflowWrap: "anywhere" }}>
          {question}
        </Typography>
      </Box>
      {answer.claims.length === 0 && <NoAnswer answer={answer} />}
      {answer.notes.map((note) => (
        <NoteCard key={note.citation} note={note} />
      ))}
      {answer.claims.map((claim, index) => (
        <ClaimCard key={index} claim={claim} number={index + 1} />
      ))}
      {answer.claims.length > 0 && (
        <Typography variant="body2" color="textSecondary">
          {answer.notices[1]}
        </Typography>
      )}
      {answer.warnings.map((warning) => (
        <Alert key={warning} severity="warning">
          {warning}
        </Alert>
      ))}
      {answer.removed.length > 0 && <Removed claims={answer.removed} />}
      {answer.status !== "not_a_question_for_us" && <FoundPanel answer={answer} />}
    </Stack>
  );
}
