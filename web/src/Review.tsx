import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, clock, message, type Passage, type Project, projectPath, type Speech } from "./api";
import { go } from "./App";
import { active, Problem, TimeField, useJob } from "./common";
import { type Doc, useDocument } from "./document";
import { Export } from "./Export";
import { NotShown, Transcript } from "./SidePanels";
import { Timeline } from "./Timeline";
import { Verses } from "./Verses";

type Tab = "verses" | "other" | "transcript";
const byTime = (a: Passage, b: Passage) => a.start - b.start;
const newId = () => Math.random().toString(36).slice(2, 10);
const SAVE_TEXT = { saved: "Saved", saving: "Saving…", failed: "Not saved", conflict: "Not saved" };

type Props = { project: Project; onReload: () => void; onAnalyze: () => void };

export function Review({ project, onReload, onAnalyze }: Props) {
  const { doc, change, save, state, problem, quotation, undo, redo, canUndo, canRedo } = useDocument(project);
  const video = useRef<HTMLVideoElement>(null);
  const [time, setTime] = useState(project.trim.start);
  const [playing, setPlaying] = useState(false);
  const [tab, setTab] = useState<Tab>("verses");
  const [selected, setSelected] = useState<string | null>(null);
  const [speech, setSpeech] = useState<Speech>({ words: [], levels: [] });
  const [videoProblem, setVideoProblem] = useState("");
  const [exporting, setExporting] = useState(false);
  const [job, setJob] = useJob(project.job?.kind === "export" ? project.job : null, () => setExporting(true));
  const duration = project.source.duration;

  useEffect(() => {
    api<Speech>("GET", `${projectPath(project.id)}/transcript`).then(setSpeech, (e) => setVideoProblem(message(e)));
  }, [project.id]);

  // The timeupdate event occurs only 4 times in a second, which is too slow for the captions.
  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const tick = () => {
      if (video.current) setTime(video.current.currentTime);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  const seek = useCallback(
    (to: number) => {
      const good = Math.min(duration, Math.max(0, to));
      if (video.current) video.current.currentTime = good;
      setTime(good);
    },
    [duration],
  );
  const play = useCallback(
    (from: number) => {
      seek(from);
      video.current?.play().catch(() => undefined);
    },
    [seek],
  );
  const toggle = useCallback(() => {
    const v = video.current;
    if (v?.paused) v.play().catch(() => undefined);
    else v?.pause();
  }, []);
  const now = useCallback(() => video.current?.currentTime ?? 0, []);

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest("input, textarea, select") || document.querySelector("dialog[open]")) return;
      const letter = e.key.toLowerCase();
      if (e.ctrlKey || e.metaKey) {
        if (letter !== "z" && letter !== "y") return;
        e.preventDefault();
        if (letter === "y" || e.shiftKey) redo();
        else undo();
      } else if (e.key === " " && !target.closest("button, a")) {
        e.preventDefault();
        toggle();
      } else if (e.key === "ArrowLeft" && !target.closest("[role=slider]")) seek(now() - 5);
      else if (e.key === "ArrowRight" && !target.closest("[role=slider]")) seek(now() + 5);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [undo, redo, toggle, seek, now]);

  const open = (passage: Passage) => {
    setTab("verses");
    setSelected(passage.id);
    seek(passage.captions[0]?.start ?? passage.start);
  };
  const select = (id: string | null) => {
    const passage = doc.passages.find((x) => x.id === id);
    if (passage) open(passage);
    else setSelected(null);
  };
  const setPassage = (passage: Passage, key = "") =>
    change((d) => ({ ...d, passages: d.passages.map((x) => (x.id === passage.id ? passage : x)).sort(byTime) }), key);
  const setTrim = (trim: Partial<Doc["trim"]>, key = "") => change((d) => ({ ...d, trim: { ...d.trim, confirmed: false, ...trim } }), key);
  const insert = (passage: Passage, suggestions?: Passage[]) => {
    change((d) => ({ ...d, suggestions: suggestions ?? d.suggestions, passages: [...d.passages, passage].sort(byTime) }));
    open(passage);
  };
  const add = async (ref: string, at: number) => {
    const q = new URLSearchParams({ ref, start: at.toFixed(2) });
    const found = await api<Omit<Passage, "id">>("GET", `${projectPath(project.id)}/captions?${q}`);
    insert({ ...found, id: newId(), confidence: 1, needsReview: false });
  };

  const captions = useMemo(() => doc.passages.flatMap((x) => x.captions).sort((a, b) => a.start - b.start), [doc.passages]);
  // If two captions overlap, the export shows the one that starts last.
  const shown = captions.filter((c) => time >= c.start && time < c.end).at(-1);
  const toCheck = doc.passages.filter((x) => x.needsReview).length;
  const tabs: [Tab, string][] = [
    ["verses", toCheck ? `Verses (${toCheck} to check)` : `Verses (${doc.passages.length})`],
    ["other", `Not shown (${doc.suggestions.length + project.mentions.length})`],
    ["transcript", "Transcript"],
  ];

  return (
    <div className="review">
      <header className="bar">
        <button className="plain" onClick={() => go("")}>
          ← All videos
        </button>
        <input
          className="name"
          aria-label="Sermon title"
          value={doc.title}
          maxLength={300}
          placeholder="Sermon title"
          onChange={(e) => change((d) => ({ ...d, title: e.target.value }), "title")}
        />
        <span className={state === "failed" || state === "conflict" ? "saved bad" : "saved"} role="status">
          {SAVE_TEXT[state]}
        </span>
        <button onClick={undo} disabled={!canUndo}>
          Undo
        </button>
        <button onClick={redo} disabled={!canRedo}>
          Redo
        </button>
        <button className="main" onClick={() => setExporting(true)}>
          {active(job) ? `Exporting ${Math.floor(job!.fraction * 100)}%` : "Export"}
        </button>
      </header>
      {problem && (
        <div className="notice">
          <Problem text={problem} />
          {state === "conflict" && <button onClick={onReload}>Load the newest version</button>}
        </div>
      )}
      <div className="stage">
        <div className="screen" onClick={toggle}>
          <video
            ref={video}
            src={`/api/${projectPath(project.id)}/preview`}
            preload="auto"
            onLoadedMetadata={() => seek(time)}
            onPlay={() => setPlaying(true)}
            onPause={() => {
              setPlaying(false);
              setTime(now());
            }}
            onError={() => setVideoProblem("The preview video did not open. Analyze the recording again.")}
          />
          {shown && (
            <div className="caption">
              <strong>{shown.ref}</strong>
              <span>{shown.text}</span>
            </div>
          )}
          {(time < doc.trim.start || time > doc.trim.end) && <span className="cutnote">Not in the finished video</span>}
        </div>
        <Problem text={videoProblem} />
        <div className="controls row">
          <button onClick={() => seek(now() - 5)} aria-label="Back 5 seconds">
            −5 s
          </button>
          <button className="playing" onClick={toggle}>
            {playing ? "Pause" : "Play"}
          </button>
          <button onClick={() => seek(now() + 5)} aria-label="Forward 5 seconds">
            +5 s
          </button>
          <span className="clock">
            {clock(time, true)} <span className="quiet">/ {clock(duration)}</span>
          </span>
        </div>
        <Timeline
          duration={duration}
          time={time}
          trim={doc.trim}
          passages={doc.passages}
          levels={speech.levels}
          selected={selected}
          onSeek={seek}
          onSelect={select}
          onTrim={(t) => setTrim(t, "trim")}
        />
        <div className="ends">
          {(["start", "end"] as const).map((side) => {
            const min = side === "end" ? doc.trim.start + 2 : 0;
            const max = side === "start" ? doc.trim.end - 2 : duration;
            const set = (t: number) => t >= min && t <= max && setTrim({ [side]: t });
            return (
              <div key={side}>
                <strong>{side === "start" ? "Starts at" : "Ends at"}</strong>
                <TimeField label={side === "start" ? "Start of the video" : "End of the video"} value={doc.trim[side]} min={min} max={max} onChange={set} />
                <button onClick={() => set(Math.round(now() * 100) / 100)}>Use current</button>
                <button onClick={() => play(side === "start" ? doc.trim.start : doc.trim.end - 5)}>Play</button>
              </div>
            );
          })}
          {doc.trim.confirmed ? (
            <span className="ok">✓ Start and end checked</span>
          ) : (
            <button className="good" onClick={() => setTrim({ confirmed: true })}>
              Start and end are right
            </button>
          )}
        </div>
      </div>
      <aside>
        <div className="tabs" role="tablist">
          {tabs.map(([name, label]) => (
            <button key={name} role="tab" aria-selected={tab === name} onClick={() => setTab(name)}>
              {label}
            </button>
          ))}
        </div>
        <div className="panel" role="tabpanel">
          {tab === "verses" && (
            <>
              {quotation?.warning && <p className="warning pad">{quotation.warning}</p>}
              <Verses
                projectId={project.id}
                passages={doc.passages}
                selected={selected}
                duration={duration}
                now={now}
                onSelect={select}
                onChange={setPassage}
                onDelete={(id) => change((d) => ({ ...d, passages: d.passages.filter((x) => x.id !== id) }))}
                onAdd={add}
                onPlay={play}
              />
            </>
          )}
          {tab === "other" && (
            <NotShown
              suggestions={doc.suggestions}
              mentions={project.mentions}
              onTake={(s) => insert({ ...s, needsReview: false }, doc.suggestions.filter((x) => x.id !== s.id))}
              onAdd={add}
              onPlay={play}
            />
          )}
          {tab === "transcript" ? (
            <Transcript words={speech.words} time={time} onSeek={seek} />
          ) : (
            <button className="plain again" disabled={active(job)} onClick={async () => (await save()) && onAnalyze()}>
              Analyze the recording again
            </button>
          )}
        </div>
      </aside>
      {exporting && (
        <Export
          projectId={project.id}
          doc={doc}
          toCheck={toCheck}
          warning={quotation?.warning ?? ""}
          job={job}
          save={save}
          onJob={setJob}
          onConfirm={() => setTrim({ confirmed: true })}
          onClose={() => setExporting(false)}
        />
      )}
    </div>
  );
}
