import { memo, useEffect, useMemo, useRef, useState } from "react";
import { clock, message, type Passage, type Project, type Speech } from "./api";
import { Problem } from "./common";

type NotShownProps = {
  suggestions: Passage[];
  mentions: Project["mentions"];
  onTake: (suggestion: Passage) => void;
  onAdd: (ref: string, time: number) => Promise<void>;
  onPlay: (time: number) => void;
};

/** Passages without a caption: possible readings, and references that were only mentioned. */
export function NotShown(p: NotShownProps) {
  const [problem, setProblem] = useState("");
  return (
    <>
      <p className="quiet pad">These were quoted from memory or only mentioned, so they have no caption.</p>
      <Problem text={problem} />
      {p.suggestions.length > 0 && <h3>Possibly read aloud</h3>}
      <ul className="others">
        {p.suggestions.map((s) => (
          <li key={s.id}>
            <div className="row">
              <span className="when">{clock(s.start)}</span>
              <strong>{s.ref}</strong>
              <button onClick={() => p.onPlay(s.start - 3)}>Play</button>
              {s.captions.length > 0 && <button onClick={() => p.onTake(s)}>Add caption</button>}
            </div>
            <p className="quiet">{s.captions[0]?.text}</p>
          </li>
        ))}
      </ul>
      {p.mentions.length > 0 && <h3>Only mentioned</h3>}
      <ul className="others">
        {p.mentions.map((m, n) => (
          <li key={n}>
            <div className="row">
              <span className="when">{clock(m.time)}</span>
              <strong>{m.ref}</strong>
              <button onClick={() => p.onPlay(m.time - 3)}>Play</button>
              {/:\d/.test(m.ref) && (
                <button onClick={() => p.onAdd(m.ref, m.time).then(() => setProblem(""), (e) => setProblem(message(e)))}>Add caption</button>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}

type Block = { start: number; end: number; words: Speech["words"] };

function divide(words: Speech["words"]): Block[] {
  const out: Block[] = [];
  for (const w of words) {
    const last = out.at(-1);
    const ended = last && /[.?!]$/.test(last.words.at(-1)![0]);
    if (!last || w[1] - last.end > 4 || (w[1] - last.start > 12 && ended) || w[1] - last.start > 25) out.push({ start: w[1], end: w[2], words: [w] });
    else {
      last.words.push(w);
      last.end = w[2];
    }
  }
  return out;
}

const Paragraph = memo(({ block, on, onSeek }: { block: Block; on: boolean; onSeek: (time: number) => void }) => {
  const item = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (on) item.current?.scrollIntoView({ block: "nearest" });
  }, [on]);
  return (
    <p
      ref={item}
      className={on ? "on" : ""}
      onClick={(e) => {
        const start = (e.target as HTMLElement).dataset.t;
        onSeek(start ? Number(start) : block.start);
      }}
    >
      <button className="when" aria-label={`Go to ${clock(block.start)}`}>
        {clock(block.start)}
      </button>
      {block.words.map(([text, start], n) => (
        <span key={n} data-t={start}>
          {text}{" "}
        </span>
      ))}
    </p>
  );
});

export function Transcript({ words, time, onSeek }: { words: Speech["words"]; time: number; onSeek: (time: number) => void }) {
  const blocks = useMemo(() => divide(words), [words]);
  const current = blocks.findLastIndex((b) => b.start <= time + 0.05);
  return (
    <div className="transcript">
      <p className="quiet">Click a word to go to it. Then set the start or the end with “Use current”.</p>
      {blocks.map((b, n) => (
        <Paragraph key={n} block={b} on={n === current} onSeek={onSeek} />
      ))}
    </div>
  );
}
