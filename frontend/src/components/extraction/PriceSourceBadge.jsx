import { Database, Globe, Cpu, FileText, User, AlertCircle, ExternalLink } from "lucide-react";

/**
 * PriceSourceBadge
 * -----------------
 * Renders a color-coded badge showing where a BOM item's price came from.
 *
 * Props:
 *   source      — "MASTER_DB" | "AI_WEB_SEARCH" | "GEMINI_FALLBACK" | "BOM_DOC" | "MANUAL" | null
 *   status      — "FOUND" | "AI_SUGGESTED" | "MANUAL_ENTERED" | "NOT_FOUND" | null
 *   confidence  — float 0-100 (shown only for AI sources)
 *   sourceUrl   — optional URL for AI_WEB_SEARCH results (opens in new tab)
 *   compact     — if true, show icon only (tooltip on hover)
 */
export default function PriceSourceBadge({
  source,
  status,
  confidence,
  sourceUrl,
  compact = false,
}) {
  const config = {
    MASTER_DB: {
      label: "Master DB",
      icon: Database,
      bg: "bg-emerald-50",
      border: "border-emerald-200",
      text: "text-emerald-700",
      dot: "bg-emerald-500",
      tip: "Price from SKU master catalogue",
    },
    AI_WEB_SEARCH: {
      label: "AI Web Search",
      icon: Globe,
      bg: "bg-violet-50",
      border: "border-violet-200",
      text: "text-violet-700",
      dot: "bg-violet-500",
      tip: "Price estimated via real web search + AI analysis",
    },
    GEMINI_FALLBACK: {
      label: "AI Estimate",
      icon: Cpu,
      bg: "bg-blue-50",
      border: "border-blue-200",
      text: "text-blue-700",
      dot: "bg-blue-400",
      tip: "Price estimated by Gemini AI (no web search — add SERPER_API_KEY for real search)",
    },
    BOM_DOC: {
      label: "BOM Document",
      icon: FileText,
      bg: "bg-amber-50",
      border: "border-amber-200",
      text: "text-amber-700",
      dot: "bg-amber-500",
      tip: "Price extracted directly from the uploaded BOM document",
    },
    MANUAL: {
      label: "Manual",
      icon: User,
      bg: "bg-sky-50",
      border: "border-sky-200",
      text: "text-sky-700",
      dot: "bg-sky-500",
      tip: "Price entered manually by the user",
    },
    NOT_FOUND: {
      label: "Price Missing",
      icon: AlertCircle,
      bg: "bg-red-50",
      border: "border-red-200",
      text: "text-red-600",
      dot: "bg-red-500",
      tip: "No price found — please enter manually",
    },
  };

  // Resolve which config to display
  const key =
    source && config[source]
      ? source
      : status === "NOT_FOUND" || !source
      ? "NOT_FOUND"
      : source;

  const cfg = config[key] || config.NOT_FOUND;
  const Icon = cfg.icon;

  const showConfidence =
    confidence != null &&
    confidence > 0 &&
    (source === "AI_WEB_SEARCH" || source === "GEMINI_FALLBACK");

  if (compact) {
    return (
      <span
        className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-xs font-medium ${cfg.bg} ${cfg.border} ${cfg.text}`}
        title={cfg.tip}
      >
        <Icon className="w-3 h-3" />
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full border text-xs font-medium ${cfg.bg} ${cfg.border} ${cfg.text} whitespace-nowrap`}
      title={cfg.tip}
    >
      <span className={`w-1.5 h-1.5 rounded-full ${cfg.dot} shrink-0`} />
      <Icon className="w-3 h-3 shrink-0" />
      <span>{cfg.label}</span>
      {showConfidence && (
        <span className="opacity-70">· {Math.round(confidence)}%</span>
      )}
      {sourceUrl && (
        <a
          href={sourceUrl}
          target="_blank"
          rel="noopener noreferrer"
          onClick={(e) => e.stopPropagation()}
          className="ml-0.5 hover:opacity-80"
          title={`View source: ${sourceUrl}`}
        >
          <ExternalLink className="w-2.5 h-2.5" />
        </a>
      )}
    </span>
  );
}
