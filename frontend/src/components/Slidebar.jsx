import React from "react";
import {
  Activity,
  Database,
  FileStack,
  History,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";

export default function Sidebar({
  health,
  datasetStats,
  docStatus,
  history,
  activeInvestigationId,
  ingesting,
  onNewInvestigation,
  onIngest,
  onSelectHistory,
}) {
  const healthOk = health?.status === "ok";

  return (
    <aside className="w-80 shrink-0 border-r border-slate-800 bg-slate-900/70 flex flex-col h-screen">
      <div className="p-4 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-lg bg-indigo-600/20 border border-indigo-500/40 flex items-center justify-center text-indigo-400">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-sm font-semibold text-slate-100 tracking-tight">
              MWI Intelligence Agent
            </h1>
            <p className="text-xs text-slate-400">Enterprise Forensics & RAG</p>
          </div>
        </div>

        <button
          onClick={onNewInvestigation}
          className="mt-4 w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition-colors"
        >
          <Plus className="w-4 h-4" />
          New Investigation
        </button>
      </div>

      <div className="p-4 border-b border-slate-800 space-y-3 text-xs">
        <div className="flex items-center justify-between">
          <span className="text-slate-400 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5" />
            Backend Status
          </span>
          <span
            className={`px-2 py-0.5 rounded-full font-medium ${
              healthOk
                ? "bg-emerald-500/15 text-emerald-400 border border-emerald-500/30"
                : "bg-amber-500/15 text-amber-400 border border-amber-500/30"
            }`}
          >
            {health?.status ? health.status.toUpperCase() : "CONNECTING"}
          </span>
        </div>

        <div className="rounded-lg bg-slate-950/70 border border-slate-800 p-3 space-y-2">
          <div className="flex items-center justify-between text-slate-300 font-medium">
            <span className="flex items-center gap-1.5">
              <Database className="w-3.5 h-3.5 text-indigo-400" />
              Dataset & Index
            </span>
            <button
              onClick={() => onIngest(false)}
              disabled={ingesting}
              title="Run incremental ingestion"
              className="flex items-center gap-1 text-indigo-400 hover:text-indigo-300 disabled:opacity-50"
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${ingesting ? "animate-spin" : ""}`}
              />
              {ingesting ? "Syncing..." : "Sync"}
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2 pt-1">
            <div className="bg-slate-900 rounded p-2 border border-slate-800/80">
              <div className="text-slate-400 text-[11px]">Dataset Files</div>
              <div className="text-slate-100 font-semibold text-sm">
                {datasetStats?.total_files ?? "—"}
              </div>
            </div>
            <div className="bg-slate-900 rounded p-2 border border-slate-800/80">
              <div className="text-slate-400 text-[11px]">SQLite Rows</div>
              <div className="text-slate-100 font-semibold text-sm">
                {datasetStats?.database?.total_rows?.toLocaleString() ?? "—"}
              </div>
            </div>
            <div className="bg-slate-900 rounded p-2 border border-slate-800/80">
              <div className="text-slate-400 text-[11px]">Indexed Chunks</div>
              <div className="text-slate-100 font-semibold text-sm">
                {docStatus?.total_chunks?.toLocaleString() ?? "0"}
              </div>
            </div>
            <div className="bg-slate-900 rounded p-2 border border-slate-800/80">
              <div className="text-slate-400 text-[11px]">FAISS Vectors</div>
              <div className="text-slate-100 font-semibold text-sm">
                {docStatus?.total_vectors?.toLocaleString() ?? "0"}
              </div>
            </div>
          </div>

          {docStatus?.total_files === 0 && (
            <button
              onClick={() => onIngest(false)}
              disabled={ingesting}
              className="w-full mt-1 py-1.5 rounded bg-indigo-500/20 hover:bg-indigo-500/30 border border-indigo-500/40 text-indigo-300 font-medium flex items-center justify-center gap-1.5"
            >
              <FileStack className="w-3.5 h-3.5" />
              {ingesting ? "Ingesting Dataset..." : "Ingest Dataset Now"}
            </button>
          )}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3">
        <div className="flex items-center gap-1.5 px-1 pb-2 text-xs font-medium text-slate-400 uppercase tracking-wider">
          <History className="w-3.5 h-3.5" />
          Query History
        </div>

        {history.length === 0 ? (
          <div className="text-xs text-slate-500 px-2 py-4 text-center border border-dashed border-slate-800 rounded-lg">
            No investigations yet. Ask a question to begin.
          </div>
        ) : (
          <div className="space-y-1.5">
            {history.map((item) => {
              const active = item.investigation_id === activeInvestigationId;
              return (
                <button
                  key={item.investigation_id}
                  onClick={() => onSelectHistory(item.investigation_id)}
                  className={`w-full text-left p-2.5 rounded-lg border transition-colors ${
                    active
                      ? "bg-indigo-600/15 border-indigo-500/40 text-slate-100"
                      : "bg-slate-950/40 border-slate-800/80 text-slate-300 hover:bg-slate-800/60"
                  }`}
                >
                  <div className="text-xs font-medium line-clamp-2">
                    {item.question}
                  </div>
                  <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-400">
                    <span>{item.evidence_count} evidence</span>
                    <span>{item.citation_count} citations</span>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </div>
    </aside>
  );
}
