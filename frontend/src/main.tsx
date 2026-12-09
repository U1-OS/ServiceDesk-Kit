import React from "react";
import { createRoot } from "react-dom/client";
import "./styles/tokens.css";
import "./styles/app.css";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { App } from "./App";

if (typeof window !== "undefined") {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker
      .getRegistrations()
      .then((regs) => {
        for (const r of regs) r.unregister().catch(() => {});
      })
      .catch(() => {});
  }
  if ("caches" in window) {
    caches
      .keys()
      .then((keys) => {
        for (const k of keys) {
          if (k.startsWith("portal-shell-")) caches.delete(k).catch(() => {});
        }
      })
      .catch(() => {});
  }
}

createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>
);
