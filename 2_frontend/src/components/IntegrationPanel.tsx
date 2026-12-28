import type { EvidenceReport } from "../types";
import { SourceChipList } from "./SourceChip";
import { StatusBadge } from "./StatusBadge";

interface IntegrationPanelProps {
  report: EvidenceReport;
  activeSourceId: string | null;
  onSelectSource: (id: string) => void;
}

export function IntegrationPanel({
  report,
  activeSourceId,
  onSelectSource,
}: IntegrationPanelProps) {
  return (
    <section className="panel space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-ink">7. Static Integration Simulator</h2>
        <StatusBadge value="adapter" label="Static assessment · Not executed" />
      </div>

      {report.interfaces.length === 0 ? (
        <p className="text-xs italic text-muted">
          No cross-candidate interfaces were recorded for this report.
        </p>
      ) : (
        <div className="space-y-2.5">
          {report.interfaces.map((iface, idx) => (
            <div
              key={`${iface.from}-${iface.to}-${idx}`}
              className="space-y-1.5 rounded-lg border border-line bg-surface-elevated p-3 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono font-bold text-ink">
                  {iface.from} → {iface.to}
                </span>
                <StatusBadge value={iface.state} />
              </div>

              <div className="grid grid-cols-1 gap-2 pt-1 sm:grid-cols-2">
                <div className="rounded border border-line bg-canvas p-2">
                  <span className="block text-[10px] font-semibold uppercase text-muted">
                    Producer Output
                  </span>
                  <span className="text-ink/90">{iface.output}</span>
                </div>
                <div className="rounded border border-line bg-canvas p-2">
                  <span className="block text-[10px] font-semibold uppercase text-muted">
                    Consumer Input
                  </span>
                  <span className="text-ink/90">{iface.input}</span>
                </div>
              </div>

              <p className="text-muted">
                <strong className="text-ink">Proposed change:</strong> {iface.change}
              </p>

              {iface.risks && iface.risks.length > 0 && (
                <ul className="list-disc pl-4 text-[11px] text-warn">
                  {iface.risks.map((risk, rIdx) => (
                    <li key={rIdx}>{risk}</li>
                  ))}
                </ul>
              )}

              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-muted">Evidence:</span>
                <SourceChipList
                  ids={iface.sources}
                  activeId={activeSourceId}
                  onSelect={onSelectSource}
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Controlled B -> D range mismatch visual, only for the illustrative citation fixture */}
      {report.illustrative && (
        <div className="grid grid-cols-1 gap-3 pt-1 md:grid-cols-2">
          <div className="rounded-lg border border-bad/45 bg-canvas p-3">
            <h3 className="text-xs font-bold text-bad">
              Without adapter: <code>permalink(..., 18, 23)</code>
            </h3>
            <p className="mt-0.5 text-[11px] text-muted">
              Emits <code>#L19-L23</code> — route decorator disappears
            </p>
            <pre className="mt-2 overflow-x-auto text-[11px] leading-relaxed">
              <div className="text-muted/60 line-through">18  @router.get("/jobs/&#123;job_id&#125;")</div>
              <div className="text-bad">19  async def get_job(job_id: str):</div>
              <div className="text-bad">20      job = await jobs.find(job_id)</div>
              <div className="text-bad">21      if job is None:</div>
              <div className="text-bad">22          raise HTTPException(status_code=404)</div>
              <div className="text-bad">23      return job</div>
            </pre>
          </div>

          <div className="rounded-lg border border-ok/45 bg-canvas p-3">
            <h3 className="text-xs font-bold text-ok">
              With adapter: <code>permalink(..., 17, 23)</code>
            </h3>
            <p className="mt-0.5 text-[11px] text-muted">
              Emits <code>#L18-L23</code> — full route preserved
            </p>
            <pre className="mt-2 overflow-x-auto text-[11px] leading-relaxed text-ok">
              <div>18  @router.get("/jobs/&#123;job_id&#125;")</div>
              <div>19  async def get_job(job_id: str):</div>
              <div>20      job = await jobs.find(job_id)</div>
              <div>21      if job is None:</div>
              <div>22          raise HTTPException(status_code=404)</div>
              <div>23      return job</div>
            </pre>
          </div>
        </div>
      )}
    </section>
  );
}
