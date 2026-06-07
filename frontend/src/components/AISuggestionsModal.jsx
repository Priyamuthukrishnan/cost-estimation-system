import { useState } from "react";
import { X, Sparkles, Check, Pencil, ExternalLink, Globe, Cpu, AlertCircle, Save } from "lucide-react";
import { formatCurrency } from "../utils/formatters";
import { acceptAISuggestion, rejectAISuggestion, updateBOMItemPrice } from "../services/rfqService";

/**
 * AISuggestionsModal
 * -------------------
 * Displays AI-generated price suggestions with full audit info.
 * Users can Accept (confirm AI price), Edit (override with custom value), or Reject.
 *
 * Props:
 *   onClose           — close handler
 *   aiSuggestedItems  — array of normalised suggestion objects
 *   onAccept          — (id) → void  (called AFTER API success)
 *   onReject          — (id) → void  (called AFTER API success)
 *   onPriceOverride   — (bomItemId, newPrice) → void (called after manual override)
 */
export default function AISuggestionsModal({
  onClose,
  aiSuggestedItems,
  onAccept,
  onReject,
  onPriceOverride,
}) {
  // Per-suggestion edit state: { [suggestionId]: { active: bool, value: string, saving: bool, error: str } }
  const [editState, setEditState] = useState({});
  const [actionState, setActionState] = useState({}); // { [id]: "accepting" | "rejecting" | null }

  const setEdit = (id, partial) =>
    setEditState((prev) => ({ ...prev, [id]: { ...(prev[id] || {}), ...partial } }));

  const setAction = (id, val) =>
    setActionState((prev) => ({ ...prev, [id]: val }));

  const handleAccept = async (item) => {
    setAction(item.id, "accepting");
    try {
      if (item.suggestionId) {
        await acceptAISuggestion(item.suggestionId);
      }
      onAccept(item.id);
    } catch (err) {
      console.error("[AISuggestionsModal] Accept failed:", err.message);
    } finally {
      setAction(item.id, null);
    }
  };

  const handleReject = async (item) => {
    setAction(item.id, "rejecting");
    try {
      if (item.suggestionId) {
        await rejectAISuggestion(item.suggestionId);
      }
      onReject(item.id);
    } catch (err) {
      console.error("[AISuggestionsModal] Reject failed:", err.message);
    } finally {
      setAction(item.id, null);
    }
  };

  const handleStartEdit = (item) => {
    setEdit(item.id, { active: true, value: String(item.price ?? ""), saving: false, error: null });
  };

  const handleSaveEdit = async (item) => {
    const raw = editState[item.id]?.value ?? "";
    const parsed = parseFloat(raw);
    if (isNaN(parsed) || parsed < 0) {
      setEdit(item.id, { error: "Enter a valid positive number." });
      return;
    }
    setEdit(item.id, { saving: true, error: null });
    try {
      if (item.bomItemId) {
        await updateBOMItemPrice(item.bomItemId, parsed);
        if (onPriceOverride) onPriceOverride(item.bomItemId, parsed);
      }
      setEdit(item.id, { active: false, saving: false });
      // Mark suggestion as accepted (with override) by calling accept + note
      onAccept(item.id);
    } catch (err) {
      setEdit(item.id, { saving: false, error: err.message || "Save failed." });
    }
  };

  const sourceLabel = (src) => {
    if (src === "AI_WEB_SEARCH") return { icon: Globe, text: "Web Search", cls: "text-violet-600" };
    if (src === "GEMINI_FALLBACK") return { icon: Cpu, text: "AI Estimate", cls: "text-blue-600" };
    return { icon: AlertCircle, text: "Unknown", cls: "text-muted-foreground" };
  };

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-2xl w-full p-8 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2">
            <Sparkles className="w-6 h-6 text-primary" />
            <h2 className="text-2xl font-semibold text-foreground">AI Price Suggestions</h2>
          </div>
          <button onClick={onClose} className="p-2 hover:bg-muted rounded-lg transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-muted-foreground mb-6">
          Review AI-suggested prices sourced from real web searches. Accept, edit, or reject each
          suggestion.
        </p>

        {aiSuggestedItems.length === 0 ? (
          <div className="text-center py-10 text-muted-foreground">
            <Sparkles className="w-10 h-10 mx-auto mb-3 opacity-30" />
            <p>No AI price suggestions pending.</p>
          </div>
        ) : (
          <div className="space-y-4 mb-6">
            {aiSuggestedItems.map((item) => {
              const es = editState[item.id] || {};
              const as = actionState[item.id];
              const srcInfo = sourceLabel(item.priceSource);
              const SrcIcon = srcInfo.icon;

              return (
                <div
                  key={item.id}
                  className="bg-ai-highlight border border-ai-border rounded-xl p-5"
                >
                  {/* Top row: name + action buttons */}
                  <div className="flex items-start justify-between mb-4 gap-3 flex-wrap">
                    <div>
                      <p className="text-base font-semibold text-foreground">{item.sku}</p>
                      <div className="flex items-center gap-3 mt-1 flex-wrap">
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-primary/10 text-primary text-xs font-medium">
                          <Sparkles className="w-3 h-3" />
                          {item.confidence}% confidence
                        </span>
                        <span className={`inline-flex items-center gap-1 text-xs font-medium ${srcInfo.cls}`}>
                          <SrcIcon className="w-3 h-3" />
                          {srcInfo.text}
                        </span>
                        {item.sourceUrl && (
                          <a
                            href={item.sourceUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-xs text-violet-600 hover:text-violet-800 transition-colors"
                          >
                            <ExternalLink className="w-3 h-3" />
                            View source
                          </a>
                        )}
                      </div>
                    </div>
                    {/* Action buttons */}
                    {!es.active && (
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          onClick={() => handleAccept(item)}
                          disabled={!!as}
                          className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-xs font-medium transition-colors disabled:opacity-60"
                        >
                          <Check className="w-3.5 h-3.5" />
                          {as === "accepting" ? "Accepting…" : "Accept"}
                        </button>
                        <button
                          onClick={() => handleStartEdit(item)}
                          disabled={!!as}
                          className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 rounded-lg text-xs font-medium transition-colors disabled:opacity-60"
                        >
                          <Pencil className="w-3.5 h-3.5" />
                          Edit
                        </button>
                        <button
                          onClick={() => handleReject(item)}
                          disabled={!!as}
                          className="flex items-center gap-1.5 px-3 py-1.5 bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 rounded-lg text-xs font-medium transition-colors disabled:opacity-60"
                        >
                          <X className="w-3.5 h-3.5" />
                          {as === "rejecting" ? "Rejecting…" : "Reject"}
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Data grid */}
                  <div className="grid grid-cols-3 gap-4 text-sm">
                    <div className="bg-white/60 rounded-lg p-3">
                      <p className="text-xs text-muted-foreground mb-0.5">SKU</p>
                      <p className="font-mono font-medium truncate">{item.sku.split(" - ")[0]}</p>
                    </div>
                    <div className="bg-white/60 rounded-lg p-3">
                      <p className="text-xs text-muted-foreground mb-0.5">Quantity</p>
                      <p className="font-mono font-medium">{item.quantity}</p>
                    </div>
                    <div className="bg-white/60 rounded-lg p-3">
                      <p className="text-xs text-muted-foreground mb-0.5">AI Suggested Price</p>
                      <p className="font-mono font-medium text-primary">{formatCurrency(item.price)}</p>
                    </div>
                  </div>

                  {/* Inline edit form */}
                  {es.active && (
                    <div className="mt-4 p-3 bg-white rounded-lg border border-blue-200 space-y-2">
                      <p className="text-xs font-semibold text-blue-700">Override price</p>
                      <div className="flex items-center gap-2">
                        <span className="text-sm text-muted-foreground font-medium">₹</span>
                        <input
                          type="number"
                          min="0"
                          step="0.01"
                          value={es.value}
                          onChange={(e) => setEdit(item.id, { value: e.target.value })}
                          className="flex-1 px-3 py-1.5 text-sm border border-border rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-400 font-mono"
                          placeholder="Enter price…"
                          autoFocus
                        />
                        <button
                          onClick={() => handleSaveEdit(item)}
                          disabled={es.saving}
                          className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-600 text-white rounded-lg text-xs font-semibold hover:bg-blue-700 transition-colors disabled:opacity-60"
                        >
                          <Save className="w-3.5 h-3.5" />
                          {es.saving ? "Saving…" : "Save"}
                        </button>
                        <button
                          onClick={() => setEdit(item.id, { active: false })}
                          className="px-2 py-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
                        >
                          Cancel
                        </button>
                      </div>
                      {es.error && <p className="text-xs text-destructive">{es.error}</p>}
                      {item.price > 0 && (
                        <p className="text-xs text-muted-foreground">
                          Original AI suggestion: {formatCurrency(item.price)}
                          {item.sourceUrl ? " (from web search)" : " (Gemini estimate)"}
                        </p>
                      )}
                    </div>
                  )}

                  {/* Reasoning */}
                  {item.reason && (
                    <p className="mt-3 text-xs text-muted-foreground italic border-t border-border/40 pt-2">
                      {item.reason}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        )}

        <div className="flex gap-3 justify-end">
          <button
            onClick={onClose}
            className="px-5 py-2.5 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
