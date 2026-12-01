import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description: string;
  action?: ReactNode;
}

export function EmptyState({ icon, title, description, action }: EmptyStateProps) {
  return (
    <div
      className="panel panel-padded"
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "flex-start",
        gap: "10px",
        padding: "28px 26px",
      }}
    >
      <div style={{ color: "var(--accent)", display: "inline-flex" }}>{icon}</div>
      <div style={{ fontWeight: 600, fontSize: "var(--text-base)", color: "var(--ink-primary)" }}>
        {title}
      </div>
      <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--ink-secondary)", maxWidth: "60ch" }}>
        {description}
      </p>
      {action ? <div style={{ marginTop: "6px" }}>{action}</div> : null}
    </div>
  );
}

