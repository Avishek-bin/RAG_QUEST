import React, { useState } from "react";
import {
  CheckCircle2,
  Database,
  ExternalLink,
  FileSearch,
  GitBranch,
  Layers,
} from "lucide-react";

const SOURCE_BADGE = {
  pdf: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  docx: "bg-blue-500/15 text-blue-300 border-blue-500/30",
  markdown: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
  text: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  email: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  slack: "bg-purple-500/15 text-purple-300 border-purple-500/30",
  sqlite: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  json: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  csv: "bg-lime-500/15 text-lime-300 border-lime-500/30",
  log: "bg-orange-500/15 text-orange-300 border-orange-500/30",
};

export default function EvidencePanel({ investigation, onPreviewCitation }) {
  const [tab, setTab] = useState("evidence");

  if (!investigation) return null;

  const { evidence = [], sql_results: sqlResults = [], resolved_entities: resolved = {}, steps = [] } =
    investigation;

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 flex flex-col overflow-hidden">
      <div className="flex border-b border-slate-800 bg-slate-950/60 px-2 pt-2 gap-1">
        {[
          { id: "evidence", label: `Evidence (${evidence.length})`, icon: FileSearch },
          { id: "sql", label: `SQL (${sqlResults.length})`, icon: Database },
          { id: "entities", label: "Entities", icon: GitBranch },
          { id: "steps", label: `Trace (${steps.length})`, icon: Layers },
        ].map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`flex items-center gap-1.5 px-3 py-2 text-xs font-medium rounded-t-lg border-b-2 transition-colors ${
                active
                  ? "border-indigo-500 text-indigo-300 bg-slate-900"
                  : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      <div className="p-4 max-h-[680px] overflow-y-auto space-y-3">
        {tab === "evidence" && (
          <>
            {evidence.length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">
                No evidence items retrieved.
              </div>
            ) : (
              evidence.map((ev) => (
                <div
                  key={ev.evidence_id}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] font-mono text-slate-400">
                        {ev.evidence_id}
                      </span>
                      <span
                        className={`text-[11px] px-2 py-0.5 rounded border font-medium uppercase ${
                          SOURCE_BADGE[ev.source_type] || SOURCE_BADGE.text
                        }`}
                      >
                        {ev.source_type}
                      </span>
                      <span className="text-xs font-medium text-slate-200">
                        {ev.source_name}
                      </span>
                    </div>
                    <button
                      onClick={() => onPreviewCitation(ev.citation, ev.source_name)}
                      className="flex items-center gap-1 text-[11px] font-mono text-indigo-300 hover:text-indigo-200 bg-indigo-500/15 px-2 py-0.5 rounded border border-indigo-500/30"
                    >
                      {ev.citation}
                      <ExternalLink className="w-3 h-3" />
                    </button>
                  </div>

                  <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-wrap line-clamp-4">
                    {ev.content}
                  </p>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                    <span>method: {ev.retrieval_method}</span>
                    <span>score: {ev.score}</span>
                  </div>
                </div>
              ))
            )}
          </>
        )}

        {tab === "sql" && (
          <>
            {sqlResults.length === 0 ? (
              <div className="text-xs text-slate-500 py-8 text-center">
                No SQL queries executed for this investigation.
              </div>
            ) : (
              sqlResults.map((res, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-emerald-400">
                      Target: {res.database}
                    </span>
                    <span className="text-slate-400">
                      {res.row_count} row(s){res.truncated ? " (truncated)" : ""}
                    </span>
                  </div>
                  <pre className="text-[11px] font-mono text-slate-300 bg-slate-900 p-2 rounded border border-slate-800 overflow-x-auto">
                    {res.sql}
                  </pre>
                  {res.error && (
                    <div className="text-xs text-rose-400">Error: {res.error}</div>
                  )}
                  {res.rows?.length > 0 && (
                    <div className="overflow-x-auto border border-slate-800 rounded">
                      <table className="min-w-full text-[11px] text-left">
                        <thead className="bg-slate-900 text-slate-300">
                          <tr>
                            {res.columns.map((col) => (
                              <th key={col} className="px-2.5 py-1.5 font-medium whitespace-nowrap">
                                {col}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/70">
                          {res.rows.slice(0, 20).map((row, rIdx) => (
                            <tr key={rIdx} className="hover:bg-slate-900/50">
                              {res.columns.map((col) => (
                                <td key={col} className="px-2.5 py-1.5 text-slate-300 whitespace-nowrap">
                                  {row[col] !== null && row[col] !== undefined
                                    ? String(row[col])
                                    : "—"}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ))
            )}
          </>
        )}

        {tab === "entities" && (
          <div className="space-y-3 text-xs">
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <div className="font-semibold text-slate-300 mb-2">
                Resolved Employees ({Object.keys(resolved.employees || {}).length})
              </div>
              <pre className="text-[11px] font-mono text-slate-300 overflow-x-auto">
                {JSON.stringify(resolved.employees || {}, null, 2)}
              </pre>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <div className="font-semibold text-slate-300 mb-2">
                Resolved Creators ({Object.keys(resolved.creators || {}).length})
              </div>
              <pre className="text-[11px] font-mono text-slate-300 overflow-x-auto">
                {JSON.stringify(resolved.creators || {}, null, 2)}
              </pre>
            </div>
            {resolved.buckets?.length > 0 && (
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="font-semibold text-slate-300 mb-1.5">
                  Cloud Buckets
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {resolved.buckets.map((b) => (
                    <span
                      key={b}
                      className="px-2 py-0.5 rounded bg-teal-500/15 text-teal-300 border border-teal-500/30 font-mono"
                    >
                      {b}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "steps" && (
          <div className="space-y-2">
            {steps.map((s) => (
              <div
                key={s.step_number}
                className="flex items-start justify-between gap-3 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs"
              >
                <div className="flex items-start gap-2.5">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                  <div>
                    <div className="font-medium text-slate-200">
                      Step {s.step_number}: {s.name}
                    </div>
                    <div className="text-slate-400 mt-0.5">{s.detail}</div>
                  </div>
                </div>
                <span className="font-mono text-[11px] text-slate-400 shrink-0">
                  {s.duration_ms} ms
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}