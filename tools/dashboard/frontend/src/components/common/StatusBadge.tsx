import { AlertTriangle, CheckCircle2, Clock, MinusCircle, XCircle } from "lucide-react";
import { statusLabel, statusTone, type BadgeTone } from "../../utils/status";

interface StatusBadgeProps {
  status: string | null | undefined;
  label?: string;
  tone?: BadgeTone;
}

export function StatusBadge({ status, label, tone }: StatusBadgeProps) {
  const resolvedTone = tone ?? statusTone(status);
  const text = label ?? statusLabel(status);
  const iconSize = 13;

  const icon =
    resolvedTone === "ok" ? (
      <CheckCircle2 size={iconSize} strokeWidth={1.9} />
    ) : resolvedTone === "err" ? (
      <XCircle size={iconSize} strokeWidth={1.9} />
    ) : resolvedTone === "warn" ? (
      <AlertTriangle size={iconSize} strokeWidth={1.9} />
    ) : resolvedTone === "info" ? (
      <Clock size={iconSize} strokeWidth={1.9} />
    ) : (
      <MinusCircle size={iconSize} strokeWidth={1.9} />
    );

  return (
    <span className={`status-badge status-${resolvedTone}`}>
      {icon}
      <span>{text}</span>
    </span>
  );
}

