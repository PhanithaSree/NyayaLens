import { StyledEngineProvider } from "@mui/material/styles";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// Before App: the CSS of a feature must come after the global CSS
import "./styles/tokens.css";
import "./styles/global.css";

import App from "./App";

// injectFirst: our CSS comes after the CSS of Material UI, so ours wins
createRoot(document.getElementById("root")).render(
  <StrictMode>
    <StyledEngineProvider injectFirst>
      <App />
    </StyledEngineProvider>
  </StrictMode>,
);
