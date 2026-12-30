import type {
  Candidate,
  CandidateFinding,
  DerivedCoverageItem,
  DerivedPlan,
  DerivedStep,
  EvidenceReport,
  FlowSlot,
  GapStatus,
  InterfaceState,
  RankedCandidate,
  RankingStatus,
  SourceRecord,
  SwapImpact,
} from "./types";

export function indexSources(report: EvidenceReport): Map<string, SourceRecord> {
  const map = new Map<string, SourceRecord>();
  for (const src of report.sources) {
    map.set(src.id, src);
  }
  return map;
}

export function indexCandidates(report: EvidenceReport): Map<string, Candidate> {
  const map = new Map<string, Candidate>();
  for (const cand of report.candidates) {
    map.set(cand.id, cand);
  }
  return map;
}

export function effectiveFindings(
  candidate: Candidate,
  simulateMissingE: boolean
): CandidateFinding[] {
  return candidate.findings.map((f) => {
    if (simulateMissingE && candidate.id === "E" && f.requirement_id === "P1") {
      return {
        ...f,
        verdict: "unknown",
        evidence_type: "unknown",
        reason: "Simulated missing helper: decorator handling left unknown (never treated as a pass).",
        sources: [],
      };
    }
    return f;
  });
}

export interface PlannerOptions {
  weights: Record<string, number>;
  promotedToRequired: Set<string>;
  slots: FlowSlot[];
  simulateMissingE?: boolean;
}

export function resolveSlotCandidateId(
  slot: Pick<FlowSlot, "scope" | "selectedCandidate">,
  plan: Pick<DerivedPlan, "rankingByRole" | "chosenByRole">
): string | null {
  const rows = plan.rankingByRole[slot.scope] ?? [];
  if (
    slot.selectedCandidate &&
    rows.some((r) => r.candidate.id === slot.selectedCandidate && r.status === "eligible")
  ) {
    return slot.selectedCandidate;
  }
  return (plan.chosenByRole[slot.scope] ?? [])[0] ?? null;
}

export function getEdgeBetweenSlots(
  slotA: FlowSlot,
  slotB: FlowSlot,
  report: EvidenceReport | null,
  plan: DerivedPlan | null,
  isPlanMode: boolean
): { state: InterfaceState | "flow"; label: string } {
  if (!isPlanMode || !report || !plan) {
    return { state: "flow", label: "flow" };
  }
  const candA = resolveSlotCandidateId(slotA, plan);
  const candB = resolveSlotCandidateId(slotB, plan);
  if (candA && candB) {
    const iface = report.interfaces.find((i) => i.from === candA && i.to === candB);
    if (iface) return { state: iface.state, label: iface.state };
  }
  return { state: "unknown", label: !candA || !candB ? "unknown" : "unverified" };
}

