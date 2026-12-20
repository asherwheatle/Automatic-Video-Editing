import { useEffect, useRef, useState } from "react";
import { api, type Caption, clock, message, type Passage, projectPath } from "./api";
import { Problem, TimeField } from "./common";

const pen = document.createElement("canvas").getContext("2d")!;

/** Number of lines in the exported video. The text area is 1667 px wide, as in captions.py. */
function lines(text: string): number {
  pen.font = '36px "DM Sans"';
  let count = 1;
  let line = "";
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const trial = line ? `${line} ${word}` : word;
    if (line && pen.measureText(trial).width > 1667) {
      count++;
      line = word;
    } else line = trial;
  }
  return count;
}

const bounds = (captions: Caption[]) => ({
  start: Math.min(...captions.map((c) => c.start)),
  end: Math.max(...captions.map((c) => c.end)),
});

type Shared = {
  projectId: string;
  duration: number;
  now: () => number;
  onChange: (passage: Passage, key?: string) => void;
  onPlay: (time: number) => void;
};

function Editor({ projectId, passage, now, duration, onChange, onDelete, onPlay }: Shared & { passage: Passage; onDelete: () => void }) {
  const [ref, setRef] = useState(passage.ref);
  const [problem, setProblem] = useState("");
  useEffect(() => setRef(passage.ref), [passage.ref]);

  const replace = (captions: Caption[], key = "") => onChange({ ...passage, ...bounds(captions), captions }, key);
  const setCaption = (n: number, part: Partial<Caption>, key = "") => {
    const captions = passage.captions.map((c, i) => (i === n ? { ...c, ...part } : c));
    if (captions[n].end <= captions[n].start) return setProblem("The caption must hide after it shows.");
    setProblem("");
    replace(captions, key);
  };
  const changeRef = async () => {
    setProblem("");
    try {
      const { start, end } = bounds(passage.captions);
      const q = new URLSearchParams({ ref, start: String(start), end: String(end) });
      const found = await api<Omit<Passage, "id">>("GET", `${projectPath(projectId)}/captions?${q}`);
      onChange({ ...passage, ...found, needsReview: false });
    } catch (e) {
      setProblem(message(e));
    }
  };

  return (
    <div className="editor">
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          changeRef();
        }}
      >
        <input aria-label="Bible reference" value={ref} onChange={(e) => setRef(e.target.value)} />
        <button disabled={ref.trim() === passage.ref}>Get text</button>
      </form>
      <Problem text={problem} />
      {passage.captions.map((c, n) => (
        <fieldset key={n}>
          <legend>{passage.captions.length > 1 ? `Caption ${n + 1} of ${passage.captions.length}: ${c.ref}` : "Caption"}</legend>
          <textarea
            aria-label={`Text of caption ${n + 1}`}
            rows={4}
            value={c.text}
            onChange={(e) => setCaption(n, { text: e.target.value }, `text${passage.id}${n}`)}
          />
          {lines(c.text) > 3 && <p className="warning">More than 3 lines. The export divides it into shorter captions.</p>}
          <div className="times">
            {(["start", "end"] as const).map((side) => (
              <div key={side}>
                <span>{side === "start" ? "Show" : "Hide"}</span>
                <TimeField
                  label={`${side === "start" ? "Show" : "Hide"} caption ${n + 1}`}
                  value={c[side]}
                  max={duration}
                  onChange={(v) => setCaption(n, { [side]: v })}
                />
                <button title="Use the time of the player" onClick={() => setCaption(n, { [side]: Math.round(now() * 100) / 100 })}>
                  Use current
                </button>
              </div>
            ))}
            {passage.captions.length > 1 && (
              <button className="plain" onClick={() => replace(passage.captions.filter((_, i) => i !== n))}>
                Delete this caption
              </button>
            )}
          </div>
        </fieldset>
      ))}
      <div className="row">
        <button onClick={() => onPlay(bounds(passage.captions).start - 2)}>Play</button>
        {passage.needsReview && (
          <button className="good" onClick={() => onChange({ ...passage, needsReview: false })}>
            Looks right
          </button>
        )}
        <button className="delete" onClick={onDelete}>
          Delete verse
        </button>
      </div>
    </div>
  );
}

type Props = Shared & {
  passages: Passage[];
  selected: string | null;
  onSelect: (id: string | null) => void;
  onDelete: (id: string) => void;
  onAdd: (ref: string, time: number) => Promise<void>;
};

export function Verses(p: Props) {
  const check = p.passages.filter((x) => x.needsReview);
  const right = p.passages.filter((x) => !x.needsReview);
  return (
    <>
      <AddVerse now={p.now} onAdd={p.onAdd} />
      {!p.passages.length && <p className="quiet pad">No verses yet. Add one above, or look in “Not shown”.</p>}
      {check.length > 0 && <h3>Please check ({check.length})</h3>}
      <ul className="verses">
        {check.map((x) => (
          <Row key={x.id} {...p} passage={x} />
        ))}
      </ul>
      {check.length > 0 && right.length > 0 && <h3>Verses ({right.length})</h3>}
      <ul className="verses">
        {right.map((x) => (
          <Row key={x.id} {...p} passage={x} />
        ))}
      </ul>
    </>
  );
}

function Row({ passage, ...p }: Props & { passage: Passage }) {
  const open = p.selected === passage.id;
  const item = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (open) item.current?.scrollIntoView({ block: "nearest" });
  }, [open]);
  return (
    <li ref={item} className={open ? "open" : ""}>
      <button className="verse" aria-expanded={open} onClick={() => p.onSelect(open ? null : passage.id)}>
        <span className="when">{clock(passage.start)}</span>
        <strong>{passage.ref}</strong>
        {passage.needsReview && <span className="tag">Check</span>}
      </button>
      {open && <Editor {...p} passage={passage} onDelete={() => p.onDelete(passage.id)} />}
    </li>
  );
}

function AddVerse({ now, onAdd }: Pick<Props, "now" | "onAdd">) {
  const [ref, setRef] = useState("");
  const [problem, setProblem] = useState("");
  return (
    <form
      className="add"
      onSubmit={async (e) => {
        e.preventDefault();
        try {
          await onAdd(ref, now());
          setRef("");
          setProblem("");
        } catch (error) {
          setProblem(message(error));
        }
      }}
    >
      <div className="row">
        <input aria-label="Reference of the new verse" placeholder="John 3:16-17" value={ref} onChange={(e) => setRef(e.target.value)} />
        <button disabled={!ref.trim()}>Add at current time</button>
      </div>
      <Problem text={problem} />
    </form>
  );
}
