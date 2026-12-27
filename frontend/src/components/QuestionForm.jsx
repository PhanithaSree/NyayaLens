import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";

export const MAX_LENGTH = 1000;

// Not from the evaluation set. The last one shows what happens without an answer.
export const EXAMPLES = [
  "When can the Supreme Court set aside bail that a High Court gave to a person accused of murder?",
  "Can the wife of a public servant be convicted for helping him to collect unexplained wealth?",
  "When may a trial judge put questions to a witness under section 165 of the Evidence Act?",
  "What is the fine for riding a motorcycle without a helmet?",
];

export default function QuestionForm({ question, onChange, onAsk, busy }) {
  const tooLong = question.length > MAX_LENGTH;
  const canAsk = !busy && !tooLong && question.trim() !== "";

  const submit = (event) => {
    event.preventDefault();
    if (canAsk) onAsk(question);
  };
  const submitWithEnter = (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  };

  return (
    <Paper component="form" onSubmit={submit} sx={{ p: { xs: 2, sm: 3 } }}>
      <Stack spacing={2}>
        <TextField
          label="Your legal question"
          value={question}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={submitWithEnter}
          multiline
          minRows={2}
          maxRows={8}
          fullWidth
          error={tooLong}
          helperText={
            tooLong
              ? `Please use at most ${MAX_LENGTH} characters (now ${question.length}).`
              : "Your question goes to Groq, an outside AI service. Leave out names and private details."
          }
        />
        <Button
          type="submit"
          variant="contained"
          size="large"
          disabled={!canAsk}
          sx={{ alignSelf: { xs: "stretch", sm: "flex-start" }, px: 4 }}
        >
          {busy ? "Searching…" : "Ask"}
        </Button>
        <Stack spacing={1}>
          <Typography variant="body2" color="textSecondary">
            Or try an example:
          </Typography>
          <Stack direction="row" useFlexGap spacing={1} sx={{ flexWrap: "wrap" }}>
            {EXAMPLES.map((example) => (
              <Chip
                key={example}
                label={example}
                variant="outlined"
                disabled={busy}
                onClick={() => {
                  onChange(example);
                  onAsk(example);
                }}
                sx={{
                  height: "auto",
                  maxWidth: "100%",
                  borderRadius: 2,
                  "& .MuiChip-label": { whiteSpace: "normal", py: 0.75 },
                }}
              />
            ))}
          </Stack>
        </Stack>
      </Stack>
    </Paper>
  );
}
