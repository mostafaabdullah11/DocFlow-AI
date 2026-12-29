import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import "./styles/v22.css";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("DocFlow AI: Root element was not found.");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
