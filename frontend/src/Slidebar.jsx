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

      
    </aside>
  );
}
