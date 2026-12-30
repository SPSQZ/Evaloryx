import { describe, expect, it } from "vitest";
import { exportReportMarkdown } from "./exportReport";
import {
  computeSwapImpacts,
  derivePlan,
  extractTargetModules,
  getEdgeBetweenSlots,
  isSafeHttpUrl,
  mergeReportSlots,
  serializeFlowSummary,
} from "./planner";
import type { EvidenceReport, FlowSlot } from "./types";

function makeSlot(overrides: Partial<FlowSlot> = {}): FlowSlot {
  return {
    id: "slot-1",
    scope: "extract",
    label: "Extractor",
    target: "1_backend/analysis/spans.py",
    fileKind: "proposed",
    origin: "user",
    pinnedRepo: "",
    behaviorNote: "",
    selectedCandidate: null,
    needsReanalysis: false,
    liveMessage: "",
    ...overrides,
  };
}

function citationReport(): EvidenceReport {
  return {
    illustrative: true,
    requirements: [
      { id: "R1", scope: "extract", text: "Sync and async defs", priority: "required", origin: "user" },
      { id: "R2", scope: "link", text: "Pinned GitHub links", priority: "required", origin: "user" },
      { id: "R3", scope: "all", text: "Local processing", priority: "required", origin: "user" },
      { id: "R4", scope: "view", text: "React citation view", priority: "required", origin: "user" },
      { id: "P1", scope: "extract", text: "Include decorators", priority: "preferred", origin: "user" },
      { id: "P2", scope: "all", text: "Prefer stdlib", priority: "preferred", origin: "user" },
    ],
    candidates: [
      {
        id: "A",
        scope: "extract",
        repository: "example/local-search",
        commit: "illustrative-A",
        entry: { path: "indexer.py", symbol: "scan" },
        findings: [
          { requirement_id: "R1", verdict: "unknown", reason: "Missing parser", sources: ["A2"] },
          { requirement_id: "R3", verdict: "contradicted", reason: "HTTP upload", sources: ["A2", "A3"] },
          { requirement_id: "P1", verdict: "unknown", reason: "Missing helper", sources: ["A2"] },
          { requirement_id: "P2", verdict: "contradicted", reason: "Uses requests", sources: ["A3"] },
        ],
        complexity: "Unknown",
        caveats: [],
      },
      {
        id: "B",
        scope: "extract",
        repository: "example/import-map",
        commit: "illustrative-B",
        entry: { path: "analysis/spans.py", symbol: "spans" },
        findings: [
          { requirement_id: "R1", verdict: "supported", reason: "Both types", sources: ["B2"] },
          { requirement_id: "R3", verdict: "supported", reason: "Local only", sources: ["B2"] },
          { requirement_id: "P1", verdict: "supported", reason: "Decorators included", sources: ["B2"] },
          { requirement_id: "P2", verdict: "supported", reason: "Stdlib only", sources: ["B2"] },
        ],
        complexity: "O(n)",
        caveats: [],
      },
      {
        id: "E",
        scope: "extract",
        repository: "example/quick-outline",
        commit: "illustrative-E",
        entry: { path: "inspectors.py", symbol: "collect" },
        findings: [
          { requirement_id: "R1", verdict: "supported", reason: "Both types", sources: ["E1"] },
          { requirement_id: "R3", verdict: "supported", reason: "Local only", sources: ["E1"] },
          { requirement_id: "P1", verdict: "contradicted", reason: "Drops decorators", sources: ["E1"] },
          { requirement_id: "P2", verdict: "supported", reason: "Stdlib only", sources: ["E1"] },
        ],
        complexity: "O(n)",
        caveats: [],
      },
      {
        id: "D",
        scope: "link",
        repository: "example/review-links",
        commit: "illustrative-D",
        entry: { path: "github/links.py", symbol: "permalink" },
        findings: [
          { requirement_id: "R2", verdict: "supported", reason: "Encoded permalink", sources: ["D1"] },
          { requirement_id: "R3", verdict: "supported", reason: "Local only", sources: ["D1"] },
          { requirement_id: "P2", verdict: "supported", reason: "Stdlib only", sources: ["D1"] },
        ],
        complexity: "O(url)",
        caveats: [],
      },
    ],
    sources: [
      { id: "A2", candidate_id: "A", path: "indexer.py", symbol: "scan", start_line: 1, end_line: 2, lines: ["a", "b"], kind: "code", permalink: null },
      { id: "A3", candidate_id: "A", path: "metrics.py", symbol: "record", start_line: 1, end_line: 1, lines: ["requests.post()"], kind: "code", permalink: null },
      { id: "B2", candidate_id: "B", path: "analysis/spans.py", symbol: "spans", start_line: 1, end_line: 1, lines: ["ast.walk"], kind: "code", permalink: null },
      { id: "D1", candidate_id: "D", path: "github/links.py", symbol: "permalink", start_line: 1, end_line: 1, lines: ["quote"], kind: "code", permalink: null },
      { id: "E1", candidate_id: "E", path: "inspectors.py", symbol: "collect", start_line: 1, end_line: 1, lines: ["node.lineno"], kind: "code", permalink: null },
    ],
    discoveries: [],
    interfaces: [
      { from: "B", to: "D", state: "adapter", output: "[first, last]", input: "[start, stop)", change: "first - 1", sources: ["B2", "D1"] },
    ],
    coverage: { inspected: ["A2", "A3", "B2", "D1", "E1"], unresolved: [], stop_reason: "Done" },
    limitations: [],
    feature_gaps: [
      { requirement_id: "R1", scope: "extract", status: "full", summary: "ok", next_action: "reuse", sources: ["B2"] },
      { requirement_id: "R2", scope: "link", status: "partial", summary: "adapter", next_action: "Convert range", sources: ["B2", "D1"] },
      { requirement_id: "R3", scope: "all", status: "full", summary: "ok", next_action: "keep", sources: ["B2", "D1"] },
      { requirement_id: "R4", scope: "view", status: "missing", summary: "no ui", next_action: "Build component", sources: [] },
    ],
  };
}

