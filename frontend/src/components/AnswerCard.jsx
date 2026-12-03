import React from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  FileText,
  HelpCircle,
  Lightbulb,
  ShieldAlert,
} from "lucide-react";

const CITATION_REGEX = /(\[(?:DOC|SQL|LOG|EMAIL|SLACK):[^\]]+\])/g;

function TextWithCitations({ text, onCitationClick }) {
  const parts = String(text || "").split(CITATION_REGEX);
  return (
    <span>
      {parts.map((part, idx) => {
        if (part.match(CITATION_REGEX)) {
          return (
            <button
              key={idx}
              type="button"
              onClick={() => onCitationClick(part)}
              className="inline-flex items-center mx-0.5 px-1.5 py-0.5 rounded text-[11px] font-mono bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 hover:bg-indigo-500/35 transition-colors"
              title="Preview source"
            >
              {part}
            </button>
          );
        }
        return <React.Fragment key={idx}>{part}</React.Fragment>;
      })}
    </span>
  );
}

function SectionList({ title, icon: Icon, items, accentClass, onCitationClick }) {
  if (!items || items.length === 0) return null;
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
      <div className={`flex items-center gap-2 text-xs font-semibold uppercase tracking-wider mb-2.5 ${accentClass}`}>
        <Icon className="w-4 h-4" />
        {title}
      </div>
      <ul className="space-y-2 text-sm text-slate-200 leading-relaxed">
        {items.map((item, idx) => (
          <li key={idx} className="flex gap-2">
            <span className="text-slate-500 select-none">•</span>
            <div>
              <TextWithCitations text={item} onCitationClick={onCitationClick} />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function AnswerCard({ investigation, onCitationClick }) {
  if (!investigation) return null;
  const { answer, citation_validation: citVal, citations_used: citationsUsed } = investigation;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300">
              {investigation.investigation_id}
            </span>
            <span className="text-xs text-slate-400">
              {new Date(investigation.created_at).toLocaleString()}
            </span>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span className="px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-medium">
              Citation Accuracy: {Math.round((citVal?.citation_accuracy ?? 1) * 100)}% ({citationsUsed?.length ?? 0} verified)
            </span>
          </div>
        </div>

        <h2 className="text-base font-semibold text-white mb-2">
          {investigation.question}
        </h2>

        <div className="text-sm text-slate-200 leading-relaxed bg-slate-950/70 border border-slate-800/80 rounded-lg p-3.5">
          <TextWithCitations text={answer.summary} onCitationClick={onCitationClick} />
        </div>
      </div>

      {answer.conflicts_detected?.length > 0 && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-950/20 p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-rose-400 mb-2">
            <ShieldAlert className="w-4 h-4" />
            Discrepancies & Policy Conflicts Detected
          </div>
          <ul className="space-y-1.5 text-sm text-rose-100">
            {answer.conflicts_detected.map((c, idx) => (
              <li key={idx}>
                <TextWithCitations text={c} onCitationClick={onCitationClick} />
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3">
        <SectionList
          title="Verified Facts"
          icon={CheckCircle2}
          items={answer.verified_facts}
          accentClass="text-emerald-400"
          onCitationClick={onCitationClick}
        />
        <SectionList
          title="Calculations"
          icon={Calculator}
          items={answer.calculations}
          accentClass="text-sky-400"
          onCitationClick={onCitationClick}
        />
        <SectionList
          title="Supporting Evidence"
          icon={FileText}
          items={answer.supporting_evidence}
          accentClass="text-indigo-400"
          onCitationClick={onCitationClick}
        />
        <SectionList
          title="Inferences"
          icon={Lightbulb}
          items={answer.inferences}
          accentClass="text-amber-400"
          onCitationClick={onCitationClick}
        />
        <SectionList
          title="Unknown / Unresolved Information"
          icon={HelpCircle}
          items={answer.unknown_information}
          accentClass="text-slate-400"
          onCitationClick={onCitationClick}
        />
      </div>

      {citVal?.unverified_citations_removed?.length > 0 && (
        <div className="flex items-center gap-2 text-xs text-amber-300 bg-amber-950/30 border border-amber-500/30 rounded-lg p-3">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            Removed {citVal.unverified_citations_removed.length} unverified citation(s):{" "}
            {citVal.unverified_citations_removed.join(", ")}
          </span>
        </div>
      )}
    </div>
  );
}
