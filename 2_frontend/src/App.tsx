import {
  AlertTriangle,
  ArrowLeft,
  Check,
  Database,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  DEFAULT_API_BASE,
  buildEventsUrl,
  checkReady,
  createJob,
  getJobReport,
  getJobStatus,
  parseInput,
  runCitationCaseStudy,
  runScout,
} from "./api";
import { BackendDetails } from "./components/BackendDetails";
import { BriefForm, type BriefFormValues } from "./components/BriefForm";
import { DecisionSummaryCard } from "./components/DecisionSummaryCard";
import { EvidencePanel } from "./components/EvidencePanel";
import { IndexSearchPanel } from "./components/IndexSearchPanel";
import { IntegrationPanel } from "./components/IntegrationPanel";
import { PlanView } from "./components/PlanView";
import { PriorityControls } from "./components/PriorityControls";
import { RankingView } from "./components/RankingView";
import { ScoutLeadsPanel } from "./components/ScoutLeadsPanel";
import { SearchProgress } from "./components/SearchProgress";
import { StatusBadge } from "./components/StatusBadge";
import { SwapImpactPanel } from "./components/SwapImpactPanel";
import { UnifiedFlow } from "./components/UnifiedFlow";
import { SEARCH_EXAMPLES, createDefaultSlot } from "./data/examples";
import {
  computeSwapImpacts,
  derivePlan,
  extractTargetModules,
  mergeReportSlots,
  serializeFlowSummary,
} from "./planner";
import type {
  EvidenceReport,
  FlowSlot,
  JobEvent,
  JobLifecycle,
  JobRequest,
  JobStage,
  ReadinessResponse,
  ScoutResponse,
} from "./types";

function buildInitialBrief(apiBase = DEFAULT_API_BASE, localOnly = false): BriefFormValues {
  const ex = SEARCH_EXAMPLES[0];
  return {
    apiBase,
    repositoriesText: ex.repositories.join("\n"),
    maxRepos: 2,
    localOnly,
    query: ex.query,
    requiredText: ex.required.join("\n"),
    preferredText: ex.preferred.join("\n"),
    stackText: ex.stack.join(", "),
    modulesText: "1_backend/",
    dataFlow: serializeFlowSummary([createDefaultSlot(ex)]),
  };
}

function splitLines(text: string): string[] {
  return text
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}

