import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";

const STEPS = {
  route: "Check the question",
  retrieve: "Search the judgments",
  answer: "Ask the AI for claims and quotes",
  verify: "Check every quote in code",
  repair: "Ask the AI to correct failed claims",
  support: "Ask the AI if the quotes support the claims",
};

const time = (seconds) => (seconds < 0.01 ? "under 0.01 s" : `${seconds.toFixed(2)} s`);

function Section({ title, children }) {
  return (
    <Box>
      <Typography variant="h3" gutterBottom>
        {title}
      </Typography>
      {children}
    </Box>
  );
}

export default function FoundPanel({ answer }) {
  const steps = Object.entries(STEPS).filter(([name]) => name in answer.seconds);
  const total = Object.values(answer.seconds).reduce((sum, value) => sum + value, 0);
  const quotes = answer.claims.flatMap((claim, index) =>
    claim.quotes.map((quote) => ({ ...quote, result: index + 1 })),
  );
  const tokens = answer.usage.prompt_tokens + answer.usage.completion_tokens;

  return (
    <Accordion disableGutters slotProps={{ transition: { unmountOnExit: true } }}>
      <AccordionSummary expandIcon={<span aria-hidden="true">▾</span>}>
        <Typography component="h2" variant="h2">
          How this answer was found
        </Typography>
      </AccordionSummary>
      <AccordionDetails>
        <Stack spacing={3}>
          <Section title="Steps">
            {steps.map(([name, label]) => (
              <Stack
                key={name}
                direction="row"
                sx={{ justifyContent: "space-between", gap: 2, maxWidth: 480 }}
              >
                <Typography variant="body2">{label}</Typography>
                <Typography
                  variant="body2"
                  color="textSecondary"
                  sx={{ whiteSpace: "nowrap", flexShrink: 0 }}
                >
                  {time(answer.seconds[name])}
                </Typography>
              </Stack>
            ))}
            <Typography variant="body2" color="textSecondary" sx={{ mt: 1 }}>
              Total {time(total)}. AI calls for this answer: {answer.llm_calls}, tokens: {tokens}.
              {answer.from_cache && " A saved AI reply was used, and the quotes were checked again."}
            </Typography>
          </Section>

          {answer.candidates.length > 0 && (
            <Section title="Search results">
              <Typography variant="body2" color="textSecondary" gutterBottom>
                Two searches run: by meaning and by words. Their rankings are joined, and the best
                passages are sent to the AI. A high place does not prove that a passage answers the
                question.
              </Typography>
              <TableContainer>
                <Table size="small" sx={{ minWidth: 620 }}>
                  <TableHead>
                    <TableRow>
                      <TableCell>Final place</TableCell>
                      <TableCell>By meaning</TableCell>
                      <TableCell>By words</TableCell>
                      <TableCell>Passage</TableCell>
                      <TableCell>Sent to AI as</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {answer.candidates.map((item) => (
                      <TableRow key={item.final_rank}>
                        <TableCell>{item.final_rank}</TableCell>
                        <TableCell>{item.semantic_rank ?? "not in top 50"}</TableCell>
                        <TableCell>{item.bm25_rank ?? "not in top 50"}</TableCell>
                        <TableCell sx={{ minWidth: 260 }}>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>
                            {item.judgment_title}
                          </Typography>
                          <Typography variant="caption" color="textSecondary" component="p">
                            {item.place}
                            {item.more_paragraphs > 0 && ` (+${item.more_paragraphs} more)`}
                          </Typography>
                          <Typography variant="caption" component="p">
                            {item.beginning}…
                          </Typography>
                        </TableCell>
                        <TableCell>{item.evidence_id ?? "not sent"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </Section>
          )}

          {quotes.length + answer.removed.length > 0 && (
            <Section title="Result of the quote check">
              <Stack component="ul" spacing={1} sx={{ m: 0, pl: 2.5 }}>
                {quotes.map((quote, index) => (
                  <Typography component="li" variant="body2" key={index}>
                    Result {quote.result}, from {quote.evidence_id}: quote found in judgment (
                    {quote.place})
                  </Typography>
                ))}
                {answer.removed.map((claim, index) => (
                  <Typography component="li" variant="body2" key={`removed-${index}`}>
                    Removed: {claim.reasons.join(" ")}
                  </Typography>
                ))}
              </Stack>
            </Section>
          )}
        </Stack>
      </AccordionDetails>
    </Accordion>
  );
}
