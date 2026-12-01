import { AlertCircle } from "lucide-react";

interface ErrorBannerProps {
  message: string;
  recovery?: string;
  onRetry?: () => void;
}

export function ErrorBanner({ message, recovery, onRetry }: ErrorBannerProps) {
  return (
    <div className="banner banner-err" role="alert" style={{ marginBottom: "16px" }}>
      <AlertCircle size={17} strokeWidth={1.8} style={{ flexShrink: 0, marginTop: "2px" }} />
      <div style={{ flex: 1 }}>
        <div style={{ fontWeight: 600 }}>{message}</div>
        {recovery ? <div style={{ marginTop: "3px", fontSize: "var(--text-xs)" }}>{recovery}</div> : null}
      </div>
      {onRetry ? (
        <button type="button" className="btn btn-sm" onClick={onRetry}>
          Retry
        </button>
      ) : null}
    </div>
  );
}

