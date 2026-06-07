import { useState, useEffect, useCallback } from "react";
import {
  ArrowLeft, Sparkles, Plus, Minus, Trash2, Truck, Package,
  Pencil, ArrowRight, Eye, Download, Check, X as XIcon, ExternalLink,
} from "lucide-react";
import { useNavigate, useOutletContext, useParams, useLocation } from "react-router-dom";
import { emptyTransport, emptyConsumable } from "../data/mockData";
import { formatCurrency } from "../utils/formatters";
import AISuggestionsModal from "../components/AISuggestionsModal";
import TransportModal from "../components/TransportModal";
import ConsumableModal from "../components/ConsumableModal";
import DocumentsModal from "../components/DocumentsModal";
import {
  fetchBOMItems,
  fetchAISuggestions,
  saveQuotation,
  updateBOMItemPrice,
  fetchRFQById,
  downloadQuotation,
  searchBOMItemPrice,
  searchMissingPrices,
} from "../services/rfqService";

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
  const { rfqId } = useParams();
  const { bomFile, cadFile, rfqId: contextRfqId } = useOutletContext();
  const activeRfqId = rfqId ?? contextRfqId;
  const location = useLocation();
  const navWarnings = location.state?.warnings || [];

  const [rfq, setRfq] = useState(null);
  const [loadingRFQ, setLoadingRFQ] = useState(false);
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

  // Inline price edit state: { [itemId]: { active, value, saving, error } }
  const [inlineEdit, setInlineEdit] = useState({});

  const [searchingItems, setSearchingItems] = useState({});
  const [searchingBulk, setSearchingBulk] = useState(false);

  const [transportModal, setTransportModal] = useState({
    open: false, itemId: null, form: emptyTransport(),
  });
  const [consumableModal, setConsumableModal] = useState({
    open: false, itemId: null, form: emptyConsumable(),
  });

  // ── Load RFQ details ────────────────────────────────────────────────────────
  const loadRFQ = useCallback(async (rfqId) => {
    if (!rfqId) { setRfq(null); return; }
    setLoadingRFQ(true);
    try {
      const data = await fetchRFQById(rfqId);
      setRfq(data);
    } catch (err) {
      console.error("[Extraction] Failed to load RFQ:", err.message);
    } finally {
      setLoadingRFQ(false);
    }
  }, []);

  // ── Load BOM items ──────────────────────────────────────────────────────────
  const loadBOMItems = useCallback(async (rfqId) => {
    if (!rfqId) { setExtractedItems([]); return; }
    setLoadingItems(true);
    setItemsError(null);
    try {
      const items = await fetchBOMItems(rfqId);
      const normalised = (items ?? []).map((item) => ({
        id: item.id,
        sku: item.sku_code + (item.description ? ` - ${item.description}` : ""),
        skuCode: item.sku_code,
        quantity: item.quantity ?? 1,
        price: item.unit_price ?? 0,
        type: item.extraction_source ?? "manual",
        confidence: item.confidence_score ?? item.ai_confidence ?? null,
        priceSource: item.price_source ?? null,
        priceStatus: item.price_status ?? null,
        sourceType: item.source_type ?? null,
        sourceUrl: item.source_url ?? null,
      }));
      setExtractedItems(normalised);
    } catch (err) {
      console.error("[Extraction] Failed to load BOM items:", err.message);
      setItemsError(err.message);
      setExtractedItems([]);
    } finally {
      setLoadingItems(false);
    }
  }, []);

  // ── Load AI suggestions ─────────────────────────────────────────────────────
  const loadAISuggestions = useCallback(async (rfqId) => {
    if (!rfqId) { setAiItems([]); return; }
    setLoadingAISuggestions(true);
    setAiError(null);
    try {
      const suggestions = await fetchAISuggestions(rfqId);
      const normalised = (suggestions ?? [])
        .filter((s) => s.status === "pending")
        .map((suggestion) => ({
          id: suggestion.id,          // suggestion UUID (used by modal actions)
          suggestionId: suggestion.id,
          bomItemId: suggestion.bom_item_id,
          sku: suggestion.suggested_sku + (suggestion.suggested_description ? ` - ${suggestion.suggested_description}` : ""),
          quantity: suggestion.suggested_quantity ?? 1,
          price: suggestion.suggested_unit_price ?? 0,
          type: "ai",
          confidence: Math.round(suggestion.confidence_score ?? 0),
          reason: suggestion.reasoning,
          sourceUrl: suggestion.source_url,
          priceSource: suggestion.source_url ? "AI_WEB_SEARCH" : "GEMINI_FALLBACK",
          originalAiPrice: suggestion.original_ai_price,
          searchedAt: suggestion.searched_at,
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
    loadRFQ(activeRfqId);
    loadBOMItems(activeRfqId);
    loadAISuggestions(activeRfqId);
  }, [loadRFQ, loadBOMItems, loadAISuggestions, activeRfqId]);

  // ── Mutation helpers ────────────────────────────────────────────────────────
  const updateItemQuantity = (id, delta) => {
    setExtractedItems((items) =>
      items.map((item) =>
        item.id === id ? { ...item, quantity: Math.max(0, item.quantity + delta) } : item
      )
    );
  };

  const deleteItem = (id) => setExtractedItems((items) => items.filter((item) => item.id !== id));

  const addManualItem = () => {
    const newId = Date.now();
    setExtractedItems([
      ...extractedItems,
      { id: newId, sku: "New Item", skuCode: "", description: "New Item", quantity: 1, price: 0, type: "manual", priceSource: "MANUAL", priceStatus: "NOT_FOUND" },
    ]);
  };

  // ── Inline price edit ───────────────────────────────────────────────────────
  const startInlineEdit = (item) => {
    setInlineEdit((prev) => ({
      ...prev,
      [item.id]: { active: true, value: String(item.price ?? ""), saving: false, error: null },
    }));
  };

  const cancelInlineEdit = (id) => {
    setInlineEdit((prev) => ({ ...prev, [id]: { active: false } }));
  };

  const saveInlineEdit = async (item) => {
    const raw = inlineEdit[item.id]?.value ?? "";
    const parsed = parseFloat(raw);
    if (isNaN(parsed) || parsed < 0) {
      setInlineEdit((prev) => ({ ...prev, [item.id]: { ...prev[item.id], error: "Enter a valid positive number." } }));
      return;
    }
    setInlineEdit((prev) => ({ ...prev, [item.id]: { ...prev[item.id], saving: true, error: null } }));
    try {
      // Call PATCH /api/bom-items/{id}/price
      if (typeof item.id === "string") {
        await updateBOMItemPrice(item.id, parsed);
      }
      setExtractedItems((items) =>
        items.map((i) =>
          i.id === item.id
            ? { ...i, price: parsed, priceSource: "MANUAL", priceStatus: "MANUAL_ENTERED" }
            : i
        )
      );
      setInlineEdit((prev) => ({ ...prev, [item.id]: { active: false } }));
    } catch (err) {
      setInlineEdit((prev) => ({
        ...prev,
        [item.id]: { ...prev[item.id], saving: false, error: err.message || "Save failed." },
      }));
    }
  };

  const handleSearchRowPrice = async (itemId) => {
    setSearchingItems((prev) => ({ ...prev, [itemId]: true }));
    try {
      const res = await searchBOMItemPrice(itemId);
      const updatedItem = res.bom_item;
      setExtractedItems((items) =>
        items.map((i) =>
          i.id === itemId
            ? {
                ...i,
                price: updatedItem.unit_price ?? 0,
                priceSource: updatedItem.price_source,
                priceStatus: updatedItem.price_status,
                confidence: updatedItem.ai_confidence,
              }
            : i
        )
      );
      loadAISuggestions(activeRfqId);
    } catch (err) {
      console.error("[Extraction] AI Search failed:", err.message);
      alert(`AI Price Search failed: ${err.message}`);
    } finally {
      setSearchingItems((prev) => ({ ...prev, [itemId]: false }));
    }
  };

  const handleSearchBulkPrices = async () => {
    if (!extractedItems.some((i) => !i.price || i.priceStatus === "NOT_FOUND")) {
      alert("No missing prices to search.");
      return;
    }
    setSearchingBulk(true);
    try {
      const res = await searchMissingPrices(activeRfqId);
      const updatedMap = {};
      (res.updated_items ?? []).forEach((ui) => {
        updatedMap[ui.id] = ui;
      });

      setExtractedItems((items) =>
        items.map((i) => {
          const ui = updatedMap[i.id];
          if (ui) {
            return {
              ...i,
              price: ui.unit_price ?? 0,
              priceSource: ui.price_source,
              priceStatus: ui.price_status,
            };
          }
          return i;
        })
      );
      loadAISuggestions(activeRfqId);
      alert(`Bulk AI search completed! Resolved ${res.resolved_count} out of ${res.processed_count} items.`);
    } catch (err) {
      console.error("[Extraction] Bulk AI Search failed:", err.message);
      alert(`Bulk Price Search failed: ${err.message}`);
    } finally {
      setSearchingBulk(false);
    }
  };

  // ── AI suggestion callbacks ─────────────────────────────────────────────────
  const acceptAISuggestionLocally = (id) => {
    const suggestion = aiItems.find((item) => item.id === id);
    if (!suggestion) return;
    // Update the corresponding BOM item price in local state
    if (suggestion.bomItemId) {
      setExtractedItems((items) =>
        items.map((item) =>
          item.id === suggestion.bomItemId
            ? { ...item, price: suggestion.price, priceSource: suggestion.priceSource, priceStatus: "FOUND" }
            : item
        )
      );
    }
    setAiItems((items) => items.filter((item) => item.id !== id));
  };

  const rejectAISuggestionLocally = (id) => {
    setAiItems((items) => items.filter((item) => item.id !== id));
  };

  const handlePriceOverrideFromModal = (bomItemId, newPrice) => {
    setExtractedItems((items) =>
      items.map((item) =>
        item.id === bomItemId
          ? { ...item, price: newPrice, priceSource: "MANUAL", priceStatus: "MANUAL_ENTERED" }
          : item
      )
    );
  };

  // ── Transport / Consumable ──────────────────────────────────────────────────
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

  // ── Cost calculation ────────────────────────────────────────────────────────
  const calculateTotals = () => {
    const materialCost = extractedItems.reduce((sum, item) => sum + item.quantity * item.price, 0);
    const aiSuggestedCost = aiItems.reduce((sum, item) => sum + item.quantity * item.price, 0);
    const transportationCost = extractedItems.reduce((sum, item) => sum + (item.transportCost?.cost ?? 0), 0);
    const consumableCost = extractedItems.reduce((sum, item) => sum + (item.consumableCost?.totalCost ?? 0), 0);
    const { onDemandCost, longTermCost, facilityCost, opex, compute, labourCost, processCost } = DEFAULT_COSTS;
    const totalCost = materialCost + transportationCost + consumableCost + onDemandCost + longTermCost + facilityCost + opex + compute + labourCost + processCost;
    return { materialCost, aiSuggestedCost, transportationCost, consumableCost, onDemandCost, longTermCost, facilityCost, opex, compute, labourCost, processCost, totalCost };
  };

  const totals = calculateTotals();

  const handleProceed = async () => {
    if (!activeRfqId) { setProceedError("No active RFQ to save quotation for."); return; }
    setProceeding(true);
    setProceedError(null);
    try {
      await saveQuotation(activeRfqId, {
        material_cost: totals.materialCost,
        ai_suggested_cost: totals.aiSuggestedCost,
        transportation_cost: totals.transportationCost,
        consumable_cost: totals.consumableCost,
        on_demand_cost: totals.onDemandCost,
        long_term_cost: totals.longTermCost,
        facility_cost: totals.facilityCost,
        opex_cost: totals.opex,
        compute_cost: totals.compute,
        labour_cost: totals.labourCost,
        process_cost: totals.processCost,
        total_cost: totals.totalCost,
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

  // helper: derive row background class by type/status
  const rowBg = (item) => {
    if (
      item.sourceType === "AI_CAD_SUGGESTED" ||
      item.sourceType === "AI_ADDED" ||
      item.sourceType === "RECONCILED" ||
      item.sourceType === "MERGED" ||
      item.sourceType === "AI_SUGGESTED"
    ) {
      return "bg-ai-highlight"; // light blue highlight
    }
    if (item.priceStatus === "NOT_FOUND" || item.sourceType === "MANUAL_REVIEW_REQUIRED") return "bg-red-50/40";
    if (item.priceStatus === "AI_SUGGESTED") return "bg-ai-highlight";
    if (item.type === "ai") return "bg-ai-highlight";
    if (item.type === "manual") return "bg-muted/20";
    return "bg-white";
  };

  const aiPendingCount = aiItems.length;
  const missingPriceCount = extractedItems.filter((i) => i.priceStatus === "NOT_FOUND").length;

  const hasBOM = rfq ? rfq.documents?.some((d) => d.document_type === "bom") : !!bomFile;
  const hasCAD = rfq ? rfq.documents?.some((d) => d.document_type === "cad") : !!cadFile;
  const isBOMOnly = hasBOM && !hasCAD;
  const isCADOnly = !hasBOM && hasCAD;

  const isApproved = rfq?.status === "approved";

  const handleDownloadQuote = async () => {
    if (!isApproved) return;
    try {
      const blob = await downloadQuotation(activeRfqId);
      const url = window.URL.createObjectURL(new Blob([blob]));
      const link = document.createElement("a");
      link.href = url;
      link.setAttribute("download", `quotation_${rfq?.rfq_number || "download"}.csv`);
      document.body.appendChild(link);
      link.click();
      link.parentNode.removeChild(link);
    } catch (err) {
      console.error("[Extraction] Failed to download quotation:", err.message);
      alert(`Download failed: ${err.message}`);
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
          <h1 className="text-2xl font-semibold text-foreground">RFQ • {rfq ? rfq.rfq_number : "RFQ-001"}</h1>
          {rfq?.customer && (
            <p className="text-sm text-muted-foreground mt-1">Customer: {rfq.customer}</p>
          )}
        </div>

        {/* Upload Case Status Messages */}
        {isBOMOnly && (
          <div className="mb-4 px-4 py-3 bg-blue-50 border border-blue-200 rounded-xl flex items-center gap-3 text-sm text-blue-800">
            <span className="w-5 h-5 bg-blue-400 rounded-full flex items-center justify-center text-white font-bold text-xs shrink-0">
              i
            </span>
            <span>
              CAD file not uploaded. BOM-CAD validation skipped.
            </span>
          </div>
        )}

        {isCADOnly && (
          <div className="mb-4 px-4 py-3 bg-blue-50 border border-blue-200 rounded-xl flex items-center gap-3 text-sm text-blue-800">
            <span className="w-5 h-5 bg-blue-400 rounded-full flex items-center justify-center text-white font-bold text-xs shrink-0">
              i
            </span>
            <span>
              BOM file not uploaded. Items generated from CAD extraction.
            </span>
          </div>
        )}

        {/* Alert banner for missing prices */}
        {missingPriceCount > 0 && (
          <div className="mb-4 px-4 py-3 bg-amber-50 border border-amber-200 rounded-xl flex items-center gap-3 text-sm text-amber-800">
            <span className="w-5 h-5 bg-amber-400 rounded-full flex items-center justify-center text-white font-bold text-xs shrink-0">
              !
            </span>
            <span>
              <strong>{missingPriceCount} item{missingPriceCount > 1 ? "s" : ""}</strong> {missingPriceCount > 1 ? "have" : "has"} no price. Click the pencil icon on any red row to enter a price manually.
            </span>
          </div>
        )}

        {/* Navigation Warning Banner */}
        {navWarnings.map((warning, idx) => (
          <div key={idx} className="mb-4 px-4 py-3 bg-amber-50 border border-amber-200 rounded-xl flex items-center gap-3 text-sm text-amber-800">
            <span className="w-5 h-5 bg-amber-400 rounded-full flex items-center justify-center text-white font-bold text-xs shrink-0">
              !
            </span>
            <span>
              {warning}
            </span>
          </div>
        ))}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Section */}
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-card border border-border rounded-xl p-6 shadow-sm">
              <div className="flex items-center justify-between mb-6">
                <h2 className="text-xl font-semibold text-foreground">Extracted Items</h2>
              </div>

              {/* Header */}
              <div className="hidden lg:grid border-b border-border pb-2 mb-0 text-xs font-semibold text-muted-foreground uppercase tracking-wide"
                style={{ gridTemplateColumns: "180px 1fr 100px 140px 140px 180px" }}>
                <span className="px-3 py-2">Part Number</span>
                <span className="px-3 py-2">Description</span>
                <span className="px-3 py-2 text-right">Quantity</span>
                <span className="px-3 py-2 text-right">Unit Price</span>
                <span className="px-3 py-2 text-right">Total Price</span>
                <span className="px-3 py-2 text-right">Action</span>
              </div>

              {/* Loading */}
              {loadingItems && (
                <div className="py-8 text-center text-sm text-muted-foreground">Loading extracted items…</div>
              )}
              {/* Error */}
              {!loadingItems && itemsError && (
                <div className="py-8 text-center text-sm text-destructive">Failed to load items: {itemsError}</div>
              )}

              {/* Rows */}
              {!loadingItems && (
                <div className="mb-4">
                  {extractedItems.length === 0 && !itemsError && (
                    <div className="py-8 text-center text-sm text-muted-foreground">
                      {activeRfqId
                        ? "No extracted BOM items found. Please check OCR upload result."
                        : "No items yet. Add a SKU manually or upload a BOM document."}
                    </div>
                  )}

                  {extractedItems.map((item) => {
                    const es = inlineEdit[item.id] || {};
                    const isPriceMissing = !item.price || item.priceStatus === "NOT_FOUND";

                    return (
                      <div key={item.id} className={`border-b border-border last:border-b-0 ${rowBg(item)}`}>
                        {/* Main grid row */}
                        <div className="flex items-center">
                          <div className="flex-1 grid items-center"
                            style={{ gridTemplateColumns: "180px 1fr 100px 140px 140px 180px" }}>
                            {/* PART NUMBER */}
                            <div className="px-3 py-3 text-sm font-medium font-mono text-foreground break-all">
                              {item.skuCode || ""}
                            </div>

                            {/* DESCRIPTION */}
                            <div className="px-3 py-3">
                              <div className="text-sm text-foreground leading-tight">{item.description || ""}</div>
                              <div className="flex items-center gap-1.5 mt-1 flex-wrap">
                                {item.type === "ai" && item.confidence && (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-primary/10 text-primary text-xs">
                                    <Sparkles className="w-3 h-3" />{item.confidence}%
                                  </span>
                                )}
                                {item.transportCost && (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-blue-50 text-blue-600 text-xs border border-blue-200">
                                    <Truck className="w-3.5 h-3.5" /><span className="font-mono">{formatCurrency(item.transportCost.cost)}</span>
                                  </span>
                                )}
                                {item.consumableCost && (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-purple-50 text-purple-600 text-xs border border-purple-200">
                                    <Package className="w-3.5 h-3.5" /><span className="font-mono">{formatCurrency(item.consumableCost.totalCost)}</span>
                                  </span>
                                )}
                                {item.sourceType && item.sourceType !== "AI_SUGGESTED" && (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-blue-100 text-blue-800 text-xs font-semibold border border-blue-200">
                                    {item.sourceType === "AI_CAD_SUGGESTED" ? "AI CAD Suggested" :
                                     item.sourceType === "AI_ADDED" ? "AI Added (CAD)" :
                                     item.sourceType === "RECONCILED" ? "Quantity Reconciled" :
                                     item.sourceType === "MERGED" ? "Duplicates Merged" : item.sourceType}
                                  </span>
                                )}
                                {item.sourceType === "AI_SUGGESTED" && (
                                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-violet-100 text-violet-800 text-xs font-semibold border border-violet-200">
                                    <Sparkles className="w-3 h-3 text-violet-500" />
                                    AI Suggested {item.confidence ? `(${Math.round(item.confidence)}%)` : ""}
                                  </span>
                                )}
                                </div>
                            </div>

                            {/* QTY */}
                            <div className="px-3 py-3 flex items-center justify-end gap-1">
                              <button onClick={() => updateItemQuantity(item.id, -1)} className="p-1 hover:bg-muted rounded transition-colors">
                                <Minus className="w-3.5 h-3.5" />
                              </button>
                              <span className="text-sm font-mono w-8 text-center">{item.quantity}</span>
                              <button onClick={() => updateItemQuantity(item.id, 1)} className="p-1 hover:bg-muted rounded transition-colors">
                                <Plus className="w-3.5 h-3.5" />
                              </button>
                            </div>

                            {/* UNIT PRICE */}
                            <div className="px-3 py-3 text-right">
                              {isPriceMissing ? (
                                <button
                                  onClick={() => startInlineEdit(item)}
                                  className="text-xs px-2 py-1 rounded bg-red-100 text-red-600 border border-red-200 hover:bg-red-200 transition-colors font-medium"
                                >
                                  + Enter price
                                </button>
                              ) : (item.priceStatus === "AI_SUGGESTED" || item.sourceType === "AI_SUGGESTED") ? (
                                <div className="flex items-center justify-end gap-1.5">
                                  <span className="text-xs text-muted-foreground">₹</span>
                                  <input
                                    type="number"
                                    min="0"
                                    step="0.01"
                                    value={
                                      inlineEdit[item.id]?.value !== undefined
                                        ? inlineEdit[item.id].value
                                        : item.price
                                    }
                                    onChange={(e) => {
                                      const val = e.target.value;
                                      const parsed = parseFloat(val) || 0;
                                      setExtractedItems((items) =>
                                        items.map((i) =>
                                          i.id === item.id ? { ...i, price: parsed } : i
                                        )
                                      );
                                      setInlineEdit((prev) => ({
                                        ...prev,
                                        [item.id]: {
                                          active: true,
                                          value: val,
                                          saving: false,
                                          error: null,
                                        },
                                      }));
                                    }}
                                    className="w-20 px-1.5 py-0.5 text-right text-sm border border-border rounded focus:outline-none focus:ring-1 focus:ring-primary font-mono bg-white"
                                    placeholder="Price"
                                  />
                                  <button
                                    onClick={async () => {
                                      const val = inlineEdit[item.id]?.value ?? String(item.price);
                                      const parsed = parseFloat(val);
                                      if (isNaN(parsed) || parsed < 0) return;
                                      try {
                                        if (typeof item.id === "string") {
                                          await updateBOMItemPrice(item.id, parsed);
                                        }
                                        setExtractedItems((items) =>
                                          items.map((i) =>
                                            i.id === item.id
                                              ? { ...i, price: parsed, priceStatus: "MANUAL_ENTERED", priceSource: "MANUAL" }
                                              : i
                                          )
                                        );
                                        setInlineEdit((prev) => {
                                          const copy = { ...prev };
                                          delete copy[item.id];
                                          return copy;
                                        });
                                      } catch (err) {
                                        console.error(err);
                                      }
                                    }}
                                    title="Accept Price"
                                    className="p-1 hover:bg-emerald-50 rounded text-emerald-600 hover:text-emerald-700 transition-colors"
                                  >
                                    <Check className="w-4 h-4" />
                                  </button>
                                </div>
                              ) : (
                                <div className="flex items-center justify-end gap-1">
                                  <span className="text-sm font-mono">{formatCurrency(item.price)}</span>
                                  <button
                                    onClick={() => startInlineEdit(item)}
                                    title="Edit price"
                                    className="p-1 hover:bg-muted rounded text-muted-foreground hover:text-foreground transition-colors"
                                  >
                                    <Pencil className="w-3 h-3" />
                                  </button>
                                </div>
                              )}
                            </div>

                            {/* TOTAL PRICE */}
                            <div className="px-3 py-3 text-right text-sm font-mono font-medium text-foreground">
                              {formatCurrency(item.quantity * item.price)}
                            </div>

                            {/* ACTION */}
                            <div className="px-3 py-2 flex items-center justify-end gap-1.5">
                              <button
                                onClick={() => openTransportModal(item)}
                                title="Add Transportation Cost"
                                className={`p-1.5 rounded-md text-xs font-medium border transition-colors ${
                                  item.transportCost
                                    ? "bg-blue-50 border-blue-400 text-blue-700 hover:bg-blue-100"
                                    : "bg-white border-blue-300 text-blue-600 hover:bg-blue-50"
                                }`}
                              >
                                <Truck className="w-3.5 h-3.5" />
                              </button>
                              <button
                                onClick={() => openConsumableModal(item)}
                                title="Add Consumable Cost"
                                className={`p-1.5 rounded-md text-xs font-medium border transition-colors ${
                                  item.consumableCost
                                    ? "bg-purple-50 border-purple-400 text-purple-700 hover:bg-purple-100"
                                    : "bg-white border-purple-300 text-purple-600 hover:bg-purple-50"
                                }`}
                              >
                                <Package className="w-3.5 h-3.5" />
                              </button>
                              <button
                                onClick={() => deleteItem(item.id)}
                                title="Delete item"
                                className="p-1.5 hover:bg-destructive/10 hover:text-destructive rounded transition-colors text-muted-foreground"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            </div>
                          </div>
                        </div>

                        {/* Inline price edit row (shown below main row) */}
                        {es.active && (
                          <div className="px-4 pb-3 flex items-center gap-2">
                            <span className="text-sm text-muted-foreground">₹</span>
                            <input
                              type="number"
                              min="0"
                              step="0.01"
                              value={es.value}
                              onChange={(e) =>
                                setInlineEdit((prev) => ({
                                  ...prev,
                                  [item.id]: { ...prev[item.id], value: e.target.value },
                                }))
                              }
                              className="w-32 px-2 py-1 text-sm border border-border rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/30 font-mono"
                              placeholder="Enter price"
                              autoFocus
                            />
                            <button
                              onClick={() => saveInlineEdit(item)}
                              disabled={es.saving}
                              className="flex items-center gap-1 px-2.5 py-1 bg-primary text-primary-foreground rounded-lg text-xs font-semibold hover:bg-primary/90 transition-colors disabled:opacity-60"
                            >
                              <Check className="w-3.5 h-3.5" />
                              {es.saving ? "Saving…" : "Save"}
                            </button>
                            <button
                              onClick={() => cancelInlineEdit(item.id)}
                              className="px-2 py-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
                            >
                              Cancel
                            </button>
                            {es.error && <span className="text-xs text-destructive">{es.error}</span>}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              <div className="flex items-center gap-3">
                <button
                  onClick={addManualItem}
                  className="flex items-center gap-2 px-4 py-2 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors text-sm font-medium"
                >
                  <Plus className="w-4 h-4" />
                  Add SKU
                </button>
              </div>
            </div>

            {/* Bottom Actions */}
            <div className="flex items-center justify-between gap-4 flex-wrap">
              <button
                onClick={() => navigate("/")}
                className="px-6 py-3 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
              >
                Cancel
              </button>

              <button
                onClick={() => setShowAISuggestionsModal(true)}
                className="flex items-center gap-3 px-6 py-3 bg-primary/10 border border-primary/20 text-primary rounded-lg hover:bg-primary/20 transition-colors font-medium relative"
              >
                <Sparkles className="w-5 h-5" />
                <div className="text-left">
                  <div className="text-sm font-semibold">AI Suggestions ({aiPendingCount})</div>
                  <div className="text-xs opacity-80">Review AI suggested prices</div>
                </div>
                <ArrowRight className="w-4 h-4" />
                {aiPendingCount > 0 && (
                  <span className="absolute -top-1.5 -right-1.5 w-5 h-5 rounded-full bg-primary text-primary-foreground text-xs flex items-center justify-center font-bold">
                    {aiPendingCount}
                  </span>
                )}
              </button>

              {proceedError && (
                <div className="text-xs text-destructive text-right">{proceedError}</div>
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
                <p className="text-lg font-semibold font-mono">{rfq ? rfq.rfq_number : "RFQ-001"}</p>
              </div>

              <div className="space-y-4">
                <div className="flex justify-between text-sm py-2 border-b border-border/60">
                  <span className="text-muted-foreground font-medium">Material Cost</span>
                  <span className="font-mono font-semibold">{formatCurrency(totals.materialCost)}</span>
                </div>

                <div className={`flex justify-between text-sm py-2 border-b border-border/60 ${totals.transportationCost > 0 ? "text-blue-700" : ""}`}>
                  <span className={`flex items-center gap-1.5 font-medium ${totals.transportationCost > 0 ? "text-blue-700" : "text-muted-foreground"}`}>
                    <Truck className="w-3.5 h-3.5" />
                    Transportation Cost
                  </span>
                  <span className={`font-mono font-semibold ${totals.transportationCost > 0 ? "text-blue-700" : "text-muted-foreground/60 text-xs italic"}`}>
                    {totals.transportationCost > 0 ? formatCurrency(totals.transportationCost) : "Not Configured"}
                  </span>
                </div>

                <div className="flex justify-between text-sm py-2 border-b border-border/60">
                  <span className={`flex items-center gap-1.5 font-medium ${totals.consumableCost > 0 ? "text-purple-700" : "text-muted-foreground"}`}>
                    <Package className="w-3.5 h-3.5" />
                    Consumable Cost
                  </span>
                  <span className={`font-mono font-semibold ${totals.consumableCost > 0 ? "text-purple-700" : "text-muted-foreground/60 text-xs italic"}`}>
                    {totals.consumableCost > 0 ? formatCurrency(totals.consumableCost) : "Not Configured"}
                  </span>
                </div>

                {/* Price intelligence summary */}
                {(aiPendingCount > 0 || missingPriceCount > 0) && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-1">
                    {aiPendingCount > 0 && (
                      <div className="flex items-center justify-between text-xs text-amber-700">
                        <span className="flex items-center gap-1"><Sparkles className="w-3 h-3" /> AI Pending Review</span>
                        <span className="font-semibold">{aiPendingCount} item{aiPendingCount > 1 ? "s" : ""}</span>
                      </div>
                    )}
                    {missingPriceCount > 0 && (
                      <div className="flex items-center justify-between text-xs text-red-600">
                        <span>⚠ Price Missing</span>
                        <span className="font-semibold">{missingPriceCount} item{missingPriceCount > 1 ? "s" : ""}</span>
                      </div>
                    )}
                  </div>
                )}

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
                      {totals.facilityCost > 0 ? (
                        <span className="font-mono">{formatCurrency(totals.facilityCost)}</span>
                      ) : (
                        <span className="text-muted-foreground/60 text-xs italic">Not Configured</span>
                      )}
                    </div>
                  </div>
                </div>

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
                      {totals.labourCost > 0 ? (
                        <span className="font-mono">{formatCurrency(totals.labourCost)}</span>
                      ) : (
                        <span className="text-muted-foreground/60 text-xs italic">Not Configured</span>
                      )}
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-muted-foreground">Process</span>
                      {totals.processCost > 0 ? (
                        <span className="font-mono">{formatCurrency(totals.processCost)}</span>
                      ) : (
                        <span className="text-muted-foreground/60 text-xs italic">Not Configured</span>
                      )}
                    </div>
                  </div>
                </div>

                {totals.aiSuggestedCost > 0 && (
                  <div className="flex justify-between text-sm py-2 border-t border-border/60">
                    <span className="text-muted-foreground flex items-center gap-1">
                      <Sparkles className="w-3 h-3 text-primary" />
                      AI Suggested Impact
                    </span>
                    <span className="font-mono font-medium text-primary">+{formatCurrency(totals.aiSuggestedCost)}</span>
                  </div>
                )}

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
                <button
                  onClick={handleDownloadQuote}
                  disabled={!isApproved}
                  className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <Download className="w-4 h-4" />
                  Download Quote
                </button>
                {!isApproved && (
                  <p className="text-xs text-muted-foreground text-center mt-1">
                    Approve quotation before downloading.
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Modals */}
      {showAISuggestionsModal && (
        <AISuggestionsModal
          onClose={() => setShowAISuggestionsModal(false)}
          aiSuggestedItems={aiItems}
          onAccept={acceptAISuggestionLocally}
          onReject={rejectAISuggestionLocally}
          onPriceOverride={handlePriceOverrideFromModal}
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
