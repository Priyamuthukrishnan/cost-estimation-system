import { useState, useEffect, useCallback } from "react";
import { ArrowLeft, Sparkles, Plus, Minus, Trash2, Truck, Package, Pencil, ArrowRight, Eye, Download } from "lucide-react";
import { useNavigate, useOutletContext, useParams } from "react-router-dom";
// emptyTransport and emptyConsumable are pure factory functions with no mock data — safe to keep using
import { emptyTransport, emptyConsumable } from "../data/mockData";
import { formatCurrency } from "../utils/formatters";
import AISuggestionsModal from "../components/AISuggestionsModal";
import TransportModal from "../components/TransportModal";
import ConsumableModal from "../components/ConsumableModal";
import DocumentsModal from "../components/DocumentsModal";
// API service — replaces initialExtractedItems from mockData.js
import { fetchBOMItems, fetchAISuggestions, saveQuotation } from "../services/rfqService";

// ── Hardcoded cost defaults (used when no QuotationSummary exists in DB yet) ──
// These values match the previous mock defaults. Once quotation data is
// stored via POST /api/rfqs/{id}/quotation, they will be fetched from the DB.
const DEFAULT_COSTS = {
  onDemandCost: 0,
  longTermCost: 0,
  facilityCost: 0,
  opex: 0,
  compute: 0,
  labourCost: 0,
  processCost: 0,
};