export function derivePlan(report: EvidenceReport, options: PlannerOptions): DerivedPlan {
  const { weights, promotedToRequired, slots, simulateMissingE = false } = options;

  const reqs = report.requirements.map((r) => ({
    ...r,
    effectivePriority: promotedToRequired.has(r.id) ? ("required" as const) : r.priority,
  }));

  const roles = [...new Set(report.candidates.map((c) => c.scope))];
  const rankingByRole: Record<string, RankedCandidate[]> = {};
  const chosenByRole: Record<string, string[]> = {};

  const statusOrder: Record<RankingStatus, number> = {
    eligible: 0,
    needs_evidence: 1,
    conflict: 2,
  };

  for (const role of roles) {
    // An `all`-scope candidate is checked against all scoped requirements too, so it cannot bypass constraints.
    const applicableReqs = reqs.filter(
      (r) => role === "all" || r.scope === role || r.scope === "all"
    );
    const requiredReqs = applicableReqs.filter((r) => r.effectivePriority === "required");
    const preferredReqs = applicableReqs.filter((r) => r.effectivePriority === "preferred");

    const scored: RankedCandidate[] = report.candidates
      .filter((c) => c.scope === role)
      .map((candidate) => {
        const findings = effectiveFindings(candidate, simulateMissingE);
        const byReq = new Map(findings.map((f) => [f.requirement_id, f]));

        let hasConflict = false;
        const missingRequired: string[] = [];

        for (const req of requiredReqs) {
          const finding = byReq.get(req.id);
          if (!finding || finding.verdict === "unknown") {
            missingRequired.push(req.id);
          } else if (finding.verdict === "contradicted") {
            hasConflict = true;
          }
        }

        const status: RankingStatus = hasConflict
          ? "conflict"
          : missingRequired.length > 0
            ? "needs_evidence"
            : "eligible";

        let earned = 0;
        let possible = 0;
        if (status === "eligible") {
          for (const pref of preferredReqs) {
            const weight = Math.max(0, Number(weights[pref.id] ?? 1));
            possible += weight;
            const finding = byReq.get(pref.id);
            if (finding?.verdict === "supported") {
              earned += weight;
            }
          }
        }

        return { candidate, findings, status, earned, possible, tied: false, missingRequired };
      });

    scored.sort((a, b) => {
      if (statusOrder[a.status] !== statusOrder[b.status]) {
        return statusOrder[a.status] - statusOrder[b.status];
      }
      if (a.status === "eligible" && b.earned !== a.earned) {
        return b.earned - a.earned;
      }
      return a.candidate.id.localeCompare(b.candidate.id);
    });

    const eligible = scored.filter((s) => s.status === "eligible");
    if (eligible.length > 0) {
      const topScore = eligible[0].earned;
      const topGroup = eligible.filter((s) => s.earned === topScore);
      if (topGroup.length > 1) {
        for (const item of topGroup) item.tied = true;
      }
      chosenByRole[role] = topGroup.map((item) => item.candidate.id);
    } else {
      chosenByRole[role] = [];
    }

    rankingByRole[role] = scored;
  }

  const selectedIds = new Set<string>();
  for (const role of Object.keys(chosenByRole)) {
    const slot = slots.find((s) => s.scope === role);
    const id = resolveSlotCandidateId(slot ?? { scope: role, selectedCandidate: null }, {
      rankingByRole,
      chosenByRole,
    });
    if (id) selectedIds.add(id);
  }

  const selectedCandidates = report.candidates.filter((c) => selectedIds.has(c.id));

  const coverage: DerivedCoverageItem[] = reqs
    .filter((r) => r.effectivePriority === "required")
    .map((req) => {
      const supported = selectedCandidates.flatMap((c) =>
        effectiveFindings(c, simulateMissingE).filter(
          (f) => f.requirement_id === req.id && f.verdict === "supported"
        )
      );
      const backendGap = report.feature_gaps?.find((g) => g.requirement_id === req.id);
      const hasAdapterNeed =
        backendGap?.status === "partial" ||
        report.interfaces.some(
          (i) =>
            i.state === "adapter" &&
            selectedIds.has(i.from) &&
            selectedIds.has(i.to) &&
            req.scope === "link"
        );

      let status: GapStatus;
      if (supported.length > 0) {
        status = hasAdapterNeed ? "partial" : "full";
      } else if (backendGap?.status === "missing") {
        status = "missing";
      } else {
        status = "unknown";
      }

      const sources = [...new Set(supported.flatMap((f) => f.sources))];
      const detail =
        supported.length > 0
          ? hasAdapterNeed
            ? backendGap?.next_action || "Adapter needed at integration boundary."
            : "Supported by the selected eligible implementation."
          : backendGap?.next_action ||
            "No eligible selected implementation proves this requirement yet.";

      return {
        requirement_id: req.id,
        scope: req.scope,
        text: req.text,
        status,
        detail,
        sources,
      };
    });

  const steps: DerivedStep[] = slots.map((slot, index) => {
    const id = resolveSlotCandidateId(slot, { rankingByRole, chosenByRole });
    const cand = id ? report.candidates.find((c) => c.id === id) ?? null : null;
    const option = cand
      ? report.build_vs_reuse?.find((o) => o.candidate_id === cand.id)
      : undefined;
    const matchingReqs = reqs
      .filter((r) => slot.scope === "all" || r.scope === slot.scope || r.scope === "all")
      .map((r) => r.id);

    let action: DerivedStep["action"] = "review";
    if (slot.needsReanalysis) {
      action = "stale";
    } else if (cand) {
      if (option?.recommendation === "reuse" || option?.recommendation === "adapt" || option?.recommendation === "build") {
        action = option.recommendation;
      } else {
        action = "review";
      }
    } else if (
      report.feature_gaps?.some((g) => g.scope === slot.scope && g.status === "missing")
    ) {
      action = "build";
    }

    const sources = cand
      ? [...new Set(effectiveFindings(cand, simulateMissingE).flatMap((f) => f.sources))]
      : [];

    const detail = cand
      ? `Review ${cand.id} (${cand.repository} :: ${cand.entry?.symbol ?? "entry unresolved"}). ${
          option?.reuse_changes?.length ? option.reuse_changes.join(" ") : "Inspect cited lines before adapting."
        }`
      : slot.needsReanalysis
        ? "Slot changed since last run — re-run POST /jobs to refresh evidence."
        : "No eligible implementation selected. Review gaps and unknowns before building or adopting code.";

    return {
      order: index + 1,
      scope: slot.scope,
      target: slot.target || "TBD",
      pathKind: slot.fileKind,
      action,
      requirements: matchingReqs,
      sources,
      detail,
    };
  });

  return { rankingByRole, chosenByRole, coverage, steps };
}

export function isSafeHttpUrl(url: string | null | undefined): url is string {
  if (!url) return false;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" && parsed.hostname === "github.com";
  } catch {
    return false;
  }
}

