import { X, FileText } from "lucide-react";

export default function DocumentsModal({ onClose, bomFile, cadFile }) {
  return (
    <div className="fixed inset-0 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 z-50">
      <div className="bg-card border border-border rounded-2xl shadow-2xl max-w-3xl w-full p-8">
        <div className="flex items-center justify-between mb-6">
          <h2 className="text-2xl font-semibold text-foreground">Uploaded Documents</h2>
          <button
            onClick={onClose}
            className="p-2 hover:bg-muted rounded-lg transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="space-y-4">
          <div className="bg-muted/50 border border-border rounded-lg p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-3">
                <FileText className="w-6 h-6 text-primary" />
                <div>
                  <p className="text-sm font-semibold text-foreground">BOM File</p>
                  <p className="text-xs text-muted-foreground">{bomFile?.name || "bom_sample.pdf"}</p>
                </div>
              </div>
              <span className="text-xs text-muted-foreground">Uploaded: 2024-06-04 10:30 AM</span>
            </div>
          </div>

          <div className="bg-muted/50 border border-border rounded-lg p-4">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-3">
                <FileText className="w-6 h-6 text-primary" />
                <div>
                  <p className="text-sm font-semibold text-foreground">CAD Drawings</p>
                  <p className="text-xs text-muted-foreground">{cadFile?.name || "cad_drawing.dwg"}</p>
                </div>
              </div>
              <span className="text-xs text-muted-foreground">Uploaded: 2024-06-04 10:30 AM</span>
            </div>
          </div>
        </div>

        <div className="flex gap-3 justify-end mt-6">
          <button
            onClick={onClose}
            className="px-5 py-2.5 bg-secondary text-secondary-foreground rounded-lg hover:bg-secondary/80 transition-colors font-medium"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
