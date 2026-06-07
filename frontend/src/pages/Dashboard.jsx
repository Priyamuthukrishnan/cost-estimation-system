import { useState, useMemo, useEffect, useCallback } from "react";
import { Search, Upload, ChevronLeft, ChevronRight, FileText, Clock, CheckCircle2, IndianRupee } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { formatCurrency, formatCrore, formatDate } from "../utils/formatters";
import UploadModal from "../components/UploadModal";
// API service — replaces direct import of mockRFQs from mockData.js
import { fetchRFQs, uploadBOMCAD } from "../services/rfqService";

export default function Dashboard({ onUploadContinue, currentRfqId }) {
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("All");
  const [currentPage, setCurrentPage] = useState(1);
  const [showUploadModal, setShowUploadModal] = useState(false);
  const itemsPerPage = 8;

  // ── API State ──────────────────────────────────────────────────────────────
  // Previously: data came from mockRFQs (mockData.js) — static array.
  // Now: fetched from GET /api/rfqs → Neon PostgreSQL rfqs table.
  const [rfqs, setRfqs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [uploadError, setUploadError] = useState(null);

  // ── Fetch RFQs from backend ────────────────────────────────────────────────
  const loadRFQs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      // GET /api/rfqs — returns { total, items }
      const data = await fetchRFQs();
      setRfqs(data.items ?? []);
    } catch (err) {
      console.error("[Dashboard] Failed to load RFQs:", err.message);
      setError(err.message);
      setRfqs([]); // graceful empty state — UI renders zero rows, not a crash
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadRFQs();
  }, [loadRFQs]);

  // ── Normalise status field ─────────────────────────────────────────────────
  // DB stores lowercase ("pending", "completed"); UI expects title-case.
  const normaliseStatus = (s) =>
    s ? s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() : s;

  // ── Filter + paginate (client-side, same logic as before) ─────────────────
  const filteredRFQs = useMemo(() => {
    return rfqs.filter((rfq) => {
      const id = rfq.rfq_number ?? rfq.id ?? "";
      const customer = rfq.customer ?? "";
      const status = normaliseStatus(rfq.status);
      const matchesSearch =
        id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        customer.toLowerCase().includes(searchQuery.toLowerCase());
      const matchesStatus = statusFilter === "All" || status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [rfqs, searchQuery, statusFilter]);

  const totalPages = Math.ceil(filteredRFQs.length / itemsPerPage);
  const paginatedRFQs = filteredRFQs.slice(
    (currentPage - 1) * itemsPerPage,
    currentPage * itemsPerPage
  );

  // ── Dashboard stats — computed from DB data (was from mockRFQs) ───────────
  const stats = useMemo(() => {
    const total = rfqs.length;
    const pending = rfqs.filter((r) => normaliseStatus(r.status) === "Pending").length;
    const completed = rfqs.filter((r) => normaliseStatus(r.status) === "Completed").length;
    const totalValue = rfqs.reduce((sum, r) => sum + (r.total_value ?? 0), 0);
    return { total, pending, completed, totalValue };
  }, [rfqs]);

  const handleReviewClick = (rfq) => {
    navigate(`/rfq/${rfq.id}/extraction`);
  };

  const handleViewClick = (rfq) => {
    navigate(`/rfq/${rfq.id}/completed`);
  };

  return (
    <div className="p-8">
      <div className="max-w-[1600px] mx-auto">
        <header className="flex items-center justify-between mb-8">
          <h1 className="text-3xl font-semibold text-foreground">RFQ Cost Estimation Dashboard</h1>
          <button
            onClick={() => setShowUploadModal(true)}
            className="flex items-center gap-2 px-5 py-2.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm"
          >
            <Upload className="w-4 h-4" />
            Upload RFQ
          </button>
        </header>
        {uploadError && (
          <div className="mb-6 rounded-xl border border-destructive bg-destructive/10 px-4 py-3 text-sm text-destructive">
            {uploadError}
          </div>
        )}

        {/* ── Stats Cards — data now comes from DB, not mockRFQs ── */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
          {/* Total RFQs - Blue */}
          <div className="bg-white border border-border rounded-xl p-6 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm text-muted-foreground font-medium">Total RFQs</span>
              <div className="w-10 h-10 rounded-lg bg-blue-50 flex items-center justify-center">
                <FileText className="w-5 h-5 text-blue-600" />
              </div>
            </div>
            <div className="text-3xl font-semibold text-blue-600 mb-1">{stats.total}</div>
            <p className="text-xs text-muted-foreground">All time requests</p>
          </div>

          {/* Pending RFQs - Amber */}
          <div className="bg-white border border-border rounded-xl p-6 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm text-muted-foreground font-medium">Pending RFQs</span>
              <div className="w-10 h-10 rounded-lg bg-amber-50 flex items-center justify-center">
                <Clock className="w-5 h-5 text-amber-500" />
              </div>
            </div>
            <div className="text-3xl font-semibold text-amber-500 mb-1">{stats.pending}</div>
            <p className="text-xs text-muted-foreground">Awaiting review</p>
          </div>

          {/* Completed RFQs - Green */}
          <div className="bg-white border border-border rounded-xl p-6 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm text-muted-foreground font-medium">Completed RFQs</span>
              <div className="w-10 h-10 rounded-lg bg-emerald-50 flex items-center justify-center">
                <CheckCircle2 className="w-5 h-5 text-emerald-600" />
              </div>
            </div>
            <div className="text-3xl font-semibold text-emerald-600 mb-1">{stats.completed}</div>
            <p className="text-xs text-muted-foreground">Successfully processed</p>
          </div>

          {/* Total RFQ Value - Purple */}
          <div className="bg-white border border-border rounded-xl p-6 shadow-sm">
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm text-muted-foreground font-medium">Total RFQ Value</span>
              <div className="w-10 h-10 rounded-lg bg-purple-50 flex items-center justify-center">
                <IndianRupee className="w-5 h-5 text-purple-600" />
              </div>
            </div>
            <div className="text-2xl font-semibold text-purple-600 mb-1">{formatCrore(stats.totalValue)}</div>
            <p className="text-xs text-muted-foreground">Aggregate quote value</p>
          </div>
        </div>

        {/* ── Search & Filter ── */}
        <div className="bg-card border border-border rounded-xl p-5 mb-6 shadow-sm">
          <div className="flex flex-col md:flex-row gap-4 items-center">
            <div className="flex-1 relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
              <input
                type="text"
                placeholder="Search RFQ ID or Customer..."
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setCurrentPage(1);
                }}
                className="w-full pl-10 pr-4 py-2.5 bg-input-background border border-input rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-ring"
              />
            </div>
            <div className="flex gap-2 shrink-0">
              {["All", "Pending", "Completed"].map((s) => (
                <button
                  key={s}
                  onClick={() => { setStatusFilter(s); setCurrentPage(1); }}
                  className={`px-4 py-2.5 text-sm font-medium rounded-lg transition-all whitespace-nowrap ${
                    statusFilter === s
                      ? "bg-primary text-primary-foreground shadow-sm"
                      : "bg-secondary text-secondary-foreground hover:bg-secondary/80"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* ── RFQ Table — rows now come from DB via GET /api/rfqs ── */}
        <div className="bg-card border border-border rounded-xl overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-border bg-muted/50">
                  <th className="text-left px-6 py-4 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    RFQ ID
                  </th>
                  <th className="text-left px-6 py-4 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    Customer
                  </th>
                  <th className="text-right px-6 py-4 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    RFQ Value
                  </th>
                  <th className="text-left px-6 py-4 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    Status
                  </th>
                  <th className="text-left px-6 py-4 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    Date
                  </th>
                  <th className="text-center px-6 py-4 text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                    Action
                  </th>
                </tr>
              </thead>
              <tbody>
                {/* Loading state */}
                {loading && (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-sm text-muted-foreground">
                      Loading RFQs…
                    </td>
                  </tr>
                )}

                {/* Error state */}
                {!loading && error && (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-sm text-destructive">
                      Failed to load RFQs: {error}
                    </td>
                  </tr>
                )}

                {/* Empty state */}
                {!loading && !error && filteredRFQs.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-sm text-muted-foreground">
                      No RFQs found.
                    </td>
                  </tr>
                )}

                {/* Data rows */}
                {!loading && !error && paginatedRFQs.map((rfq, index) => {
                  const displayStatus = normaliseStatus(rfq.status);
                  return (
                    <tr
                      key={rfq.id}
                      className={`border-b border-border hover:bg-muted/30 transition-colors ${
                        index === paginatedRFQs.length - 1 ? "border-b-0" : ""
                      }`}
                    >
                      <td className="px-6 py-4 text-sm font-medium font-mono">{rfq.rfq_number}</td>
                      <td className="px-6 py-4 text-sm text-foreground">{rfq.customer}</td>
                      <td className="px-6 py-4 text-sm text-right font-medium font-mono">
                        {formatCurrency(rfq.total_value ?? 0)}
                      </td>
                      <td className="px-6 py-4">
                        <span
                          className={`inline-flex items-center px-3 py-1 rounded-full text-xs font-medium ${
                            displayStatus === "Completed"
                              ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                              : "bg-orange-50 text-orange-600 border border-orange-200"
                          }`}
                        >
                          {displayStatus}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-sm text-muted-foreground">
                        {formatDate(rfq.created_at)}
                      </td>
                      <td className="px-6 py-4 text-center">
                        {displayStatus === "Pending" ? (
                          <button
                            onClick={() => handleReviewClick(rfq)}
                            className="px-5 py-2 text-sm font-medium rounded-lg bg-blue-600 text-white hover:bg-blue-700 transition-colors shadow-sm"
                          >
                            Review
                          </button>
                        ) : (
                          <button
                            onClick={() => handleViewClick(rfq)}
                            className="px-5 py-2 text-sm font-medium rounded-lg bg-white text-gray-600 hover:bg-gray-50 border border-gray-300 transition-colors"
                          >
                            View
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {!loading && !error && filteredRFQs.length > 0 && (
            <div className="flex items-center justify-between px-6 py-4 border-t border-border bg-muted/20">
              <div className="text-sm text-muted-foreground">
                Showing <span className="font-medium text-foreground">{(currentPage - 1) * itemsPerPage + 1}</span> to{" "}
                <span className="font-medium text-foreground">
                  {Math.min(currentPage * itemsPerPage, filteredRFQs.length)}
                </span>{" "}
                of <span className="font-medium text-foreground">{filteredRFQs.length}</span> results
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                  disabled={currentPage === 1}
                  className="p-2 rounded-lg border border-border hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <div className="flex items-center gap-1">
                  {Array.from({ length: totalPages }, (_, i) => i + 1).map((page) => (
                    <button
                      key={page}
                      onClick={() => setCurrentPage(page)}
                      className={`min-w-[32px] h-8 px-2 text-sm font-medium rounded-lg transition-colors ${
                        currentPage === page
                          ? "bg-primary text-primary-foreground"
                          : "hover:bg-muted text-muted-foreground"
                      }`}
                    >
                      {page}
                    </button>
                  ))}
                </div>
                <button
                  onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                  disabled={currentPage === totalPages || totalPages === 0}
                  className="p-2 rounded-lg border border-border hover:bg-muted disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {showUploadModal && (
        <UploadModal
          onClose={() => {
            setShowUploadModal(false);
            setUploadError(null);
          }}
          error={uploadError}
          onContinue={async (files) => {
            console.log("[DEBUG] Upload started. Files:", files);
            setUploadError(null);
            try {
              const formData = new FormData();
              if (files.bomFile) formData.append("bom_file", files.bomFile);
              if (files.cadFile) formData.append("cad_file", files.cadFile);
              
              const response = await uploadBOMCAD(formData);
              console.log("[DEBUG] Upload response received:", response);
              
              const resolvedRfqId = response?.rfq?.id || currentRfqId;
              const bomItemsInserted = response?.bom_items_inserted ?? 0;
              console.log("[DEBUG] Resolved rfqId:", resolvedRfqId, "bomItemsInserted:", bomItemsInserted);
              
              if (!resolvedRfqId) {
                throw new Error("Upload succeeded but RFQ ID was not returned.");
              }
              
              if (bomItemsInserted > 0) {
                if (onUploadContinue) {
                  onUploadContinue(files, response);
                }
                setShowUploadModal(false);
                console.log("[DEBUG] Navigating to extraction page:", `/rfq/${resolvedRfqId}/extraction`);
                navigate(`/rfq/${resolvedRfqId}/extraction`, { state: { warnings: response.warnings || [] } });
              } else {
                const warningText = response.warnings && response.warnings.length > 0
                  ? response.warnings.join(". ")
                  : "OCR text extracted but BOM parser could not identify item rows.";
                setUploadError(warningText);
                throw new Error(warningText);
              }
            } catch (err) {
              console.error("[DEBUG] Upload failed error:", err);
              setUploadError(err.message || "Upload failed.");
              throw err; // re-throw so the modal can stop its loading spinner
            }
          }}
        />
      )}
    </div>
  );
}
