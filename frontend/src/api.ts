export type Evidence = { id: string; text: string; section: string; source: string; score: number };

export type Match = {
  requirement: string;
  kind: "must" | "nice";
  covered: boolean;
  reason: string;
  evidence: Evidence[];
};

export type Bullet = { text: string; evidence_ids: string[]; evidence: Evidence[] };

export type Critique = { round: number; approved: boolean; issues: string[]; instructions: string };

export type Application = {
  id: number;
  created_at: string;
  role_title: string;
  company: string;
  match_score: number;
  status: string;
  job_description: string;
  analysis: {
    role_title: string;
    company: string;
    seniority: string;
    must_have: string[];
    nice_to_have: string[];
    responsibilities: string[];
    keywords: string[];
  };
  matches: Match[];
  gaps: string[];
  draft: { summary: string; bullets: Bullet[]; cover_note: string };
  critiques: Critique[];
  approved: boolean;
  revisions: number;
  trace: string[];
  latency_ms: number;
};

export type ApplicationRow = Pick<Application, "id" | "created_at" | "role_title" | "company" | "match_score" | "status">;

export const STATUSES = ["drafted", "applied", "interviewing", "offer", "rejected"];

const BASE = import.meta.env.VITE_API_URL ?? "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) throw new Error(`${res.status}: ${await res.text()}`);
  return res.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  create: (job_description: string) => request<Application>("/api/applications", json("POST", { job_description })),
  list: () => request<ApplicationRow[]>("/api/applications"),
  get: (id: number) => request<Application>(`/api/applications/${id}`),
  setStatus: (id: number, status: string) => request(`/api/applications/${id}`, json("PATCH", { status })),
  remove: (id: number) => request(`/api/applications/${id}`, { method: "DELETE" }),
  exportUrl: (id: number) => `${BASE}/api/applications/${id}/export.md`,
  profile: () => request<{ count: number; evidence: Evidence[] }>("/api/profile"),
  uploadProfile: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ file: string; evidence_items: number }>("/api/profile", { method: "POST", body: form });
  },
  samples: () => request<{ name: string; text: string }[]>("/api/samples"),
  health: () => request<{ llm: string; profile_items: number }>("/health"),
};
