import { BookOpen, FileJson, FlaskConical, Play, RotateCcw, Server, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { FIELD_HELP, SEARCH_EXAMPLES } from "../data/examples";
import type { ReadinessResponse } from "../types";
import { HelpTip } from "./HelpTip";
import { StatusBadge } from "./StatusBadge";

export interface BriefFormValues {
  apiBase: string;
  repositoriesText: string;
  maxRepos: number;
  localOnly: boolean;
  query: string;
  requiredText: string;
  preferredText: string;
  stackText: string;
  modulesText: string;
  dataFlow: string;
}

interface BriefFormProps {
  values: BriefFormValues;
  busy: boolean;
  readiness: ReadinessResponse | null;
  backendError: string | null;
  onChange: (patch: Partial<BriefFormValues>) => void;
  onCheckBackend: () => void;
  onRunJob: () => void;
  onRunCitationDemo: () => void;
  onLoadBlueprintJson: () => void;
  onApplyExample: (exampleId: string) => void;
  onReset: () => void;
}

export function BriefForm({
  values,
  busy,
  readiness,
  backendError,
  onChange,
  onCheckBackend,
  onRunJob,
  onRunCitationDemo,
  onLoadBlueprintJson,
  onApplyExample,
  onReset,
}: BriefFormProps) {
  const [selectedExample, setSelectedExample] = useState(SEARCH_EXAMPLES[0].id);
  const [showAdvanced, setShowAdvanced] = useState(false);

  const advancedCount = [
    values.requiredText.trim(),
    values.preferredText.trim(),
    values.stackText.trim(),
    values.modulesText.trim(),
  ].filter(Boolean).length;

  return (
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center text-base font-bold text-ink">
            1. Project Brief
            <code className="ml-2 rounded bg-surface-elevated px-1.5 py-0.5 text-[11px] font-medium text-muted">
              POST /jobs
            </code>
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            Read-only GitHub API discovery &amp; static inspection. No cloning, installing, or executing candidate code.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="btn btn-ghost text-xs"
            disabled={busy}
            onClick={onRunCitationDemo}
            title="Runs POST /demo/citation-case-study on the controlled fictional A–E fixtures"
          >
            <FlaskConical className="h-3.5 w-3.5" />
            Load citation fixture
          </button>
          <button
            type="button"
            className="btn btn-ghost text-xs"
            disabled={busy}
            onClick={onLoadBlueprintJson}
            title="Loads GET /examples/source-citations static blueprint JSON"
          >
            <FileJson className="h-3.5 w-3.5" />
            Blueprint JSON
          </button>
          <button type="button" className="btn btn-ghost text-xs" disabled={busy} onClick={onReset}>
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Brief
          </button>
          <button type="button" className="btn btn-primary text-xs" disabled={busy} onClick={onRunJob}>
            <Play className="h-3.5 w-3.5 fill-current" />
            Run Deep Search
          </button>
        </div>
      </div>

      {/* Backend connection bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-canvas/80 px-3 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <Server className="h-3.5 w-3.5 text-muted" />
          {readiness ? (
            <>
              <StatusBadge value="connected" label="Backend connected" />
              <span className="text-muted">
                GitHub token:{" "}
                <strong className={readiness.github_token_configured ? "text-ok" : "text-warn"}>
                  {readiness.github_token_configured ? "configured" : "missing (limited discovery)"}
                </strong>
              </span>
              <span className="text-line-strong">·</span>
              <span className="text-muted">
                AI:{" "}
                <strong className={readiness.llm_available ? "text-ok" : "text-ink"}>
                  {readiness.llm_available ? readiness.llm_provider : "deterministic only"}
                </strong>
              </span>
              <span className="text-line-strong">·</span>
              <span className="text-muted">
                Parsers:{" "}
                <code className="text-ink">
                  .py{readiness.treesitter_extensions.length ? `, ${readiness.treesitter_extensions.join(", ")}` : ""}
                </code>
              </span>
            </>
          ) : (
            <>
              <StatusBadge value={backendError ? "failed" : "unknown"} label={backendError ? "Offline" : "Checking…"} />
              <span className="text-muted">
                {backendError
                  ? `${backendError} — start 1_backend with .\\run_backend.ps1`
                  : "Probing GET /ready…"}
              </span>
            </>
          )}
        </div>
        <button type="button" onClick={onCheckBackend} className="text-xs font-semibold text-accent hover:underline">
          Recheck
        </button>
      </div>

      {/* Preset bar */}
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface-elevated/60 px-3 py-2">
        <BookOpen className="h-3.5 w-3.5 text-accent" />
        <label htmlFor="preset-select" className="text-xs font-medium text-ink">
          Start with an example
        </label>
        <select
          id="preset-select"
          value={selectedExample}
          onChange={(e) => setSelectedExample(e.target.value)}
          className="rounded-md border border-line bg-canvas px-2.5 py-1 text-xs text-ink focus:border-accent focus:outline-none"
        >
          {SEARCH_EXAMPLES.map((ex) => (
            <option key={ex.id} value={ex.id}>
              {ex.title}
            </option>
          ))}
        </select>
        <button
          type="button"
          disabled={busy}
          onClick={() => onApplyExample(selectedExample)}
          className="rounded-md border border-line-strong bg-canvas px-2.5 py-1 text-xs font-semibold text-ink hover:border-accent hover:text-accent disabled:opacity-50"
        >
          Use example
        </button>
        <span className="text-[11px] text-muted">Replaces brief &amp; slots without starting a search.</span>
      </div>

      {/* Form grid — Simple mode by default; Advanced fields behind one toggle */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="md:col-span-2">
          <label htmlFor="input-repos" className="mb-1 flex items-center text-xs font-medium text-muted">
            GitHub repositories (one per line; leave blank for discovery)
            <HelpTip label="GitHub repositories" text={FIELD_HELP.repositories} />
          </label>
          <textarea
            id="input-repos"
            rows={2}
            placeholder={"encode/httpx\npsf/requests"}
            className="input-control font-mono text-xs"
            value={values.repositoriesText}
            onChange={(e) => onChange({ repositoriesText: e.target.value })}
          />
        </div>

        <div className="md:col-span-2">
          <label htmlFor="input-query" className="mb-1 flex items-center text-xs font-medium text-muted">
            Query (what feature are you looking for or checking?)
            <HelpTip label="Query" text={FIELD_HELP.query} />
          </label>
          <textarea
            id="input-query"
            rows={2}
            className="input-control"
            placeholder="Describe the feature or project need..."
            value={values.query}
            onChange={(e) => onChange({ query: e.target.value })}
          />
        </div>

        <div className="md:col-span-2 flex flex-wrap items-center justify-between gap-2 pt-0.5">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-ink">
            <input
              type="checkbox"
              checked={values.localOnly}
              onChange={(e) => onChange({ localOnly: e.target.checked })}
              className="h-4 w-4 rounded border-line bg-canvas accent-accent"
            />
            <span>Local analysis only — keep source out of remote AI APIs</span>
            <HelpTip label="Local analysis only" text={FIELD_HELP.localOnly} />
          </label>

          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface-elevated px-2.5 py-1.5 text-xs font-semibold text-ink transition-colors hover:border-accent hover:text-accent"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {showAdvanced ? "Hide advanced options" : "Advanced options"}
            {!showAdvanced && advancedCount > 0 && (
              <span className="rounded-full bg-accent/15 px-1.5 py-0.5 font-mono text-[10px] text-accent">
                {advancedCount} set
              </span>
            )}
          </button>
        </div>

        {showAdvanced && (
          <>
            <div>
              <label htmlFor="input-api" className="mb-1 flex items-center text-xs font-medium text-muted">
                Main backend URL
                <HelpTip label="Main backend URL" text={FIELD_HELP.apiBase} />
              </label>
              <input
                id="input-api"
                type="url"
                className="input-control font-mono text-xs"
                value={values.apiBase}
                onChange={(e) => onChange({ apiBase: e.target.value })}
                onBlur={onCheckBackend}
              />
            </div>

            <div>
              <label htmlFor="input-max-repos" className="mb-1 flex items-center text-xs font-medium text-muted">
                Maximum repositories (1–5)
                <HelpTip label="Maximum repositories" text={FIELD_HELP.maxRepos} />
              </label>
              <input
                id="input-max-repos"
                type="number"
                min={1}
                max={5}
                className="input-control"
                value={values.maxRepos}
                onChange={(e) => onChange({ maxRepos: Number(e.target.value) })}
              />
            </div>

            <div>
              <label htmlFor="input-required" className="mb-1 flex items-center text-xs font-medium text-muted">
                Required behaviors (one per line)
                <HelpTip label="Required behaviors" text={FIELD_HELP.required} />
              </label>
              <textarea
                id="input-required"
                rows={4}
                className="input-control text-xs"
                placeholder={"Support asynchronous HTTP requests.\nAllow a request timeout to be configured."}
                value={values.requiredText}
                onChange={(e) => onChange({ requiredText: e.target.value })}
              />
            </div>

            <div>
              <label htmlFor="input-preferred" className="mb-1 flex items-center text-xs font-medium text-muted">
                Preferred qualities (one per line)
                <HelpTip label="Preferred qualities" text={FIELD_HELP.preferred} />
              </label>
              <textarea
                id="input-preferred"
                rows={4}
                className="input-control text-xs"
                placeholder={"Prefer fewer required dependencies.\nPrefer a small integration surface."}
                value={values.preferredText}
                onChange={(e) => onChange({ preferredText: e.target.value })}
              />
            </div>

            <div>
              <label htmlFor="input-stack" className="mb-1 flex items-center text-xs font-medium text-muted">
                Stack (comma-separated)
                <HelpTip label="Stack" text={FIELD_HELP.stack} />
              </label>
              <input
                id="input-stack"
                type="text"
                className="input-control text-xs"
                placeholder="Python, FastAPI, React, TypeScript"
                value={values.stackText}
                onChange={(e) => onChange({ stackText: e.target.value })}
              />
            </div>

            <div>
              <label htmlFor="input-modules" className="mb-1 flex items-center text-xs font-medium text-muted">
                Target modules (comma-separated)
                <HelpTip label="Target modules" text={FIELD_HELP.modules} />
              </label>
              <input
                id="input-modules"
                type="text"
                className="input-control font-mono text-xs"
                placeholder="1_backend/, 2_frontend/"
                value={values.modulesText}
                onChange={(e) => onChange({ modulesText: e.target.value })}
              />
            </div>

            <div className="md:col-span-2">
              <label htmlFor="input-flow" className="mb-1 flex items-center text-xs font-medium text-muted">
                Auto-serialized{" "}
                <code className="mx-1 rounded bg-surface-elevated px-1 py-0.5 text-[11px] text-ink">
                  project.data_flow
                </code>
                <HelpTip label="Data flow" text={FIELD_HELP.dataFlow} />
              </label>
              <input
                id="input-flow"
                type="text"
                className="input-control font-mono text-xs"
                value={values.dataFlow}
                onChange={(e) => onChange({ dataFlow: e.target.value })}
              />
            </div>
          </>
        )}
      </div>
    </section>
  );
}
