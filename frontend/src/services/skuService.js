/**
 * frontend/src/services/skuService.js
 * -------------------------------------
 * Service functions for SKU Master catalogue API calls.
 *
 * Replaces hardcoded SKU prices that were embedded in the mock BOM items
 * (initialExtractedItems from mockData.js).
 *
 * All functions return Promises that resolve to the response data.
 */

import apiClient from "./api";

// ── SKU Price List ────────────────────────────────────────────────────────────

/**
 * Fetch the full active SKU catalogue with standard unit prices.
 * Previously: prices were hardcoded in initialExtractedItems (mockData.js)
 * Now: GET /api/sku-prices → Neon PostgreSQL sku_master table
 *
 * @param {Object} params - Optional query parameters
 * @param {string} [params.category]    - Filter by category
 * @param {boolean} [params.active_only] - Return only active SKUs (default true)
 * @returns {Promise<Array>} List of SKUMaster records with standard_price
 */
export async function fetchSKUPrices(params = { active_only: true }) {
  return apiClient.get("/api/sku-prices", { params });
}

// ── SKU Price Lookup Helper ───────────────────────────────────────────────────

/**
 * Look up the standard price for a given SKU code.
 * Returns undefined if the SKU is not in the catalogue.
 *
 * @param {Array} skuList    - Result of fetchSKUPrices()
 * @param {string} skuCode   - The SKU code to look up
 * @returns {number|undefined}
 */
export function lookupSKUPrice(skuList, skuCode) {
  const match = skuList.find(
    (sku) => sku.sku_code.toLowerCase() === skuCode.toLowerCase()
  );
  return match?.standard_price;
}
