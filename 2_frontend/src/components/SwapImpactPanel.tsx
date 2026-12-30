import { ArrowLeftRight } from "lucide-react";
import type { SwapImpact } from "../types";

interface SwapImpactPanelProps {
  impacts: SwapImpact[];
  onSwapToCandidate: (role: string, candidateId: string) => void;
}

export function SwapImpactPanel({ impacts, onSwapToCandidate }: SwapImpactPanelProps) {
  if (impacts.length === 0) return null;

  return (
    <section className="panel space-y-3 border-accent/25">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold text-ink">
            <ArrowLeftRight className="h-4 w-4 text-accent" />
            What Breaks If I Swap?
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            Deterministic counterfactual diff between your selected candidate and each eligible alternative in the same
            role.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {impacts.map((imp) => (
          <div
            key={`${imp.role}-${imp.currentId}-${imp.alternativeId}`}
            className="flex flex-col justify-between gap-2.5 rounded-lg border border-line bg-surface-elevated p-3 text-xs"
          >
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono font-bold text-ink">
                  role: {imp.role} · {imp.currentId} ({imp.currentScore}) → {imp.alternativeId} ({imp.alternativeScore})
                </span>
                <button
                  type="button"
                  onClick={() => onSwapToCandidate(imp.role, imp.alternativeId)}
                  className="rounded border border-accent/40 bg-accent/10 px-2 py-0.5 text-[11px] font-semibold text-accent hover:bg-accent hover:text-[#06101c]"
                >
                  Swap to {imp.alternativeId}
                </button>
              </div>

              {imp.lostSupported.length > 0 ? (
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold text-bad">
                    Lost if switching to {imp.alternativeId}:
                  </div>
                  <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-ink/90">
                    {imp.lostSupported.map((item) => (
                      <li key={item.requirement_id}>
                        <code>{item.requirement_id}</code> ({item.text}) —{" "}
                        <span className="text-muted">{item.reason}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : (
                <p className="text-[11px] text-ok">
                  No supported requirements are lost by switching to {imp.alternativeId}.
                </p>
              )}

              {imp.gainedSupported.length > 0 && (
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold text-ok">
                    Gained with {imp.alternativeId}:
                  </div>
                  <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-ink/90">
                    {imp.gainedSupported.map((item) => (
                      <li key={item.requirement_id}>
                        <code>{item.requirement_id}</code> ({item.text}) —{" "}
                        <span className="text-muted">{item.reason}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {imp.interfaceNotes.length > 0 && (
                <div className="rounded border border-line bg-canvas px-2.5 py-1.5 text-[11px] text-muted">
                  <strong className="text-ink/85">Boundary check:</strong>{" "}
                  {imp.interfaceNotes.join(" ")}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
