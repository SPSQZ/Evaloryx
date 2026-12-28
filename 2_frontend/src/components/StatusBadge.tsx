interface StatusBadgeProps {
  value: string;
  label?: string;
  className?: string;
}

const STYLES: Record<string, string> = {
  supported: "bg-ok/15 text-ok border-ok/30",
  eligible: "bg-ok/15 text-ok border-ok/30",
  full: "bg-ok/15 text-ok border-ok/30",
  direct: "bg-ok/15 text-ok border-ok/30",
  complete: "bg-ok/15 text-ok border-ok/30",
  reuse: "bg-ok/15 text-ok border-ok/30",
  connected: "bg-ok/15 text-ok border-ok/30",

  contradicted: "bg-bad/15 text-bad border-bad/30",
  conflict: "bg-bad/15 text-bad border-bad/30",
  failed: "bg-bad/15 text-bad border-bad/30",
  reject: "bg-bad/15 text-bad border-bad/30",
  stale: "bg-bad/15 text-bad border-bad/35",
  contradiction: "bg-bad/15 text-bad border-bad/30",

  partial: "bg-warn/15 text-warn border-warn/30",
  adapter: "bg-warn/15 text-warn border-warn/30",
  hidden: "bg-warn/15 text-warn border-warn/30",
  adapt: "bg-warn/15 text-warn border-warn/30",
  live: "bg-warn/15 text-warn border-warn/30",
  active: "bg-warn/15 text-warn border-warn/30",
  illustrative: "bg-warn/15 text-warn border-warn/30",

  unknown: "bg-unknown/15 text-unknown border-unknown/30",
  needs_evidence: "bg-unknown/15 text-unknown border-unknown/30",
  missing: "bg-unknown/15 text-unknown border-unknown/30",
  unverified: "bg-unknown/15 text-unknown border-unknown/30",
  review: "bg-unknown/15 text-unknown border-unknown/30",
};

export function StatusBadge({ value, label, className = "" }: StatusBadgeProps) {
  const tone = STYLES[value] ?? "bg-accent/15 text-accent border-accent/30";
  const display = label ?? value.replaceAll("_", " ");
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${tone} ${className}`}
    >
      {display}
    </span>
  );
}
