import React from "react";
import { Loader2, X } from "lucide-react";

export default function SourcePreviewModal({ preview, loading, error, onClose }) {
  if (!preview && !loading && !error) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-2xl rounded-xl border border-slate-700 bg-slate-900 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3 border-b border-slate-800 bg-slate-950">
          <div>
            <h3 className="text-sm font-semibold text-white">
              {preview?.filename || "Source Preview"}
            </h3>
            {preview?.citation && (
              <span className="text-xs font-mono text-indigo-300">
                {preview.citation}
              </span>
            )}
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 max-h-[70vh] overflow-y-auto space-y-3 text-xs">
          {loading && (
            <div className="flex items-center justify-center py-10 text-slate-400 gap-2">
              <Loader2 className="w-4 h-4 animate-spin" />
              Loading source record...
            </div>
          )}

          {error && (
            <div className="p-3 rounded-lg bg-rose-950/40 border border-rose-500/40 text-rose-200">
              {error}
            </div>
          )}

          {preview && !loading && (
            <>
              <div className="flex flex-wrap gap-2 text-[11px] text-slate-300">
                <span className="px-2 py-0.5 rounded bg-slate-800">
                  Type: {preview.source_type}
                </span>
                {preview.page_number && (
                  <span className="px-2 py-0.5 rounded bg-slate-800">
                    Page: {preview.page_number}
                  </span>
                )}
                {preview.line_number && (
                  <span className="px-2 py-0.5 rounded bg-slate-800">
                    Line: {preview.line_number}
                  </span>
                )}
                {preview.timestamp_utc && (
                  <span className="px-2 py-0.5 rounded bg-slate-800">
                    UTC: {preview.timestamp_utc}
                  </span>
                )}
              </div>

              <pre className="whitespace-pre-wrap font-mono text-xs text-slate-200 bg-slate-950 p-4 rounded-lg border border-slate-800 leading-relaxed">
                {preview.content}
              </pre>
            </>
          )}
        </div>
      </div>
    </div>
  );
}