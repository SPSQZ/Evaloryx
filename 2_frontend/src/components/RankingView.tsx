import { resolveSlotCandidateId } from "../planner";
import type { DerivedPlan, Discovery, FlowSlot } from "../types";
import { SourceChipList } from "./SourceChip";
import { StatusBadge } from "./StatusBadge";

interface RankingViewProps {
  plan: DerivedPlan;
  slots: FlowSlot[];
  discoveries?: Discovery[];
  activeSourceId: string | null;
  onSelectSource: (id: string) => void;
}

export function RankingView({
  plan,
  slots,
  discoveries = [],
  activeSourceId,
  onSelectSource,
}: RankingViewProps) {
  const roles = Object.entries(plan.rankingByRole);

  return (
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-ink">5. Per-Role Candidate Ranking</h2>
        <span className="text-xs text-muted">
          Scores are never compared across roles · Earned / Possible points
        </span>
      </div>

      {roles.length === 0 ? (
        <p className="rounded-lg border border-line bg-canvas p-4 text-xs text-muted">
          No candidates were returned. Check inspection coverage, limitations, and the stop reason below.
        </p>
      ) : (
        <div className="space-y-5">
          {roles.map(([role, rows]) => {
            const slot = slots.find((s) => s.scope === role);
            const chosen = plan.chosenByRole[role] ?? [];
            const activePick = resolveSlotCandidateId(
              slot ?? { scope: role, selectedCandidate: null },
              plan
            );

            return (
              <div key={role} className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2">
                  <span className="text-sm font-bold text-ink">
                    Role: <code className="text-accent">{role}</code>
                  </span>
                  <span className="text-xs text-muted">
                    {chosen.length === 0
                      ? "No eligible candidate"
                      : chosen.length > 1
                        ? `Tie: ${chosen.join(" & ")} (in flow: ${activePick})`
                        : `Preferred: ${chosen[0]}`}
                  </span>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                        <th className="py-2 pr-3 font-semibold">Candidate</th>
                        <th className="py-2 pr-3 font-semibold">Status</th>
                        <th className="py-2 pr-3 font-semibold">Score</th>
                        <th className="py-2 pr-3 font-semibold">Findings &amp; Evidence</th>
                        <th className="py-2 font-semibold">Profile / Theoretical Complexity</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line/80">
                      {rows.map((row) => {
                        const c = row.candidate;
                        const isPicked = activePick === c.id;
                        const scoreLabel =
                          row.status !== "eligible"
                            ? "—"
                            : row.possible === 0
                              ? "0 / 0 (unranked)"
                              : `${row.earned} / ${row.possible}${row.tied ? " (tie)" : ""}`;

                        return (
                          <tr
                            key={c.id}
                            className={
                              isPicked
                                ? "bg-ok/[0.06]"
                                : row.status === "conflict"
                                  ? "opacity-80"
                                  : ""
                            }
                          >
                            <td className="py-3 pr-3 align-top">
                              <div className="font-semibold text-ink">
                                {c.id} · {c.repository}
                              </div>
                              <div className="mt-0.5 font-mono text-[11px] text-muted">
                                {c.entry
                                  ? `${c.entry.path} :: ${c.entry.symbol ?? "—"}`
                                  : "entry unresolved"}
                              </div>
                              <div className="mt-0.5 font-mono text-[11px] text-muted/80">
                                commit: {c.commit.slice(0, 12)}
                              </div>
                              <div className="mt-1 flex flex-wrap gap-1">
                                {c.language && (
                                  <span className="rounded bg-surface-elevated px-1.5 py-0.5 text-[10px] text-muted">
                                    {c.language}
                                  </span>
                                )}
                                {c.license && (
                                  <span className="rounded bg-surface-elevated px-1.5 py-0.5 text-[10px] text-ink/80">
                                    {c.license}
                                  </span>
                                )}
                                {discoveries.some(
                                  (d) => d.candidate_id === c.id && d.kind === "contradiction"
                                ) && (
                                  <StatusBadge value="contradiction" label="CONTRADICTED" />
                                )}
                                {discoveries.some(
                                  (d) => d.candidate_id === c.id && d.kind === "hidden"
                                ) && (
                                  <StatusBadge value="hidden" label="HIDDEN GEM" />
                                )}
                              </div>
                            </td>

                            <td className="py-3 pr-3 align-top">
                              <div className="flex flex-col items-start gap-1">
                                <StatusBadge value={row.status} />
                                {isPicked && (
                                  <span className="text-[10px] font-semibold text-ok">
                                    In flow
                                  </span>
                                )}
                                {row.missingRequired.length > 0 && (
                                  <span className="text-[10px] text-unknown">
                                    Missing: {row.missingRequired.join(", ")}
                                  </span>
                                )}
                              </div>
                            </td>

                            <td className="py-3 pr-3 align-top font-mono text-ink whitespace-nowrap">
                              {scoreLabel}
                            </td>

                            <td className="py-3 pr-3 align-top">
                              <div className="space-y-1.5">
                                {row.findings.length === 0 ? (
                                  <span className="italic text-muted">No applicable findings.</span>
                                ) : (
                                  row.findings.map((f) => (
                                    <div key={f.requirement_id} className="space-y-0.5">
                                      <div className="flex flex-wrap items-center gap-1.5">
                                        <strong className="font-mono text-ink">
                                          {f.requirement_id}
                                        </strong>
                                        <StatusBadge value={f.verdict} />
                                        {f.evidence_type && f.evidence_type !== "observation" && (
                                          <span className="rounded border border-line bg-canvas px-1 py-0.5 text-[10px] text-muted">
                                            {f.evidence_type}
                                          </span>
                                        )}
                                        <SourceChipList
                                          ids={f.sources}
                                          activeId={activeSourceId}
                                          onSelect={onSelectSource}
                                        />
                                      </div>
                                      <p className="text-[11px] text-muted">{f.reason}</p>
                                    </div>
                                  ))
                                )}
                              </div>
                            </td>

                            <td className="py-3 align-top text-[11px]">
                              <p className="text-ink/90">{c.complexity}</p>
                              {c.caveats.map((caveat, idx) => (
                                <p key={idx} className="mt-1 text-muted">
                                  • {caveat}
                                </p>
                              ))}
                              {c.dependencies && c.dependencies.length > 0 && (() => {
                                const nonStd = c.dependencies.filter((d) => d.kind !== "stdlib");
                                return (
                                  <p className="mt-1.5 text-muted">
                                    Deps:{" "}
                                    <code className="text-ink/80">
                                      {nonStd.length === 0
                                        ? "stdlib only"
                                        : `${nonStd
                                            .slice(0, 6)
                                            .map((d) => d.name)
                                            .join(", ")}${nonStd.length > 6 ? ` +${nonStd.length - 6}` : ""}`}
                                    </code>
                                  </p>
                                );
                              })()}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
