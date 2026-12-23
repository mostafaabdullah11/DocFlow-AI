import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";

import "./styles/aries.css";
import "./styles/workspace.css";
import "./styles/workflow.css";
import "./styles/financial-operations.css";
import "./styles/v25.css";
import "./styles/v25-final.css";
import "./styles/tokens.css";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error(
    "DocFlow AI: Root element was not found."
  );
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>
);
import "./styles/product-polish.css";
import "./styles/ui-fixes.css";
