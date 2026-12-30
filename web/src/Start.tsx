import { useEffect, useState } from "react";
import { api, clock, type Listed, message, projectPath } from "./api";
import { go } from "./App";
import { active, Problem, UpdateNotice } from "./common";

function status(p: Listed): string {
  if (active(p.job)) return `${p.job!.kind === "analyze" ? "Analyzing" : "Exporting"}, ${Math.floor(p.job!.fraction * 100)}%`;
  if (!p.sourceExists) return "Video file is missing";
  if (p.job?.kind === "export" && p.job.state === "done") return "Exported";
  return p.ready ? "Ready to review" : "Not analyzed";
}

export function Start() {
  const [list, setList] = useState<Listed[] | null>(null);
  const [problem, setProblem] = useState("");
  const [choosing, setChoosing] = useState(false);

  const load = () => api<Listed[]>("GET", "projects").then(setList, (e) => setProblem(message(e)));
  useEffect(() => {
    load();
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, []);

  const choose = async () => {
    setProblem("");
    setChoosing(true);
    try {
      const { id } = await api<{ id: string | null }>("POST", "projects", {});
      if (id) go(`video/${encodeURIComponent(id)}`);
    } catch (e) {
      setProblem(message(e));
    }
    setChoosing(false);
  };

  const [stopped, setStopped] = useState(false);
  const quit = async () => {
    try {
      await api("POST", "quit");
      setStopped(true);
    } catch (e) {
      setProblem(message(e));
    }
  };

  const remove = async (p: Listed) => {
    if (!confirm(`Remove "${p.title || p.fileName}" from the list?\n\nYour verse changes will be lost. The original recording and exported videos stay.`)) return;
    await api("DELETE", projectPath(p.id)).catch((e) => setProblem(message(e)));
    load();
  };

  if (stopped)
    return (
      <main className="page narrow">
        <h1>Sermon editor is closed</h1>
        <p>You can close this browser tab. To use the application again, start it from the Start menu or the desktop.</p>
      </main>
    );
  return (
    <main className="page">
      <header className="row between">
        <h1>Sermon editor</h1>
        <div className="row">
          <button onClick={() => go("settings")}>Settings</button>
          <button onClick={quit}>Quit</button>
        </div>
      </header>
      <UpdateNotice />
      <section className="choose">
        <div>
          <h2>Edit a new recording</h2>
          <p>Adds the intro, outro, music and Bible verses, trims the ends and levels the sound.</p>
        </div>
        <button className="main" onClick={choose} disabled={choosing}>
          {choosing ? "Waiting for you to choose…" : "Choose video"}
        </button>
      </section>
      <Problem text={problem} />
      {list && list.length > 0 && (
        <section>
          <h2>Your videos</h2>
          <ul className="videos">
            {list.map((p) => (
              <li key={p.id}>
                <a href={`#/video/${encodeURIComponent(p.id)}`}>
                  <strong>{p.title || p.fileName}</strong>
                  <span className="quiet">
                    {p.title ? `${p.fileName} · ` : ""}
                    {clock(p.duration)}
                  </span>
                </a>
                <span className={p.sourceExists ? "state" : "state bad"}>{status(p)}</span>
                <button className="plain" onClick={() => remove(p)} disabled={active(p.job)} aria-label={`Remove ${p.title || p.fileName}`}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
