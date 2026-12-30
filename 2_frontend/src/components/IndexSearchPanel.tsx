import { Database, ExternalLink, Search } from "lucide-react";
import { useState } from "react";
import { searchIndexedCode } from "../api";
import { isSafeHttpUrl } from "../planner";
import type { IndexSearchResponse } from "../types";

interface IndexSearchPanelProps {
  apiBase: string;
  alwaysOpen?: boolean;
}

export function IndexSearchPanel({ apiBase, alwaysOpen = false }: IndexSearchPanelProps) {
  const [query, setQuery] = useState("");
  const [repoFilter, setRepoFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<IndexSearchResponse | null>(null);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (q.length < 2) return;
    setLoading(true);
    setError(null);
    try {
      const data = await searchIndexedCode(apiBase, q, repoFilter || undefined, 20);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  const body = (
    <div className={alwaysOpen ? "space-y-3" : "mt-3 space-y-3 border-t border-line pt-3"}>
        <form onSubmit={(e) => void handleSearch(e)} className="flex flex-wrap gap-2">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search any word, function, or import (e.g., AsyncClient, decorator_list, requests.post)"
            className="input-control min-w-[240px] flex-1 font-mono text-xs"
          />
          <input
            type="text"
            value={repoFilter}
            onChange={(e) => setRepoFilter(e.target.value)}
            placeholder="Optional repo filter (owner/repo)"
            className="input-control w-56 font-mono text-xs"
          />
          <button
            type="submit"
            disabled={loading || query.trim().length < 2}
            className="btn btn-primary px-3 py-1.5 text-xs"
          >
            <Search className="h-3.5 w-3.5" />
            {loading ? "Searching…" : "Search Index"}
          </button>
        </form>

        {error && <p className="text-xs text-bad">{error}</p>}

        {result && (
          <div className="space-y-2 text-xs">
            <p className="text-muted">
              Found <strong className="text-ink">{result.hits.length}</strong> match
              {result.hits.length === 1 ? "" : "es"} across{" "}
              <strong className="text-ink">{result.indexed_files_total}</strong> indexed file
              {result.indexed_files_total === 1 ? "" : "s"} ({result.engine}).
            </p>
            {result.hits.length === 0 ? (
              <p className="rounded-lg border border-line bg-black/35 p-3 italic text-muted">
                No indexed files matched <code>{result.query}</code>. Run a live Deep Search first to populate the
                local index.
              </p>
            ) : (
              <ul className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
                {result.hits.map((hit, i) => (
                  <li
                    key={`${hit.repo}-${hit.path}-${hit.line_number}-${i}`}
                    className="rounded-xl border border-line bg-black/35 p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-accent break-all">
                        {hit.repo}@{hit.commit_sha.slice(0, 7)} · {hit.path}:L{hit.line_number}
                      </span>
                      {isSafeHttpUrl(hit.permalink) && (
                        <a
                          href={hit.permalink}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-[11px] font-semibold text-accent hover:underline"
                        >
                          GitHub
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                    <pre className="mt-1 overflow-x-auto text-[11px] text-ink/90">{hit.snippet}</pre>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
    </div>
  );

  if (alwaysOpen) {
    return (
      <section className="panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-ink">
            <Database className="h-4 w-4 text-accent" />
            Offline Code Index Search
            <span className="rounded-full border border-line bg-white/[0.04] px-2 py-0.5 font-mono text-[10px] text-muted">
              SQLite FTS5
            </span>
          </div>
          <span className="text-xs text-muted">Search every word or symbol in previously inspected repos</span>
        </div>
        {body}
      </section>
    );
  }

  return (
    <details className="panel group">
      <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 text-sm font-semibold text-ink">
        <span className="flex items-center gap-2">
          <Database className="h-4 w-4 text-accent" />
          Search Stored Code Index
          <code className="rounded-full border border-line bg-white/[0.04] px-2 py-0.5 text-[10px] font-medium text-muted">
            SQLite FTS5
          </code>
        </span>
        <span className="text-xs font-normal text-muted group-open:hidden">
          Click to search every word in previously inspected repos
        </span>
      </summary>
      {body}
    </details>
  );
}
