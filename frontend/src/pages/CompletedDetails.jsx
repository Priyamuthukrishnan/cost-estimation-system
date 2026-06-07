import { useState, useEffect, useCallback } from "react";
import { ArrowLeft, Check, Download } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { formatCurrency } from "../utils/formatters";
// API services — replace initialExtractedItems import and all hardcoded cost values
import { fetchBOMItems, fetchQuotation, fetchRFQById, downloadQuotation } from "../services/rfqService";

export default function CompletedDetails() {
  const navigate = useNavigate();
  const { rfqId } = useParams();

  // ── API State ──────────────────────────────────────────────────────────────
  // Previously: extractedItems came from initialExtractedItems (mockData.js).
  // Now: fetched from GET /api/rfqs/{rfq_id}/bom-items → Neon PostgreSQL.
  const [extractedItems, setExtractedItems] = useState([]);
  const [loadingItems, setLoadingItems] = useState(false);
  const [itemsError, setItemsError] = useState(null);

  // Previously: all cost values were hardcoded literals in the JSX.
  // Now: fetched from GET /api/rfqs/{rfq_id}/quotation → quotation_summaries table.
  const [quotation, setQuotation] = useState(null);
  const [loadingQuotation, setLoadingQuotation] = useState(false);
  const [quotationError, setQuotationError] = useState(null);

  const [rfq, setRfq] = useState(null);
  const [loadingRFQ, setLoadingRFQ] = useState(false);

  // ── Load RFQ details ────────────────────────────────────────────────────────
  const loadRFQ = useCallback(async (rfqId) => {
    if (!rfqId) {
      setRfq(null);
      return;
    }
    setLoadingRFQ(true);
    try {
      const data = await fetchRFQById(rfqId);
      setRfq(data);
    } catch (err) {
      console.error("[CompletedDetails] Failed to load RFQ:", err.message);
    } finally {
      setLoadingRFQ(false);
    }
  }, []);

  // ── Load BOM items ─────────────────────────────────────────────────────────
  const loadBOMItems = useCallback(async (rfqId) => {
    if (!rfqId) {
      setExtractedItems([]);
      return;
    }
    setLoadingItems(true);
    setItemsError(null);
    try {
      // GET /api/rfqs/{rfq_id}/bom-items — previously initialExtractedItems from mockData.js
      const items = await fetchBOMItems(rfqId);
      // Normalise DB field names → UI field names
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
      console.error("[CompletedDetails] Failed to load BOM items:", err.message);
      setItemsError(err.message);
      setExtractedItems([]);
    } finally {
      setLoadingItems(false);
    }
  }, []);

  // ── Load Quotation Summary ─────────────────────────────────────────────────
  const loadQuotation = useCallback(async (rfqId) => {
    if (!rfqId) {
      setQuotation(null);
      return;
    }
    setLoadingQuotation(true);
    setQuotationError(null);
    try {
      // GET /api/rfqs/{rfq_id}/quotation
      // Previously all cost values were hardcoded (8750, 7200, 2450, 3250, etc.)
      const data = await fetchQuotation(rfqId);
      setQuotation(data); // null if 404 (no quotation yet)
    } catch (err) {
      console.error("[CompletedDetails] Failed to load quotation:", err.message);
      setQuotationError(err.message);
      setQuotation(null);
    } finally {
      setLoadingQuotation(false);
    }
  }, []);

  useEffect(() => {
    // rfqId comes from route param /rfq/:rfqId/completed
    loadBOMItems(rfqId);
    loadQuotation(rfqId);
    loadRFQ(rfqId);
  }, [loadBOMItems, loadQuotation, loadRFQ, rfqId]);

  // ── Helper: safe cost value ────────────────────────────────────────────────
  // Returns the DB value if quotation exists, otherwise 0.
  const cost = (field) => quotation?.[field] ?? 0;

  return (
    <div className="p-8">
      <div className="max-w-[1400px] mx-auto">
        <div className="mb-6">
          <button
            onClick={() => navigate("/")}
            className="flex items-center gap-2 text-muted-foreground hover:text-foreground transition-colors mb-4"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Dashboard
          </button>
          <div className="flex items-center justify-between">
            <h1 className="text-2xl font-semibold text-foreground">RFQ • RFQ-001 (Completed)</h1>
            <span className="inline-flex items-center px-4 py-1.5 rounded-full text-sm font-medium bg-success/10 text-success border border-success/20">
              Completed
            </span>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* ── Left: Extracted Items — now from DB via GET /api/rfqs/{id}/bom-items ── */}
          <div className="lg:col-span-2 space-y-6">
            <div className="bg-card border border-border rounded-xl p-6 shadow-sm">
              <h2 className="text-xl font-semibold text-foreground mb-6">Extracted Items</h2>

              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-border">
                      <th className="text-left px-4 py-3 text-xs font-semibold text-muted-foreground uppercase">ID</th>
                      <th className="text-left px-4 py-3 text-xs font-semibold text-muted-foreground uppercase">SKU (Item)</th>
                      <th className="text-right px-4 py-3 text-xs font-semibold text-muted-foreground uppercase">Quantity</th>
                      <th className="text-right px-4 py-3 text-xs font-semibold text-muted-foreground uppercase">Price</th>
                      <th className="text-right px-4 py-3 text-xs font-semibold text-muted-foreground uppercase">Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {/* Loading state */}
                    {loadingItems && (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-sm text-muted-foreground">Loading items…</td>
                      </tr>
                    )}

                    {/* Error state */}
                    {!loadingItems && itemsError && (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-sm text-destructive">
                          Failed to load items: {itemsError}
                        </td>
                      </tr>
                    )}

                    {/* Empty state */}
                    {!loadingItems && !itemsError && extractedItems.length === 0 && (
                      <tr>
                        <td colSpan={5} className="px-4 py-8 text-center text-sm text-muted-foreground">No items found.</td>
                      </tr>
                    )}

                    {/* Data rows — previously from initialExtractedItems (mockData.js) */}
                    {!loadingItems && !itemsError && extractedItems.map((item) => (
                      <tr key={item.id} className="border-b border-border bg-white">
                        <td className="px-4 py-4">
                          <div className="flex items-center gap-3">
                            <div
                              className={`w-1 h-8 rounded-full ${item.type === "ocr" ? "bg-ocr-indicator" : "bg-primary"
                                }`}
                            ></div>
                            <span className="text-sm font-mono">{item.id}</span>
                          </div>
                        </td>
                        <td className="px-4 py-4">
                          <div className="flex items-center gap-2">
                            <span className="text-sm text-foreground">{item.sku}</span>
                            {item.type === "ai" && (
                              <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-success/10 text-success text-xs">
                                <Check className="w-3 h-3" />
                                AI Accepted
                              </div>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-4 text-right text-sm font-mono">{item.quantity}</td>
                        <td className="px-4 py-4 text-right text-sm font-mono">{formatCurrency(item.price)}</td>
                        <td className="px-4 py-4 text-right text-sm font-mono font-medium">
                          {formatCurrency(item.quantity * item.price)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          {/* ── Right: Final Quotation — costs now fetched from DB quotation_summaries ── */}
          <div>
            <div className="bg-card border border-border rounded-xl p-6 shadow-sm sticky top-8">
              <h2 className="text-xl font-semibold text-foreground mb-6">Final Quotation</h2>

              <div className="mb-6">
                <h3 className="text-sm font-medium text-muted-foreground mb-1">RFQ ID</h3>
                <p className="text-lg font-semibold font-mono">RFQ-001</p>
              </div>

              {loadingQuotation && (
                <div className="py-4 text-center text-sm text-muted-foreground">Loading quotation…</div>
              )}

              {!loadingQuotation && quotationError && (
                <div className="py-4 text-center text-sm text-destructive">
                  Failed to load quotation: {quotationError}
                </div>
              )}

              {!loadingQuotation && (
                <div className="space-y-6">
                  {/* Purchase Component Cost — previously hardcoded 8750 / 7200 / 2450 */}
                  <div>
                    <h3 className="text-sm font-semibold text-foreground mb-3">Purchase Component Cost</h3>
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">On Demand Cost</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("on_demand_cost"))}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Long Term Cost</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("long_term_cost"))}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Facility Cost</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("facility_cost"))}</span>
                      </div>
                    </div>
                  </div>

                  {/* Operating Expenses — previously hardcoded 3250 / 1580 / 12500 / 4800 */}
                  <div className="border-t border-border pt-4">
                    <h3 className="text-sm font-semibold text-foreground mb-3">Operating Expenses</h3>
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Opex</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("opex_cost"))}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Compute</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("compute_cost"))}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Labour Cost</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("labour_cost"))}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Process Cost</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("process_cost"))}</span>
                      </div>
                    </div>
                  </div>

                  {/* Cost Summary — previously hardcoded 97.5 / 82.5 / 40710 */}
                  <div className="border-t border-border pt-4">
                    <h3 className="text-sm font-semibold text-foreground mb-3">Cost Summary</h3>
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">Material Cost</span>
                        <span className="font-mono font-medium">{formatCurrency(cost("material_cost"))}</span>
                      </div>
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">AI Impact</span>
                        <span className="font-mono font-medium text-success">
                          +{formatCurrency(cost("ai_suggested_cost"))}
                        </span>
                      </div>
                      <div className="flex justify-between pt-3 border-t border-border">
                        <span className="text-base font-semibold text-foreground">Total Cost</span>
                        <span className="text-lg font-bold font-mono text-primary">
                          {formatCurrency(cost("total_cost"))}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              <div className="mt-6 pt-6 border-t border-border">
                <button className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm">
                  <Download className="w-4 h-4" />
                  Download Quote
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