describe("derivePlan personalized scoring", () => {
  it("ranks B (3/3) ahead of E (1/3), excludes A as conflict, and scores D (1/1) only on link preferences", () => {
    const report = citationReport();
    const plan = derivePlan(report, {
      weights: { P1: 2, P2: 1 },
      promotedToRequired: new Set(),
      slots: [makeSlot({ scope: "extract" }), makeSlot({ id: "slot-link", scope: "link", target: "1_backend/citations.py" })],
    });

    const extract = plan.rankingByRole.extract;
    expect(extract.map((r) => [r.candidate.id, r.status, r.earned, r.possible])).toEqual([
      ["B", "eligible", 3, 3],
      ["E", "eligible", 1, 3],
      ["A", "conflict", 0, 0],
    ]);
    expect(plan.rankingByRole.link[0].earned).toBe(1);
    expect(plan.rankingByRole.link[0].possible).toBe(1);
    expect(plan.coverage.find((c) => c.requirement_id === "R2")?.status).toBe("partial");
    expect(plan.coverage.find((c) => c.requirement_id === "R4")?.status).toBe("missing");
  });

  it("marks B and E as tied when decorator weight P1 is set to 0", () => {
    const report = citationReport();
    const plan = derivePlan(report, {
      weights: { P1: 0, P2: 1 },
      promotedToRequired: new Set(),
      slots: [makeSlot()],
    });

    expect(plan.chosenByRole.extract).toEqual(["B", "E"]);
    expect(plan.rankingByRole.extract[0].tied).toBe(true);
    expect(plan.rankingByRole.extract[1].tied).toBe(true);
  });

  it("separates needs_evidence from conflict when P1 is promoted and E evidence is unknown", () => {
    const report = citationReport();
    const plan = derivePlan(report, {
      weights: { P1: 2, P2: 1 },
      promotedToRequired: new Set(["P1"]),
      simulateMissingE: true,
      slots: [makeSlot()],
    });

    const eRow = plan.rankingByRole.extract.find((r) => r.candidate.id === "E");
    const aRow = plan.rankingByRole.extract.find((r) => r.candidate.id === "A");
    expect(eRow?.status).toBe("needs_evidence");
    expect(eRow?.missingRequired).toEqual(["P1"]);
    expect(aRow?.status).toBe("conflict");
  });

  it("prevents all-scope candidates from bypassing scoped required constraints", () => {
    const report: EvidenceReport = {
      requirements: [{ id: "R7", scope: "extract", text: "Async requests", priority: "required", origin: "user" }],
      candidates: [
        {
          id: "X",
          scope: "all",
          repository: "org/repo",
          commit: "1234567",
          entry: null,
          findings: [{ requirement_id: "R7", verdict: "contradicted", reason: "No async", sources: [] }],
          complexity: "Unknown",
          caveats: [],
        },
      ],
      sources: [],
      discoveries: [],
      interfaces: [],
      coverage: { inspected: [], unresolved: [], stop_reason: "Done" },
      limitations: [],
    };
    const plan = derivePlan(report, {
      weights: {},
      promotedToRequired: new Set(),
      slots: [makeSlot({ scope: "all" })],
    });
    expect(plan.rankingByRole.all[0].status).toBe("conflict");
    expect(plan.coverage[0].status).toBe("unknown");
  });

  it("handles empty report without fabricating success", () => {
    const report: EvidenceReport = {
      requirements: [{ id: "R1", scope: "all", text: "Custom requirement", priority: "required", origin: "user" }],
      candidates: [],
      sources: [],
      discoveries: [],
      interfaces: [],
      coverage: { inspected: [], unresolved: ["None"], stop_reason: "No repos" },
      limitations: [],
    };
    const plan = derivePlan(report, {
      weights: {},
      promotedToRequired: new Set(),
      slots: [makeSlot({ scope: "all" })],
    });
    expect(plan.coverage[0].status).toBe("unknown");
    expect(plan.steps[0].action).toBe("review");
  });
});

