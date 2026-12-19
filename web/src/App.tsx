import { useCallback, useEffect, useState } from "react";
import { api, ApiError, message, type Project, projectPath } from "./api";
import { Problem } from "./common";
import { Prepare } from "./Prepare";
import { Review } from "./Review";
import { Settings } from "./Settings";
import { Start } from "./Start";

const here = () => window.location.hash.replace(/^#\/?/, "");
export const go = (place: string) => {
  window.location.hash = `/${place}`;
};

export function App() {
  const [place, setPlace] = useState(here);
  useEffect(() => {
    const change = () => setPlace(here());
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  if (place === "settings") return <Settings />;
  if (place.startsWith("video/")) return <Video key={place} id={decodeURIComponent(place.slice(6))} />;
  return <Start />;
}

function Video({ id }: { id: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [problem, setProblem] = useState("");
  const [again, setAgain] = useState(false);
  const load = useCallback(
    () =>
      api<Project>("GET", projectPath(id)).then(setProject, (e) =>
        setProblem(e instanceof ApiError && e.status === 404 ? "This video is not in the list now." : message(e)),
      ),
    [id],
  );
  useEffect(() => void load(), [load]);
  if (problem)
    return (
      <main className="page">
        <Problem text={problem} />
        <button onClick={() => go("")}>Back to all videos</button>
      </main>
    );
  if (!project) return <main className="page quiet">Loading…</main>;
  if (!project.ready || again)
    return (
      <Prepare
        project={project}
        onReady={async () => {
          await load();
          setAgain(false);
        }}
        onBack={again ? () => setAgain(false) : undefined}
      />
    );
  return <Review key={project.revision} project={project} onReload={load} onAnalyze={() => load().then(() => setAgain(true))} />;
}
