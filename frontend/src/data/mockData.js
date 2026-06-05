export const emptyTransport = () => ({ mode: "", supplierLocation: "", distanceKm: "", cost: 0, remarks: "" });
export const emptyConsumable = () => ({ item: "", quantity: 1, unitCost: 0, totalCost: 0, remarks: "" });

export const mockRFQs = [
  { id: "RFQ-2026-001", customer: "TVS Motors", value: 1850000, status: "Completed", date: "2026-05-12" },
  { id: "RFQ-2026-002", customer: "Ashok Leyland", value: 3240000, status: "Pending", date: "2026-05-18" },
  { id: "RFQ-2026-003", customer: "Bosch", value: 2175000, status: "Completed", date: "2026-05-22" },
  { id: "RFQ-2026-004", customer: "Caterpillar", value: 4820000, status: "Pending", date: "2026-05-28" },
  { id: "RFQ-2026-005", customer: "Tata Motors", value: 6390000, status: "Completed", date: "2026-05-30" },
  { id: "RFQ-2026-006", customer: "Mahindra & Mahindra", value: 2980000, status: "Pending", date: "2026-06-01" },
  { id: "RFQ-2026-007", customer: "Kirloskar", value: 1460000, status: "Completed", date: "2026-06-02" },
  { id: "RFQ-2026-008", customer: "Larsen & Toubro", value: 5270000, status: "Completed", date: "2026-06-03" },
  { id: "RFQ-2026-009", customer: "Cummins India", value: 3105000, status: "Pending", date: "2026-06-03" },
  { id: "RFQ-2026-010", customer: "Royal Enfield", value: 1720000, status: "Pending", date: "2026-06-04" },
];

export const initialExtractedItems = [
  { id: 1, sku: "1234 - Nut", quantity: 100, price: 0.25, type: "ocr" },
  { id: 2, sku: "1256 - Screw", quantity: 200, price: 0.15, type: "ocr" },
  { id: 3, sku: "2568 - Bolt", quantity: 150, price: 0.35, type: "ai", confidence: 92 },
  { id: 4, sku: "3697 - Washer", quantity: 300, price: 0.10, type: "ai", confidence: 88 },
];
