import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

import { QUOTE_FONT } from "../theme";

// A fixed text for judgments in which the judges did not agree. The AI does not write it.
export default function NoteCard({ note }) {
  return (
    <Paper
      component="aside"
      aria-label="The judges did not agree"
      sx={{ p: { xs: 2, sm: 3 }, borderLeft: 4, borderLeftColor: "warning.main" }}
    >
      <Typography variant="h2" gutterBottom>
        The judges did not agree
      </Typography>
      <Typography variant="body2" color="textSecondary" gutterBottom sx={{ overflowWrap: "anywhere" }}>
        {note.judgment_title}, {note.citation} ·{" "}
        <Link href={note.source_url} target="_blank" rel="noopener noreferrer">
          Open the PDF
        </Link>
      </Typography>
      <Typography>{note.summary}</Typography>
      {note.views.length > 0 && (
        <Stack spacing={2} sx={{ mt: 2 }}>
          {note.views.map((view) => (
            <Box key={view.heading}>
              <Typography variant="h3" gutterBottom>
                {view.heading}
              </Typography>
              {view.quotes.map((quote) => (
                <Box key={quote.quote} sx={{ pl: 2, mb: 1, borderLeft: 2, borderColor: "divider" }}>
                  <Typography sx={{ fontFamily: QUOTE_FONT }}>“{quote.quote}”</Typography>
                  <Typography variant="body2" color="textSecondary">
                    {quote.place}
                  </Typography>
                </Box>
              ))}
            </Box>
          ))}
        </Stack>
      )}
      <Typography variant="body2" color="textSecondary" sx={{ mt: 1.5 }}>
        This is a fixed note, not written by the AI for this question.
      </Typography>
    </Paper>
  );
}
