import { AlertTriangle } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  DEFAULT_API_BASE,
  buildEventsUrl,
  checkReady,
  createJob,
  getIllustrativeExample,
  getJobReport,
  getJobStatus,
  runCitationCaseStudy,
} from "./api";
import { BackendDetails } from "./components/BackendDetails";
import { BriefForm, type BriefFormValues } from "./components/BriefForm";
import { EvidencePanel } from "./components/EvidencePanel";
import { IntegrationPanel } from "./components/IntegrationPanel";
import { PlanView } from "./components/PlanView";
import { PriorityControls } from "./components/PriorityControls";
import { RankingView } from "./components/RankingView";
import { SearchProgress } from "./components/SearchProgress";
import { StatusBadge } from "./components/StatusBadge";
import { UnifiedFlow } from "./components/UnifiedFlow";
import { SEARCH_EXAMPLES, createDefaultSlot } from "./data/examples";
import {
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
} from "./types";

function buildInitialBrief(apiBase = DEFAULT_API_BASE, localOnly = true): BriefFormValues {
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

  const handleRunJob = async () => {
    if (inFlightRef.current || busy) return;
    const payload = buildRequestPayload();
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

  const handleRunCitationDemo = async () => {
    stopLiveStreams();
    saveActiveJob(brief.apiBase, null);
    setBusy(true);
    setBackendError(null);
    try {
      const demoReport = await runCitationCaseStudy(brief.apiBase);
      setJobVisible(false);
      applyReport(demoReport, []);
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleLoadBlueprintJson = async () => {
    stopLiveStreams();
    saveActiveJob(brief.apiBase, null);
    setBusy(true);
    setBackendError(null);
    try {
      const payload = await getIllustrativeExample(brief.apiBase);
      setJobVisible(false);
      const reportWithFlag: EvidenceReport = {
        ...payload.report,
        illustrative: payload.illustrative ?? true,
      };
      applyReport(reportWithFlag, [], payload.plan?.weights ?? { P1: 2, P2: 1 });
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleApplyExample = (exampleId: string) => {
    const ex = SEARCH_EXAMPLES.find((e) => e.id === exampleId);
    if (!ex || busy) return;
    stopLiveStreams();
    saveActiveJob(brief.apiBase, null);
    const slot = createDefaultSlot(ex);
    setReport(null);
    setJobVisible(false);
    setMode("blueprint");
    setSlots([slot]);
    setSelectedSlotId(slot.id);
    setBrief((prev) => ({
      ...prev,
      repositoriesText: ex.repositories.join("\n"),
      maxRepos: 2,
      query: ex.query,
      requiredText: ex.required.join("\n"),
      preferredText: ex.preferred.join("\n"),
      stackText: ex.stack.join(", "),
      modulesText: extractTargetModules([slot]).join(", "),
      dataFlow: serializeFlowSummary([slot]),
    }));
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

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <header className="sticky top-0 z-20 border-b border-line bg-surface/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-gradient-to-br from-blue-500 to-cyan-400 text-lg font-black text-[#071019]">
              E
            </div>
            <div>
              <h1 className="flex flex-wrap items-center gap-2 text-base font-bold text-ink">
                Evaloryx
                <StatusBadge value="info" label="Read-only research" />
              </h1>
              <p className="text-xs text-muted">
                Deep code search · Cited evidence report · Client-side project planning
              </p>
            </div>
          </div>

          <div className="text-xs text-muted">
            API contract:{" "}
            <code className="rounded bg-canvas px-1.5 py-0.5 text-ink">1_backend/openapi.json</code>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-4 px-4 py-5 pb-16 sm:px-6">
        <BriefForm
          values={brief}
          busy={busy}
          readiness={readiness}
          backendError={backendError}
          onChange={handleBriefChange}
          onCheckBackend={() => void probeBackend()}
          onRunJob={() => void handleRunJob()}
          onRunCitationDemo={() => void handleRunCitationDemo()}
          onLoadBlueprintJson={() => void handleLoadBlueprintJson()}
          onApplyExample={handleApplyExample}
          onReset={handleReset}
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

        {jobVisible && (
          <SearchProgress
            jobId={jobId}
            status={jobStatus}
            currentStage={jobStage}
            events={events}
            metaMessage={jobMeta}
          />
        )}

        {mode === "live" && !report && (
          <section
            aria-label="Loading evidence report"
            className="panel space-y-3 animate-pulse"
          >
            <div className="h-4 w-56 rounded bg-surface-elevated" />
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="h-24 rounded-lg bg-surface-elevated" />
              <div className="h-24 rounded-lg bg-surface-elevated" />
              <div className="h-24 rounded-lg bg-surface-elevated" />
            </div>
          </section>
        )}

        {report && plan && (
          <div className="space-y-4">
            {report.illustrative && (
              <div className="flex items-start gap-2.5 rounded-xl border border-warn/40 bg-warn/10 px-4 py-3 text-xs text-[#f8d899]">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn" />
                <div>
                  <strong>Illustrative sample data:</strong> Fictional repositories and excerpts from{" "}
                  <code>examples/source-citations.json</code>. Commits are non-live, so no external GitHub links are
                  fabricated.
                </div>
              </div>
            )}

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
              activeSourceId={activeSourceId}
              onSelectSource={setActiveSourceId}
            />

            <EvidencePanel
              report={report}
              activeSourceId={activeSourceId}
              onSelectSource={setActiveSourceId}
            />

            <IntegrationPanel
              report={report}
              activeSourceId={activeSourceId}
              onSelectSource={setActiveSourceId}
            />

            <PlanView
              report={report}
              plan={plan}
              activeSourceId={activeSourceId}
              onSelectSource={setActiveSourceId}
            />

            <BackendDetails
              report={report}
              activeSourceId={activeSourceId}
              onSelectSource={setActiveSourceId}
            />
          </div>
        )}
      </main>
    </div>
  );
}
