import type { DerivedPlan, EvidenceReport } from "../types";
import { SourceChipList } from "./SourceChip";
import { StatusBadge } from "./StatusBadge";

interface PlanViewProps {
  report: EvidenceReport;
  plan: DerivedPlan;
  activeSourceId: string | null;
  onSelectSource: (id: string) => void;
}

export function PlanView({
  report,
  plan,
  activeSourceId,
  onSelectSource,
}: PlanViewProps) {
  const alternatives = [
    ...new Set((report.build_vs_reuse ?? []).map((o) => o.custom_alternative).filter(Boolean)),
  ];
  const unresolvedSet = new Set(report.coverage.unresolved);
  const questions = [
    ...new Set([
      ...report.coverage.unresolved.map((u) => `Unresolved: ${u}`),
      ...report.limitations,
      ...(report.open_questions ?? []).filter(
        (q) => !unresolvedSet.has(q.replace(/^Unresolved call:\s*/, ""))
      ),
    ]),
  ];
  const reviewCases = report.review_cases ?? [];

  return (
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-ink">
          8. Ordered Text Plan &amp; Requirement Coverage
        </h2>
        <span className="text-xs text-muted">
          Always synced with the Unified Flow &amp; Plan cards above · Expected outcomes are proposals
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Feature Gap / Coverage table */}
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-ink">Feature Gap / Coverage</h3>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                  <th className="py-2 pr-3 font-semibold">Req</th>
                  <th className="py-2 pr-3 font-semibold">Status</th>
                  <th className="py-2 font-semibold">Detail / Evidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/80">
                {plan.coverage.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="py-3 italic text-muted">
                      No mandatory requirements found.
                    </td>
                  </tr>
                ) : (
                  plan.coverage.map((item) => (
                    <tr key={item.requirement_id}>
                      <td className="py-2.5 pr-3 align-top font-mono font-bold text-ink">
                        {item.requirement_id}
                      </td>
                      <td className="py-2.5 pr-3 align-top">
                        <StatusBadge value={item.status} />
                      </td>
                      <td className="py-2.5 align-top space-y-1">
                        <div className="text-ink/90">{item.text}</div>
                        <div className="text-[11px] text-muted">{item.detail}</div>
                        <SourceChipList
                          ids={item.sources}
                          activeId={activeSourceId}
                          onSelect={onSelectSource}
                        />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Ordered implementation steps */}
        <div className="space-y-2">
          <h3 className="text-sm font-semibold text-ink">Ordered Implementation Steps</h3>
          <div className="space-y-2">
            {plan.steps.map((step) => (
              <div
                key={`${step.order}-${step.scope}-${step.target}`}
                className="space-y-1 rounded-lg border border-line bg-surface-elevated p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-bold text-ink break-all">
                    {step.order}. {step.target}
                  </span>
                  <StatusBadge value={step.action} />
                </div>
                <p className="text-muted">{step.detail}</p>
                <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[11px] text-muted">
                  <span>
                    Reqs:{" "}
                    <code className="text-ink">
                      {step.requirements.length ? step.requirements.join(", ") : "custom"}
                    </code>
                  </span>
                  <span>·</span>
                  <span>{step.pathKind === "existing" ? "Existing file" : "Proposed file"}</span>
                  <span>·</span>
                  <SourceChipList
                    ids={step.sources}
                    activeId={activeSourceId}
                    onSelect={onSelectSource}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Closing trust panel */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <div className="rounded-lg border border-line bg-canvas/80 p-3 text-xs">
          <h3 className="mb-1.5 font-semibold text-ink">Build vs. Reuse Alternative</h3>
          <p className="leading-relaxed text-muted">
            {alternatives.length > 0
              ? alternatives.join(" ")
              : "No build/reuse alternative supplied. Inspect source evidence and dependency risk below."}
          </p>
        </div>

        <div className="rounded-lg border border-line bg-canvas/80 p-3 text-xs">
          <h3 className="mb-1.5 font-semibold text-ink">Open Questions &amp; Limitations</h3>
          <ul className="list-disc space-y-1 pl-4 text-muted">
            {questions.length > 0 ? (
              questions.map((q, idx) => <li key={idx}>{q}</li>)
            ) : (
              <li>None reported.</li>
            )}
          </ul>
        </div>

        <div className="rounded-lg border border-line bg-canvas/80 p-3 text-xs">
          <h3 className="mb-1.5 font-semibold text-ink">Review Cases &amp; Stop Reason</h3>
          <ul className="list-disc space-y-1 pl-4 text-muted">
            {reviewCases.length > 0 ? (
              reviewCases.map((rc, idx) => <li key={idx}>{rc}</li>)
            ) : (
              <li>Manually verify cited lines before adopting code.</li>
            )}
          </ul>
          <p className="mt-2 border-t border-line pt-2 text-[11px] text-muted/90">
            <strong className="text-ink">Stop reason:</strong> {report.coverage.stop_reason}
          </p>
        </div>
      </div>
    </section>
  );
}
