import { useEffect, useState } from "react";
import { api, type Job, message, type SettingsData, type System, type UserSettings } from "./api";
import { go } from "./App";
import { active, JobProgress, Problem, TitlePicture, useJob } from "./common";

const FILES: { name: "logo" | "introVideo" | "introMusic" | "outroVideo" | "outroMusic"; kind: string; label: string }[] = [
  { name: "logo", kind: "picture", label: "Logo" },
  { name: "introVideo", kind: "video", label: "Intro background" },
  { name: "introMusic", kind: "music", label: "Intro music" },
  { name: "outroVideo", kind: "video", label: "Outro background" },
  { name: "outroMusic", kind: "music", label: "Outro music" },
];

export function Settings() {
  const [data, setData] = useState<SettingsData | null>(null);
  const [text, setText] = useState({ church: "", closing: "", credits: "" });
  const [problem, setProblem] = useState("");
  const [saved, setSaved] = useState(false);
  const [version, setVersion] = useState(0);

  const show = (d: SettingsData) => {
    setData(d);
    setText({ church: d.settings.church, closing: d.settings.closing, credits: d.settings.credits });
  };
  const [system, setSystem] = useState<System | null>(null);
  const [gpuJob, setGpuJob] = useJob(null, () => api<System>("GET", "system").then(setSystem));
  const [bibleName, setVersionName] = useState("");
  const [bibleNote, setBibleNote] = useState("");
  useEffect(() => void api<SettingsData>("GET", "settings").then(show, (e) => setProblem(message(e))), []);
  useEffect(() => {
    api<System>("GET", "system").then((s) => {
      setSystem(s);
      if (active(s.job)) setGpuJob(s.job);
    }, () => undefined);
  }, []);
  const download = async () => {
    setProblem("");
    try {
      setGpuJob(await api<Job>("POST", "gpu"));
    } catch (e) {
      setProblem(message(e));
    }
  };
  const addBible = async () => {
    setProblem("");
    setBibleNote("");
    try {
      const answer = await api<{ versions: string[]; added: string | null; verses?: number }>("POST", "bibles", { version: bibleName });
      if (!answer.added || !data) return;
      setData({ ...data, versions: answer.versions });
      setBibleNote(`${answer.added} is added (${answer.verses?.toLocaleString()} verses). Select it before the analysis.`);
      setVersionName("");
    } catch (e) {
      setProblem(message(e));
    }
  };

  const save = async (change: Partial<UserSettings>) => {
    setProblem("");
    setSaved(false);
    try {
      show(await api<SettingsData>("PATCH", "settings", change));
      setSaved(true);
      setVersion((v) => v + 1);
    } catch (e) {
      setProblem(message(e));
    }
  };
  const pick = async (kind: string, name: keyof UserSettings) => {
    try {
      const { path } = await api<{ path: string | null }>("POST", `pick/${kind}`);
      if (path) save({ [name]: path });
    } catch (e) {
      setProblem(message(e));
    }
  };
  const ownMusic = data && (data.settings.introMusic || data.settings.outroMusic);
  const field = (name: keyof typeof text) => ({
    value: text[name],
    onChange: (e: { target: { value: string } }) => setText({ ...text, [name]: e.target.value }),
    onBlur: () => data && text[name] !== data.settings[name] && save({ [name]: text[name].trim() }),
  });

  return (
    <main className="page narrow">
      <header>
        <button className="plain" onClick={() => go("")}>
          ← All videos
        </button>
        <h1>Settings</h1>
        <p className="quiet" role="status">
          {saved ? "Saved. Your next export uses these settings." : "Changes save automatically."}
        </p>
      </header>
      <Problem text={problem} />
      {data && (
        <>
          <section className="fields">
            <h2>Intro and outro</h2>
            <TitlePicture key={version} title="Your sermon title" />
            <label>
              Church name
              <input placeholder="Gainesville International Christian Church" {...field("church")} />
            </label>
            <label>
              Outro text
              <input placeholder="THANK YOU" {...field("closing")} />
            </label>
            {FILES.map((f) => (
              <div className="file" key={f.name}>
                <div>
                  <strong>{f.label}</strong>
                  <span className="quiet">{data.settings[f.name] || "Supplied with the application"}</span>
                </div>
                {data.settings[f.name] && <button onClick={() => save({ [f.name]: "" })}>Use supplied</button>}
                <button onClick={() => pick(f.kind, f.name)}>Choose file</button>
              </div>
            ))}
            <label>
              Music credit
              <textarea rows={3} placeholder="Leave empty to use the supplied credit" {...field("credits")} />
              <span className={ownMusic && !data.settings.credits ? "warning" : "quiet"}>
                {ownMusic && !data.settings.credits
                  ? "You chose your own music. If its license asks for a credit, type it here."
                  : "Added to the text for the video description. The supplied music requires it."}
              </span>
            </label>
          </section>
          <section className="fields">
            <h2>Export</h2>
            <div className="file">
              <div>
                <strong>Folder for finished videos</strong>
                <span className="quiet">{data.outputFolder}</span>
              </div>
              <button onClick={() => pick("folder", "outputFolder")}>Choose folder</button>
            </div>
            <label className="check">
              <input type="checkbox" checked={data.settings.noiseReduction} onChange={(e) => save({ noiseReduction: e.target.checked })} />
              Reduce background noise
            </label>
            <label>
              Usual Bible version
              <select value={data.settings.bible} onChange={(e) => save({ bible: e.target.value })}>
                {data.versions.map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          </section>
          <section className="fields">
            <h2>Bible versions</h2>
            <p className="quiet">
              The Berean Standard Bible is supplied. To use a different version, for example the NIV, add a text file that you have
              permission to use. Each line has the reference, a tab and the verse: <code>John 3:16→For God so loved…</code>
            </p>
            <form
              className="row"
              onSubmit={(e) => {
                e.preventDefault();
                addBible();
              }}
            >
              <input aria-label="Name of the version" placeholder="Name, for example NIV" maxLength={10} value={bibleName} onChange={(e) => setVersionName(e.target.value)} />
              <button disabled={!bibleName.trim()}>Choose file</button>
            </form>
            {bibleNote && <p className="ok">{bibleNote}</p>}
          </section>
          {system && (
            <section className="fields">
              <h2>This computer</h2>
              {system.gpu === "ready" && <p>The analysis uses your NVIDIA graphics card.</p>}
              {system.gpu === "none" && <p>The analysis uses the processor. It takes longer than with an NVIDIA graphics card.</p>}
              {system.gpu === "available" &&
                (active(gpuJob) ? (
                  <JobProgress job={gpuJob!} />
                ) : (
                  <div className="file">
                    <div>
                      <strong>Use your NVIDIA graphics card</strong>
                      <span className="quiet">
                        The analysis is approximately 3 times faster, and it finds the verses better. This is a download of{" "}
                        {(system.gpuSize / 1e9).toFixed(1)} GB, one time only.
                      </span>
                      {gpuJob?.state === "failed" && <Problem text={gpuJob.error} />}
                    </div>
                    <button onClick={download}>Download</button>
                  </div>
                ))}
              <p className="quiet path">
                Version {system.version}. Your projects and settings are in {system.dataFolder}
              </p>
            </section>
          )}
        </>
      )}
    </main>
  );
}
