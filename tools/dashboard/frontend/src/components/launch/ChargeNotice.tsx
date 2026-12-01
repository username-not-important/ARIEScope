import { AlertTriangle, CheckCircle2 } from "lucide-react";

interface ChargeNoticeProps {
  mayIncurCharges: boolean;
  chargeNote: string;
}

export function ChargeNotice({ mayIncurCharges, chargeNote }: ChargeNoticeProps) {
  return (
    <div className={`banner ${mayIncurCharges ? "banner-warn" : "banner-ok"}`}>
      {mayIncurCharges ? (
        <AlertTriangle size={17} strokeWidth={1.85} style={{ flexShrink: 0, marginTop: "2px" }} />
      ) : (
        <CheckCircle2 size={17} strokeWidth={1.85} style={{ flexShrink: 0, marginTop: "2px" }} />
      )}
      <div>
        <div style={{ fontWeight: 600 }}>
          {mayIncurCharges ? "External model API usage may incur charges" : "Local or managed model runtime"}
        </div>
        <div style={{ fontSize: "var(--text-xs)", marginTop: "2px" }}>{chargeNote}</div>
      </div>
    </div>
  );
}

