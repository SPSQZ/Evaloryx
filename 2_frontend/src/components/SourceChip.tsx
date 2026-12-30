interface SourceChipProps {
  id: string;
  active?: boolean;
  onSelect: (id: string) => void;
}

export function SourceChip({ id, active = false, onSelect }: SourceChipProps) {
  return (
    <button
      type="button"
      onClick={() => onSelect(id)}
      className={`inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[11px] font-medium transition-colors ${
        active
          ? "border-accent bg-accent text-[#07080d]"
          : "border-accent/35 bg-accent/10 text-accent hover:bg-accent hover:text-[#07080d]"
      }`}
    >
      {id}
    </button>
  );
}

interface SourceChipListProps {
  ids: string[];
  activeId?: string | null;
  onSelect: (id: string) => void;
}

export function SourceChipList({ ids, activeId, onSelect }: SourceChipListProps) {
  if (!ids.length) {
    return <span className="text-xs italic text-muted">none cited</span>;
  }
  return (
    <span className="inline-flex flex-wrap gap-1 align-middle">
      {ids.map((id) => (
        <SourceChip key={id} id={id} active={activeId === id} onSelect={onSelect} />
      ))}
    </span>
  );
}
