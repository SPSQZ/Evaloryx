import type {
  EvidenceReport,
  IllustrativeExamplePayload,
  IndexSearchResponse,
  JobCreated,
  JobRequest,
  JobStatus,
  ParseInputRequest,
  ParsedInputResponse,
  ReadinessResponse,
  ScoutResponse,
} from "./types";

export const DEFAULT_API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() || "http://127.0.0.1:8000";

export function normalizeApiBase(raw: string): string {
  const parsed = new URL(raw.trim());
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("Backend URL must start with http:// or https://");
  }
  return parsed.href.replace(/\/$/, "");
}

async function fetchJson<T>(base: string, path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${base}${path}`, {
    ...init,
    signal: init.signal ?? AbortSignal.timeout(30_000),
  });
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }
  if (!res.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? typeof (data as { detail: unknown }).detail === "string"
          ? (data as { detail: string }).detail
          : JSON.stringify((data as { detail: unknown }).detail)
        : `HTTP ${res.status}`;
    throw new Error(`${path}: ${detail}`);
  }
  return data as T;
}

export async function checkReady(rawBase: string): Promise<ReadinessResponse> {
  return fetchJson<ReadinessResponse>(normalizeApiBase(rawBase), "/ready", {
    signal: AbortSignal.timeout(8_000),
  });
}

export async function createJob(rawBase: string, payload: JobRequest): Promise<JobCreated> {
  return fetchJson<JobCreated>(normalizeApiBase(rawBase), "/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function getJobStatus(rawBase: string, jobId: string): Promise<JobStatus> {
  return fetchJson<JobStatus>(normalizeApiBase(rawBase), `/jobs/${encodeURIComponent(jobId)}`, {
    signal: AbortSignal.timeout(10_000),
  });
}

export async function getJobReport(rawBase: string, jobId: string): Promise<EvidenceReport> {
  return fetchJson<EvidenceReport>(
    normalizeApiBase(rawBase),
    `/jobs/${encodeURIComponent(jobId)}/report`
  );
}

export async function runCitationCaseStudy(rawBase: string): Promise<EvidenceReport> {
  return fetchJson<EvidenceReport>(normalizeApiBase(rawBase), "/demo/citation-case-study", {
    method: "POST",
  });
}

export async function getIllustrativeExample(rawBase: string): Promise<IllustrativeExamplePayload> {
  return fetchJson<IllustrativeExamplePayload>(
    normalizeApiBase(rawBase),
    "/examples/source-citations"
  );
}

export async function parseInput(
  rawBase: string,
  payload: ParseInputRequest
): Promise<ParsedInputResponse> {
  return fetchJson<ParsedInputResponse>(normalizeApiBase(rawBase), "/inputs/parse", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function runScout(
  rawBase: string,
  payload: JobRequest
): Promise<ScoutResponse> {
  return fetchJson<ScoutResponse>(normalizeApiBase(rawBase), "/scout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(25_000),
  });
}

export async function searchIndexedCode(
  rawBase: string,
  query: string,
  repo?: string,
  limit = 20
): Promise<IndexSearchResponse> {
  const params = new URLSearchParams({ q: query, limit: String(limit) });
  if (repo?.trim()) params.set("repo", repo.trim());
  return fetchJson<IndexSearchResponse>(
    normalizeApiBase(rawBase),
    `/index/search?${params.toString()}`,
    { signal: AbortSignal.timeout(10_000) }
  );
}

export function buildEventsUrl(rawBase: string, jobId: string, lastEventId?: number): string {
  const base = normalizeApiBase(rawBase);
  const url = `${base}/jobs/${encodeURIComponent(jobId)}/events`;
  if (typeof lastEventId === "number" && lastEventId > 0) {
    return `${url}?last_event_id=${lastEventId}`;
  }
  return url;
}
