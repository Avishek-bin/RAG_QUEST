import React, { useEffect, useState } from "react";
import { Loader2, Search, Sparkles } from "lucide-react";

import {
  fetchDatasetStats,
  fetchDocuments,
  fetchHealth,
  fetchHistory,
  fetchInvestigationById,
  previewSource,
  runInvestigation,
  triggerIngestion,
} from "./api/client";
import AnswerCard from "./components/AnswerCard";
import EvidencePanel from "./components/EvidencePanel";
import Sidebar from "./components/Slidebar";
import SourcePreviewModal from "./components/SourcePreviewModal";

const SAMPLE_PROMPTS = [
  "Which creator received a major Q3 payout despite failing mandatory onboarding requirements? How much was paid, and who approved it?",
  "Which cloud storage bucket caused the PII and SDK exposure? What files were inside it, and which security standard did it violate?",
];

const PIPELINE_STEPS = [
  "Planning & Entity Extraction",
  "Hybrid Retrieval (BM25 + Semantic MMR)",
  "Read-Only SQL & Telemetry Queries",
  "Cross-Source Entity Resolution",
  "Verification & Citation Validation",
];

export default function App() {
  const [health, setHealth] = useState(null);
  const [datasetStats, setDatasetStats] = useState(null);
  const [docStatus, setDocStatus] = useState(null);
  const [history, setHistory] = useState([]);

  const [question, setQuestion] = useState("");
  const [investigation, setInvestigation] = useState(null);
  const [loading, setLoading] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [error, setError] = useState("");

  const [previewState, setPreviewState] = useState({
    preview: null,
    loading: false,
    error: "",
  });

  async function refreshSidebarData() {
    try {
      const [h, stats, docs, hist] = await Promise.all([
        fetchHealth(),
        fetchDatasetStats(),
        fetchDocuments(),
        fetchHistory(),
      ]);
      setHealth(h);
      setDatasetStats(stats);
      setDocStatus(docs);
      setHistory(hist);
    } catch (err) {
      setError(
        err?.response?.data?.message ||
          "Unable to reach FastAPI backend on /api. Ensure uvicorn is running."
      );
    }
  }

  useEffect(() => {
    refreshSidebarData();
  }, []);

  async function handleIngest(force = false) {
    setIngesting(true);
    setError("");
    try {
      await triggerIngestion(force, true);
      await refreshSidebarData();
    } catch (err) {
      setError(err?.response?.data?.detail || "Ingestion failed.");
    } finally {
      setIngesting(false);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || loading) return;

    setLoading(true);
    setError("");
    try {
      const result = await runInvestigation(trimmed, 12, true);
      setInvestigation(result);
      const hist = await fetchHistory();
      setHistory(hist);
    } catch (err) {
      setError(err?.response?.data?.detail || "Investigation request failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectHistory(investigationId) {
    setLoading(true);
    setError("");
    try {
      const result = await fetchInvestigationById(investigationId);
      setInvestigation(result);
      setQuestion(result.question);
    } catch (err) {
      setError(err?.response?.data?.detail || "Failed to load investigation.");
    } finally {
      setLoading(false);
    }
  }

  async function handlePreviewCitation(citation, filename) {
    setPreviewState({ preview: null, loading: true, error: "" });
    try {
      const data = await previewSource({ citation, filename });
      setPreviewState({ preview: data, loading: false, error: "" });
    } catch (err) {
      setPreviewState({
        preview: null,
        loading: false,
        error: err?.response?.data?.detail || `Preview unavailable for ${citation || filename}`,
      });
    }
  }

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <Sidebar
        health={health}
        datasetStats={datasetStats}
        docStatus={docStatus}
        history={history}
        activeInvestigationId={investigation?.investigation_id}
        ingesting={ingesting}
        onNewInvestigation={() => {
          setInvestigation(null);
          setQuestion("");
          setError("");
        }}
        onIngest={handleIngest}
        onSelectHistory={handleSelectHistory}
      />

      <main className="flex-1 flex flex-col min-w-0">
        <header className="border-b border-slate-800 bg-slate-900/50 px-6 py-4">
          <form onSubmit={handleSubmit} className="max-w-6xl mx-auto flex gap-3">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask a multi-source business or security investigation question (e.g., CR-208, PAY-8801, S3 buckets)..."
                className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500"
              />
            </div>
            <button
              type="submit"
              disabled={loading || !question.trim()}
              className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-medium text-white flex items-center gap-2 transition-colors"
            >
              {loading ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Investigating...
                </>
              ) : (
                "Investigate"
              )}
            </button>
          </form>
        </header>

        <div className="flex-1 overflow-y-auto p-6">
          <div className="max-w-6xl mx-auto space-y-5">
            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-950/30 px-4 py-3 text-sm text-rose-200">
                {error}
              </div>
            )}

            {loading && (
              <div className="rounded-xl border border-indigo-500/30 bg-indigo-950/20 p-5 space-y-3">
                <div className="flex items-center gap-2 text-sm font-medium text-indigo-300">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Running Multi-Step Cross-Source Investigation...
                </div>
                <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
                  {PIPELINE_STEPS.map((label, idx) => (
                    <div
                      key={idx}
                      className="text-xs px-3 py-2 rounded-lg bg-slate-900/80 border border-slate-800 text-slate-300"
                    >
                      {idx + 1}. {label}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {!loading && !investigation && (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/40 p-8 text-center space-y-5">
                <div className="inline-flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-600/20 border border-indigo-500/40 text-indigo-400">
                  <Sparkles className="w-6 h-6" />
                </div>
                <div className="max-w-xl mx-auto space-y-2">
                  <h2 className="text-lg font-semibold text-white">
                    Enterprise Multi-Source Investigation Workspace
                  </h2>
                  <p className="text-sm text-slate-400">
                    Queries across MWI PDFs, DOCX checklists, SQLite tables, Slack threads,
                    emails, and cloud/payment/auth logs with read-only SQL guardrails and
                    verified source citations.
                  </p>
                </div>

                <div className="max-w-2xl mx-auto grid grid-cols-1 gap-2.5 text-left">
                  <div className="text-xs font-medium text-slate-400 uppercase tracking-wider">
                    Load an Evaluation Prompt into Query Box
                  </div>
                  {SAMPLE_PROMPTS.map((prompt, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setQuestion(prompt)}
                      className="p-3 rounded-xl border border-slate-800 bg-slate-950/70 hover:border-indigo-500/40 hover:bg-slate-900 text-xs text-slate-300 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {!loading && investigation && (
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
                <div className="lg:col-span-7">
                  <AnswerCard
                    investigation={investigation}
                    onCitationClick={(cit) => handlePreviewCitation(cit, null)}
                  />
                </div>
                <div className="lg:col-span-5">
                  <EvidencePanel
                    investigation={investigation}
                    onPreviewCitation={handlePreviewCitation}
                  />
                </div>
              </div>
            )}
          </div>
        </div>
      </main>

      <SourcePreviewModal
        preview={previewState.preview}
        loading={previewState.loading}
        error={previewState.error}
        onClose={() => setPreviewState({ preview: null, loading: false, error: "" })}
      />
    </div>
  );
}