function splitCsv(text: string): string[] {
  return text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

const ACTIVE_JOB_STORAGE_KEY = "evaloryx.activeJob";

function saveActiveJob(apiBase: string, jobId: string | null) {
  try {
    if (!jobId) {
      window.sessionStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(ACTIVE_JOB_STORAGE_KEY, JSON.stringify({ apiBase, jobId }));
    }
  } catch {
    // Ignore storage quota / privacy mode errors
  }
}

function loadSavedActiveJob(): { apiBase: string; jobId: string } | null {
  try {
    const raw = window.sessionStorage.getItem(ACTIVE_JOB_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { apiBase?: string; jobId?: string };
    if (parsed.apiBase && parsed.jobId) {
      return { apiBase: parsed.apiBase, jobId: parsed.jobId };
    }
  } catch {
    // Ignore malformed storage
  }
  return null;
}

export default function App() {
  const [brief, setBrief] = useState<BriefFormValues>(() => buildInitialBrief());
  const [slots, setSlots] = useState<FlowSlot[]>(() => [createDefaultSlot(SEARCH_EXAMPLES[0])]);
  const [selectedSlotId, setSelectedSlotId] = useState<string | null>(() => createDefaultSlot(SEARCH_EXAMPLES[0]).id);
  const [mode, setMode] = useState<"blueprint" | "live" | "plan">("blueprint");

  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [jobVisible, setJobVisible] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobStatus, setJobStatus] = useState<JobLifecycle>("queued");
  const [jobStage, setJobStage] = useState<JobStage | null>(null);
  const [events, setEvents] = useState<JobEvent[]>([]);
  const [jobMeta, setJobMeta] = useState("");
  const [activeLiveScope, setActiveLiveScope] = useState<string | null>(null);

  const [report, setReport] = useState<EvidenceReport | null>(null);
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [promotedToRequired, setPromotedToRequired] = useState<Set<string>>(() => new Set());
  const [simulateMissingE, setSimulateMissingE] = useState(false);
  const [activeSourceId, setActiveSourceId] = useState<string | null>(null);
  const [reportTab, setReportTab] = useState<"compare" | "evidence" | "flow" | "risks" | "search">("compare");
  const [workspaceStep, setWorkspaceStep] = useState<"start" | "analyze" | "report">("start");
  const [statusOpen, setStatusOpen] = useState(false);

  const [parseMessage, setParseMessage] = useState<string | null>(null);
  const [clarifyingQuestions, setClarifyingQuestions] = useState<string[]>([]);
  const [parseWarnings, setParseWarnings] = useState<string[]>([]);
  const [scoutResult, setScoutResult] = useState<ScoutResponse | null>(null);
  const [selectedScoutRepos, setSelectedScoutRepos] = useState<Set<string>>(() => new Set());

  const eventSourceRef = useRef<EventSource | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const mountedRef = useRef(true);
  const inFlightRef = useRef(false);

  const stopLiveStreams = useCallback(() => {
    eventSourceRef.current?.close();
    eventSourceRef.current = null;
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      stopLiveStreams();
    };
  }, [stopLiveStreams]);

  const probeBackend = useCallback(async (baseOverride?: string) => {
    setBackendError(null);
    try {
      const data = await checkReady(baseOverride ?? brief.apiBase);
      if (mountedRef.current) setReadiness(data);
    } catch (err) {
      if (mountedRef.current) {
        setReadiness(null);
        setBackendError(err instanceof Error ? err.message : String(err));
      }
    }
  }, [brief.apiBase]);

  useEffect(() => {
    void probeBackend(DEFAULT_API_BASE);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const plan = useMemo(() => {
    if (!report) return null;
    return derivePlan(report, {
      weights,
      promotedToRequired,
      slots,
      simulateMissingE,
    });
  }, [report, weights, promotedToRequired, slots, simulateMissingE]);

  const swapImpacts = useMemo(() => {
    if (!report || !plan) return [];
    return computeSwapImpacts(report, plan, slots);
  }, [report, plan, slots]);

  const handleSwapCandidateByRole = (role: string, candidateId: string) => {
    setSlots((prev) =>
      prev.map((s) => (s.scope === role ? { ...s, selectedCandidate: candidateId } : s))
    );
  };

  const handleSelectSourceJump = (id: string) => {
    setActiveSourceId(id);
    setReportTab("evidence");
  };

  const syncBriefFromSlots = useCallback((nextSlots: FlowSlot[]) => {
    const flow = serializeFlowSummary(nextSlots);
    const modules = extractTargetModules(nextSlots);
    setBrief((prev) => ({
      ...prev,
      dataFlow: flow,
      modulesText: modules.length ? modules.join(", ") : prev.modulesText,
    }));
  }, []);

  const handleBriefChange = (patch: Partial<BriefFormValues>) => {
    setBrief((prev) => ({ ...prev, ...patch }));
    const affectsAnalysis = Object.keys(patch).some((k) => k !== "apiBase");
    if (report && affectsAnalysis) {
      setSlots((prev) => prev.map((s) => ({ ...s, needsReanalysis: true })));
    }
  };

  const applyReport = useCallback((nextReport: EvidenceReport, baseSlots?: FlowSlot[], initialWeights?: Record<string, number>) => {
    setReport(nextReport);
    setWeights(initialWeights ?? {});
    setPromotedToRequired(new Set());
    setSimulateMissingE(false);
    setActiveSourceId(null);
    setActiveLiveScope(null);
    setMode("plan");
    setWorkspaceStep("report");
    setSlots((prev) => {
      const merged = mergeReportSlots(baseSlots ?? prev, nextReport);
      setSelectedSlotId((cur) => cur && merged.some((s) => s.id === cur) ? cur : merged[0]?.id ?? null);
      return merged;
    });
  }, []);

  const buildRequestPayload = (): JobRequest => ({
    query: brief.query.trim(),
    required: splitLines(brief.requiredText),
    preferred: splitLines(brief.preferredText),
    repositories: splitLines(brief.repositoriesText),
    local_only: brief.localOnly,
    max_repositories: Number.isInteger(brief.maxRepos) ? brief.maxRepos : 2,
    slots: slots.map((s) => ({
      id: s.id,
      scope: s.scope,
      label: s.label,
      repository: s.pinnedRepo || null,
      target_path: s.target || null,
      required_behavior: s.behaviorNote || null,
    })),
    project: {
      stack: splitCsv(brief.stackText),
      modules: splitCsv(brief.modulesText),
      data_flow: brief.dataFlow.trim(),
    },
  });

  const attachToJob = useCallback(
    (apiBase: string, targetJobId: string) => {
      stopLiveStreams();
      setJobVisible(true);
      setJobId(targetJobId);
      setBusy(true);
      setMode("live");
      setWorkspaceStep("analyze");
      setJobMeta(`Streaming progress from ${apiBase}`);

      let finished = false;
      let completing = false;
      const seenEventIds = new Set<string>();
      let lastEventNum = 0;

      const finishFail = (err: unknown) => {
        if (finished) return;
        finished = true;
        inFlightRef.current = false;
        stopLiveStreams();
        if (!mountedRef.current) return;
        setMode("blueprint");
        setJobStatus("failed");
        setJobMeta(err instanceof Error ? err.message : String(err));
        setBusy(false);
      };

      const completeJob = async () => {
        if (finished || completing) return;
        completing = true;
        try {
          const finalReport = await getJobReport(apiBase, targetJobId);
          finished = true;
          inFlightRef.current = false;
          stopLiveStreams();
          if (!mountedRef.current) return;
          applyReport(finalReport);
          setJobStatus("complete");
          setJobStage("report");
          setJobMeta(`Completed against ${apiBase}`);
          setBusy(false);
        } catch (err) {
          finishFail(err);
        }
      };

      let pollFailures = 0;
      const poll = async () => {
        if (finished || !mountedRef.current) return;
        try {
          const st = await getJobStatus(apiBase, targetJobId);
          if (finished || !mountedRef.current) return;
          pollFailures = 0;
          setJobStatus(st.status);
          if (st.stage) setJobStage(st.stage);
          if (st.status === "complete") {
            await completeJob();
            return;
          }
          if (st.status === "failed") {
            finishFail(new Error(st.error || "Analysis job failed."));
            return;
          }
        } catch (err) {
          pollFailures += 1;
          if (pollFailures >= 3) {
            finishFail(
              new Error(
                `Connection lost. Job ${targetJobId} may still be running. ${err instanceof Error ? err.message : String(err)}`
              )
            );
            return;
          }
        }
        if (!finished) {
          pollTimerRef.current = window.setTimeout(poll, 3000);
        }
      };

      const es = new EventSource(buildEventsUrl(apiBase, targetJobId, lastEventNum));
      eventSourceRef.current = es;

      es.onmessage = async (event) => {
        if (finished || !mountedRef.current) return;
        try {
          if (event.lastEventId) {
            if (seenEventIds.has(event.lastEventId)) return;
            seenEventIds.add(event.lastEventId);
            const parsedNum = Number(event.lastEventId);
            if (Number.isInteger(parsedNum) && parsedNum > lastEventNum) lastEventNum = parsedNum;
          }
          const data = JSON.parse(event.data) as JobEvent;
          setJobStatus(data.status as JobLifecycle);
          setJobStage(data.stage as JobStage);
          setEvents((prev) => [...prev, data]);
          setActiveLiveScope(data.scope ?? null);
          setSlots((prev) =>
            prev.map((s) =>
              data.scope === s.scope || data.scope === "all"
                ? { ...s, liveMessage: data.message }
                : s
            )
          );
          if (data.status === "complete") {
            await completeJob();
          } else if (data.status === "failed") {
            const st = await getJobStatus(apiBase, targetJobId).catch(() => null);
            finishFail(new Error(st?.error || data.message));
          }
        } catch (err) {
          finishFail(err);
        }
      };

      es.onerror = () => {
        if (!finished && !completing && mountedRef.current) {
          setJobMeta(`Reconnecting progress stream (last event #${lastEventNum}); status polling active.`);
        }
      };

      pollTimerRef.current = window.setTimeout(poll, 1500);
    },
    [applyReport, stopLiveStreams]
  );

  useEffect(() => {
    const saved = loadSavedActiveJob();
    if (!saved) return;
    setBrief((prev) => ({ ...prev, apiBase: saved.apiBase }));
    void (async () => {
      try {
        const st = await getJobStatus(saved.apiBase, saved.jobId);
        if (!mountedRef.current) return;
        setJobVisible(true);
        setJobId(saved.jobId);
        setJobStatus(st.status);
        if (st.stage) setJobStage(st.stage);
        if (st.status === "complete") {
          const finalReport = await getJobReport(saved.apiBase, saved.jobId);
          if (!mountedRef.current) return;
          applyReport(finalReport);
          setJobMeta(`Restored completed job ${saved.jobId}`);
        } else if (st.status === "failed") {
          setJobMeta(st.error || "Previous job failed.");
          saveActiveJob(saved.apiBase, null);
        } else {
          attachToJob(saved.apiBase, saved.jobId);
        }
      } catch {
        saveActiveJob(saved.apiBase, null);
      }
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRunJob = async (reposOverride?: string[]) => {
    if (inFlightRef.current || busy) return;
    const payload = buildRequestPayload();
    if (reposOverride && reposOverride.length > 0) {
      payload.repositories = reposOverride;
      payload.max_repositories = Math.min(Math.max(reposOverride.length, 1), 5);
    }
    setJobVisible(true);
    if (payload.query.length < 3 || !payload.max_repositories || payload.max_repositories < 1 || payload.max_repositories > 5) {
      setJobStatus("failed");
      setJobMeta("Enter a query of at least 3 characters and a repository limit from 1 to 5.");
      return;
    }

    inFlightRef.current = true;
    stopLiveStreams();
    setBusy(true);
    setReport(null);
    setEvents([]);
    setJobId(null);
    setJobStatus("queued");
    setJobStage("discover");
    setActiveLiveScope(null);
    setMode("live");
    setWorkspaceStep("analyze");
    setSlots((prev) =>
      prev.map((s) => ({ ...s, needsReanalysis: false, liveMessage: "", selectedCandidate: null }))
    );

    try {
      const { job_id } = await createJob(brief.apiBase, payload);
      if (!mountedRef.current) return;
      saveActiveJob(brief.apiBase, job_id);
      attachToJob(brief.apiBase, job_id);
    } catch (err) {
      inFlightRef.current = false;
      setMode("blueprint");
      setJobStatus("failed");
      setJobMeta(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  };

  const handleParseInput = async (content: string, filename?: string) => {
    setBusy(true);
    setBackendError(null);
    setParseMessage(null);
    setParseWarnings([]);
    setClarifyingQuestions([]);
    try {
      const parsed = await parseInput(brief.apiBase, { content, filename, local_only: brief.localOnly });
      const nextSlots: FlowSlot[] = parsed.slots.length
        ? parsed.slots.map((s, idx) => ({
            id: s.id || `slot-parsed-${idx + 1}`,
            scope: s.scope || "all",
            label: s.label || `Component ${idx + 1}`,
            target: s.target_path || "",
            fileKind: "proposed",
            origin: "user",
            pinnedRepo: s.repository || "",
            behaviorNote: s.required_behavior || "",
            selectedCandidate: null,
            needsReanalysis: Boolean(report),
            liveMessage: "",
          }))
        : [
            {
              id: "slot-all",
              scope: "all",
              label: (parsed.query || "Uploaded brief").slice(0, 48),
              target: "",
              fileKind: "proposed",
              origin: "user",
              pinnedRepo: parsed.repositories[0] || "",
              behaviorNote: "",
              selectedCandidate: null,
              needsReanalysis: Boolean(report),
              liveMessage: "",
            },
          ];
      setSlots(nextSlots);
      setSelectedSlotId(nextSlots[0].id);
      const hadRepos = brief.repositoriesText.trim().length > 0;
      setBrief((prev) => ({
        ...prev,
        query: parsed.query || prev.query,
        requiredText: parsed.required.join("\n"),
        preferredText: parsed.preferred.join("\n"),
        stackText: parsed.stack.join(", "),
        modulesText: parsed.modules.length
          ? parsed.modules.join(", ")
          : parsed.slots.length
            ? extractTargetModules(nextSlots).join(", ")
            : "",
        repositoriesText: parsed.repositories.join("\n"),
        maxRepos: parsed.repositories.length
          ? Math.min(Math.max(parsed.repositories.length, 1), 5)
          : prev.maxRepos,
        dataFlow: parsed.data_flow || (parsed.slots.length ? serializeFlowSummary(nextSlots) : ""),
      }));
      setParseWarnings(parsed.warnings);
      setClarifyingQuestions(parsed.clarifying_questions);
      const repoNote =
        parsed.repositories.length === 0 && hadRepos
          ? " · cleared previous repos for discovery"
          : "";
      setParseMessage(
        `Detected ${parsed.detected_format} input · filled query, ${parsed.required.length} required, ${parsed.preferred.length} preferred, ${parsed.slots.length} flow slot(s)${repoNote}. Review before running search.`
      );
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRunScout = async () => {
    if (busy) return;
    setBusy(true);
    setBackendError(null);
    try {
      const payload = buildRequestPayload();
      const res = await runScout(brief.apiBase, payload);
      setScoutResult(res);
      setSelectedScoutRepos(new Set(res.leads.slice(0, 3).map((l) => l.repository)));
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleToggleScoutRepo = (repo: string) => {
    setSelectedScoutRepos((prev) => {
      const next = new Set(prev);
      if (next.has(repo)) next.delete(repo);
      else next.add(repo);
      return next;
    });
  };

  const handleRejectScoutRepo = (repo: string) => {
    setScoutResult((prev) =>
      prev ? { ...prev, leads: prev.leads.filter((l) => l.repository !== repo) } : prev
    );
    setSelectedScoutRepos((prev) => {
      const next = new Set(prev);
      next.delete(repo);
      return next;
    });
  };

  const handleVerifySelectedLeads = () => {
    const picked = [...selectedScoutRepos].slice(0, 5);
    if (!picked.length) return;
    setBrief((prev) => ({
      ...prev,
      repositoriesText: picked.join("\n"),
      maxRepos: Math.min(Math.max(picked.length, 1), 5),
    }));
    void handleRunJob(picked);
  };

  const handleRunDemo = async () => {
    stopLiveStreams();
    saveActiveJob(brief.apiBase, null);
    setScoutResult(null);
    setSelectedScoutRepos(new Set());
    setBusy(true);
    setBackendError(null);
    try {
      const demoReport = await runCitationCaseStudy(brief.apiBase);
      setJobVisible(false);
      setReportTab("compare");
      applyReport(demoReport, [], { P1: 2, P2: 1 });
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleReset = () => {
    stopLiveStreams();
    saveActiveJob(brief.apiBase, null);
    const slot = createDefaultSlot(SEARCH_EXAMPLES[0]);
    setReport(null);
    setJobVisible(false);
    setEvents([]);
    setMode("blueprint");
    setSlots([slot]);
    setSelectedSlotId(slot.id);
    setParseMessage(null);
    setParseWarnings([]);
    setClarifyingQuestions([]);
    setScoutResult(null);
    setSelectedScoutRepos(new Set());
    setReportTab("compare");
    setWorkspaceStep("start");
    setBrief(buildInitialBrief(brief.apiBase, brief.localOnly));
  };

  const handleAddSlot = () => {
    const n = slots.length + 1;
    const newSlot: FlowSlot = {
      id: `slot-custom-${Date.now()}`,
      scope: `custom_${n}`,
      label: "Custom component",
      target: `1_backend/step_${n}.py`,
      fileKind: "proposed",
      origin: "user",
      pinnedRepo: "",
      behaviorNote: "",
      selectedCandidate: null,
      needsReanalysis: mode === "plan",
      liveMessage: "",
    };
    const next = [...slots, newSlot];
    setSlots(next);
    setSelectedSlotId(newSlot.id);
    syncBriefFromSlots(next);
  };

  const handleResetSlots = () => {
    const slot = createDefaultSlot(SEARCH_EXAMPLES[0]);
    const next = [{ ...slot, needsReanalysis: Boolean(report) }];
    setSlots(next);
    setSelectedSlotId(slot.id);
    syncBriefFromSlots(next);
  };

  const handleMoveSlot = (id: string, direction: -1 | 1) => {
    const idx = slots.findIndex((s) => s.id === id);
    const targetIdx = idx + direction;
    if (idx < 0 || targetIdx < 0 || targetIdx >= slots.length) return;
    const next = [...slots];
    [next[idx], next[targetIdx]] = [next[targetIdx], next[idx]];
    setSlots(next);
    syncBriefFromSlots(next);
  };

  const handleRemoveSlot = (id: string) => {
    if (slots.length <= 1) return;
    const next = slots.filter((s) => s.id !== id);
    setSlots(next);
    if (selectedSlotId === id) setSelectedSlotId(next[0].id);
    syncBriefFromSlots(next);
  };

  const handleUpdateSlot = (id: string, patch: Partial<FlowSlot>, marksStale = false) => {
    setSlots((prev) => {
      const next = prev.map((s) =>
        s.id === id
          ? { ...s, ...patch, needsReanalysis: marksStale ? true : s.needsReanalysis }
          : s
      );
      if ("target" in patch || "pinnedRepo" in patch || "scope" in patch) {
        syncBriefFromSlots(next);
      }
      return next;
    });
  };

  const stepItems: Array<{ id: "start" | "analyze" | "report"; num: string; label: string; enabled: boolean }> = [
    { id: "start", num: "1", label: "Start", enabled: true },
    { id: "analyze", num: "2", label: "Analyzing", enabled: jobVisible || busy || Boolean(report) },
    { id: "report", num: "3", label: "Report", enabled: Boolean(report && plan) },
  ];

  const statusLabel = readiness
    ? readiness.llm_available
      ? `Live · ${readiness.llm_provider}`
      : "Live · Local"
    : backendError
      ? "Offline"
      : "Connecting…";

  return (
    <div className="min-h-screen text-ink">
      {/* Sleek Raycast-style Obsidian Glass Header */}
      <header className="sticky top-0 z-30 border-b border-line bg-canvas/75 backdrop-blur-2xl">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          {/* Brand */}
          <button
            type="button"
            onClick={() => setWorkspaceStep("start")}
            className="flex items-center gap-2.5 text-left cursor-pointer group"
          >
            <div
              className="grid h-8 w-8 place-items-center rounded-xl text-sm font-extrabold text-[#07080d] transition-transform group-hover:scale-105"
              style={{
                background: "linear-gradient(135deg, #819dff 0%, #5b8cff 55%, #22d3ee 100%)",
                boxShadow: "0 0 20px -4px rgba(124,154,255,0.65), inset 0 1px 0 rgba(255,255,255,0.45)",
              }}
            >
              E
            </div>
            <span className="text-[15px] font-semibold tracking-tight text-ink">Evaloryx</span>
          </button>

          {/* Centered 3-Step Workspace Stepper */}
          <nav
            aria-label="Workspace steps"
            className="glass-pill flex items-center gap-1 p-1"
          >
            {stepItems.map((step) => {
              const isActive = workspaceStep === step.id;
              const isDone =
                (step.id === "start" && (jobVisible || Boolean(report))) ||
                (step.id === "analyze" && Boolean(report) && !busy);
              return (
                <button
                  key={step.id}
                  type="button"
                  disabled={!step.enabled}
                  onClick={() => setWorkspaceStep(step.id)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-all cursor-pointer disabled:cursor-not-allowed disabled:opacity-40 ${
                    isActive
                      ? "bg-white/[0.11] text-ink shadow-[inset_0_1px_0_rgba(255,255,255,0.16)] ring-1 ring-white/15"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  <span
                    className={`grid h-4 w-4 place-items-center rounded-full text-[10px] font-bold ${
                      isActive
                        ? "bg-accent text-[#07080d]"
                        : isDone
                          ? "bg-ok/20 text-ok"
                          : "bg-white/[0.08] text-muted"
                    }`}
                  >
                    {isDone && !isActive ? <Check className="h-2.5 w-2.5" /> : step.num}
                  </span>
                  <span className="hidden sm:inline">{step.label}</span>
                  {step.id === "report" && report && !isActive && (
                    <span className="h-1.5 w-1.5 rounded-full bg-ok shadow-[0_0_8px_rgba(52,211,153,0.9)]" />
                  )}
                </button>
              );
            })}
          </nav>

          {/* Compact System Status Pill + Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setStatusOpen((v) => !v)}
              className="glass-pill inline-flex items-center gap-2 px-3 py-1.5 text-xs font-medium text-ink transition-colors hover:border-line-strong cursor-pointer"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  readiness
                    ? "bg-ok shadow-[0_0_10px_rgba(52,211,153,0.9)]"
                    : backendError
                      ? "bg-bad shadow-[0_0_10px_rgba(251,113,133,0.85)]"
                      : "bg-warn animate-pulse"
                }`}
              />
              <span className="hidden sm:inline">{statusLabel}</span>
            </button>

            {statusOpen && (
              <div className="glass-popover absolute right-0 mt-2 w-80 p-4 text-xs space-y-3 z-40">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-1.5 font-semibold text-ink">
                    <Server className="h-3.5 w-3.5 text-accent" />
                    System Status
                  </span>
                  <button
                    type="button"
                    onClick={() => setStatusOpen(false)}
                    className="rounded-lg p-1 text-muted hover:bg-white/[0.08] hover:text-ink cursor-pointer"
                    aria-label="Close status popover"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>

                {readiness ? (
                  <div className="space-y-1.5 rounded-xl border border-line bg-black/35 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-muted">GitHub token</span>
                      <span className={readiness.github_token_configured ? "font-medium text-ok" : "font-medium text-warn"}>
                        {readiness.github_token_configured ? "Configured" : "Missing"}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-muted">AI reasoning</span>
                      <span className={readiness.llm_available ? "font-medium text-ok" : "text-ink"}>
                        {readiness.llm_available ? readiness.llm_provider : "Deterministic only"}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-muted">Parsers</span>
                      <code className="text-right text-[10px] text-ink/90">
                        .py{readiness.treesitter_extensions.length ? `, ${readiness.treesitter_extensions.join(", ")}` : ""}
                      </code>
                    </div>
                  </div>
                ) : (
                  <p className="rounded-xl border border-bad/30 bg-bad/10 p-2.5 text-bad">
                    {backendError || "Probing backend…"} — run <code>1_backend\run_backend.ps1</code>
                  </p>
                )}

                <div className="space-y-1.5">
                  <label htmlFor="popover-api" className="block text-[11px] text-muted">
                    Backend endpoint
                  </label>
                  <div className="flex gap-2">
                    <input
                      id="popover-api"
                      type="url"
                      className="input-control py-1.5 font-mono text-[11px]"
                      value={brief.apiBase}
                      onChange={(e) => handleBriefChange({ apiBase: e.target.value })}
                    />
                    <button
                      type="button"
                      onClick={() => void probeBackend()}
                      className="btn btn-ghost px-2.5 py-1.5 text-xs"
                      title="Recheck connection"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                <div className="flex items-start gap-2 rounded-xl border border-line bg-white/[0.02] p-2.5 text-[11px] text-muted">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ok" />
                  <span>Read-only GitHub API inspection. Candidate code is never cloned, installed, or executed.</span>
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 pb-20 sm:px-6">
        {/* ==================== STEP 1: START ==================== */}
        {workspaceStep === "start" && (
          <div className="mx-auto max-w-4xl space-y-6">
            <div className="space-y-2.5 pt-2 text-center">
              <div className="glass-pill mx-auto inline-flex items-center gap-1.5 px-3 py-1 text-[11px] font-medium text-accent">
                <Sparkles className="h-3 w-3" />
                Read-only GitHub Deep Code Search
              </div>
              <h1 className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">
                Find &amp; verify reusable code before you write it.
              </h1>
              <p className="mx-auto max-w-2xl text-sm text-muted">
                Drop a spec, architecture diagram, or GitHub repo — Evaloryx traces real AST call paths,
                licenses, dependencies, and contradictions without executing code.
              </p>
            </div>

            <BriefForm
              values={brief}
              busy={busy}
              readiness={readiness}
              parseMessage={parseMessage}
              clarifyingQuestions={clarifyingQuestions}
              parseWarnings={parseWarnings}
              onChange={handleBriefChange}
              onParseInput={(content, filename) => void handleParseInput(content, filename)}
              onRunScout={() => void handleRunScout()}
              onRunJob={() => void handleRunJob()}
              onRunDemo={() => void handleRunDemo()}
              onReset={handleReset}
            />

            {scoutResult && (
              <ScoutLeadsPanel
                scout={scoutResult}
                selectedRepos={selectedScoutRepos}
                busy={busy}
                onToggleRepo={handleToggleScoutRepo}
                onRejectRepo={handleRejectScoutRepo}
                onVerifySelected={handleVerifySelectedLeads}
                onDismiss={() => setScoutResult(null)}
              />
            )}

            {/* Collapsible Architecture Flow Editor so Step 1 stays uncluttered */}
            <details className="panel group">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-medium text-ink">
                <span className="flex items-center gap-2">
                  <span>Architecture Flow &amp; Slots</span>
                  <span className="rounded-full border border-line bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] text-muted">
                    {slots.length} slot{slots.length === 1 ? "" : "s"}
                  </span>
                </span>
                <span className="text-xs text-muted group-open:hidden">
                  Optional · click to customize target files &amp; roles
                </span>
                <span className="hidden text-xs text-muted group-open:inline">Hide</span>
              </summary>
              <div className="mt-4 border-t border-line pt-4">
                <UnifiedFlow
                  mode={mode}
                  slots={slots}
                  selectedSlotId={selectedSlotId}
                  activeLiveScope={activeLiveScope}
                  report={report}
                  plan={plan}
                  busy={busy}
                  onSelectSlot={setSelectedSlotId}
                  onAddSlot={handleAddSlot}
                  onResetSlots={handleResetSlots}
                  onMoveSlot={handleMoveSlot}
                  onRemoveSlot={handleRemoveSlot}
                  onUpdateSlot={handleUpdateSlot}
                  onReanalyze={() => void handleRunJob()}
                />
              </div>
            </details>

            <IndexSearchPanel apiBase={brief.apiBase} />
          </div>
        )}

        {/* ==================== STEP 2: ANALYZING ==================== */}
        {workspaceStep === "analyze" && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => setWorkspaceStep("start")}
                className="btn btn-ghost px-3 py-1.5 text-xs"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Back to Brief
              </button>
              <div className="flex items-center gap-2 text-xs text-muted">
                <StatusBadge value={jobStatus} />
                {report && (
                  <button
                    type="button"
                    onClick={() => setWorkspaceStep("report")}
                    className="btn btn-primary px-3 py-1.5 text-xs"
                  >
                    Open Report →
                  </button>
                )}
              </div>
            </div>

            {jobVisible && (
              <SearchProgress
                jobId={jobId}
                status={jobStatus}
                currentStage={jobStage}
                events={events}
                metaMessage={jobMeta}
              />
            )}

            <UnifiedFlow
              mode={mode}
              slots={slots}
              selectedSlotId={selectedSlotId}
              activeLiveScope={activeLiveScope}
              report={report}
              plan={plan}
              busy={busy}
              onSelectSlot={setSelectedSlotId}
              onAddSlot={handleAddSlot}
              onResetSlots={handleResetSlots}
              onMoveSlot={handleMoveSlot}
              onRemoveSlot={handleRemoveSlot}
              onUpdateSlot={handleUpdateSlot}
              onReanalyze={() => void handleRunJob()}
            />

            {mode === "live" && !report && (
              <section
                aria-label="Loading evidence report"
                className="panel space-y-3 animate-pulse"
              >
                <div className="h-4 w-56 rounded-full bg-white/[0.08]" />
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div className="h-24 rounded-xl bg-white/[0.05]" />
                  <div className="h-24 rounded-xl bg-white/[0.05]" />
                  <div className="h-24 rounded-xl bg-white/[0.05]" />
                </div>
              </section>
            )}
          </div>
        )}

        {/* ==================== STEP 3: REPORT ==================== */}
        {workspaceStep === "report" && report && plan && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex min-w-0 items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setWorkspaceStep("start")}
                  className="btn btn-ghost shrink-0 px-3 py-1.5 text-xs"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  Edit Brief
                </button>
                <span className="truncate text-xs text-muted">{brief.query}</span>
              </div>
              <div className="flex shrink-0 items-center gap-2">
                {jobVisible && (
                  <button
                    type="button"
                    onClick={() => setWorkspaceStep("analyze")}
                    className="btn btn-ghost px-3 py-1.5 text-xs"
                  >
                    Progress Log
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleReset}
                  className="btn btn-ghost px-3 py-1.5 text-xs"
                >
                  New Search
                </button>
              </div>
            </div>

            {report.illustrative && (
              <div className="flex items-start gap-2.5 rounded-2xl border border-warn/35 bg-warn/10 px-4 py-3 text-xs text-[#fde68a] backdrop-blur-xl">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" />
                <div>
                  <strong>Offline Demo Report:</strong> Controlled fictional fixtures A–E showcasing contradictions,
                  hidden gems, Swap Impact, adapter contracts, and exports. Commits are non-live, so no external
                  GitHub links are fabricated.
                </div>
              </div>
            )}

            {/* LAYER 1: 10-Second Decision Summary + .md / .json Export */}
            <DecisionSummaryCard query={brief.query} report={report} plan={plan} />

            {/* LAYER 2: Frosted Segmented Proof Tabs */}
            <div
              role="tablist"
              aria-label="Report proof views"
              className="inline-flex flex-wrap gap-1 rounded-2xl border border-line bg-white/[0.03] p-1.5 backdrop-blur-xl"
            >
              {(
                [
                  ["compare", "Compare & Score"],
                  ["evidence", `Evidence & Code (${report.sources.length})`],
                  ["flow", `Flow & Swap (${swapImpacts.length})`],
                  ["risks", "Risks & Reuse"],
                  ["search", "Code Search"],
                ] as const
              ).map(([tabKey, label]) => (
                <button
                  key={tabKey}
                  type="button"
                  role="tab"
                  aria-selected={reportTab === tabKey}
                  onClick={() => setReportTab(tabKey)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-1.5 text-xs font-medium transition-all cursor-pointer ${
                    reportTab === tabKey
                      ? "bg-white/[0.11] text-ink shadow-[inset_0_1px_0_rgba(255,255,255,0.16),0_0_20px_-8px_rgba(124,154,255,0.65)] ring-1 ring-accent/35"
                      : "text-muted hover:bg-white/[0.05] hover:text-ink"
                  }`}
                >
                  {tabKey === "search" && <Database className="h-3 w-3" />}
                  {label}
                </button>
              ))}
            </div>

            {reportTab === "compare" && (
              <div className="space-y-4">
                <PriorityControls
                  report={report}
                  weights={weights}
                  promotedToRequired={promotedToRequired}
                  simulateMissingE={simulateMissingE}
                  onWeightChange={(id, w) => setWeights((prev) => ({ ...prev, [id]: w }))}
                  onTogglePromote={(id, promoted) =>
                    setPromotedToRequired((prev) => {
                      const next = new Set(prev);
                      if (promoted) next.add(id);
                      else next.delete(id);
                      return next;
                    })
                  }
                  onToggleSimulateMissingE={setSimulateMissingE}
                />
                <RankingView
                  plan={plan}
                  slots={slots}
                  discoveries={report.discoveries}
                  activeSourceId={activeSourceId}
                  onSelectSource={handleSelectSourceJump}
                />
              </div>
            )}

            {reportTab === "evidence" && (
              <EvidencePanel
                report={report}
                activeSourceId={activeSourceId}
                onSelectSource={setActiveSourceId}
              />
            )}

            {reportTab === "flow" && (
              <div className="space-y-4">
                <SwapImpactPanel
                  impacts={swapImpacts}
                  onSwapToCandidate={handleSwapCandidateByRole}
                />
                <UnifiedFlow
                  mode={mode}
                  slots={slots}
                  selectedSlotId={selectedSlotId}
                  activeLiveScope={activeLiveScope}
                  report={report}
                  plan={plan}
                  busy={busy}
                  onSelectSlot={setSelectedSlotId}
                  onAddSlot={handleAddSlot}
                  onResetSlots={handleResetSlots}
                  onMoveSlot={handleMoveSlot}
                  onRemoveSlot={handleRemoveSlot}
                  onUpdateSlot={handleUpdateSlot}
                  onReanalyze={() => void handleRunJob()}
                />
                <IntegrationPanel
                  report={report}
                  activeSourceId={activeSourceId}
                  onSelectSource={handleSelectSourceJump}
                />
                <PlanView
                  report={report}
                  plan={plan}
                  activeSourceId={activeSourceId}
                  onSelectSource={handleSelectSourceJump}
                />
              </div>
            )}

            {reportTab === "risks" && (
              <BackendDetails
                report={report}
                activeSourceId={activeSourceId}
                onSelectSource={handleSelectSourceJump}
              />
            )}

            {reportTab === "search" && (
              <IndexSearchPanel apiBase={brief.apiBase} alwaysOpen />
            )}

            {/* LAYER 3: Collapsed Audit Trail */}
            <details className="panel">
              <summary className="cursor-pointer text-xs font-semibold uppercase tracking-wider text-muted hover:text-ink">
                Audit Trail · stop reason, queries, inspected paths, metrics
              </summary>
              <div className="mt-3 space-y-2 border-t border-line pt-3 text-xs text-muted">
                <p>
                  <strong className="text-ink">Stop reason:</strong> {report.coverage.stop_reason}
                </p>
                {report.coverage.search_queries && report.coverage.search_queries.length > 0 && (
                  <p>
                    <strong className="text-ink">Queries run:</strong>{" "}
                    <code className="text-ink/85">{report.coverage.search_queries.join(" | ")}</code>
                  </p>
                )}
                {report.metrics && (
                  <p>
                    <strong className="text-ink">Metrics:</strong>{" "}
                    {report.metrics.duration_ms} ms · {report.metrics.github_requests} GitHub reqs ·{" "}
                    {report.metrics.files_inspected} files · {report.metrics.llm_calls} LLM calls ·{" "}
                    {report.metrics.cache_hits} cache hits · local_only={String(report.metrics.local_only)}
                  </p>
                )}
                {report.coverage.inspected_paths && report.coverage.inspected_paths.length > 0 && (
                  <ul className="max-h-40 list-disc overflow-auto pl-4 font-mono text-[11px]">
                    {report.coverage.inspected_paths.map((p) => (
                      <li key={p}>{p}</li>
                    ))}
                  </ul>
                )}
              </div>
            </details>
          </div>
        )}
      </main>
    </div>
  );
}
