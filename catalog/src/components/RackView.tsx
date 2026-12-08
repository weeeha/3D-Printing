"use client";

import type { Spool } from "@/lib/spools";
import type { Status } from "@/lib/status";
import { fractionLeft, gramsLabel, gramsSentence, type Level } from "@/lib/levels";
import { SpoolSvg } from "./Spool";

/**
 * The wall rack. Spools sit edge-on along horizontal rails, twelve to a row at
 * desktop width, fewer as the viewport narrows. Gone spools keep their slot so
 * the shelf shows the gap rather than silently reflowing.
 */
export type Section = { family: string | null; spools: Spool[] };

function Shelf({ spools, status, onToggle, levels }: {
  spools: Spool[];
  status: Record<string, Status>;
  onToggle: (id: string) => void;
  levels: Map<string, Level>;
}) {
  const rows: Spool[][] = [];
  for (let i = 0; i < spools.length; i += 12) rows.push(spools.slice(i, i + 12));
  // A shelf-edge tag under each spool once the tracker has any levels. Every
  // spool gets the line, filled or not, so the row stays level on the rail.
  const tags = levels.size > 0;
  return (
    <>
      {rows.map((row, i) => (
        <div key={i} className="relative">
          <div className="grid gap-x-2 gap-y-1 justify-items-center items-end px-3 pb-2
                          grid-cols-[repeat(auto-fill,minmax(58px,1fr))]">
            {row.map((s) => {
              const level = levels.get(s.id);
              return (
                <div key={s.id} className="flex flex-col items-center gap-1">
                  <SpoolSvg spool={s} status={status[s.id] ?? "have"} size={58}
                    onClick={() => onToggle(s.id)}
                    fraction={fractionLeft(level, s.weightKg)}
                    levelText={level ? gramsSentence(level) : undefined} />
                  {tags && (
                    <span aria-hidden className="h-4 text-[12px] leading-4 tabular-nums text-[var(--muted)]">
                      {level ? gramsLabel(level) : ""}
                    </span>
                  )}
                </div>
              );
            })}
          </div>
          <div className="h-2 w-full bg-[var(--rail)] rounded-[1px]" />
          <div className="h-6" />
        </div>
      ))}
    </>
  );
}

export function RackView({
  sections, status, onToggle, levels,
}: {
  sections: Section[];
  status: Record<string, Status>;
  onToggle: (id: string) => void;
  levels: Map<string, Level>;
}) {
  const total = sections.reduce((t, s) => t + s.spools.length, 0);

  if (total === 0) {
    return (
      <p className="py-16 text-center text-sm text-[var(--muted)]">
        No spools match these filters.
      </p>
    );
  }

  return (
    <div className="flex flex-col">
      {sections.map((section) => (
        <div key={section.family ?? "all"} className="flex flex-col">
          {section.family && (
            <div className="flex items-baseline gap-3 pb-2">
              <span className="text-[11px] uppercase tracking-[0.14em]">
                {section.family}
              </span>
              <span className="text-[10.5px] text-[var(--muted)]">
                {section.spools.length}
              </span>
            </div>
          )}
          <Shelf spools={section.spools} status={status} onToggle={onToggle} levels={levels} />
        </div>
      ))}
    </div>
  );
}
