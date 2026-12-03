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

