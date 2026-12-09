import React from "react";

type State = { hasError: boolean; message: string };

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error?.message || "Unexpected interface error." };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="sd-login-wrap" role="alert">
          <div className="sd-login-card">
            <h1 style={{ margin: "0 0 8px", fontSize: 19 }}>Workspace paused for safety</h1>
            <p style={{ margin: "0 0 14px", color: "var(--muted)" }}>
              A rendering error interrupted this screen. No ledger data was altered.
            </p>
            <div className="sd-alert error" style={{ marginBottom: 16 }}>
              <span>{this.state.message}</span>
            </div>
            <button
              type="button"
              className="sd-btn primary"
              style={{ width: "100%" }}
              onClick={() => window.location.reload()}
            >
              Reload Workspace
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
