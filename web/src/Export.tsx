import { useEffect, useRef, useState } from "react";
import { api, clock, type Job, message, projectPath } from "./api";
import { active, JobProgress, Problem, TitlePicture } from "./common";
import type { Doc } from "./document";

const INTRO_AND_OUTRO = 16;

type Props = {
  projectId: string;
  doc: Doc;
  toCheck: number;
  warning: string;
  job: Job | null;
  save: () => Promise<boolean>;
  onJob: (job: Job | null) => void;
  onConfirm: () => void;
  onClose: () => void;
};

export function Export({ projectId, doc, toCheck, warning, job, save, onJob, onConfirm, onClose }: Props) {
  const box = useRef<HTMLDialogElement>(null);
  const [problem, setProblem] = useState("");
  const [folder, setFolder] = useState("");
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    if (!box.current?.open) box.current?.showModal();
    api<{ outputFolder: string }>("GET", "settings").then((s) => setFolder(s.outputFolder), () => undefined);
  }, []);

  const start = async () => {
    setProblem("");
    setStarting(true);
    try {
      if (await save()) onJob(await api<Job>("POST", `${projectPath(projectId)}/export`));
      else setProblem("Your last changes are not saved, so the export did not start.");
    } catch (e) {
      setProblem(message(e));
    }
    setStarting(false);
  };

  return (
    <dialog ref={box} onClose={onClose} aria-label="Export">
      {active(job) ? (
        <>
          <h2>Exporting “{doc.title}”</h2>
          <JobProgress job={job!} />
          <p className="quiet">You can close this window and continue to work. Keep the application open and the computer on.</p>
          <button onClick={onClose}>Close window</button>
        </>
      ) : job?.state === "done" ? (
        <>
          <h2>Your video is ready</h2>
          <p className="path">{job.output}</p>
          <p>The text for the video description is in the .txt file next to it. Copy it into the description on YouTube: the music needs its credit.</p>
          <Problem text={problem} />
          <div className="row">
            <button className="main" onClick={() => api("POST", `jobs/${job.id}/reveal`).catch((e) => setProblem(message(e)))}>
              Show in folder
            </button>
            <button onClick={() => onJob(null)}>Export again</button>
            <button onClick={onClose}>Close</button>
          </div>
        </>
      ) : (
        <>
          <h2>Export the video</h2>
          <TitlePicture title={doc.title} />
          <ul className="checks">
            <li className={doc.trim.confirmed ? "ok" : "todo"}>
              {doc.trim.confirmed ? "Start and end are checked" : `Check the start (${clock(doc.trim.start)}) and the end (${clock(doc.trim.end)})`}
              {!doc.trim.confirmed && <button onClick={onConfirm}>They are right</button>}
            </li>
            <li className={toCheck ? "todo" : "ok"}>
              {toCheck ? `${toCheck} ${toCheck === 1 ? "verse is" : "verses are"} not checked` : `${doc.passages.length} Bible passages are shown`}
              {toCheck > 0 && <button onClick={onClose}>Check them</button>}
            </li>
          </ul>
          {warning && <p className="warning">{warning}</p>}
          <Problem text={problem || (job?.state === "failed" ? job.error : "")} />
          <p className="quiet path">
            Saved in {folder}. The finished video is about {clock(doc.trim.end - doc.trim.start + INTRO_AND_OUTRO)} long.
          </p>
          <div className="row">
            <button className="main" disabled={!doc.trim.confirmed || !doc.title.trim() || starting} onClick={start}>
              Export video
            </button>
            <button onClick={onClose}>Cancel</button>
          </div>
        </>
      )}
    </dialog>
  );
}
