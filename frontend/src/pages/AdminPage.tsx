import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api, Document, Source } from "../api/client";
import JobsTable from "../components/JobsTable";

// ---- Sidebar nav ----

function AdminNav() {
  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `block px-3 py-2 rounded text-sm font-medium ${
      isActive ? "bg-indigo-100 text-indigo-700" : "text-gray-700 hover:bg-gray-100"
    }`;
  return (
    <nav className="w-48 flex-shrink-0 border-r border-gray-200 p-4 space-y-1">
      <NavLink to="/admin/sources" className={linkClass}>Sources</NavLink>
      <NavLink to="/admin/jobs" className={linkClass}>Jobs</NavLink>
    </nav>
  );
}

// ---- Sources list ----

function SourcesList() {
  const qc = useQueryClient();
  const { data: sources = [], isLoading } = useQuery({
    queryKey: ["sources"],
    queryFn: api.listSources,
  });
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");

  const createMut = useMutation({
    mutationFn: () =>
      api.createSource({ name, source_type: url ? "url" : "upload", url: url || undefined }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sources"] });
      setShowForm(false);
      setName("");
      setUrl("");
    },
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteSource(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["sources"] }),
  });

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-gray-900">Sources</h2>
        <button
          onClick={() => setShowForm((s) => !s)}
          className="px-3 py-1.5 text-sm bg-indigo-600 text-white rounded-md hover:bg-indigo-700"
        >
          + New source
        </button>
      </div>

      {showForm && (
        <div className="mb-4 p-4 bg-white border border-gray-200 rounded-lg shadow-sm space-y-3">
          <input
            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm"
            placeholder="Source name *"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <input
            className="w-full border border-gray-300 rounded-md px-3 py-2 text-sm"
            placeholder="URL (optional — for url-type sources)"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <div className="flex gap-2">
            <button
              disabled={!name || createMut.isPending}
              onClick={() => createMut.mutate()}
              className="px-3 py-1.5 text-sm bg-indigo-600 text-white rounded-md hover:bg-indigo-700 disabled:opacity-50"
            >
              {createMut.isPending ? "Creating…" : "Create"}
            </button>
            <button
              onClick={() => setShowForm(false)}
              className="px-3 py-1.5 text-sm text-gray-600 border border-gray-300 rounded-md hover:bg-gray-50"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {isLoading ? (
        <p className="text-sm text-gray-500">Loading…</p>
      ) : sources.length === 0 ? (
        <p className="text-sm text-gray-500">No sources yet. Create one to get started.</p>
      ) : (
        <div className="space-y-2">
          {sources.map((s) => (
            <SourceRow
              key={s.id}
              source={s}
              onDelete={() => deleteMut.mutate(s.id)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function SourceRow({ source, onDelete }: { source: Source; onDelete: () => void }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="bg-white border border-gray-200 rounded-lg shadow-sm">
      <div
        className="flex items-center justify-between px-4 py-3 cursor-pointer hover:bg-gray-50"
        onClick={() => setOpen((o) => !o)}
      >
        <div>
          <span className="font-medium text-gray-900">{source.name}</span>
          <span className="ml-2 text-xs text-gray-400 uppercase">{source.source_type}</span>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-gray-400">
            {new Date(source.created_at).toLocaleDateString()}
          </span>
          <button
            onClick={(e) => { e.stopPropagation(); onDelete(); }}
            className="text-xs text-red-500 hover:text-red-700"
          >
            Delete
          </button>
          <span className="text-gray-400 text-xs">{open ? "▲" : "▼"}</span>
        </div>
      </div>
      {open && <SourceDocuments sourceId={source.id} />}
    </div>
  );
}

// ---- Documents panel ----

function SourceDocuments({ sourceId }: { sourceId: number }) {
  const qc = useQueryClient();
  const { data: docs = [], isLoading } = useQuery({
    queryKey: ["documents", sourceId],
    queryFn: () => api.listDocuments(sourceId),
  });

  const uploadMut = useMutation({
    mutationFn: (file: File) => api.uploadDocument(sourceId, file),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents", sourceId] }),
  });

  const indexMut = useMutation({
    mutationFn: (docId: number) => api.triggerIndex(docId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents", sourceId] });
      qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const deleteMut = useMutation({
    mutationFn: (docId: number) => api.deleteDocument(docId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["documents", sourceId] }),
  });

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) uploadMut.mutate(file);
    e.target.value = "";
  };

  return (
    <div className="border-t border-gray-100 px-4 py-3 bg-gray-50">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-gray-700">Documents</h3>
        <label className="px-3 py-1 text-xs bg-white border border-gray-300 rounded-md cursor-pointer hover:bg-gray-50 text-gray-700">
          {uploadMut.isPending ? "Uploading…" : "Upload file"}
          <input
            type="file"
            className="hidden"
            accept=".txt,.md,.pdf"
            onChange={handleFileChange}
            disabled={uploadMut.isPending}
          />
        </label>
      </div>

      {isLoading ? (
        <p className="text-xs text-gray-500">Loading…</p>
      ) : docs.length === 0 ? (
        <p className="text-xs text-gray-500">No documents uploaded yet.</p>
      ) : (
        <table className="w-full text-xs">
          <thead>
            <tr className="text-gray-500 border-b border-gray-200">
              <th className="text-left py-1 font-medium">Filename</th>
              <th className="text-left py-1 font-medium">Status</th>
              <th className="text-right py-1 font-medium">Actions</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((doc) => (
              <DocumentRow
                key={doc.id}
                doc={doc}
                onIndex={() => indexMut.mutate(doc.id)}
                onDelete={() => deleteMut.mutate(doc.id)}
                indexing={indexMut.isPending}
              />
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

const STATUS_COLORS: Record<string, string> = {
  pending: "text-yellow-600 bg-yellow-50",
  processing: "text-blue-600 bg-blue-50",
  indexed: "text-green-700 bg-green-50",
  failed: "text-red-600 bg-red-50",
};

function DocumentRow({
  doc,
  onIndex,
  onDelete,
  indexing,
}: {
  doc: Document;
  onIndex: () => void;
  onDelete: () => void;
  indexing: boolean;
}) {
  return (
    <tr className="border-b border-gray-100 last:border-0">
      <td className="py-1.5 text-gray-800">{doc.filename}</td>
      <td className="py-1.5">
        <span className={`px-1.5 py-0.5 rounded text-xs font-medium ${STATUS_COLORS[doc.status] ?? ""}`}>
          {doc.status}
        </span>
      </td>
      <td className="py-1.5 text-right space-x-2">
        <button
          onClick={onIndex}
          disabled={indexing || doc.status === "processing"}
          className="text-indigo-600 hover:text-indigo-800 disabled:opacity-40"
        >
          {doc.status === "indexed" ? "Re-index" : "Index"}
        </button>
        <button onClick={onDelete} className="text-red-500 hover:text-red-700">
          Delete
        </button>
      </td>
    </tr>
  );
}

// ---- Page shell ----

export default function AdminPage() {
  return (
    <div className="max-w-7xl mx-auto flex min-h-[calc(100vh-56px)]">
      <AdminNav />
      <div className="flex-1 p-6">
        <Routes>
          <Route index element={<SourcesList />} />
          <Route path="sources" element={<SourcesList />} />
          <Route path="jobs" element={<JobsTable />} />
        </Routes>
      </div>
    </div>
  );
}
