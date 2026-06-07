import { useState } from "react";
import { X, FileUp, Loader2 } from "lucide-react";

export default function UploadModal({ onClose, onContinue, error }) {
  const [bomFile, setBomFile] = useState(null);
  const [cadFile, setCadFile] = useState(null);
  const [loading, setLoading] = useState(false);

  const handleContinue = async () => {
    setLoading(true);
    try {
      await onContinue({ bomFile, cadFile });
    } catch (err) {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-3xl w-full p-8">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-2xl font-semibold text-foreground">Upload RFQ Documents</h2>
          <button
            onClick={loading ? undefined : onClose}
            disabled={loading}
            className={`p-2 rounded-lg transition-colors ${
              loading ? "opacity-45 cursor-not-allowed" : "hover:bg-muted"
            }`}
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-muted-foreground mb-8">
          Upload BOM and CAD files for automated extraction and cost estimation.
        </p>

        {error && !loading && (
          <div className="mb-6 p-3 bg-red-50 border border-red-200 text-red-700 text-sm rounded-xl text-center font-medium">
            {error}
          </div>
        )}

        {loading && (
          <div className="mb-6 p-4 bg-primary/10 border border-primary/20 rounded-xl flex items-center gap-3 text-sm text-primary animate-pulse">
            <Loader2 className="w-5 h-5 animate-spin shrink-0 text-primary" />
            <span className="font-medium">
              Processing OCR extraction and price lookup. Please wait...
            </span>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
          {/* BOM File Card */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-3">BOM File</label>
            <div
              className={`relative border-2 border-dashed border-border rounded-xl p-8 text-center transition-all ${
                loading
                  ? "opacity-50 cursor-not-allowed"
                  : "hover:border-primary/50 hover:bg-primary/5 cursor-pointer"
              }`}
            >
              {bomFile && !loading && (
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setBomFile(null);
                  }}
                  className="absolute top-2 right-2 p-1 bg-muted hover:bg-destructive/10 hover:text-destructive rounded transition-colors z-10"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
              <input
                type="file"
                onChange={(e) => setBomFile(e.target.files?.[0] || null)}
                className="hidden"
                id="bom-upload"
                accept=".pdf,.csv,.xlsx,.png,.jpg,.jpeg"
                disabled={loading}
              />
              <label htmlFor={loading ? undefined : "bom-upload"} className={loading ? "cursor-not-allowed" : "cursor-pointer"}>
                <FileUp className="w-10 h-10 text-muted-foreground mx-auto mb-3" />
                <p className="text-sm font-medium text-foreground mb-1">
                  {bomFile ? bomFile.name : "Click to upload"}
                </p>
                <p className="text-xs text-muted-foreground">PDF, CSV, XLSX, PNG, JPG</p>
              </label>
            </div>
          </div>

          {/* CAD Drawings Card */}
          <div>
            <label className="block text-sm font-medium text-foreground mb-3">CAD Drawings</label>
            <div
              className={`relative border-2 border-dashed border-border rounded-xl p-8 text-center transition-all ${
                loading
                  ? "opacity-50 cursor-not-allowed"
                  : "hover:border-primary/50 hover:bg-primary/5 cursor-pointer"
              }`}
            >
              {cadFile && !loading && (
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setCadFile(null);
                  }}
                  className="absolute top-2 right-2 p-1 bg-muted hover:bg-destructive/10 hover:text-destructive rounded transition-colors z-10"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
              <input
                type="file"
                onChange={(e) => setCadFile(e.target.files?.[0] || null)}
                className="hidden"
                id="cad-upload"
                accept=".pdf,.dwg,.dxf,.step,.png,.jpg,.jpeg"
                disabled={loading}
              />
              <label htmlFor={loading ? undefined : "cad-upload"} className={loading ? "cursor-not-allowed" : "cursor-pointer"}>
                <FileUp className="w-10 h-10 text-muted-foreground mx-auto mb-3" />
                <p className="text-sm font-medium text-foreground mb-1">
                  {cadFile ? cadFile.name : "Click to upload"}
                </p>
                <p className="text-xs text-muted-foreground">PDF, DWG, DXF, STEP, PNG, JPG</p>
              </label>
            </div>
          </div>
        </div>

        <div className="flex gap-3 justify-end">
          <button
            onClick={loading ? undefined : onClose}
            disabled={loading}
            className={`px-5 py-2.5 bg-secondary text-secondary-foreground rounded-lg transition-colors font-medium ${
              loading ? "opacity-50 cursor-not-allowed" : "hover:bg-secondary/80"
            }`}
          >
            Cancel
          </button>
          <button
            onClick={handleContinue}
            disabled={loading || (!bomFile && !cadFile)}
            className="px-5 py-2.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center min-w-[150px]"
          >
            {loading ? (
              <span className="flex items-center gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-primary-foreground" />
                Processing...
              </span>
            ) : (
              "Upload & Continue"
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
