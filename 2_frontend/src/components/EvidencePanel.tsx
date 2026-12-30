import { ExternalLink } from "lucide-react";
import { useMemo } from "react";
import { indexCandidates, indexSources, isSafeHttpUrl } from "../planner";
import type { EvidenceReport } from "../types";
import { SourceChipList } from "./SourceChip";
import { StatusBadge } from "./StatusBadge";

interface EvidencePanelProps {
  report: EvidenceReport;
  activeSourceId: string | null;
  onSelectSource: (id: string) => void;
}

export function EvidencePanel({
  report,
  activeSourceId,
  onSelectSource,
}: EvidencePanelProps) {
  const sourcesById = useMemo(() => indexSources(report), [report]);
  const candidatesById = useMemo(() => indexCandidates(report), [report]);
  const activeSource = activeSourceId ? sourcesById.get(activeSourceId) ?? null : null;
  const activeCandidate = activeSource ? candidatesById.get(activeSource.candidate_id) ?? null : null;
  const safePermalink = activeSource && isSafeHttpUrl(activeSource.permalink) ? activeSource.permalink : null;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {/* Discoveries & Contradictions */}
      <section className="panel space-y-3">
        <h2 className="text-base font-bold text-ink">6. Discoveries &amp; Contradictions</h2>
        {report.discoveries.length === 0 ? (
          <p className="text-xs italic text-muted">
            No undocumented capabilities or README contradictions were recorded in the inspected files.
          </p>
        ) : (
          <div className="space-y-2.5">
            {report.discoveries.map((disc, idx) => (
              <div
                key={`${disc.candidate_id}-${disc.kind}-${idx}`}
                className="space-y-1.5 rounded-lg border border-line bg-surface-elevated p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <StatusBadge value={disc.kind} />
                    {disc.visibility && disc.visibility !== "unknown" && (
                      <span className="rounded bg-canvas px-1.5 py-0.5 text-[10px] text-muted">
                        {disc.visibility}
                      </span>
                    )}
                  </div>
                  <span className="text-muted">
                    Candidate <strong className="text-ink">{disc.candidate_id}</strong>
                  </span>
                </div>

                {disc.symbol && (
                  <p className="font-mono text-[11px] text-accent">symbol: {disc.symbol}</p>
                )}
                <p className="text-ink/90">{disc.reason}</p>

                {disc.call_path && disc.call_path.length > 0 && (
                  <p className="font-mono text-[10px] text-muted break-words">
                    Call path: {disc.call_path.join(" → ")}
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  <span className="text-[11px] text-muted">Evidence:</span>
                  <SourceChipList
                    ids={disc.sources}
                    activeId={activeSourceId}
                    onSelect={onSelectSource}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
        {report.sources.length > 0 && (
          <div className="space-y-1.5 border-t border-line pt-2.5">
            <span className="text-[11px] font-medium text-muted">
              All Cited Sources ({report.sources.length})
            </span>
            <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto pr-1">
              <SourceChipList
                ids={report.sources.map((s) => s.id)}
                activeId={activeSourceId}
                onSelect={onSelectSource}
              />
            </div>
          </div>
        )}
      </section>

      {/* Source Excerpt Viewer */}
      <section className="panel space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-base font-bold text-ink">Source Excerpt Viewer</h2>
          <span className="text-[11px] text-muted">
            {activeSource ? `${activeSource.id} · 1-based inclusive lines` : "Click any source ID badge"}
          </span>
        </div>

        {!activeSource ? (
          <div className="flex min-h-[180px] items-center justify-center rounded-lg border border-dashed border-line bg-black/35 p-4 text-center text-xs text-muted">
            Select a source badge
            {report.sources.length > 0 && (
              <>
                {" "}(e.g.,{" "}
                {report.sources.slice(0, 3).map((s, i) => (
                  <span key={s.id}>
                    {i > 0 && ", "}
                    <code className="text-accent">{s.id}</code>
                  </span>
                ))}
                )
              </>
            )}{" "}
            to inspect the exact pinned lines.
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="rounded-lg border border-line bg-surface-elevated px-3 py-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-ink">
                  {activeCandidate?.repository ?? activeSource.candidate_id}
                  <code className="ml-1.5 text-muted">
                    @{activeCandidate?.commit.slice(0, 12) ?? "unknown"}
                  </code>
                </span>
                {activeSource.kind && (
                  <span className="rounded border border-line bg-canvas px-1.5 py-0.5 text-[10px] font-semibold uppercase text-muted">
                    {activeSource.kind}
                  </span>
                )}
              </div>
              <div className="mt-0.5 font-mono text-[11px] text-accent break-all">
                {activeSource.path}
                {activeSource.symbol ? ` :: ${activeSource.symbol}` : ""} (L{activeSource.start_line}–L
                {activeSource.end_line})
              </div>
            </div>

            <div className="max-h-[340px] overflow-auto rounded-lg border border-line bg-canvas p-3">
              <pre className="text-xs leading-relaxed text-ink">
                {activeSource.lines.map((line, idx) => (
                  <div key={idx} className="flex">
                    <span className="mr-3 inline-block w-9 shrink-0 select-none text-right text-muted/70">
                      {activeSource.start_line + idx}
                    </span>
                    <span className="whitespace-pre">{line || " "}</span>
                  </div>
                ))}
              </pre>
            </div>

            {safePermalink ? (
              <a
                href={safePermalink}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent hover:underline"
              >
                Open commit-pinned GitHub link
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            ) : (
              <p className="text-[11px] italic text-muted">
                No validated external GitHub permalink available (illustrative or unverified revision). Showing the
                inspected excerpt locally.
              </p>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
