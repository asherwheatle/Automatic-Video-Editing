export type Caption = { ref: string; text: string; start: number; end: number };
export type Passage = {
  id: string;
  ref: string;
  start: number;
  end: number;
  confidence: number;
  needsReview: boolean;
  captions: Caption[];
};
export type Trim = { start: number; end: number; confirmed: boolean };
export type Quotation = { verses: number; part: number; warning: string };
export type Job = {
  id: string;
  kind: "analyze" | "export" | "gpu";
  state: "queued" | "running" | "done" | "failed" | "cancelled";
  stage: string;
  fraction: number;
  remaining: number | null;
  error: string;
  output?: string;
};
export type Project = {
  id: string;
  revision?: number;
  title: string;
  fileName: string;
  sourceExists: boolean;
  ready: boolean;
  edited?: boolean;
  bibleVersion: string;
  source: { duration: number };
  trim: Trim;
  passages: Passage[];
  suggestions: Passage[];
  mentions: { ref: string; time: number }[];
  quotation: Quotation;
  job: Job | null;
};
export type Listed = Pick<Project, "id" | "title" | "fileName" | "sourceExists" | "ready" | "job"> & {
  duration: number;
  changed: number;
};
export type UserSettings = {
  church: string;
  closing: string;
  logo: string;
  introVideo: string;
  outroVideo: string;
  introMusic: string;
  outroMusic: string;
  credits: string;
  noiseReduction: boolean;
  bible: string;
  outputFolder: string;
};
export type SettingsData = { settings: UserSettings; versions: string[]; outputFolder: string };
export type System = { version: string; gpu: "none" | "available" | "ready"; gpuSize: number; dataFolder: string; job: Job | null };
export type Speech = { words: [string, number, number][]; levels: number[] };

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(`/api/${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("The application is not running. Start it again, then reload this page.", 0);
  }
  const data = await answer.json().catch(() => null);
  if (!answer.ok) {
    const detail = data?.detail;
    throw new ApiError(typeof detail === "string" ? detail : `Something went wrong (${answer.status}).`, answer.status);
  }
  return data as T;
}

export const projectPath = (id: string) => `projects/${encodeURIComponent(id)}`;
export const message = (error: unknown) => (error instanceof Error ? error.message : String(error));

export function clock(seconds: number, tenths = false): string {
  const units = Math.round(Math.max(0, seconds) * 10);
  const s = Math.floor(units / 10);
  const pad = (n: number) => String(n).padStart(2, "0");
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor(s / 60) % 60;
  return (hours ? `${hours}:${pad(minutes)}` : `${minutes}`) + `:${pad(s % 60)}` + (tenths ? `.${units % 10}` : "");
}

/** Read `1:02:03.5`, `4:10` or `250`. Return null if it is not a time. */
export function readClock(text: string): number | null {
  if (!/^\s*(\d+:){0,2}\d+(\.\d+)?\s*$/.test(text)) return null;
  return text.split(":").reduce((sum, part) => sum * 60 + Number(part), 0);
}
