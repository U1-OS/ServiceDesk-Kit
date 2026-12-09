import React from "react";
import { IconAlert, IconRefresh } from "./Icons";

export function ErrorBanner({
  title = "Unable to load live records",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="sd-alert error" role="alert">
      <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
        <IconAlert size={18} />
        <div>
          <strong style={{ display: "block", fontSize: 13.5 }}>{title}</strong>
          <span style={{ fontSize: 13 }}>{message}</span>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="sd-btn sm" onClick={onRetry}>
          <IconRefresh size={13} /> Retry
        </button>
      )}
    </div>
  );
}

export function StaleBanner({
  title,
  detail,
  actionLabel,
  onAction,
}: {
  title: string;
  detail: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="sd-alert warn" role="status">
      <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
        <IconAlert size={18} />
        <div>
          <strong style={{ display: "block", fontSize: 13.5 }}>{title}</strong>
          <span style={{ fontSize: 12.5 }}>{detail}</span>
        </div>
      </div>
      {actionLabel && onAction && (
        <button type="button" className="sd-btn sm" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}

export function LoadingCard({ lines = 4 }: { lines?: number }) {
  return (
    <section className="sd-card" aria-busy="true" aria-label="Loading content">
      <div className="sd-card-body" style={{ display: "grid", gap: 10 }}>
        {Array.from({ length: lines }).map((_, idx) => (
          <div key={idx} className="sd-skeleton" style={{ width: `${94 - idx * 9}%` }} />
        ))}
      </div>
    </section>
  );
}

export function EmptyState({
  title,
  detail,
  action,
}: {
  title: string;
  detail: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="sd-empty">
      <strong style={{ display: "block", color: "var(--ink)", marginBottom: 4 }}>{title}</strong>
      <p style={{ margin: "0 0 12px", fontSize: 13 }}>{detail}</p>
      {action}
    </div>
  );
}

export function Badge({
  tone = "muted",
  children,
}: {
  tone?: "emerald" | "amber" | "red" | "accent" | "muted";
  children: React.ReactNode;
}) {
  return <span className={`sd-badge ${tone}`}>{children}</span>;
}
