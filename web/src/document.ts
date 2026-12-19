import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { api, ApiError, message, type Passage, type Project, projectPath, type Quotation, type Trim } from "./api";

/** The parts of a project that the user can change. */
export type Doc = { title: string; trim: Trim; passages: Passage[]; suggestions: Passage[] };
type History = { past: Doc[]; now: Doc; future: Doc[]; key: string; time: number };
type Action = { type: "change"; make: (doc: Doc) => Doc; key: string; time: number } | { type: "undo" } | { type: "redo" };

function reduce(h: History, a: Action): History {
  if (a.type === "undo")
    return h.past.length ? { past: h.past.slice(0, -1), now: h.past[h.past.length - 1], future: [h.now, ...h.future], key: "", time: 0 } : h;
  if (a.type === "redo")
    return h.future.length ? { past: [...h.past, h.now], now: h.future[0], future: h.future.slice(1), key: "", time: 0 } : h;
  const now = a.make(h.now);
  if (now === h.now) return h;
  // Continuous typing or dragging is one step for undo.
  const same = a.key !== "" && a.key === h.key && a.time - h.time < 1500;
  return { past: same ? h.past : [...h.past.slice(-199), h.now], now, future: [], key: a.key, time: a.time };
}

export type SaveState = "saved" | "saving" | "failed" | "conflict";

export function useDocument(project: Project) {
  const [history, dispatch] = useReducer(reduce, project, (p): History => ({
    past: [],
    now: { title: p.title, trim: p.trim, passages: p.passages, suggestions: p.suggestions },
    future: [],
    key: "",
    time: 0,
  }));
  const [state, setState] = useState<SaveState>("saved");
  const [problem, setProblem] = useState("");
  const [quotation, setQuotation] = useState<Quotation>(project.quotation);
  const revision = useRef(project.revision ?? 0);
  const saved = useRef(history.now);
  const latest = useRef(history.now);
  latest.current = history.now;
  const working = useRef<Promise<boolean> | null>(null);

  /** Save the newest data. Return true when the server has all of it. */
  const save = useCallback(async (): Promise<boolean> => {
    while (working.current) await working.current;
    const doc = latest.current;
    if (doc === saved.current) {
      setState("saved");
      return true;
    }
    const run = async () => {
      setState("saving");
      try {
        const body: Record<string, unknown> = { revision: revision.current };
        for (const name of ["title", "trim", "passages", "suggestions"] as const)
          if (doc[name] !== saved.current[name]) body[name] = doc[name];
        const answer = await api<{ revision: number; quotation: Quotation }>("PATCH", projectPath(project.id), body);
        revision.current = answer.revision;
        saved.current = doc;
        setQuotation(answer.quotation);
        setProblem("");
        setState(latest.current === doc ? "saved" : "saving");
        return true;
      } catch (e) {
        setProblem(message(e));
        setState(e instanceof ApiError && e.status === 409 ? "conflict" : "failed");
        return false;
      } finally {
        working.current = null;
      }
    };
    working.current = run();
    const good = await working.current;
    return good && (latest.current === saved.current || save());
  }, [project.id]);

  useEffect(() => {
    if (state === "conflict") return;
    if (history.now !== saved.current) setState("saving");
    const timer = setTimeout(save, 500);
    return () => clearTimeout(timer);
  }, [history.now]);

  // If the save failed, try again until it is successful.
  useEffect(() => {
    if (state !== "failed") return;
    const timer = setInterval(save, 4000);
    return () => clearInterval(timer);
  }, [state, save]);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (latest.current !== saved.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      if (latest.current !== saved.current) void save();
    };
  }, [save]);

  const change = useCallback((make: (doc: Doc) => Doc, key = "") => dispatch({ type: "change", make, key, time: Date.now() }), []);
  return {
    doc: history.now,
    change,
    save,
    state,
    problem,
    quotation,
    undo: useCallback(() => dispatch({ type: "undo" }), []),
    redo: useCallback(() => dispatch({ type: "redo" }), []),
    canUndo: history.past.length > 0,
    canRedo: history.future.length > 0,
  };
}
