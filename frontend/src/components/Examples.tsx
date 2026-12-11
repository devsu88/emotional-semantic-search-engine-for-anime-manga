/** The six notebook queries and two in Italian (spec §7.3). A click fills the box; it does not search. */
export const EXAMPLES: readonly { label: string; query: string; lang?: 'it' }[] = [
  {
    label: 'Epic, inspiring, a huge emotional charge',
    query: 'I want something truly epic and inspiring, that gives me a huge emotional and visual charge',
  },
  {
    label: 'Melancholic, quiet, a bit supernatural',
    query:
      "I'm looking for a melancholic, quiet, and reflective anime, maybe with a slightly mysterious or supernatural atmosphere",
  },
  {
    label: 'A light, funny rom-com to unwind',
    query: 'I need to unwind with a light, funny romantic comedy that makes me feel good',
  },
  {
    label: 'Dark, psychological, unsettling',
    query:
      'Recommend something dark, psychological, a bit unsettling, that makes you think about human nature',
  },
  {
    label: 'Carefree fantasy adventure',
    query: 'A carefree adventure in a colorful fantasy world, to dream a little',
  },
  {
    label: 'Tear-jerking romance across social classes',
    query: 'a tear-jerking romantic story between a boy and a girl from different social classes',
  },
  {
    label: 'Malinconico e delicato, come la pioggia',
    query: 'Qualcosa di malinconico e delicato, come un pomeriggio di pioggia',
    lang: 'it',
  },
  {
    label: "Un'avventura epica che mi carichi",
    query: "Un'avventura epica che mi carichi a mille",
    lang: 'it',
  },
];

export function Examples({ onPick }: { onPick: (query: string) => void }) {
  return (
    <section aria-labelledby="vs-examples" className="flex min-w-0 flex-col gap-2.5">
      <h2 id="vs-examples" className="font-mono font-semibold text-[13px] uppercase tracking-[0.14em]">
        Try a vibe
      </h2>
      <ul className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1.5 md:mx-0 md:flex-wrap md:overflow-visible md:px-0 md:pb-0">
        {EXAMPLES.map((example) => (
          <li key={example.label} className="shrink-0 md:shrink">
            <button
              type="button"
              onClick={() => onPick(example.query)}
              lang={example.lang}
              className="min-h-11 whitespace-nowrap rounded-[18px_18px_18px_3px] border-2 border-ink bg-panel px-3.5 py-2 text-left font-medium text-[14px] text-ink leading-[1.3] md:whitespace-normal"
            >
              {example.label}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