describe("flow helpers & link safety", () => {
  it("only allows HTTPS github.com permalinks", () => {
    expect(isSafeHttpUrl("https://github.com/org/repo/blob/abc1234/a.py#L1-L2")).toBe(true);
    expect(isSafeHttpUrl("http://github.com/org/repo/blob/abc1234/a.py#L1-L2")).toBe(false);
    expect(isSafeHttpUrl("https://evil.invalid/org/repo")).toBe(false);
    expect(isSafeHttpUrl("javascript:alert(1)")).toBe(false);
    expect(isSafeHttpUrl(null)).toBe(false);
  });

  it("merges discovered roles into existing slots and derives adapter edges", () => {
    const report = citationReport();
    const merged = mergeReportSlots([makeSlot()], report);
    expect(merged.map((s) => s.scope)).toEqual(["extract", "link"]);
    expect(merged[1].origin).toBe("evaloryx");

    const plan = derivePlan(report, {
      weights: { P1: 2, P2: 1 },
      promotedToRequired: new Set(),
      slots: merged,
    });
    expect(getEdgeBetweenSlots(merged[0], merged[1], report, plan, true)).toEqual({
      state: "adapter",
      label: "adapter",
    });
    expect(serializeFlowSummary(merged)).toContain("extract (1_backend/analysis/spans.py)");
    expect(extractTargetModules(merged)).toEqual(["1_backend/"]);
  });

  it("computes counterfactual swap impacts between B and E and exports clean markdown", () => {
    const report = citationReport();
    report.discoveries = [
      { kind: "contradiction", candidate_id: "A", reason: "Uploads source", sources: ["A2", "A3"] },
      { kind: "hidden", candidate_id: "B", reason: "Undocumented decorator spans", sources: ["B2"] },
    ];
    const slots = [makeSlot({ scope: "extract" }), makeSlot({ id: "slot-link", scope: "link" })];
    const plan = derivePlan(report, {
      weights: { P1: 2, P2: 1 },
      promotedToRequired: new Set(),
      slots,
    });

    const impacts = computeSwapImpacts(report, plan, slots);
    expect(impacts).toHaveLength(1);
    expect(impacts[0].currentId).toBe("B");
    expect(impacts[0].alternativeId).toBe("E");
    expect(impacts[0].lostSupported.map((x) => x.requirement_id)).toEqual(["P1"]);
    expect(impacts[0].interfaceNotes[0]).toContain("unverified");

    const md = exportReportMarkdown("Add source citations", report, plan);
    expect(md).toContain("## Decision Summary");
    expect(md).toContain("CONTRADICTED (A)");
    expect(md).toContain("HIDDEN GEM (B)");
    expect(md).toContain("`missing`");
    expect(md).not.toContain("https://github.com/example/");
  });
});
