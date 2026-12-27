import { createTheme } from "@mui/material/styles";

export const QUOTE_FONT = 'Georgia, "Times New Roman", serif';

export const theme = createTheme({
  palette: {
    primary: { main: "#1f3f5b" },
    warning: { main: "#8a5a00" },
    background: { default: "#f5f6f8", paper: "#ffffff" },
    text: { primary: "#1c2430", secondary: "#55606e" },
    divider: "#dde1e6",
  },
  shape: { borderRadius: 8 },
  typography: {
    fontFamily: '"Segoe UI", system-ui, -apple-system, Roboto, sans-serif',
    h1: { fontSize: "1.5rem", fontWeight: 700, letterSpacing: "-0.01em" },
    h2: { fontSize: "1.15rem", fontWeight: 600 },
    h3: { fontSize: "1rem", fontWeight: 600 },
    button: { textTransform: "none", fontWeight: 600 },
  },
  components: {
    MuiPaper: { defaultProps: { elevation: 0, variant: "outlined" } },
    MuiButton: { defaultProps: { disableElevation: true } },
  },
});
