import { useEffect, useRef, useState } from "react";
import { api, clock, type Job, readClock } from "./api";

const STAGES: Record<string, string> = {
  sound: "Reading the sound",
  transcript: "Writing down the speech",
  verses: "Finding the Bible verses",
  preview: "Making a preview video",
  model: "Downloading the speech model (one time only)",
  gpu: "Downloading the NVIDIA libraries",
  loudness: "Measuring the volume",
  video: "Making the video",
};

export const active = (job: Job | null | undefined) => job?.state === "queued" || job?.state === "running";

/** Follow a job until it finishes. */
export function useJob(first: Job | null, done: (job: Job) => void): [Job | null, (job: Job | null) => void] {
  const [job, setJob] = useState(first);
  const finish = useRef(done);
  finish.current = done;
  const id = active(job) ? job!.id : null;
  useEffect(() => {
    if (!id) return;
    let stop = false;
    const timer = setInterval(async () => {
      const next = await api<Job>("GET", `jobs/${id}`).catch(() => null);
      if (stop || !next) return;
      setJob(next);
      if (!active(next)) {
        stop = true;
        clearInterval(timer);
        finish.current(next);
      }
    }, 800);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, [id]);
  return [job, setJob];
}

export function JobProgress({ job }: { job: Job }) {
  const [stopping, setStopping] = useState(false);
  const percent = Math.floor(job.fraction * 100);
  const left = job.remaining;
  return (
    <div className="job">
      <div className="row between">
        <strong>{job.state === "queued" ? "Waiting for another video to finish" : STAGES[job.stage] ?? "Starting"}</strong>
        <span className="quiet">{percent}%</span>
      </div>
      <progress value={job.fraction} max={1} aria-label="Progress" />
      <div className="row between">
        <span className="quiet">
          {left === null ? "Estimating the time left…" : left < 60 ? "Less than a minute left" : `About ${Math.round(left / 60)} min left`}
        </span>
        <button
          disabled={stopping}
          onClick={() => {
            setStopping(true);
            api("POST", `jobs/${job.id}/cancel`).catch(() => setStopping(false));
          }}
        >
          {stopping ? "Stopping…" : "Cancel"}
        </button>
      </div>
    </div>
  );
}

export function Problem({ text }: { text: string }) {
  return text ? (
    <p className="problem" role="alert">
      {text}
    </p>
  ) : null;
}

/** A time that the user can type. An incorrect time goes back to the last correct one. */
export function TimeField(props: { label: string; value: number; min?: number; max?: number; onChange: (value: number) => void }) {
  const { label, value, min = 0, max = Infinity, onChange } = props;
  const [text, setText] = useState(clock(value, true));
  useEffect(() => setText(clock(value, true)), [value]);
  const accept = () => {
    const time = readClock(text);
    if (time !== null && time >= min && time <= max && text !== clock(value, true)) onChange(time);
    else setText(clock(value, true));
  };
  return (
    <input
      className="time"
      aria-label={label}
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={accept}
      onKeyDown={(e) => {
        if (e.key === "Enter") e.currentTarget.blur();
        if (e.key === "Escape") setText(clock(value, true));
      }}
    />
  );
}

/** The picture of the intro. It waits until the user stops typing. */
export function TitlePicture({ title }: { title: string }) {
  const [picture, setPicture] = useState<{ url: string; error: string }>({ url: "", error: "" });
  useEffect(() => {
    if (!title.trim()) return setPicture({ url: "", error: "" });
    const stop = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const answer = await fetch(`/api/title.png?title=${encodeURIComponent(title)}`, { signal: stop.signal });
        if (answer.ok) {
          const url = URL.createObjectURL(await answer.blob());
          setPicture({ url, error: "" });
        } else setPicture({ url: "", error: (await answer.json()).detail });
      } catch {
        /* a newer title replaced this one */
      }
    }, 500);
    return () => {
      clearTimeout(timer);
      stop.abort();
    };
  }, [title]);
  useEffect(() => () => URL.revokeObjectURL(picture.url), [picture.url]);
  return (
    <div className="title-picture">
      {picture.url ? <img src={picture.url} alt={`Intro with the title ${title}`} /> : <span>{picture.error || (title.trim() ? "Drawing the intro…" : "Type a title to see the intro")}</span>}
    </div>
  );
}

type Update = { version: string; update: { version: string; url: string } | null };

/** Says when a newer version is on the Releases page. Nothing without the internet. */
export function UpdateNotice() {
  const [found, setFound] = useState<Update["update"]>(null);
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    api<Update>("GET", "update").then((u) => setFound(u.update), () => undefined);
  }, []);
  if (!found || hidden) return null;
  return (
    <p className="update row" role="status">
      <span>
        Sermon Editor {found.version} is available. Download and run the new installer. Your videos and settings stay.
      </span>
      <a href={found.url} target="_blank" rel="noreferrer">
        Download
      </a>
      <button className="plain" onClick={() => setHidden(true)} aria-label="Hide the update notice">
        Later
      </button>
    </p>
  );
}
