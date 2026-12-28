import { ChevronDown } from "lucide-react";
import { useState } from "react";
import type { EvidenceReport } from "../types";
import { SourceChipList } from "./SourceChip";
import { StatusBadge } from "./StatusBadge";

interface BackendDetailsProps {
  report: EvidenceReport;
  activeSourceId: string | null;
  onSelectSource: (id: string) => void;
}

export function BackendDetails({
  report,
  activeSourceId,
  onSelectSource,
}: BackendDetailsProps) {
  const [showRawJson, setShowRawJson] = useState(false);

  return (
    <section className="panel space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-ink">9. Backend Analysis Details (7 Analyzers)</h2>
          <p className="mt-0.5 text-xs text-muted">
            Original backend findings, theoretical estimates, and run metrics. Local ranking changes never overwrite
            these values.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-ghost px-2.5 py-1 text-xs"
          onClick={() => setShowRawJson((v) => !v)}
        >
          {showRawJson ? "Structured view" : "View raw JSON"}
        </button>
      </div>

      {showRawJson ? (
        <pre className="max-h-[460px] overflow-auto rounded-lg border border-line bg-canvas p-3 text-[11px] text-ink/90">
          {JSON.stringify(report, null, 2)}
        </pre>
      ) : (
        <div className="space-y-2">
          {/* Performance Arena */}
          <Disclosure title={`Performance Arena (Theoretical · ${report.performance?.length ?? 0})`}>
            {!report.performance?.length ? (
              <p className="text-xs italic text-muted">No theoretical comparisons emitted.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-line text-[11px] uppercase text-muted">
                      <th className="py-1.5 pr-3">Candidate</th>
                      <th className="py-1.5 pr-3">Time</th>
                      <th className="py-1.5 pr-3">Aux Space</th>
                      <th className="py-1.5 pr-3">Output Size</th>
                      <th className="py-1.5">Bottlenecks / Assumptions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/70">
                    {report.performance.map((p, i) => (
                      <tr key={i}>
                        <td className="py-2 pr-3 align-top font-mono text-ink">
                          {p.candidate_id} {p.symbol ? `:: ${p.symbol}` : ""}
                        </td>
                        <td className="py-2 pr-3 align-top text-ink/90">{p.time_complexity}</td>
                        <td className="py-2 pr-3 align-top text-ink/90">{p.space_complexity}</td>
                        <td className="py-2 pr-3 align-top text-muted">{p.output_size}</td>
                        <td className="py-2 align-top text-[11px] text-muted">
                          {p.bottlenecks.join("; ") || "—"}
                          {p.assumptions.length > 0 && (
                            <div className="mt-0.5 italic">Assumptions: {p.assumptions.join("; ")}</div>
                          )}
                          <div className="mt-1">
                            <SourceChipList
                              ids={p.sources}
                              activeId={activeSourceId}
                              onSelect={onSelectSource}
                            />
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Disclosure>

          {/* Dependency Risk Analyzer */}
          <Disclosure title={`Dependency & License Risk (${report.dependency_risks?.length ?? 0})`}>
            {!report.dependency_risks?.length ? (
              <p className="text-xs italic text-muted">No dependency summaries emitted.</p>
            ) : (
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {report.dependency_risks.map((d) => (
                  <div key={d.candidate_id} className="space-y-1 rounded-lg border border-line bg-canvas p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <strong className="text-ink">
                        {d.candidate_id} · {d.repository}
                      </strong>
                      {d.stdlib_only === true && <StatusBadge value="supported" label="stdlib only" />}
                      {d.stdlib_only === false && <StatusBadge value="partial" label="external deps" />}
                      {d.stdlib_only === null && <StatusBadge value="unknown" label="deps unknown" />}
                    </div>
                    <p className="text-[11px] text-muted">
                      <strong className="text-ink">License:</strong> {d.license_evidence}
                    </p>
                    <p className="text-[11px] text-muted">
                      <strong className="text-ink">Required:</strong>{" "}
                      {d.required_dependencies.join(", ") || "none observed"}
                    </p>
                    <p className="text-[11px] text-muted">
                      <strong className="text-ink">Optional:</strong>{" "}
                      {d.optional_dependencies.join(", ") || "none observed"}
                    </p>
                    {d.unknowns.length > 0 && (
                      <p className="text-[11px] text-unknown">Unknowns: {d.unknowns.join("; ")}</p>
                    )}
                    {d.conflicts.length > 0 && (
                      <p className="text-[11px] text-bad">Conflicts: {d.conflicts.join("; ")}</p>
                    )}
                    <SourceChipList ids={d.sources} activeId={activeSourceId} onSelect={onSelectSource} />
                  </div>
                ))}
              </div>
            )}
          </Disclosure>

          {/* Build vs Reuse */}
          <Disclosure title={`Build vs. Reuse Options (${report.build_vs_reuse?.length ?? 0})`}>
            {!report.build_vs_reuse?.length ? (
              <p className="text-xs italic text-muted">No build vs. reuse entries emitted.</p>
            ) : (
              <div className="space-y-2">
                {report.build_vs_reuse.map((b, i) => (
                  <div key={i} className="space-y-1 rounded-lg border border-line bg-canvas p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-bold text-ink">
                        scope: {b.scope} {b.candidate_id ? `· ${b.candidate_id}` : ""}
                      </span>
                      <StatusBadge value={b.recommendation} />
                    </div>
                    <p className="text-muted">
                      <strong className="text-ink">Alternative:</strong> {b.custom_alternative}
                    </p>
                    {b.reuse_changes.length > 0 && (
                      <p className="text-[11px] text-muted">Changes: {b.reuse_changes.join(" ")}</p>
                    )}
                    {b.maintenance_notes.length > 0 && (
                      <p className="text-[11px] text-muted">Maintenance: {b.maintenance_notes.join(" ")}</p>
                    )}
                    <SourceChipList ids={b.sources} activeId={activeSourceId} onSelect={onSelectSource} />
                  </div>
                ))}
              </div>
            )}
          </Disclosure>

          {/* Inspection Coverage & Metrics */}
          <Disclosure title="Inspection Coverage & Run Metrics">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
              <div className="space-y-1.5 rounded-lg border border-line bg-canvas p-3">
                <div className="font-semibold text-ink">Inspected Paths ({report.coverage.inspected_paths?.length ?? 0})</div>
                {report.coverage.inspected_paths?.length ? (
                  <ul className="max-h-40 list-disc overflow-auto pl-4 font-mono text-[11px] text-muted">
                    {report.coverage.inspected_paths.map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted">Source IDs: {report.coverage.inspected.join(", ") || "none"}</p>
                )}
                {report.coverage.search_queries && report.coverage.search_queries.length > 0 && (
                  <p className="pt-1 text-[11px] text-muted">
                    Queries: <code className="text-ink">{report.coverage.search_queries.join(" | ")}</code>
                  </p>
                )}
              </div>

              <div className="space-y-1.5 rounded-lg border border-line bg-canvas p-3">
                <div className="font-semibold text-ink">Run Metrics</div>
                {report.metrics ? (
                  <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px]">
                    <dt className="text-muted">Duration</dt>
                    <dd className="font-mono text-ink">{report.metrics.duration_ms} ms</dd>
                    <dt className="text-muted">GitHub requests</dt>
                    <dd className="font-mono text-ink">{report.metrics.github_requests}</dd>
                    <dt className="text-muted">Files inspected</dt>
                    <dd className="font-mono text-ink">{report.metrics.files_inspected}</dd>
                    <dt className="text-muted">LLM calls</dt>
                    <dd className="font-mono text-ink">{report.metrics.llm_calls}</dd>
                    <dt className="text-muted">Cache hits</dt>
                    <dd className="font-mono text-ink">{report.metrics.cache_hits}</dd>
                    <dt className="text-muted">Local only</dt>
                    <dd className="font-mono text-ink">{String(report.metrics.local_only)}</dd>
                    <dt className="text-muted">AI provider</dt>
                    <dd className="font-mono text-ink">{report.metrics.ai_provider ?? "none"}</dd>
                  </dl>
                ) : (
                  <p className="italic text-muted">No run metrics reported (static fixture).</p>
                )}
              </div>
            </div>
          </Disclosure>
        </div>
      )}
    </section>
  );
}

function Disclosure({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <details className="group rounded-lg border border-line bg-surface-elevated">
      <summary className="flex cursor-pointer list-none items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-ink">
        <span>{title}</span>
        <ChevronDown className="h-4 w-4 text-muted transition-transform group-open:rotate-180" />
      </summary>
      <div className="border-t border-line p-3">{children}</div>
    </details>
  );
}
