import { AlertTriangle, CheckCircle2, Download, FileCode2, ShieldAlert, Sparkles } from "lucide-react";
import { downloadTextFile, exportReportMarkdown } from "../exportReport";
import type { DerivedPlan, EvidenceReport } from "../types";
import { StatusBadge } from "./StatusBadge";

interface DecisionSummaryCardProps {
  query: string;
  report: EvidenceReport;
  plan: DerivedPlan;
}

export function DecisionSummaryCard({ query, report, plan }: DecisionSummaryCardProps) {
  const missingCount = plan.coverage.filter((c) => c.status === "missing").length;
  const unknownCount = plan.coverage.filter((c) => c.status === "unknown").length;
  const partialCount = plan.coverage.filter((c) => c.status === "partial").length;
  const fullCount = plan.coverage.filter((c) => c.status === "full").length;

  const contradictions = report.discoveries.filter((d) => d.kind === "contradiction").length;
  const hiddenGems = report.discoveries.filter((d) => d.kind === "hidden").length;

  const chosenEntries = Object.entries(plan.chosenByRole).filter(([, ids]) => ids.length > 0);
  const hasAnyConflict = Object.values(plan.rankingByRole).some((rows) =>
    rows.some((r) => r.status === "conflict")
  );
  const hasAdapter = report.interfaces.some((i) => i.state === "adapter");

  let verdict: { status: string; headline: string };
  if (chosenEntries.length === 0) {
    verdict = hasAnyConflict
      ? { status: "conflict", headline: "No eligible candidate — all inspected options hit constraints" }
      : { status: "needs_evidence", headline: "Needs more evidence before recommending reuse" };
  } else if (hasAdapter || partialCount > 0) {
    verdict = {
      status: "adapter",
      headline: `Compose ${chosenEntries.map(([, ids]) => ids[0]).join(" + ")} with a small adapter`,
    };
  } else if (missingCount > 0 || unknownCount > 0) {
    verdict = {
      status: "partial",
      headline: `Partial match: reuse ${chosenEntries.map(([, ids]) => ids[0]).join(" + ")} and fill gaps`,
    };
  } else {
    verdict = {
      status: "eligible",
      headline: `Ready to reuse: ${chosenEntries.map(([, ids]) => ids[0]).join(" + ")}`,
    };
  }

  const licenseRisks = (report.dependency_risks ?? []).filter((d) =>
    d.license_evidence.toLowerCase().includes("unknown")
  ).length;

  return (
    <section className="panel panel-glow space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[11px] font-bold uppercase tracking-wider text-accent">
              10-Second Decision Summary
            </span>
            <StatusBadge value={verdict.status} label={verdict.headline} />
          </div>
          <p className="text-xs text-muted">
            Trust tags: <strong className="text-ok">Observed</strong> (code/manifest) ·{" "}
            <strong className="text-accent">Inferred</strong> (AI on cited lines) ·{" "}
            <strong className="text-unknown">Unknown</strong> (unverified) ·{" "}
            <strong className="text-warn">Proposed</strong> (no files edited)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="btn btn-ghost px-2.5 py-1.5 text-xs"
            onClick={() =>
              downloadTextFile(
                "evaloryx-report.md",
                exportReportMarkdown(query, report, plan),
                "text/markdown;charset=utf-8"
              )
            }
          >
            <Download className="h-3.5 w-3.5" />
            Export .md
          </button>
          <button
            type="button"
            className="btn btn-ghost px-2.5 py-1.5 text-xs"
            onClick={() =>
              downloadTextFile(
                "evaloryx-report.json",
                JSON.stringify({ query, report, plan }, null, 2),
                "application/json;charset=utf-8"
              )
            }
          >
            <FileCode2 className="h-3.5 w-3.5" />
            Export .json
          </button>
        </div>
      </div>

      {report.ai_synthesis && (
        <div className="rounded-xl border border-accent/25 bg-accent/[0.06] px-4 py-3 text-xs leading-relaxed text-ink/95">
          <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-accent">
            <Sparkles className="h-3 w-3" />
            AI Comparison Memo · grounded in cited findings
          </div>
          <p>{report.ai_synthesis}</p>
        </div>
      )}

      {/* 4 quick metric tiles */}
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <div className="rounded-lg border border-line bg-canvas/75 p-3 text-xs">
          <div className="flex items-center gap-1.5 text-muted">
            <CheckCircle2 className="h-3.5 w-3.5 text-ok" />
            Coverage
          </div>
          <div className="mt-1 font-mono text-sm font-bold text-ink">
            {fullCount} full · {partialCount} partial
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            {missingCount} missing · {unknownCount} unknown
          </div>
        </div>

        <div className="rounded-lg border border-line bg-canvas/75 p-3 text-xs">
          <div className="flex items-center gap-1.5 text-muted">
            <ShieldAlert className="h-3.5 w-3.5 text-bad" />
            Claim Audit
          </div>
          <div className="mt-1 font-mono text-sm font-bold text-ink">
            {contradictions} contradicted
          </div>
          <div className="mt-0.5 flex items-center gap-1 text-[11px] text-warn">
            <Sparkles className="h-3 w-3" />
            {hiddenGems} hidden gem{hiddenGems === 1 ? "" : "s"}
          </div>
        </div>

        <div className="rounded-lg border border-line bg-canvas/75 p-3 text-xs">
          <div className="flex items-center gap-1.5 text-muted">
            <AlertTriangle className="h-3.5 w-3.5 text-warn" />
            Risks to Review
          </div>
          <div className="mt-1 font-mono text-sm font-bold text-ink">
            {licenseRisks > 0 ? `${licenseRisks} license unknown` : "Review licenses"}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            {report.limitations.length} limitation{report.limitations.length === 1 ? "" : "s"} logged
          </div>
        </div>

        <div className="rounded-lg border border-line bg-canvas/75 p-3 text-xs">
          <div className="text-muted">Next Steps ({plan.steps.length})</div>
          <ol className="mt-1 space-y-0.5 text-[11px] text-ink/90">
            {plan.steps.slice(0, 3).map((s) => (
              <li key={s.order} className="truncate font-mono">
                {s.order}. [{s.action}] {s.target}
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
