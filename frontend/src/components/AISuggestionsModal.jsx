import { X, Sparkles, Check, Pencil } from "lucide-react";
import { formatCurrency } from "../utils/formatters";

export default function AISuggestionsModal({ onClose, aiSuggestedItems, onAccept, onReject }) {
  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-2xl w-full p-8 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2">
            <Sparkles className="w-6 h-6 text-primary" />
            <h2 className="text-2xl font-semibold text-foreground">AI Suggestions</h2>
          </div>
          <button onClick={onClose} className="p-2 hover:bg-muted rounded-lg transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-muted-foreground mb-6">
          Review AI suggested items with confidence scores. Accept, edit, or reject each suggestion.
        </p>

        {aiSuggestedItems.length === 0 ? (
          <div className="text-center py-10 text-muted-foreground">
            <Sparkles className="w-10 h-10 mx-auto mb-3 opacity-30" />
            <p>No AI suggestions pending.</p>
          </div>
        ) : (
          <div className="space-y-4 mb-6">
            {aiSuggestedItems.map((item) => (
              <div key={item.id} className="bg-ai-highlight border border-ai-border rounded-xl p-5">
                <div className="flex items-start justify-between mb-4">
                  <div>
                    <p className="text-base font-semibold text-foreground">{item.sku}</p>
                    <div className="flex items-center gap-3 mt-1">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-primary/10 text-primary text-xs font-medium">
                        <Sparkles className="w-3 h-3" />
                        {item.confidence}% confidence
                      </span>
                      <span className="text-xs text-muted-foreground">Similar BOM patterns & historical data</span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => onAccept(item.id)}
                      title="Accept"
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-lg text-xs font-medium transition-colors"
                    >
                      <Check className="w-3.5 h-3.5" />
                      Accept
                    </button>
                    <button
                      title="Edit"
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 rounded-lg text-xs font-medium transition-colors"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                      Edit
                    </button>
                    <button
                      onClick={() => onReject(item.id)}
                      title="Reject"
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 rounded-lg text-xs font-medium transition-colors"
                    >
                      <X className="w-3.5 h-3.5" />
                      Reject
                    </button>
                  </div>
                </div>
                <div className="grid grid-cols-3 gap-4 text-sm">
                  <div className="bg-white/60 rounded-lg p-3">
                    <p className="text-xs text-muted-foreground mb-0.5">SKU</p>
                    <p className="font-mono font-medium">{item.sku.split(" - ")[0]}</p>
                  </div>
                  <div className="bg-white/60 rounded-lg p-3">
                    <p className="text-xs text-muted-foreground mb-0.5">Quantity</p>
                    <p className="font-mono font-medium">{item.quantity}</p>
                  </div>
                  <div className="bg-white/60 rounded-lg p-3">
                    <p className="text-xs text-muted-foreground mb-0.5">Unit Price</p>
                    <p className="font-mono font-medium">{formatCurrency(item.price)}</p>
                  </div>
                </div>
              </div>
            ))}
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
