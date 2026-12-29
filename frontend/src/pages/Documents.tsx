import { useCallback, useEffect, useRef, useState } from "react";
import { Upload, CheckCircle2, Loader2, XCircle, FileText } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, getDefaultProject, type DocumentItem } from "@/lib/api";

const DOC_TYPES = ["spec", "submittal", "rfi", "schedule", "minutes"];

const STATUS_BADGE: Record<string, { icon: React.ComponentType<{ className?: string }>; cls: string; label: string }> = {
  ready: { icon: CheckCircle2, cls: "text-emerald-500", label: "Ready" },
  indexing: { icon: Loader2, cls: "text-amber-500 animate-spin", label: "Indexing" },
  pending: { icon: Loader2, cls: "text-muted-foreground animate-spin", label: "Pending" },
  error: { icon: XCircle, cls: "text-destructive", label: "Error" },
};

export function Documents() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [docType, setDocType] = useState("spec");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async (pid: string) => {
    try {
      setDocs(await api.listDocuments(pid));
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    getDefaultProject().then((p) => {
      if (!p) return;
      setProjectId(p.id);
      refresh(p.id);
    });
  }, [refresh]);

  // Poll while any document is still being processed.
  useEffect(() => {
    if (!projectId) return;
    const anyPending = docs.some((d) => d.status === "pending" || d.status === "indexing");
    if (!anyPending) return;
    const t = setInterval(() => refresh(projectId), 2000);
    return () => clearInterval(t);
  }, [projectId, docs, refresh]);

  async function onUpload(file: File) {
    if (!projectId) return;
    setUploading(true);
    setUploadError(null);
    try {
      await api.uploadDocument(projectId, file, docType);
      await refresh(projectId);
    } catch (error) {
      setUploadError(error instanceof Error ? error.message : String(error));
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Documents</h1>
        <p className="text-muted-foreground">
          Upload project documents (specs, RFIs, submittals, schedules, minutes) and track their
          ingestion status.
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle>Upload Document</CardTitle>
          <CardDescription>PDF, DOCX or XLSX — parsed, chunked and embedded automatically.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Document Type</label>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="rounded-md border border-border bg-background px-3 py-2 text-sm"
            >
              {DOC_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </div>
          <input
            ref={fileRef}
            type="file"
            accept=".pdf,.docx,.xlsx"
            className="hidden"
            onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0])}
          />
          <Button onClick={() => fileRef.current?.click()} disabled={!projectId || uploading}>
            {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
            Choose File
          </Button>
        </CardContent>
      </Card>
      {uploadError && (
        <p role="alert" className="rounded-md border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
          {uploadError}
        </p>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Document Library</CardTitle>
          <CardDescription>{docs.length} documents in this project</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs uppercase text-muted-foreground">
                <th className="px-6 py-3">Filename</th>
                <th className="px-6 py-3">Type</th>
                <th className="px-6 py-3">Chunks</th>
                <th className="px-6 py-3">Status</th>
              </tr>
            </thead>
            <tbody>
              {docs.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-6 py-8 text-center text-muted-foreground">
                    No documents yet. Upload one above, or run the seed script.
                  </td>
                </tr>
              )}
              {docs.map((d) => {
                const badge = STATUS_BADGE[d.status] ?? STATUS_BADGE.pending;
                const Icon = badge.icon;
                return (
                  <tr key={d.document_id} className="border-b border-border/60">
                    <td className="px-6 py-3">
                      <span className="flex items-center gap-2 font-medium">
                        <FileText className="h-4 w-4 text-muted-foreground" />
                        {d.filename}
                      </span>
                    </td>
                    <td className="px-6 py-3 text-muted-foreground">{d.doc_type ?? "—"}</td>
                    <td className="px-6 py-3 text-muted-foreground">{d.chunk_count}</td>
                    <td className="px-6 py-3">
                      <span className="flex items-center gap-2">
                        <Icon className={`h-4 w-4 ${badge.cls}`} />
                        {badge.label}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
