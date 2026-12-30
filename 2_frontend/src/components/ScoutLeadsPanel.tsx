import { ExternalLink, Play, Star, X } from "lucide-react";
import type { ScoutResponse } from "../types";
import { StatusBadge } from "./StatusBadge";

interface ScoutLeadsPanelProps {
  scout: ScoutResponse;
  selectedRepos: Set<string>;
  busy: boolean;
  onToggleRepo: (repo: string) => void;
  onRejectRepo: (repo: string) => void;
  onVerifySelected: () => void;
  onDismiss: () => void;
}

export function ScoutLeadsPanel({
  scout,
  selectedRepos,
  busy,
  onToggleRepo,
  onRejectRepo,
  onVerifySelected,
  onDismiss,
}: ScoutLeadsPanelProps) {
  const count = selectedRepos.size;

  return (
    <section className="panel space-y-3 border-warn/35">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex flex-wrap items-center gap-2 text-base font-bold text-ink">
            Fast Scout Shortlist
            <StatusBadge value="unverified" label="Unverified leads" />
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            Found in {scout.duration_ms} ms ({scout.github_requests} GitHub requests). Prune noisy leads, then click{" "}
            <strong>Verify Selected</strong> to run read-only Deep Verify on only the repos you want.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button type="button" className="btn btn-ghost text-xs" onClick={onDismiss}>
            Close
          </button>
          <button
            type="button"
            disabled={busy || count === 0}
            onClick={onVerifySelected}
            className="btn btn-primary text-xs"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            Verify Selected ({count})
          </button>
        </div>
      </div>

      {scout.clarifying_questions.length > 0 && (
        <div className="rounded-lg border border-warn/35 bg-warn/10 px-3 py-2 text-xs text-[#f8d899]">
          <strong>Clarifying question:</strong>{" "}
          {scout.clarifying_questions.join(" ")}
        </div>
      )}

      {scout.leads.length === 0 ? (
        <p className="rounded-lg border border-line bg-canvas p-3 text-xs text-muted">
          No candidate leads matched those queries. Adjust your query, add a stack language, or paste a GitHub URL directly.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
          {scout.leads.map((lead) => {
            const checked = selectedRepos.has(lead.repository);
            return (
              <div
                key={lead.repository}
                className={`flex flex-col justify-between gap-2 rounded-lg border p-3 text-xs transition-colors ${
                  checked
                    ? "border-accent/60 bg-accent/[0.07]"
                    : "border-line bg-surface-elevated"
                }`}
              >
                <div className="space-y-1">
                  <div className="flex items-start justify-between gap-2">
                    <label className="flex cursor-pointer items-center gap-2 font-semibold text-ink">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => onToggleRepo(lead.repository)}
                        className="h-4 w-4 rounded border-line bg-canvas accent-accent"
                      />
                      <span className="break-all">{lead.repository}</span>
                    </label>
                    <div className="flex items-center gap-1.5">
                      <a
                        href={lead.url}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`Open ${lead.repository} on GitHub`}
                        className="text-muted hover:text-accent"
                      >
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                      <button
                        type="button"
                        onClick={() => onRejectRepo(lead.repository)}
                        title="Reject lead"
                        aria-label={`Reject ${lead.repository}`}
                        className="rounded p-0.5 text-muted hover:bg-bad/15 hover:text-bad"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  {lead.description && (
                    <p className="text-[11px] text-ink/85">{lead.description}</p>
                  )}
                  <p className="text-[11px] text-muted">
                    <strong className="text-ink/80">Why matched:</strong> {lead.match_reason}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[10px]">
                  <span className="rounded border border-accent/30 bg-accent/10 px-1.5 py-0.5 font-mono text-accent">
                    scope: {lead.role_scope}
                  </span>
                  {lead.language && (
                    <span className="rounded bg-canvas px-1.5 py-0.5 text-ink/85">
                      {lead.language}
                    </span>
                  )}
                  {lead.stars > 0 && (
                    <span className="inline-flex items-center gap-0.5 rounded bg-canvas px-1.5 py-0.5 text-muted">
                      <Star className="h-2.5 w-2.5" />
                      {lead.stars.toLocaleString()}
                    </span>
                  )}
                  {lead.license && (
                    <span className="rounded bg-canvas px-1.5 py-0.5 text-muted">
                      {lead.license}
                    </span>
                  )}
                  <span className="rounded bg-canvas px-1.5 py-0.5 text-muted">
                    {lead.source === "github_code_search" ? "code hit" : "repo search"}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {(scout.queries_run.length > 0 || scout.limitations.length > 0) && (
        <details className="rounded-lg border border-line bg-canvas/80 px-3 py-2 text-[11px] text-muted">
          <summary className="cursor-pointer font-semibold text-ink/90">
            Queries run ({scout.queries_run.length}) &amp; notes ({scout.limitations.length})
          </summary>
          <div className="mt-2 space-y-1.5">
            {scout.queries_run.map((q, idx) => (
              <div key={idx}>
                <code className="text-accent">{q.query}</code>{" "}
                <span className="text-muted">({q.scope} · {q.kind}) — {q.rationale}</span>
              </div>
            ))}
            {scout.limitations.map((lim, idx) => (
              <div key={`lim-${idx}`} className="text-warn">
                • {lim}
              </div>
            ))}
          </div>
        </details>
      )}
    </section>
  );
}
