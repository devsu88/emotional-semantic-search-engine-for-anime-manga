import { formatSigned, popularityMeaning } from '../lib/format';
import { NOTEBOOK_POPULARITY } from '../lib/options';

/** −1 hidden gems, 0 ignore popularity, +1 mainstream, step 0.05 (spec FR-4). */
export function PopularitySlider({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  const described = `${formatSigned(value)} · ${popularityMeaning(value)}`;
  return (
    <div className="flex flex-col gap-1">
      <div className="flex justify-between gap-2 font-bold text-[14px]">
        <label htmlFor="vs-popularity">Popularity</label>
        <span aria-hidden="true" className="font-mono font-semibold">
          {described}
        </span>
      </div>
      <input
        id="vs-popularity"
        type="range"
        min={-1}
        max={1}
        step={0.05}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-valuetext={described}
        aria-describedby="vs-popularity-hint"
      />
      <div
        aria-hidden="true"
        className="flex justify-between font-mono font-semibold text-[11px] uppercase tracking-[0.06em]"
      >
        <span>Hidden gems</span>
        <span>Ignore</span>
        <span>Mainstream</span>
      </div>
      <p id="vs-popularity-hint" className="mt-1.5 text-[13px] text-muted leading-[1.45]">
        {formatSigned(NOTEBOOK_POPULARITY)} reproduces the capstone notebook. Options apply to the next
        search.
      </p>
    </div>
  );
}
