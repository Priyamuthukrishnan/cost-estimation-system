/**
 * frontend/src/services/rfqService.js
 * ------------------------------------
 * Service functions for all RFQ-related API calls.
 *
 * Replaces direct usage of mockRFQs and initialExtractedItems from
 * frontend/src/data/mockData.js.
 *
 * All functions return Promises that resolve to the response data.
 */

import apiClient from "./api";

// ── RFQ List ──────────────────────────────────────────────────────────────────

/**
 * Fetch all RFQs from the backend.
 * Previously: mockRFQs array from mockData.js
 * Now: GET /api/rfqs → Neon PostgreSQL rfqs table
 *
 * @param {Object} params - Optional query parameters
 * @param {string} [params.status] - Filter by status (pending|completed|reviewing)
 * @param {number} [params.skip]   - Offset for pagination
 * @param {number} [params.limit]  - Page size (default 100)
 * @returns {Promise<{total: number, items: Array}>}
 */
export async function fetchRFQs(params = {}) {
  return apiClient.get("/api/rfqs", { params });
}

// ── Single RFQ ────────────────────────────────────────────────────────────────

/**
 * Fetch a single RFQ by its UUID.
 * Previously: find in mockRFQs
 * Now: GET /api/rfqs/{id} → Neon PostgreSQL rfqs table
 *
 * @param {string} rfqId - UUID of the RFQ
 * @returns {Promise<Object>} RFQ record
 */
export async function fetchRFQById(rfqId) {
  return apiClient.get(`/api/rfqs/${rfqId}`);
}

// ── Create RFQ ────────────────────────────────────────────────────────────────

/**
 * Create a new RFQ record in the database.
 * Now: POST /api/rfqs → persists to Neon PostgreSQL
 *
 * @param {Object} rfqData - { rfq_number, customer, status, total_value }
 * @returns {Promise<Object>} Newly created RFQ record
 */
export async function createRFQ(rfqData) {
  return apiClient.post("/api/rfqs", rfqData);
}

// ── BOM Items for an RFQ ──────────────────────────────────────────────────────

/**
 * Fetch all BOM items for a given RFQ.
 * Previously: initialExtractedItems from mockData.js
 * Now: GET /api/rfqs/{id}/bom-items → Neon PostgreSQL bom_items table
 *
 * @param {string} rfqId - UUID of the parent RFQ
 * @returns {Promise<Array>} List of BOM item records
 */
export async function fetchBOMItems(rfqId) {
  return apiClient.get(`/api/rfqs/${rfqId}/bom-items`);
}

/**
 * Fetch AI suggestions for a given RFQ.
 * Now: GET /api/rfqs/{id}/ai-suggestions
 */
export async function fetchAISuggestions(rfqId) {
  return apiClient.get(`/api/rfqs/${rfqId}/ai-suggestions`);
}

// ── Create BOM Item ───────────────────────────────────────────────────────────

/**
 * Persist a single BOM item to the database.
 * Previously BOM items only existed in React local state.
 * Now: POST /api/bom-items → persists to Neon PostgreSQL
 *
 * @param {Object} itemData - BOM item payload
 * @returns {Promise<Object>} Created BOM item record
 */
export async function createBOMItem(itemData) {
  return apiClient.post("/api/bom-items", itemData);
}

// ── Quotation Summary ─────────────────────────────────────────────────────────

/**
 * Fetch the quotation summary for a given RFQ.
 * Previously: hardcoded cost values in Extraction.jsx / CompletedDetails.jsx
 * Now: GET /api/rfqs/{id}/quotation → Neon PostgreSQL quotation_summaries table
 *
 * Returns null if no quotation exists yet (404 is swallowed).
 *
 * @param {string} rfqId - UUID of the parent RFQ
 * @returns {Promise<Object|null>} QuotationSummary or null
 */
export async function fetchQuotation(rfqId) {
  try {
    return await apiClient.get(`/api/rfqs/${rfqId}/quotation`);
  } catch (err) {
    // Treat 404 as "not yet generated" — caller renders empty state
    if (err.message?.includes("not found") || err.message?.includes("404")) {
      return null;
    }
    throw err;
  }
}

