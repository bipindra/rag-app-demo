const BASE = import.meta.env.VITE_API_BASE_URL ?? "";

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...init.headers },
    ...init,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`${res.status}: ${err}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

// ---- Types ----

export interface Source {
  id: number;
  name: string;
  source_type: "upload" | "url";
  url: string | null;
  meta: Record<string, unknown>;
  created_at: string;
}

export interface Document {
  id: number;
  source_id: number;
  filename: string;
  status: "pending" | "processing" | "indexed" | "failed";
  checksum: string | null;
  created_at: string;
}

export interface Job {
  id: number;
  job_type: string;
  status: "pending" | "running" | "completed" | "failed";
  payload: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface Conversation {
  id: number;
  title: string | null;
  created_at: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  citations: Citation[] | null;
  created_at: string;
}

export interface Citation {
  chunk_id: number;
  document_id: number;
  filename: string;
  score: number;
  snippet: string;
}

export interface ChatResponse {
  answer: string;
  citations: Citation[];
  conversation_id: number;
  message_id: number;
}

// ---- API functions ----

export const api = {
  // Sources
  listSources: () => request<Source[]>("/api/admin/sources"),
  createSource: (body: { name: string; source_type: string; url?: string }) =>
    request<Source>("/api/admin/sources", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteSource: (id: number) =>
    request<void>(`/api/admin/sources/${id}`, { method: "DELETE" }),

  // Documents
  listDocuments: (sourceId: number) =>
    request<Document[]>(`/api/admin/sources/${sourceId}/documents`),
  uploadDocument: (sourceId: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return fetch(`${BASE}/api/admin/sources/${sourceId}/documents`, {
      method: "POST",
      body: form,
    }).then((r) => {
      if (!r.ok) throw new Error(`Upload failed: ${r.status}`);
      return r.json() as Promise<Document>;
    });
  },
  triggerIndex: (documentId: number) =>
    request<{ job_id: number; document_id: number; message: string }>(
      `/api/admin/documents/${documentId}/index`,
      { method: "POST" }
    ),
  deleteDocument: (documentId: number) =>
    request<void>(`/api/admin/documents/${documentId}`, { method: "DELETE" }),

  // Jobs
  listJobs: (status?: string) =>
    request<Job[]>(`/api/admin/jobs${status ? `?status=${status}` : ""}`),
  getJob: (id: number) => request<Job>(`/api/admin/jobs/${id}`),

  // Chat
  chat: (query: string, conversationId?: number, sourceIds?: number[]) =>
    request<ChatResponse>("/api/chat", {
      method: "POST",
      body: JSON.stringify({
        query,
        conversation_id: conversationId ?? null,
        source_ids: sourceIds ?? null,
      }),
    }),
  listConversations: () => request<Conversation[]>("/api/conversations"),
  getMessages: (convId: number) =>
    request<ChatMessage[]>(`/api/conversations/${convId}/messages`),
};
