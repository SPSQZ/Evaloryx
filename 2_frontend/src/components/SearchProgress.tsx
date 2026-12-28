import type { JobEvent, JobLifecycle, JobStage } from "../types";
import { StatusBadge } from "./StatusBadge";

const STAGES: JobStage[] = ["discover", "inspect", "analyze", "report"];

interface SearchProgressProps {
  jobId: string | null;
  status: JobLifecycle;
  currentStage: JobStage | null;
  events: JobEvent[];
  metaMessage: string;
}

export function SearchProgress({
  jobId,
  status,
  currentStage,
  events,
  metaMessage,
}: SearchProgressProps) {
  const visitedStages = new Set(events.map((e) => e.stage));

  return (
    <section className="panel space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-bold text-ink">
          3. Adaptive Search Progress
          <code className="rounded bg-surface-elevated px-1.5 py-0.5 text-[11px] font-medium text-muted">
            GET /jobs/&#123;id&#125;/events
          </code>
        </h2>
        <StatusBadge value={status} />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {STAGES.map((stage) => {
          const isCurrent = currentStage === stage && status !== "complete";
          const isDone =
            (status === "complete" && (visitedStages.has(stage) || stage === "report")) ||
            (!isCurrent && visitedStages.has(stage));
          return (
            <span
              key={stage}
              className={`rounded-full border px-3 py-1 text-[11px] font-bold uppercase tracking-wider transition-colors ${
                isCurrent
                  ? "border-accent bg-accent/15 text-accent"
                  : isDone
                    ? "border-ok/40 bg-ok/10 text-ok"
                    : "border-line bg-canvas text-muted"
              }`}
            >
              {stage}
            </span>
          );
        })}
      </div>

      <p className="text-xs text-muted">
        {jobId ? (
          <>
            Job <code className="text-ink">{jobId}</code> ·{" "}
          </>
        ) : null}
        {metaMessage}
      </p>

      {events.length > 0 && (
        <ul className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
          {events.map((evt, i) => (
            <li
              key={evt.id ?? i}
              className="flex flex-wrap items-baseline gap-2 rounded-lg border border-line bg-canvas px-3 py-2 text-xs"
            >
              <StatusBadge value={String(evt.stage)} />
              {evt.scope && (
                <span className="rounded border border-ok/30 bg-ok/10 px-1.5 py-0.5 font-mono text-[10px] text-ok">
                  {evt.scope}
                </span>
              )}
              <span className="text-ink/90 break-words">{evt.message}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