export default function Extraction() {
  const navigate = useNavigate();
  const params = useParams();
  const { bomFile, cadFile, rfqId: contextRfqId } = useOutletContext();
  const activeRfqId = params.rfqId ?? contextRfqId;

  // ── API State ──────────────────────────────────────────────────────────────
  // Previously: extractedItems was seeded from initialExtractedItems (mockData.js).
  // Now: loaded from GET /api/rfqs/{rfq_id}/bom-items → Neon PostgreSQL bom_items table.
  // Falls back to an empty array gracefully if the API returns nothing.
  const [extractedItems, setExtractedItems] = useState([]);
  const [loadingItems, setLoadingItems] = useState(false);
  const [itemsError, setItemsError] = useState(null);
  const [aiItems, setAiItems] = useState([]);
  const [loadingAISuggestions, setLoadingAISuggestions] = useState(false);
  const [aiError, setAiError] = useState(null);

  const [showAISuggestionsModal, setShowAISuggestionsModal] = useState(false);
  const [showDocumentsModal, setShowDocumentsModal] = useState(false);
  const [proceeding, setProceeding] = useState(false);
  const [proceedError, setProceedError] = useState(null);
  const [transportModal, setTransportModal] = useState({
    open: false, itemId: null, form: emptyTransport(),
  });
  const [consumableModal, setConsumableModal] = useState({
    open: false, itemId: null, form: emptyConsumable(),
  });

  // ── Load BOM items from DB ─────────────────────────────────────────────────
  // TODO: wire rfqId from navigation state (useLocation) once RFQ routing is finalised.
  // For now we fetch items for the active RFQ (the first pending RFQ, or from route params).
  // The UI renders an empty list gracefully if no rfqId is available yet.
  const loadBOMItems = useCallback(async (rfqId) => {
    if (!rfqId) {
      // No RFQ context yet — start with empty list (user can add manually)
      setExtractedItems([]);
      return;
    }
    setLoadingItems(true);
    setItemsError(null);
    try {
      // GET /api/rfqs/{rfq_id}/bom-items — returns array of BOM item records
      const items = await fetchBOMItems(rfqId);
      // Normalise DB fields to the shape the UI components expect:
      // DB: { id, sku_code, quantity, unit_price, extraction_source, ai_confidence }
      // UI: { id, sku,      quantity, price,      type,              confidence }
      const normalised = (items ?? []).map((item) => ({
        id: item.id,
        sku: item.sku_code + (item.description ? ` - ${item.description}` : ""),
        quantity: item.quantity ?? 1,
        price: item.unit_price ?? 0,
        type: item.extraction_source ?? "manual",
        confidence: item.ai_confidence ?? null,
      }));
      setExtractedItems(normalised);
    } catch (err) {
      console.error("[Extraction] Failed to load BOM items:", err.message);
      setItemsError(err.message);
      setExtractedItems([]); // graceful empty state
    } finally {
      setLoadingItems(false);
    }
  }, []);

  const loadAISuggestions = useCallback(async (rfqId) => {
    if (!rfqId) {
      setAiItems([]);
      return;
    }
    setLoadingAISuggestions(true);
    setAiError(null);
    try {
      const suggestions = await fetchAISuggestions(rfqId);
      const normalised = (suggestions ?? []).map((suggestion) => ({
        id: suggestion.id,
        sku: suggestion.suggested_sku,
        quantity: suggestion.suggested_quantity ?? 1,
        price: suggestion.suggested_unit_price ?? 0,
        type: "ai",
        confidence: Math.round((suggestion.confidence_score ?? 0) * 100),
        reason: suggestion.reasoning,
      }));
      setAiItems(normalised);
    } catch (err) {
      console.error("[Extraction] Failed to load AI suggestions:", err.message);
      setAiError(err.message);
      setAiItems([]);
    } finally {
      setLoadingAISuggestions(false);
    }
  }, []);

  useEffect(() => {
    // Prefer route param RFQ ID to support direct linking / refresh.
    loadBOMItems(activeRfqId);
    loadAISuggestions(activeRfqId);
  }, [loadBOMItems, loadAISuggestions, activeRfqId]);

  // ── Item mutation handlers (same logic as before) ─────────────────────────

  const updateItemQuantity = (id, delta) => {
    setExtractedItems((items) =>
      items.map((item) =>
        item.id === id ? { ...item, quantity: Math.max(0, item.quantity + delta) } : item
      )
    );
  };

  const deleteItem = (id) => {
    setExtractedItems((items) => items.filter((item) => item.id !== id));
  };

  const addManualItem = () => {
    const newId = Date.now(); // Temporary local ID; persisted to DB on Proceed
    setExtractedItems([
      ...extractedItems,
      { id: newId, sku: "New Item", quantity: 1, price: 0, type: "manual" },
    ]);
  };

  const openTransportModal = (item) => {
    setTransportModal({ open: true, itemId: item.id, form: item.transportCost ? { ...item.transportCost } : emptyTransport() });
  };

  const saveTransportCost = () => {
    setExtractedItems((items) =>
      items.map((i) => i.id === transportModal.itemId ? { ...i, transportCost: { ...transportModal.form } } : i)
    );
    setTransportModal({ open: false, itemId: null, form: emptyTransport() });
  };

  const openConsumableModal = (item) => {
    setConsumableModal({ open: true, itemId: item.id, form: item.consumableCost ? { ...item.consumableCost } : emptyConsumable() });
  };

  const saveConsumableCost = () => {
    setExtractedItems((items) =>
      items.map((i) => i.id === consumableModal.itemId ? { ...i, consumableCost: { ...consumableModal.form } } : i)
    );
    setConsumableModal({ open: false, itemId: null, form: emptyConsumable() });
  };

  const acceptAISuggestion = (id) => {
    const suggestion = aiItems.find((item) => item.id === id);
    if (!suggestion) {
      return;
    }
    setExtractedItems((items) => [
      ...items,
      { ...suggestion, type: "ocr" },
    ]);
    setAiItems((items) => items.filter((item) => item.id !== id));
  };

  const rejectAISuggestion = (id) => {
    setAiItems((items) => items.filter((item) => item.id !== id));
  };

  const aiSuggestedItems = aiItems;

  // ── Cost calculation ───────────────────────────────────────────────────────
  // Material cost is computed live from BOM items (DB values or user edits).
  // Fixed operating costs (onDemand, opex, etc.) are initialised from DEFAULT_COSTS.
  // In a future iteration these will be fetched from GET /api/rfqs/{id}/quotation.
  const calculateTotals = () => {
    const materialCost = extractedItems.reduce((sum, item) => sum + item.quantity * item.price, 0);
    const aiSuggestedCost = aiSuggestedItems.reduce((sum, item) => sum + item.quantity * item.price, 0);
    const transportationCost = extractedItems.reduce((sum, item) => sum + (item.transportCost?.cost ?? 0), 0);
    const consumableCost = extractedItems.reduce((sum, item) => sum + (item.consumableCost?.totalCost ?? 0), 0);
    const { onDemandCost, longTermCost, facilityCost, opex, compute, labourCost, processCost } = DEFAULT_COSTS;
    const totalCost = materialCost + transportationCost + consumableCost + onDemandCost + longTermCost + facilityCost + opex + compute + labourCost + processCost;
    return {
      materialCost, aiSuggestedCost, transportationCost, consumableCost,
      onDemandCost, longTermCost, facilityCost, opex, compute, labourCost, processCost, totalCost,
    };
  };

  const totals = calculateTotals();

  // ── Proceed: save quotation to DB then navigate ────────────────────────────
  const handleProceed = async () => {
    if (!activeRfqId) {
      setProceedError("No active RFQ to save quotation for.");
      return;
    }
    setProceeding(true);
    setProceedError(null);
    try {
      await saveQuotation(activeRfqId, {
        material_cost:      totals.materialCost,
        ai_suggested_cost:  totals.aiSuggestedCost,
        transportation_cost: totals.transportationCost,
        consumable_cost:    totals.consumableCost,
        on_demand_cost:     totals.onDemandCost,
        long_term_cost:     totals.longTermCost,
        facility_cost:      totals.facilityCost,
        opex_cost:          totals.opex,
        compute_cost:       totals.compute,
        labour_cost:        totals.labourCost,
        process_cost:       totals.processCost,
        total_cost:         totals.totalCost,
        currency: "INR",
        version: "1.0",
      });
      navigate(`/rfq/${activeRfqId}/completed`);
    } catch (err) {
      console.error("[Extraction] Failed to save quotation:", err.message);
      setProceedError(err.message || "Failed to save quotation. Please try again.");
    } finally {
      setProceeding(false);
    }
  };

  return (
    <div className="p-8">
      <div className="max-w-[1800px] mx-auto">
        <div className="mb-6">
          <button
            onClick={() => navigate("/")}
            className="flex items-center gap-2 text-muted-foreground hover:text-foreground transition-colors mb-4"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Dashboard
          </button>
          <h1 className="text-2xl font-semibold text-foreground">RFQ • RFQ-001</h1>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Section */}
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-card border border-border rounded-xl p-6 shadow-sm">
              <div className="flex items-center justify-between mb-6">
                <h2 className="text-xl font-semibold text-foreground">Extracted Items (OCR + AI)</h2>
                <div className="flex items-center gap-6 text-sm">
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 bg-ocr-indicator rounded"></div>
                    <span className="text-muted-foreground">OCR Extracted</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <div className="w-3 h-3 bg-primary rounded"></div>
                    <span className="text-muted-foreground">AI Suggested</span>
                  </div>
                </div>
              </div>

              {/* Header row */}
              <div className="flex items-center border-b border-border pb-2 mb-0">
                <div className="grid gap-0 text-xs font-semibold text-muted-foreground uppercase tracking-wide"
                  style={{ display: "grid", gridTemplateColumns: "60px 1fr 140px 90px 44px", flex: 1 }}>
                  <span className="px-3 py-2">ID</span>
                  <span className="px-3 py-2">SKU (Item)</span>
                  <span className="px-3 py-2 text-right">Quantity</span>
                  <span className="px-3 py-2 text-right">Price</span>
                  <span className="px-3 py-2 text-center">Del</span>
                </div>
                <div className="flex gap-2 pl-4 border-l border-border shrink-0">
                  <span className="px-2 py-2 text-xs font-semibold text-blue-600 uppercase tracking-wide whitespace-nowrap">Transport</span>
                  <span className="px-2 py-2 text-xs font-semibold text-purple-600 uppercase tracking-wide whitespace-nowrap">Consumable</span>
                </div>
              </div>

              {/* Loading state */}
              {loadingItems && (
                <div className="py-8 text-center text-sm text-muted-foreground">Loading extracted items…</div>
              )}

              {/* Error state */}
              {!loadingItems && itemsError && (
                <div className="py-8 text-center text-sm text-destructive">Failed to load items: {itemsError}</div>
              )}

              {/* Item rows — previously from initialExtractedItems (mockData.js), now from DB */}
              {!loadingItems && (
                <div className="mb-4">
                  {extractedItems.length === 0 && !itemsError && (
                    <div className="py-8 text-center text-sm text-muted-foreground">
                      {activeRfqId
                        ? "No extracted BOM items found. Please check OCR upload result."
                        : "No items yet. Add a SKU manually or upload a BOM document."}
                    </div>
                  )}
                  {extractedItems.map((item) => (
                    <div
                      key={item.id}
                      className={`flex items-center border-b border-border last:border-b-0 ${
                        item.type === "ai" ? "bg-ai-highlight" : item.type === "manual" ? "bg-muted/20" : "bg-white"
                      }`}
                    >
                      {/* Main data columns */}
                      <div className="flex-1" style={{ display: "grid", gridTemplateColumns: "60px 1fr 140px 90px 44px", alignItems: "center" }}>
                        {/* ID + indicator */}
                        <div className="px-3 py-3.5 flex items-center gap-2">
                          <div className={`w-1 h-7 rounded-full shrink-0 ${
                            item.type === "ocr" ? "bg-ocr-indicator" : item.type === "ai" ? "bg-primary" : "bg-muted-foreground"
                          }`} />
                          <span className="text-sm font-mono">{item.id}</span>
                        </div>
                        {/* SKU */}
                        <div className="px-3 py-3.5">
                          <div className="flex items-center gap-2">
                            <span className="text-sm text-foreground">{item.sku}</span>
                            {item.type === "ai" && (
                              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-primary/10 text-primary text-xs">
                                <Sparkles className="w-3 h-3" />{item.confidence}%
                              </span>
                            )}
                            {item.transportCost && (
                              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-blue-50 text-blue-600 text-xs border border-blue-200">
                                <Truck className="w-3 h-3" />
                                {formatCurrency(item.transportCost.cost)}
                              </span>
                            )}
                            {item.consumableCost && (
                              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-purple-50 text-purple-600 text-xs border border-purple-200">
                                <Package className="w-3 h-3" />
                                {formatCurrency(item.consumableCost.totalCost)}
                              </span>
                            )}
                          </div>
                        </div>
                        {/* Quantity */}
                        <div className="px-3 py-3.5 flex items-center justify-end gap-1">
                          <button onClick={() => updateItemQuantity(item.id, -1)} className="p-1 hover:bg-muted rounded transition-colors">
                            <Minus className="w-3.5 h-3.5" />
                          </button>
                          <span className="text-sm font-mono w-10 text-center">{item.quantity}</span>
                          <button onClick={() => updateItemQuantity(item.id, 1)} className="p-1 hover:bg-muted rounded transition-colors">
                            <Plus className="w-3.5 h-3.5" />
                          </button>
                        </div>
                        {/* Price */}
                        <div className="px-3 py-3.5 text-right text-sm font-mono">{formatCurrency(item.price)}</div>
                        {/* Delete */}
                        <div className="px-2 py-3.5 flex justify-center">
                          <button
                            onClick={() => deleteItem(item.id)}
                            title="Delete item"
                            className="p-1.5 hover:bg-destructive/10 hover:text-destructive rounded transition-colors text-muted-foreground"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </div>

                      {/* Cost action buttons */}
                      <div className="flex items-center gap-2 pl-4 pr-3 border-l border-border shrink-0">
                        <button
                          onClick={() => openTransportModal(item)}
                          title="Add Transportation Cost"
                          className={`flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium border transition-colors ${
                            item.transportCost
                              ? "bg-blue-50 border-blue-400 text-blue-700 hover:bg-blue-100"
                              : "bg-white border-blue-300 text-blue-600 hover:bg-blue-50"
                          }`}
                        >
                          <Truck className="w-3.5 h-3.5" />
                          {item.transportCost ? <Pencil className="w-3 h-3" /> : <Plus className="w-3 h-3" />}
                        </button>
                        <button
                          onClick={() => openConsumableModal(item)}
                          title="Add Consumable Cost"
                          className={`flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium border transition-colors ${
                            item.consumableCost
                              ? "bg-purple-50 border-purple-400 text-purple-700 hover:bg-purple-100"
                              : "bg-white border-purple-300 text-purple-600 hover:bg-purple-50"
                          }`}
                        >
                          <Package className="w-3.5 h-3.5" />
                          {item.consumableCost ? <Pencil className="w-3 h-3" /> : <Plus className="w-3 h-3" />}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <button
                onClick={addManualItem}
                className="flex items-center gap-2 px-4 py-2 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors text-sm font-medium"
              >
                <Plus className="w-4 h-4" />
                Add SKU
              </button>
            </div>

            {/* Bottom Actions */}
            <div className="flex items-center justify-between gap-4">
              <button
                onClick={() => navigate("/")}
                className="px-6 py-3 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
              >
                Cancel
              </button>

              <button
                onClick={() => setShowAISuggestionsModal(true)}
                className="flex items-center gap-3 px-6 py-3 bg-primary/10 border border-primary/20 text-primary rounded-lg hover:bg-primary/20 transition-colors font-medium"
              >
                <Sparkles className="w-5 h-5" />
                <div className="text-left">
                  <div className="text-sm font-semibold">AI Suggestions ({aiSuggestedItems.length})</div>
                  <div className="text-xs opacity-80">Review AI suggested items</div>
                </div>
                <ArrowRight className="w-4 h-4" />
              </button>

              {proceedError && (
                <div className="mt-1 text-xs text-destructive text-right">{proceedError}</div>
              )}

              <button
                onClick={handleProceed}
                disabled={proceeding}
                className="px-6 py-3 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm disabled:opacity-60 disabled:cursor-not-allowed"
              >
                {proceeding ? "Saving…" : "Proceed"}
              </button>
            </div>
          </div>

          {/* Right Section - Preview Quotation */}
          <div className="space-y-6">
            <div className="bg-card border border-border rounded-xl p-6 shadow-sm sticky top-8">
              <h2 className="text-xl font-semibold text-foreground mb-6">Preview Quotation</h2>

              <div className="mb-5">
                <h3 className="text-xs font-medium text-muted-foreground mb-1 uppercase tracking-wide">RFQ ID</h3>
                <p className="text-lg font-semibold font-mono">RFQ-001</p>
              </div>

              {/* Cost breakdown — material/transport/consumable are computed from DB BOM items */}
              <div className="space-y-4">
                {/* Material Cost — calculated from DB BOM items */}
                <div className="flex justify-between text-sm py-2 border-b border-border/60">
                  <span className="text-muted-foreground font-medium">Material Cost</span>
                  <span className="font-mono font-semibold">{formatCurrency(totals.materialCost)}</span>
                </div>

                {/* Transportation Cost */}
                <div className={`flex justify-between text-sm py-2 border-b border-border/60 ${totals.transportationCost > 0 ? "text-blue-700" : ""}`}>
                  <span className={`flex items-center gap-1.5 font-medium ${totals.transportationCost > 0 ? "text-blue-700" : "text-muted-foreground"}`}>
                    <Truck className="w-3.5 h-3.5" />
                    Transportation Cost
                  </span>
                  <span className={`font-mono font-semibold ${totals.transportationCost > 0 ? "text-blue-700" : ""}`}>
                    {formatCurrency(totals.transportationCost)}
                  </span>
                </div>

                {/* Consumable Cost */}
                <div className="flex justify-between text-sm py-2 border-b border-border/60">
                  <span className={`flex items-center gap-1.5 font-medium ${totals.consumableCost > 0 ? "text-purple-700" : "text-muted-foreground"}`}>
                    <Package className="w-3.5 h-3.5" />
                    Consumable Cost
                  </span>
                  <span className={`font-mono font-semibold ${totals.consumableCost > 0 ? "text-purple-700" : ""}`}>
                    {formatCurrency(totals.consumableCost)}
                  </span>
                </div>

                {/* Purchase Component Cost — will be fetched from DB quotation summary */}
                <div>
                  <h3 className="text-xs font-semibold text-foreground mb-2 uppercase tracking-wide">Purchase Component Cost</h3>
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">On Demand</span>
                      <span className="font-mono">{formatCurrency(totals.onDemandCost)}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Long Term</span>
                      <span className="font-mono">{formatCurrency(totals.longTermCost)}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Facility</span>
                      <span className="font-mono">{formatCurrency(totals.facilityCost)}</span>
                    </div>
                  </div>
                </div>

                {/* Operating Expenses — will be fetched from DB quotation summary */}
                <div className="border-t border-border pt-3">
                  <h3 className="text-xs font-semibold text-foreground mb-2 uppercase tracking-wide">Operating Expenses</h3>
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Opex</span>
                      <span className="font-mono">{formatCurrency(totals.opex)}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Compute</span>
                      <span className="font-mono">{formatCurrency(totals.compute)}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Labour</span>
                      <span className="font-mono">{formatCurrency(totals.labourCost)}</span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Process</span>
                      <span className="font-mono">{formatCurrency(totals.processCost)}</span>
                    </div>
                  </div>
                </div>

                {/* AI Impact */}
                {totals.aiSuggestedCost > 0 && (
                  <div className="flex justify-between text-sm py-2 border-t border-border/60">
                    <span className="text-muted-foreground flex items-center gap-1">
                      <Sparkles className="w-3 h-3 text-primary" />
                      AI Suggested Impact
                    </span>
                    <span className="font-mono font-medium text-primary">+{formatCurrency(totals.aiSuggestedCost)}</span>
                  </div>
                )}

                {/* Total — computed from DB BOM items + operating costs */}
                <div className="flex justify-between pt-3 border-t-2 border-border">
                  <span className="text-base font-semibold text-foreground">Total Cost</span>
                  <span className="text-lg font-bold font-mono text-primary">{formatCurrency(totals.totalCost)}</span>
                </div>
              </div>

              <div className="mt-6 pt-5 border-t border-border space-y-3">
                <button
                  onClick={() => setShowDocumentsModal(true)}
                  className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
                >
                  <Eye className="w-4 h-4" />
                  Preview Uploaded Documents
                </button>
                <button className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm">
                  <Download className="w-4 h-4" />
                  Download Quote
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {showAISuggestionsModal && (
        <AISuggestionsModal
          onClose={() => setShowAISuggestionsModal(false)}
          aiSuggestedItems={aiSuggestedItems}
          onAccept={acceptAISuggestion}
          onReject={rejectAISuggestion}
        />
      )}

      {transportModal.open && (
        <TransportModal
          onClose={() => setTransportModal({ open: false, itemId: null, form: emptyTransport() })}
          form={transportModal.form}
          setForm={(form) => setTransportModal({ ...transportModal, form })}
          onSave={saveTransportCost}
        />
      )}

      {consumableModal.open && (
        <ConsumableModal
          onClose={() => setConsumableModal({ open: false, itemId: null, form: emptyConsumable() })}
          form={consumableModal.form}
          setForm={(form) => setConsumableModal({ ...consumableModal, form })}
          onSave={saveConsumableCost}
        />
      )}

      {showDocumentsModal && (
        <DocumentsModal
          onClose={() => setShowDocumentsModal(false)}
          bomFile={bomFile}
          cadFile={cadFile}
        />
      )}
    </div>
  );
}
