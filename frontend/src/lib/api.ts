// Typed API client for the EPC-AI backend.
// In Docker the browser calls the backend published on localhost:8000 (CORS
// enabled). Override with VITE_API_BASE if needed.

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export interface HealthResponse {
  status: string;
  service: string;
}

export interface DbHealthResponse {
  status: string;
  pgvector: boolean;
  tables: string[];
  migrated: boolean;
}

export interface Project {
  id: string;
  name: string;
  client: string | null;
  status: string;
}

export interface DocumentItem {
  document_id: string;
  filename: string;
  doc_type: string | null;
  status: string;
  chunk_count: number;
  uploaded_at: string | null;
}

export interface Citation {
  index: number;
  label: string;
  filename: string | null;
  page_num: number | null;
  doc_type: string | null;
  similarity: number;
}

export interface Finding {
  id: string;
  parameter: string;
  spec_value: string;
  submittal_value: string;
  severity: "CRITICAL" | "MAJOR" | "MINOR";
  verdict: "PASS" | "FAIL" | "REVIEW";
  note: string;
  spec_doc_id: string | null;
  submittal_doc_id: string | null;
  created_at: string | null;
}

export interface ComplianceSummary {
  total: number;
  passed: number;
  critical: number;
  major: number;
  compliance_score: number | null;
}

export interface ComplianceResult {
  findings: Finding[];
  summary: ComplianceSummary;
}

export interface ScheduleActivity {
  id: string;
  task_name: string | null;
  planned_start: string | null;
  planned_finish: string | null;
  actual_finish: string | null;
  risk_score: number | null;
  dependency: string | null;
}

export interface DashboardData {
  project: { id: string; name: string; client: string | null };
  health_score: number | null;
  compliance_score: number | null;
  schedule_score: number | null;
  document_count: number;
  critical_findings: number;
  major_findings: number;
  open_rfis: number;
  at_risk_activities: number;
  briefing: string;
  top_risk_activities: ScheduleActivity[];
}

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { credentials: "include" });
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText}`);
  }
  return (await res.json()) as T;
}

async function postJSON<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "include",
  });
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try {
      const data = await res.json();
      if (data?.detail) detail = data.detail;
    } catch {
      /* ignore parse errors */
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export type ChatEvent =
  | { type: "citations"; citations: Citation[] }
  | { type: "token"; text: string }
  | { type: "error"; message: string }
  | { type: "done"; answer: string };

// Stream a chat answer over SSE. EventSource only supports GET, so we POST and
// parse the `data:` frames off the response body reader ourselves.
async function streamChat(
  projectId: string,
  question: string,
  onEvent: (e: ChatEvent) => void
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ project_id: projectId, question }),
    credentials: "include",
  });
  if (!res.ok || !res.body) {
    throw new Error(`chat failed: ${res.status} ${res.statusText}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const handleFrame = (frame: string) => {
    const dataLine = frame.split("\n").find((l) => l.startsWith("data:"));
    if (!dataLine) return;
    const json = dataLine.slice(5).trim();
    if (!json) return;
    try {
      onEvent(JSON.parse(json) as ChatEvent);
    } catch (e) {
      console.warn("[streamChat] skipped malformed SSE frame:", e);
    }
  };

  for (;;) {
    const { value, done } = await reader.read();
    if (done) {
      // Drain any complete frame still sitting in the buffer — the final
      // event sometimes arrives without a trailing blank line before close.
      if (buffer.trim()) {
        for (const frame of buffer.replace(/\r\n/g, "\n").split("\n\n")) handleFrame(frame);
        buffer = "";
      }
      break;
    }
    buffer += decoder.decode(value, { stream: true });

    // SSE frames are separated by a blank line; each frame has `data:` lines.
    // sse-starlette emits \r\n line endings — normalise before splitting, or
    // no frames match and the stream renders as empty.
    const frames = buffer.replace(/\r\n/g, "\n").split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) handleFrame(frame);
  }
}

export const api = {
  base: API_BASE,
  health: () => getJSON<HealthResponse>("/api/health"),
  dbHealth: () => getJSON<DbHealthResponse>("/api/health/db"),
  authSession: () => getJSON<{ authenticated: boolean }>("/api/auth/session"),
  login: (secret: string) =>
    postJSON<{ authenticated: boolean }>("/api/auth/login", { secret }),
  logout: () =>
    postJSON<{ authenticated: boolean }>("/api/auth/logout", {}),

  listProjects: () => getJSON<Project[]>("/api/projects"),
  listDocuments: (projectId: string) =>
    getJSON<DocumentItem[]>(`/api/documents/${projectId}`),

  uploadDocument: async (projectId: string, file: File, docType?: string) => {
    const form = new FormData();
    form.append("project_id", projectId);
    if (docType) form.append("doc_type", docType);
    form.append("file", file);
    const res = await fetch(`${API_BASE}/api/documents/upload`, {
      method: "POST",
      body: form,
      credentials: "include",
    });
    if (!res.ok) {
      let detail = `upload failed: ${res.status} ${res.statusText}`;
      try {
        const data = await res.json();
        if (data?.detail) detail = data.detail;
      } catch {
        // Keep the HTTP failure visible when the response is not JSON.
      }
      throw new Error(detail);
    }
    return (await res.json()) as { document_id: string; status: string };
  },

  streamChat,

  runCompliance: (body: {
    project_id: string;
    spec_doc_id: string;
    submittal_doc_id: string;
    category: string;
  }) => postJSON<ComplianceResult>("/api/compliance/run", body),
  getCompliance: (projectId: string) =>
    getJSON<ComplianceResult>(`/api/compliance/${projectId}`),

  getDashboard: (projectId: string) =>
    getJSON<DashboardData>(`/api/dashboard/${projectId}`),
  getSchedule: (projectId: string) =>
    getJSON<{ activities: ScheduleActivity[] }>(`/api/schedule/${projectId}`),
};

// Cache the demo project id (first project) so pages don't each re-fetch.
let _projectPromise: Promise<Project | null> | null = null;
export function getDefaultProject(): Promise<Project | null> {
  if (!_projectPromise) {
    _projectPromise = api
      .listProjects()
      .then((ps) => ps[0] ?? null)
      .catch(() => null);
  }
  return _projectPromise;
}
