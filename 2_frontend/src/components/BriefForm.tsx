import {
  ArrowRight,
  Compass,
  FileUp,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  Upload,
} from "lucide-react";
import { useRef, useState } from "react";
import { FIELD_HELP } from "../data/examples";
import type { ReadinessResponse } from "../types";
import { HelpTip } from "./HelpTip";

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
  parseMessage: string | null;
  clarifyingQuestions: string[];
  parseWarnings: string[];
  onChange: (patch: Partial<BriefFormValues>) => void;
  onParseInput: (content: string, filename?: string) => void;
  onRunScout: () => void;
  onRunJob: () => void;
  onRunDemo: () => void;
  onReset: () => void;
}

export function BriefForm({
  values,
  busy,
  readiness,
  parseMessage,
  clarifyingQuestions,
  parseWarnings,
  onChange,
  onParseInput,
  onRunScout,
  onRunJob,
  onRunDemo,
  onReset,
}: BriefFormProps) {
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [showImport, setShowImport] = useState(false);
  const [importText, setImportText] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [lastFileName, setLastFileName] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const ingestFile = async (file: File) => {
    const text = await file.text();
    setLastFileName(file.name);
    setImportText(text);
    onParseInput(text, file.name);
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    await ingestFile(file);
    e.target.value = "";
  };

  const handleDrop = async (e: React.DragEvent<HTMLElement>) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) await ingestFile(file);
  };

  const advancedCount = [
    values.requiredText.trim(),
    values.preferredText.trim(),
    values.stackText.trim(),
    values.modulesText.trim(),
  ].filter(Boolean).length;

  return (
    <section
      className={`panel panel-glow space-y-5 transition-all ${
        dragActive ? "ring-2 ring-accent/70 border-accent/60" : ""
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragActive(true);
      }}
      onDragLeave={() => setDragActive(false)}
      onDrop={(e) => void handleDrop(e)}
    >
      {/* Drag-and-drop Universal Input bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-line-strong bg-white/[0.025] px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {dragActive ? (
            <FileUp className="h-4 w-4 text-accent" />
          ) : (
            <Upload className="h-3.5 w-3.5 text-accent" />
          )}
          <span className="font-medium text-ink">
            {dragActive ? "Drop to auto-fill brief & flow" : "Drop a spec or diagram"}
          </span>
          <span className="text-[11px] text-muted">
            .md · .mmd · .json · .txt · GitHub URL
          </span>
          {lastFileName && (
            <span className="rounded-full border border-ok/30 bg-ok/10 px-2 py-0.5 font-mono text-[10px] text-ok">
              {lastFileName}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept=".md,.markdown,.json,.txt,.mmd,.mermaid"
            className="hidden"
            onChange={(e) => void handleFileChange(e)}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => fileInputRef.current?.click()}
            className="btn btn-ghost px-2.5 py-1 text-xs"
          >
            Upload file
          </button>
          <button
            type="button"
            onClick={() => setShowImport((v) => !v)}
            className="px-2 py-1 text-xs font-medium text-accent transition-opacity hover:opacity-80 cursor-pointer"
          >
            {showImport ? "Hide paste" : "Paste spec"}
          </button>
        </div>
      </div>

      {showImport && (
        <div className="space-y-2">
          <textarea
            rows={4}
            value={importText}
            onChange={(e) => setImportText(e.target.value)}
            placeholder="Paste a Markdown spec with ```mermaid diagram, React Flow JSON {nodes, edges}, package.json, or a GitHub URL..."
            className="input-control font-mono text-xs"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] text-warn">
              {importText.trim()
                ? "Unapplied text in paste box — click Auto-fill before running Deep Search."
                : "Paste a Markdown spec, Mermaid diagram, JSON graph, or GitHub URL."}
            </span>
            <button
              type="button"
              className="btn btn-ghost px-3 py-1.5 text-xs border-warn/50 text-warn hover:border-warn hover:bg-warn/10"
              disabled={busy || !importText.trim()}
              onClick={() => {
                setLastFileName(null);
                onParseInput(importText);
                setShowImport(false);
              }}
            >
              Auto-fill Brief &amp; Flow
            </button>
          </div>
        </div>
      )}

      {(parseMessage || parseWarnings.length > 0 || clarifyingQuestions.length > 0) && (
        <div className="space-y-1.5">
          {parseMessage && (
            <p className="rounded-lg border border-ok/25 bg-ok/10 px-3 py-1.5 text-[11px] text-ok">
              {parseMessage}
            </p>
          )}
          {parseWarnings.length > 0 && (
            <ul className="list-disc rounded-lg border border-warn/25 bg-warn/10 py-1.5 pl-6 pr-3 text-[11px] text-warn">
              {parseWarnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}
          {clarifyingQuestions.length > 0 && (
            <div className="rounded-lg border border-warn/30 bg-warn/10 px-3 py-1.5 text-[11px] text-[#fde68a]">
              <strong>Tip:</strong> {clarifyingQuestions.join(" ")}
            </div>
          )}
        </div>
      )}

      {/* Main Query + Repositories */}
      <div className="space-y-4">
        <div>
          <label htmlFor="input-query" className="mb-1.5 flex items-center text-xs font-medium text-muted">
            What do you want to build or verify?
            <HelpTip label="Query" text={FIELD_HELP.query} />
          </label>
          <textarea
            id="input-query"
            rows={3}
            className="input-control text-[15px] leading-relaxed"
            placeholder="Describe the feature, constraints, or architecture you need — e.g., async Python HTTP client with timeouts and minimal deps..."
            value={values.query}
            onChange={(e) => onChange({ query: e.target.value })}
          />
        </div>

        <div>
          <label htmlFor="input-repos" className="mb-1.5 flex items-center text-xs font-medium text-muted">
            Target GitHub repositories
            <span className="ml-1.5 font-normal text-muted/70">· optional, one per line (leave blank to discover)</span>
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
      </div>

      {/* Bottom control & single primary CTA bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-ink/90">
            <input
              type="checkbox"
              checked={values.localOnly}
              onChange={(e) => onChange({ localOnly: e.target.checked })}
              className="h-4 w-4 rounded border-line-strong bg-black/50 accent-accent"
            />
            <span>Local only</span>
            <HelpTip label="Local analysis only" text={FIELD_HELP.localOnly} />
          </label>

          {values.localOnly && readiness?.llm_available && (
            <span className="rounded-full border border-warn/30 bg-warn/10 px-2.5 py-0.5 text-[11px] text-warn">
              AI ({readiness.llm_provider}) paused — uncheck for full verdicts
            </span>
          )}
          {!values.localOnly && readiness?.llm_available && (
            <span className="rounded-full border border-ok/30 bg-ok/10 px-2.5 py-0.5 text-[11px] text-ok">
              AI active · {readiness.llm_provider}
            </span>
          )}

          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white/[0.03] px-3 py-1 text-xs font-medium text-muted transition-colors hover:border-line-strong hover:text-ink cursor-pointer"
          >
            <SlidersHorizontal className="h-3 w-3" />
            {showAdvanced ? "Hide filters" : "Filters"}
            {!showAdvanced && advancedCount > 0 && (
              <span className="rounded-full bg-accent/20 px-1.5 py-0.5 font-mono text-[10px] text-accent">
                {advancedCount}
              </span>
            )}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="btn btn-ghost px-2.5 py-1.5 text-xs text-muted hover:text-ink"
            disabled={busy}
            onClick={() => {
              setLastFileName(null);
              onReset();
            }}
            title="Reset brief"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            Reset
          </button>
          <button
            type="button"
            className="btn btn-ghost px-3 py-1.5 text-xs border-warn/35 text-warn hover:border-warn/60 hover:bg-warn/10"
            disabled={busy}
            onClick={onRunDemo}
            title="Runs the offline citation case study showcasing contradictions, hidden gems, Swap Impact, adapter, and export"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Try Demo
          </button>
          <button
            type="button"
            className="btn btn-ghost px-3 py-1.5 text-xs border-accent/30 text-accent hover:border-accent/60 hover:bg-accent/10"
            disabled={busy}
            onClick={onRunScout}
            title="Fast Stage-1 GitHub lead discovery"
          >
            <Compass className="h-3.5 w-3.5" />
            Fast Scout
          </button>
          <button
            type="button"
            className="btn btn-primary px-4 py-2 text-xs"
            disabled={busy}
            onClick={onRunJob}
          >
            Deep Search
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Collapsible Advanced Filters */}
      {showAdvanced && (
        <div className="grid grid-cols-1 gap-3 border-t border-line pt-4 md:grid-cols-2">
          <div>
            <label htmlFor="input-required" className="mb-1 flex items-center text-xs font-medium text-muted">
              Required behaviors (one per line)
              <HelpTip label="Required behaviors" text={FIELD_HELP.required} />
            </label>
            <textarea
              id="input-required"
              rows={3}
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
              rows={3}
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
              className="input-control text-xs"
              value={values.maxRepos}
              onChange={(e) => onChange({ maxRepos: Number(e.target.value) })}
            />
          </div>

          <div>
            <label htmlFor="input-flow" className="mb-1 flex items-center text-xs font-medium text-muted">
              Data flow summary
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
        </div>
      )}
    </section>
  );
}
