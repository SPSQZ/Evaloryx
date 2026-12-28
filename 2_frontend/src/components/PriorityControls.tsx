import type { EvidenceReport } from "../types";
import { StatusBadge } from "./StatusBadge";

interface PriorityControlsProps {
  report: EvidenceReport;
  weights: Record<string, number>;
  promotedToRequired: Set<string>;
  simulateMissingE: boolean;
  onWeightChange: (reqId: string, weight: number) => void;
  onTogglePromote: (reqId: string, promoted: boolean) => void;
  onToggleSimulateMissingE: (enabled: boolean) => void;
}

export function PriorityControls({
  report,
  weights,
  promotedToRequired,
  simulateMissingE,
  onWeightChange,
  onTogglePromote,
  onToggleSimulateMissingE,
}: PriorityControlsProps) {
  const prefs = report.requirements.filter((r) => r.priority === "preferred");

  return (
    <section className="panel space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-ink">
            4. Personalized Scoring Controls
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            Adjust weights or promote a preference to mandatory. Rankings, ties, coverage, and plan steps recompute
            locally without re-calling the backend.
          </p>
        </div>
        <StatusBadge value="eligible" label="Evidence untouched on rerank" />
      </div>

      {prefs.length === 0 && !report.illustrative ? (
        <p className="text-xs italic text-muted">
          No preferred qualities were included in this report — eligible candidates are shown without preference ranking.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {prefs.map((pref) => {
            const promoted = promotedToRequired.has(pref.id);
            const value = weights[pref.id] ?? 1;
            return (
              <div
                key={pref.id}
                className="flex flex-col justify-between gap-2.5 rounded-lg border border-line bg-surface-elevated p-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-ink">
                      {pref.id} ·{" "}
                      <code className="rounded bg-canvas px-1 py-0.5 text-[11px] text-accent">
                        {pref.scope}
                      </code>
                    </span>
                    <span className="min-w-[34px] rounded bg-canvas px-1.5 py-0.5 text-center font-mono text-xs font-bold text-accent">
                      {promoted ? "REQ" : value}
                    </span>
                  </div>
                  <p className="text-xs text-muted">{pref.text}</p>
                </div>

                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-xs text-muted">
                    <span>Weight</span>
                    <input
                      type="range"
                      min={0}
                      max={5}
                      step={1}
                      disabled={promoted}
                      value={value}
                      onChange={(e) => onWeightChange(pref.id, Number(e.target.value))}
                      className="flex-1 accent-accent disabled:opacity-40"
                    />
                  </div>
                  <label className="flex cursor-pointer items-center gap-2 text-xs text-ink">
                    <input
                      type="checkbox"
                      checked={promoted}
                      onChange={(e) => onTogglePromote(pref.id, e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-line bg-canvas accent-accent"
                    />
                    Treat as mandatory constraint
                  </label>
                </div>
              </div>
            );
          })}

          {report.illustrative && (
            <div className="flex flex-col justify-between gap-2 rounded-lg border border-unknown/35 bg-unknown/5 p-3">
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-ink">Edge-case check</span>
                  <StatusBadge value="needs_evidence" />
                </div>
                <p className="text-xs text-muted">
                  Promote <strong>P1</strong> to mandatory and enable this toggle to verify candidate{" "}
                  <strong>E</strong> moves to <code>needs_evidence</code> instead of passing or merging into{" "}
                  <code>conflict</code>.
                </p>
              </div>
              <label className="flex cursor-pointer items-center gap-2 text-xs text-ink">
                <input
                  type="checkbox"
                  checked={simulateMissingE}
                  onChange={(e) => onToggleSimulateMissingE(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-line bg-canvas accent-unknown"
                />
                Simulate missing evidence on E (P1 → unknown)
              </label>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