export function mergeReportSlots(existing: FlowSlot[], report: EvidenceReport): FlowSlot[] {
  const next = existing.map((s) => ({ ...s, liveMessage: "", selectedCandidate: null, needsReanalysis: false }));
  const discoveredRoles = new Set([
    ...report.candidates.map((c) => c.scope),
    ...(report.architecture_map ?? []).map((n) => n.scope),
  ]);
  for (const role of discoveredRoles) {
    if (!next.some((s) => s.scope === role)) {
      const arch = report.architecture_map?.find((n) => n.scope === role);
      next.push({
        id: `result-${role}`,
        scope: role,
        label: arch?.role_label ?? `Inspected ${role} role`,
        target: arch?.target_path ?? "TBD",
        fileKind: arch?.path_status === "existing_file" ? "existing" : "proposed",
        origin: "evaloryx",
        pinnedRepo: "",
        behaviorNote: "",
        selectedCandidate: null,
        needsReanalysis: false,
        liveMessage: "",
      });
    }
  }
  return next;
}

export function serializeFlowSummary(slots: FlowSlot[]): string {
  return slots
    .map((s) => `${s.scope} (${s.target || "TBD"}${s.pinnedRepo ? ` @ ${s.pinnedRepo}` : ""})`)
    .join(" -> ");
}

export function extractTargetModules(slots: FlowSlot[]): string[] {
  const dirs = slots
    .map((s) => s.target.trim())
    .filter((target) => Boolean(target) && target.toUpperCase() !== "TBD")
    .map((target) => {
      const slash = target.indexOf("/");
      return slash >= 0 ? `${target.slice(0, slash + 1)}` : target;
    });
  return [...new Set(dirs)];
}

/** Counterfactual "What Breaks If I Swap?" diff over eligible candidates in the same role. */
export function computeSwapImpacts(
  report: EvidenceReport,
  plan: DerivedPlan,
  slots: FlowSlot[]
): SwapImpact[] {
  const reqText = new Map(report.requirements.map((r) => [r.id, r.text]));
  const impacts: SwapImpact[] = [];

  for (const [role, rows] of Object.entries(plan.rankingByRole)) {
    const eligible = rows.filter((r) => r.status === "eligible");
    if (eligible.length < 2) continue;

    const slot = slots.find((s) => s.scope === role);
    const currentId = resolveSlotCandidateId(
      slot ?? { scope: role, selectedCandidate: null },
      plan
    );
    const current = eligible.find((r) => r.candidate.id === currentId) ?? eligible[0];
    const currentMap = new Map(current.findings.map((f) => [f.requirement_id, f]));

    for (const alt of eligible) {
      if (alt.candidate.id === current.candidate.id) continue;
      const altMap = new Map(alt.findings.map((f) => [f.requirement_id, f]));
      const allReqIds = [...new Set([...currentMap.keys(), ...altMap.keys()])];

      const lostSupported: SwapImpact["lostSupported"] = [];
      const gainedSupported: SwapImpact["gainedSupported"] = [];

      for (const reqId of allReqIds) {
        const curF = currentMap.get(reqId);
        const altF = altMap.get(reqId);
        if (curF?.verdict === "supported" && altF?.verdict !== "supported") {
          lostSupported.push({
            requirement_id: reqId,
            text: reqText.get(reqId) ?? reqId,
            reason: altF?.reason ?? "Not supported by alternative.",
          });
        } else if (altF?.verdict === "supported" && curF?.verdict !== "supported") {
          gainedSupported.push({
            requirement_id: reqId,
            text: reqText.get(reqId) ?? reqId,
            reason: altF.reason,
          });
        }
      }

      const interfaceNotes: string[] = [];
      const curIfaces = report.interfaces.filter(
        (i) => i.from === current.candidate.id || i.to === current.candidate.id
      );
      for (const ci of curIfaces) {
        const peer = ci.from === current.candidate.id ? ci.to : ci.from;
        const ai = report.interfaces.find(
          (i) =>
            (i.from === alt.candidate.id && i.to === peer) ||
            (i.to === alt.candidate.id && i.from === peer)
        );
        if (!ai) {
          interfaceNotes.push(`Interface with ${peer} is unverified for ${alt.candidate.id}.`);
        } else if (ai.state !== ci.state) {
          interfaceNotes.push(
            `Boundary with ${peer} changes from '${ci.state}' to '${ai.state}'.`
          );
        } else {
          interfaceNotes.push(
            `Boundary with ${peer} stays '${ai.state}' (${ai.change}).`
          );
        }
      }

      const fmtScore = (r: RankedCandidate) =>
        r.possible === 0 ? "0/0 (unranked)" : `${r.earned}/${r.possible}`;

      impacts.push({
        role,
        currentId: current.candidate.id,
        alternativeId: alt.candidate.id,
        currentScore: fmtScore(current),
        alternativeScore: fmtScore(alt),
        lostSupported,
        gainedSupported,
        interfaceNotes,
      });
    }
  }
  return impacts;
}
