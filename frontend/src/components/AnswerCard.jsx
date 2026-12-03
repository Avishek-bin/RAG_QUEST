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

