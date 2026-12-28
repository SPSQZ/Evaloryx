import { ArrowLeft, ArrowRight, Plus, RefreshCw, RotateCcw, Trash2 } from "lucide-react";
import { FIELD_HELP } from "../data/examples";
import { getEdgeBetweenSlots, indexCandidates, resolveSlotCandidateId } from "../planner";
import type { DerivedPlan, EvidenceReport, FlowSlot } from "../types";
import { HelpTip } from "./HelpTip";
import { StatusBadge } from "./StatusBadge";

interface UnifiedFlowProps {
  mode: "blueprint" | "live" | "plan";
  slots: FlowSlot[];
  selectedSlotId: string | null;
  activeLiveScope: string | null;
  report: EvidenceReport | null;
  plan: DerivedPlan | null;
  busy: boolean;
  onSelectSlot: (id: string) => void;
  onAddSlot: () => void;
  onResetSlots: () => void;
  onMoveSlot: (id: string, direction: -1 | 1) => void;
  onRemoveSlot: (id: string) => void;
  onUpdateSlot: (id: string, patch: Partial<FlowSlot>, marksStale?: boolean) => void;
  onReanalyze: () => void;
}

export function UnifiedFlow({
  mode,
  slots,
  selectedSlotId,
  activeLiveScope,
  report,
  plan,
  busy,
  onSelectSlot,
  onAddSlot,
  onResetSlots,
  onMoveSlot,
  onRemoveSlot,
  onUpdateSlot,
  onReanalyze,
}: UnifiedFlowProps) {
  const candidatesById = report ? indexCandidates(report) : null;
  const anyStale = slots.some((s) => s.needsReanalysis);
  const selectedIndex = slots.findIndex((s) => s.id === selectedSlotId);
  const selectedSlot = selectedIndex >= 0 ? slots[selectedIndex] : null;
  const eligibleForSelected =
    selectedSlot && plan
      ? (plan.rankingByRole[selectedSlot.scope] ?? []).filter((r) => r.status === "eligible")
      : [];
  const currentCandId =
    selectedSlot && plan ? resolveSlotCandidateId(selectedSlot, plan) : null;

  return (
    <section className="panel space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex flex-wrap items-center gap-2 text-base font-bold text-ink">
            2. Unified Flow &amp; Plan
            <StatusBadge
              value={mode === "blueprint" ? "info" : mode === "live" ? "live" : "eligible"}
              label={
                mode === "blueprint"
                  ? "Blueprint (Input)"
                  : mode === "live"
                    ? "Live Filling (SSE)"
                    : "Interactive Plan (Output)"
              }
            />
          </h2>
          <p className="mt-0.5 text-xs text-muted">
            One evolving flow across input, live streaming, and final plan. Click a card to edit target paths or swap
            eligible candidates locally.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button type="button" className="btn btn-ghost text-xs" onClick={onAddSlot}>
            <Plus className="h-3.5 w-3.5" />
            Add Slot
          </button>
          <button type="button" className="btn btn-ghost text-xs" onClick={onResetSlots}>
            <RotateCcw className="h-3.5 w-3.5" />
            Reset Slots
          </button>
        </div>
      </div>

      {anyStale && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-warn/40 bg-warn/10 px-3.5 py-2.5 text-xs text-[#f8d899]">
          <span>
            <strong>Needs re-analysis:</strong> A brief field, required behavior, scope, or pinned repository changed
            since the last report. Previous source evidence stays separate until you re-run search.
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={onReanalyze}
            className="btn btn-primary px-3 py-1 text-xs"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Re-run POST /jobs
          </button>
        </div>
      )}

      {/* Horizontal auto-sized card strip */}
      <div className="flex items-stretch gap-2 overflow-x-auto pb-2 pt-0.5">
        {slots.map((slot, idx) => {
          const prevEdge =
            idx > 0
              ? getEdgeBetweenSlots(slots[idx - 1], slot, report, plan, mode === "plan")
              : null;
          const candId = plan ? resolveSlotCandidateId(slot, plan) : null;
          const cand = candId && candidatesById ? candidatesById.get(candId) ?? null : null;
          const action =
            mode === "plan" && plan
              ? slot.needsReanalysis
                ? "stale"
                : report?.build_vs_reuse?.find((o) => o.candidate_id === candId && candId)
                    ?.recommendation ?? (candId ? "review" : "unknown")
              : slot.scope;
          const isSelected = slot.id === selectedSlotId;
          const isLive =
            mode === "live" && (activeLiveScope === slot.scope || activeLiveScope === "all");

          return (
            <div key={slot.id} className="flex shrink-0 items-stretch gap-2">
              {prevEdge && (
                <div className="flex min-w-[76px] flex-col items-center justify-center gap-1 px-0.5">
                  <StatusBadge value={prevEdge.state} label={prevEdge.label} />
                  <ArrowRight className="h-4 w-4 text-muted" />
                </div>
              )}

              <button
                type="button"
                onClick={() => onSelectSlot(slot.id)}
                className={`flex w-[288px] flex-col justify-between rounded-xl border p-3.5 text-left transition-all ${
                  slot.needsReanalysis
                    ? "border-dashed border-bad/70 bg-bad/5"
                    : isLive
                      ? "border-warn bg-warn/10 ring-2 ring-warn/25"
                      : isSelected
                        ? "border-accent bg-surface-elevated ring-2 ring-accent/25"
                        : slot.origin === "evaloryx"
                          ? "border-ok/40 bg-surface-elevated/80 hover:border-ok"
                          : "border-line bg-surface-elevated/70 hover:border-line-strong"
                }`}
              >
                <div className="space-y-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-mono text-sm font-bold text-ink break-words">
                      {idx + 1}. {slot.scope}
                    </span>
                    <StatusBadge value={action} />
                  </div>

                  <p className="text-xs font-medium text-ink/90 break-words">{slot.label}</p>
                  <p className="font-mono text-[11px] text-accent break-words [overflow-wrap:anywhere]">
                    {slot.target || "Target path TBD"}
                  </p>

                  {cand ? (
                    <p className="text-[11px] text-ink/85 break-words">
                      <strong className="text-ok">{cand.id}</strong> · {cand.repository}
                      <span className="block font-mono text-muted">
                        :: {cand.entry?.symbol ?? "entry unresolved"}
                      </span>
                    </p>
                  ) : mode === "plan" ? (
                    <p className="text-[11px] italic text-muted">
                      No eligible implementation selected for this role.
                    </p>
                  ) : (
                    <p className="text-[11px] text-muted break-all">
                      {slot.pinnedRepo ? `Pinned: ${slot.pinnedRepo}` : "Repo: auto-search"}
                    </p>
                  )}
                </div>

                <div className="mt-3 space-y-1.5">
                  <div className="flex flex-wrap gap-1">
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                        slot.origin === "evaloryx"
                          ? "border-ok/35 bg-ok/10 text-ok"
                          : "border-accent/35 bg-accent/10 text-accent"
                      }`}
                    >
                      {slot.origin === "evaloryx" ? "Suggested by Evaloryx" : "User slot"}
                    </span>
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                        slot.fileKind === "existing"
                          ? "border-line-strong bg-canvas text-ink"
                          : "border-warn/35 bg-warn/10 text-warn"
                      }`}
                    >
                      {slot.fileKind === "existing" ? "Existing file" : "Proposed file"}
                    </span>
                    {slot.needsReanalysis && (
                      <span className="rounded border border-bad/40 bg-bad/15 px-1.5 py-0.5 text-[10px] font-semibold text-bad">
                        Needs re-analysis
                      </span>
                    )}
                  </div>

                  {mode === "live" && slot.liveMessage && (
                    <div className="rounded border border-warn/25 bg-canvas/90 px-2 py-1 text-[11px] text-warn break-words">
                      {slot.liveMessage}
                    </div>
                  )}
                </div>
              </button>
            </div>
          );
        })}
      </div>

      {/* Inline Slot Inspector */}
      {selectedSlot && (
        <div className="rounded-xl border border-line bg-canvas/85 p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs">
              <strong className="text-ink">
                Inspect Slot #{selectedIndex + 1}: <code>{selectedSlot.scope}</code>
              </strong>
              <span className="ml-2 text-muted">
                Target path &amp; candidate swaps update locally; scope, repo, or behavior edits mark stale.
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                className="btn btn-ghost px-2 py-1 text-xs"
                disabled={selectedIndex === 0}
                onClick={() => onMoveSlot(selectedSlot.id, -1)}
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Move
              </button>
              <button
                type="button"
                className="btn btn-ghost px-2 py-1 text-xs"
                disabled={selectedIndex === slots.length - 1}
                onClick={() => onMoveSlot(selectedSlot.id, 1)}
              >
                Move
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                className="btn btn-ghost px-2 py-1 text-xs text-bad hover:border-bad/50"
                disabled={slots.length <= 1}
                onClick={() => onRemoveSlot(selectedSlot.id)}
              >
                <Trash2 className="h-3.5 w-3.5" />
                Remove
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <label htmlFor="ins-scope" className="mb-1 flex items-center text-xs text-muted">
                Role / Scope ID
                <HelpTip label="Role / Scope ID" text={FIELD_HELP.slotScope} />
              </label>
              <input
                id="ins-scope"
                type="text"
                className="input-control font-mono text-xs"
                value={selectedSlot.scope}
                onChange={(e) => {
                  const cleaned = e.target.value.toLowerCase().replace(/[^a-z0-9_-]/g, "");
                  onUpdateSlot(
                    selectedSlot.id,
                    { scope: cleaned || selectedSlot.scope },
                    mode === "plan" && cleaned !== selectedSlot.scope
                  );
                }}
              />
            </div>

            <div>
              <label htmlFor="ins-target" className="mb-1 flex items-center text-xs text-muted">
                Target folder / file path (local edit)
                <HelpTip label="Target path" text={FIELD_HELP.slotTarget} />
              </label>
              <input
                id="ins-target"
                type="text"
                className="input-control font-mono text-xs"
                value={selectedSlot.target}
                onChange={(e) => onUpdateSlot(selectedSlot.id, { target: e.target.value }, false)}
              />
            </div>

            <div>
              <label htmlFor="ins-file-kind" className="mb-1 block text-xs text-muted">
                File status label
              </label>
              <select
                id="ins-file-kind"
                className="input-control text-xs"
                value={selectedSlot.fileKind}
                onChange={(e) =>
                  onUpdateSlot(
                    selectedSlot.id,
                    { fileKind: e.target.value === "existing" ? "existing" : "proposed" },
                    false
                  )
                }
              >
                <option value="proposed">Proposed file</option>
                <option value="existing">Existing file</option>
              </select>
            </div>

            {mode === "plan" && eligibleForSelected.length > 0 ? (
              <div>
                <label htmlFor="ins-candidate" className="mb-1 block text-xs text-muted">
                  Selected candidate (local swap)
                </label>
                <select
                  id="ins-candidate"
                  className="input-control text-xs"
                  value={currentCandId ?? ""}
                  onChange={(e) =>
                    onUpdateSlot(selectedSlot.id, { selectedCandidate: e.target.value }, false)
                  }
                >
                  {eligibleForSelected.map((r) => (
                    <option key={r.candidate.id} value={r.candidate.id}>
                      {r.candidate.id} — {r.candidate.repository} (
                      {r.possible === 0 ? "0/0 unranked" : `${r.earned}/${r.possible}`})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div>
                <label htmlFor="ins-label" className="mb-1 block text-xs text-muted">
                  Component label
                </label>
                <input
                  id="ins-label"
                  type="text"
                  className="input-control text-xs"
                  value={selectedSlot.label}
                  onChange={(e) => onUpdateSlot(selectedSlot.id, { label: e.target.value }, false)}
                />
              </div>
            )}

            <div>
              <label htmlFor="ins-repo" className="mb-1 flex items-center text-xs text-muted">
                Pinned repo URL (optional)
                <HelpTip label="Pinned repository" text={FIELD_HELP.slotRepo} />
              </label>
              <input
                id="ins-repo"
                type="text"
                placeholder="Leave blank for auto-search"
                className="input-control font-mono text-xs"
                value={selectedSlot.pinnedRepo}
                onChange={(e) =>
                  onUpdateSlot(selectedSlot.id, { pinnedRepo: e.target.value }, mode === "plan")
                }
              />
            </div>

            <div>
              <label htmlFor="ins-behavior" className="mb-1 flex items-center text-xs text-muted">
                Required behavior note (optional)
                <HelpTip label="Required behavior note" text={FIELD_HELP.slotBehavior} />
              </label>
              <input
                id="ins-behavior"
                type="text"
                placeholder="Extra must-have behavior for this slot"
                className="input-control text-xs"
                value={selectedSlot.behaviorNote}
                onChange={(e) =>
                  onUpdateSlot(selectedSlot.id, { behaviorNote: e.target.value }, mode === "plan")
                }
              />
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
