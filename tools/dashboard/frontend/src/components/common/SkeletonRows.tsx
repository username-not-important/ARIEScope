interface SkeletonRowsProps {
  rows?: number;
}

export function SkeletonRows({ rows = 5 }: SkeletonRowsProps) {
  return (
    <div className="panel panel-padded" style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
      {Array.from({ length: rows }).map((_, idx) => (
        <div key={idx} style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 1fr", gap: "14px" }}>
          <div className="skeleton-row" />
          <div className="skeleton-row" />
          <div className="skeleton-row" />
          <div className="skeleton-row" />
        </div>
      ))}
    </div>
  );
}

