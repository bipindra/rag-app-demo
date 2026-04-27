import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, Job } from "../api/client";

const STATUS_COLORS: Record<string, string> = {
  pending: "text-yellow-700 bg-yellow-50 border-yellow-200",
  running: "text-blue-700 bg-blue-50 border-blue-200",
  completed: "text-green-700 bg-green-50 border-green-200",
  failed: "text-red-700 bg-red-50 border-red-200",
};

function StatusBadge({ status }: { status: string }) {
  return (
    <span
      className={`px-2 py-0.5 text-xs font-medium rounded border ${
        STATUS_COLORS[status] ?? "bg-gray-50 text-gray-700 border-gray-200"
      }`}
    >
      {status}
    </span>
  );
}

export default function JobsTable() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState("");

  const { data: jobs = [], isLoading, dataUpdatedAt } = useQuery({
    queryKey: ["jobs", filter],
    queryFn: () => api.listJobs(filter || undefined),
    refetchInterval: 5000,
  });

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-gray-900">Job Monitor</h2>
        <div className="flex items-center gap-3">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="text-sm border border-gray-300 rounded-md px-2 py-1.5 bg-white"
          >
            <option value="">All statuses</option>
            <option value="pending">Pending</option>
            <option value="running">Running</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
          </select>
          <button
            onClick={() => qc.invalidateQueries({ queryKey: ["jobs"] })}
            className="text-sm text-indigo-600 hover:text-indigo-800"
          >
            Refresh
          </button>
        </div>
      </div>

      {isLoading ? (
        <p className="text-sm text-gray-500">Loading…</p>
      ) : jobs.length === 0 ? (
        <p className="text-sm text-gray-500">No jobs found.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="bg-gray-100 text-gray-600 text-left text-xs uppercase tracking-wide">
                <th className="px-3 py-2 rounded-tl">ID</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Created</th>
                <th className="px-3 py-2">Finished</th>
                <th className="px-3 py-2 rounded-tr">Error</th>
              </tr>
            </thead>
            <tbody className="bg-white divide-y divide-gray-100">
              {jobs.map((job) => (
                <JobRow key={job.id} job={job} />
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="mt-2 text-xs text-gray-400">
        Auto-refreshes every 5s · Last updated:{" "}
        {dataUpdatedAt ? new Date(dataUpdatedAt).toLocaleTimeString() : "—"}
      </p>
    </div>
  );
}

function JobRow({ job }: { job: Job }) {
  const [expanded, setExpanded] = useState(false);

  return (
    <>
      <tr
        className="hover:bg-gray-50 cursor-pointer"
        onClick={() => setExpanded((e) => !e)}
      >
        <td className="px-3 py-2 font-mono text-gray-500">{job.id}</td>
        <td className="px-3 py-2 text-gray-800">{job.job_type}</td>
        <td className="px-3 py-2">
          <StatusBadge status={job.status} />
        </td>
        <td className="px-3 py-2 text-gray-500 text-xs">
          {new Date(job.created_at).toLocaleString()}
        </td>
        <td className="px-3 py-2 text-gray-500 text-xs">
          {job.finished_at ? new Date(job.finished_at).toLocaleString() : "—"}
        </td>
        <td className="px-3 py-2 text-red-600 text-xs max-w-xs truncate">
          {job.error ?? "—"}
        </td>
      </tr>
      {expanded && (
        <tr className="bg-gray-50">
          <td colSpan={6} className="px-4 py-3">
            <div className="text-xs text-gray-700 space-y-2">
              <div>
                <span className="font-medium">Payload:</span>{" "}
                <code className="bg-gray-100 px-1 rounded">
                  {JSON.stringify(job.payload)}
                </code>
              </div>
              {job.result && (
                <div>
                  <span className="font-medium">Result:</span>{" "}
                  <code className="bg-gray-100 px-1 rounded">
                    {JSON.stringify(job.result)}
                  </code>
                </div>
              )}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
