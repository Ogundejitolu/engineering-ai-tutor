"use client";
import type { ModeInfo } from "@/lib/api";

export default function ModeSelect({ modes, value, onChange }: { modes: ModeInfo[]; value: string; onChange: (m: string) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <span className="sr-only sm:not-sr-only text-mute">Mode</span>
      <select aria-label="Response mode" value={value} onChange={(e) => onChange(e.target.value)}
        className="max-w-[11rem] rounded-lg border border-line bg-bg py-1.5 pl-2 pr-7 text-sm sm:max-w-none">
        {modes.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
      </select>
    </label>
  );
}
