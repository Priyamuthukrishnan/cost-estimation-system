import { useState } from "react";
import { X, FileUp } from "lucide-react";

export default function UploadModal({ onClose, onContinue }) {
  const [bomFile, setBomFile] = useState(null);
  const [cadFile, setCadFile] = useState(null);

  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-3xl w-full p-8">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-2xl font-semibold text-foreground">Upload RFQ Documents</h2>
          <button
            onClick={onClose}
            className="p-2 hover:bg-muted rounded-lg transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <p className="text-muted-foreground mb-8">
          Upload BOM and CAD files for automated extraction and cost estimation.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-8">
          <div>
            <label className="block text-sm font-medium text-foreground mb-3">BOM File</label>
            <div className="relative border-2 border-dashed border-border rounded-xl p-8 text-center hover:border-primary/50 hover:bg-primary/5 transition-all cursor-pointer">
              {bomFile && (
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
              />
              <label htmlFor="bom-upload" className="cursor-pointer">
                <FileUp className="w-10 h-10 text-muted-foreground mx-auto mb-3" />
                <p className="text-sm font-medium text-foreground mb-1">
                  {bomFile ? bomFile.name : "Click to upload"}
                </p>
                <p className="text-xs text-muted-foreground">PDF, CSV, XLSX</p>
              </label>
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-foreground mb-3">CAD Drawings</label>
            <div className="relative border-2 border-dashed border-border rounded-xl p-8 text-center hover:border-primary/50 hover:bg-primary/5 transition-all cursor-pointer">
              {cadFile && (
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
                accept=".pdf,.png,.jpg,.jpeg,.dwg,.dxf,.step"
              />
              <label htmlFor="cad-upload" className="cursor-pointer">
                <FileUp className="w-10 h-10 text-muted-foreground mx-auto mb-3" />
                <p className="text-sm font-medium text-foreground mb-1">
                  {cadFile ? cadFile.name : "Click to upload"}
                </p>
                <p className="text-xs text-muted-foreground">PDF, DWG, DXF, STEP</p>
              </label>
            </div>
          </div>
        </div>

        <div className="flex gap-3 justify-end">
          <button
            onClick={onClose}
            className="px-5 py-2.5 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
          >
            Cancel
          </button>
          <button
            onClick={() => onContinue({ bomFile, cadFile })}
            className="px-5 py-2.5 bg-primary text-primary-foreground rounded-lg hover:bg-primary/90 transition-colors font-medium shadow-sm"
          >
            Upload & Continue
          </button>
        </div>
      </div>
    </div>
  );
}
