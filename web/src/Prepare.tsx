import { useEffect, useState } from "react";
import { api, clock, type Job, message, type Project, projectPath, type SettingsData } from "./api";
import { go } from "./App";
import { active, JobProgress, Problem, TitlePicture, useJob } from "./common";

/** Type the title, then analyze the recording. */
export function Prepare({ project, onReady, onBack }: { project: Project; onReady: () => void; onBack?: () => void }) {
  const [title, setTitle] = useState(project.title);
  const [bible, setBible] = useState(project.bibleVersion);
  const [versions, setVersions] = useState<string[]>([project.bibleVersion]);
  const [problem, setProblem] = useState("");
  const [job, setJob] = useJob(project.job?.kind === "analyze" ? project.job : null, (j) => j.state === "done" && onReady());

  useEffect(() => {
    api<SettingsData>("GET", "settings").then((s) => setVersions(s.versions), () => undefined);
  }, []);

  const analyze = async () => {
    if (project.edited && !confirm("Analyze again?\n\nThis finds the verses again and replaces the changes you made to them.")) return;
    setProblem("");
    try {
      setJob(await api<Job>("POST", `${projectPath(project.id)}/analyze`, { title: title.trim(), bible }));
    } catch (e) {
      setProblem(message(e));
    }
  };

  const running = active(job);
  return (
    <main className="page narrow">
      <header>
        <button className="plain" onClick={() => (onBack && !running ? onBack() : go(""))}>
          ← {onBack && !running ? "Back to review" : "All videos"}
        </button>
        <h1>{project.fileName}</h1>
        <p className="quiet">{clock(project.source.duration)} long</p>
      </header>
      {!project.sourceExists && <Problem text="The recording is not in its folder now. Put it back, then try again." />}
      {running ? (
        <>
          <JobProgress job={job!} />
          <p className="quiet">You can close this page. The work continues while the application is open.</p>
        </>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            analyze();
          }}
        >
          <label>
            Sermon title
            <input value={title} onChange={(e) => setTitle(e.target.value)} autoFocus maxLength={300} required />
          </label>
          <TitlePicture title={title} />
          <label>
            Bible version for the captions
            <select value={bible} onChange={(e) => setBible(e.target.value)}>
              {versions.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </label>
          <Problem text={problem || (job?.state === "failed" ? job.error : "")} />
          {job?.state === "cancelled" && <p className="quiet">Stopped. The finished steps are saved, so it continues from there.</p>}
          <button className="main" disabled={!title.trim() || !project.sourceExists}>
            {job?.state === "cancelled" ? "Continue" : "Analyze"}
          </button>
        </form>
      )}
    </main>
  );
}