/**
 * Save (create or update) the quotation summary for a given RFQ.
 * Calls POST /api/rfqs/{rfqId}/quotation with cost breakdown.
 *
 * @param {string} rfqId    - UUID of the parent RFQ
 * @param {Object} payload  - Cost breakdown matching QuotationSummaryCreate schema
 * @returns {Promise<Object>} Saved QuotationSummary record
 */
export async function saveQuotation(rfqId, payload) {
  return apiClient.post(`/api/rfqs/${rfqId}/quotation`, payload);
}


// ── Upload BOM / CAD ──────────────────────────────────────────────────────────

/**
 * Upload BOM and CAD files for extraction and AI-assisted matching.
 * Accepts FormData containing bom_file, cad_file, and optional rfq_id.
 *
 * @param {FormData} formData - multipart/form-data payload
 * @returns {Promise<Object>} Upload result payload
 */
export async function uploadBOMCAD(formData, rfqId = null) {
  if (rfqId) {
    formData.append("rfq_id", rfqId);
  }
  return apiClient.post("/api/upload/bom-cad", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
}


// ── AI Price Intelligence ──────────────────────────────────────────────────────

/**
 * Manually override the unit price for a BOM item.
 * Sets price_source=MANUAL and price_status=MANUAL_ENTERED.
 * The original AI-suggested price is preserved in ai_suggestions for audit.
 *
 * @param {string} itemId    - UUID of the BOM item
 * @param {number} unitPrice - New price value
 * @param {string} [notes]   - Optional note about the override
 * @returns {Promise<Object>} Updated BOM item summary
 */
export async function updateBOMItemPrice(itemId, unitPrice, notes = null) {
  return apiClient.patch(`/api/bom-items/${itemId}/price`, {
    unit_price: unitPrice,
    ...(notes ? { notes } : {}),
  });
}

/**
 * Accept an AI-suggested price.
 * Confirms the AI price on the BOM item (price_status → FOUND).
 *
 * @param {string} suggestionId - UUID of the AISuggestion
 * @returns {Promise<Object>} Updated AISuggestion record
 */
export async function acceptAISuggestion(suggestionId) {
  return apiClient.patch(`/api/ai-suggestions/${suggestionId}/accept`, {});
}

/**
 * Reject an AI-suggested price.
 * Clears the price on the BOM item (price_status → NOT_FOUND) for manual entry.
 *
 * @param {string} suggestionId - UUID of the AISuggestion
 * @returns {Promise<Object>} Updated AISuggestion record
 */
export async function rejectAISuggestion(suggestionId) {
  return apiClient.patch(`/api/ai-suggestions/${suggestionId}/reject`, {});
}

/**
 * Download approved quotation summary and BOM items as a CSV file.
 * Returns a Promise resolving to the Blob content.
 *
 * @param {string} rfqId - UUID of the RFQ
 * @returns {Promise<Blob>} CSV file content as a Blob
 */
export async function downloadQuotation(rfqId) {
  return apiClient.get(`/api/rfqs/${rfqId}/download`, { responseType: "blob" });
}

/**
 * Trigger AI price search for a single BOM item.
 * POST /api/bom-items/{itemId}/search-price
 *
 * @param {string} itemId - UUID of the BOM item
 * @returns {Promise<Object>} { bom_item, suggestion }
 */
export async function searchBOMItemPrice(itemId) {
  return apiClient.post(`/api/bom-items/${itemId}/search-price`, {});
}

/**
 * Trigger bulk AI search for missing prices in an RFQ.
 * POST /api/rfqs/{rfqId}/search-missing-prices
 *
 * @param {string} rfqId - UUID of the parent RFQ
 * @returns {Promise<Object>} { rfq_id, processed_count, resolved_count, created_suggestions_count, updated_items }
 */
export async function searchMissingPrices(rfqId) {
  return apiClient.post(`/api/rfqs/${rfqId}/search-missing-prices`, {});
}

