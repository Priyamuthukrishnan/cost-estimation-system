import { X, Package } from "lucide-react";

export default function ConsumableModal({ onClose, form, setForm, onSave }) {
  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-lg w-full p-8">
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center gap-2">
            <div className="w-9 h-9 rounded-lg bg-purple-50 flex items-center justify-center">
              <Package className="w-5 h-5 text-purple-600" />
            </div>
            <h2 className="text-xl font-semibold text-foreground">Consumable Cost</h2>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-muted rounded-lg transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-foreground mb-1.5">Consumable Item</label>
            <input
              type="text"
              placeholder="e.g. Cutting Oil, Lubricant, Abrasive"
              value={form.item}
              onChange={(e) => setForm({ ...form, item: e.target.value })}
              className="w-full px-3 py-2.5 bg-input-background border border-input rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-foreground mb-1.5">Quantity</label>
              <input
                type="number"
                min={1}
                value={form.quantity}
                onChange={(e) => {
                  const qty = parseFloat(e.target.value) || 0;
                  setForm({ ...form, quantity: qty, totalCost: qty * form.unitCost });
                }}
                className="w-full px-3 py-2.5 bg-input-background border border-input rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-foreground mb-1.5">Unit Cost (₹)</label>
              <input
                type="number"
                min={0}
                placeholder="0"
                value={form.unitCost || ""}
                onChange={(e) => {
                  const uc = parseFloat(e.target.value) || 0;
                  setForm({ ...form, unitCost: uc, totalCost: uc * form.quantity });
                }}
                className="w-full px-3 py-2.5 bg-input-background border border-input rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1.5">Total Cost (₹)</label>
            <input
              type="number"
              min={0}
              value={form.totalCost || ""}
              onChange={(e) => setForm({ ...form, totalCost: parseFloat(e.target.value) || 0 })}
              className="w-full px-3 py-2.5 bg-input-background border border-input rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-foreground mb-1.5">Remarks</label>
            <textarea
              rows={2}
              placeholder="Optional notes..."
              value={form.remarks}
              onChange={(e) => setForm({ ...form, remarks: e.target.value })}
              className="w-full px-3 py-2.5 bg-input-background border border-input rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-ring resize-none"
            />
          </div>
        </div>

        <div className="flex gap-3 justify-end mt-6">
          <button
            onClick={onClose}
            className="px-5 py-2.5 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
          >
            Cancel
          </button>
          <button
            onClick={onSave}
            className="px-5 py-2.5 bg-purple-600 text-white rounded-lg hover:bg-purple-700 transition-colors font-medium shadow-sm"
          >
            Save
          </button>
        </div>
      </div>
    </div>
  );
}
