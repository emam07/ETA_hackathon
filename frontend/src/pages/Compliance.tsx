import { useEffect, useMemo, useState } from "react";
import { Loader2, Play, Download, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  api,
  getDefaultProject,
  type DocumentItem,
  type Finding,
  type ComplianceSummary,
} from "@/lib/api";

const CATEGORIES = ["UPS", "Generator", "PDU", "CRAC", "Switchgear", "Transformer"];

const SEVERITY_STYLES: Record<string, string> = {
  CRITICAL: "bg-red-500/15 text-red-600 dark:text-red-400 border-red-500/30",
  MAJOR: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30",
  MINOR: "bg-slate-500/15 text-slate-500 border-slate-500/30",
};

const VERDICT_STYLES: Record<string, string> = {
  FAIL: "bg-red-500/15 text-red-600 dark:text-red-400",
  REVIEW: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
  PASS: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
};

function Badge({ text, className }: { text: string; className: string }) {
  return (
    <span className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${className}`}>
      {text}
    </span>
  );
}

export function Compliance() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [specId, setSpecId] = useState("");
  const [submittalId, setSubmittalId] = useState("");
  const [category, setCategory] = useState("UPS");
  const [findings, setFindings] = useState<Finding[]>([]);
  const [summary, setSummary] = useState<ComplianceSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getDefaultProject().then((p) => {
      if (!p) return;
      setProjectId(p.id);
      api.listDocuments(p.id).then(setDocs).catch(() => setDocs([]));
      api.getCompliance(p.id).then((r) => {
        setFindings(r.findings);
        setSummary(r.summary);
      }).catch(() => {});
    });
  }, []);

  const specs = useMemo(() => docs.filter((d) => d.doc_type === "spec"), [docs]);
  const submittals = useMemo(() => docs.filter((d) => d.doc_type === "submittal"), [docs]);

  async function run() {
    if (!projectId || !specId || !submittalId) return;
    setBusy(true);
    setError(null);
    // Clear the previous run's findings up front so a failed new run never
    // shows stale rows under a mismatched spec/submittal header.
    setFindings([]);
    setSummary(null);
    try {
      const res = await api.runCompliance({
        project_id: projectId,
        spec_doc_id: specId,
        submittal_doc_id: submittalId,
        category,
      });
      setFindings(res.findings);
      setSummary(res.summary);
    } catch (err) {
      setError(String(err instanceof Error ? err.message : err));
    } finally {
      setBusy(false);
    }
  }

  const specName = docs.find((d) => d.document_id === specId)?.filename;
  const submittalName = docs.find((d) => d.document_id === submittalId)?.filename;

  return (
    <div className="space-y-6">
      <header className="flex items-start justify-between print:hidden">
        <div>
          <h1 className="text-2xl font-bold">Compliance</h1>
          <p className="text-muted-foreground">
            Compare a vendor submittal against the specification and review a colour-coded
            non-conformance report.
          </p>
        </div>
        {findings.length > 0 && (
          <Button variant="outline" onClick={() => window.print()}>
            <Download className="h-4 w-4" /> Export Report
          </Button>
        )}
      </header>

      <Card className="print:hidden">
        <CardHeader>
          <CardTitle>Run Analysis</CardTitle>
          <CardDescription>Select a specification, a submittal, and the equipment type.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-4">
          <Select label="Specification" value={specId} onChange={setSpecId} options={specs} />
          <Select label="Submittal" value={submittalId} onChange={setSubmittalId} options={submittals} />
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Equipment Type</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <Button className="w-full" onClick={run} disabled={busy || !specId || !submittalId}>
              {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
              Run Analysis
            </Button>
          </div>
        </CardContent>
      </Card>

      {error && (
        <div className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-600 dark:text-amber-400 print:hidden">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {summary && findings.length > 0 && (
        <>
          <div className="grid gap-4 sm:grid-cols-4">
            <ScoreCard
              label="Compliance Score"
              value={summary.compliance_score === null ? "Not evaluated" : `${summary.compliance_score}%`}
              tone="primary"
            />
            <ScoreCard label="Critical" value={summary.critical} tone="critical" />
            <ScoreCard label="Major" value={summary.major} tone="major" />
            <ScoreCard label="Passed" value={`${summary.passed}/${summary.total}`} tone="pass" />
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Non-Conformance Report</CardTitle>
              <CardDescription>
                {specName} vs {submittalName} · {category}
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto p-0">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs uppercase text-muted-foreground">
                    <th className="px-4 py-3">Parameter</th>
                    <th className="px-4 py-3">Spec Value</th>
                    <th className="px-4 py-3">Submittal Value</th>
                    <th className="px-4 py-3">Severity</th>
                    <th className="px-4 py-3">Verdict</th>
                    <th className="px-4 py-3">Note</th>
                  </tr>
                </thead>
                <tbody>
                  {findings.map((f) => (
                    <tr key={f.id} className="border-b border-border/60 align-top">
                      <td className="px-4 py-3 font-medium">{f.parameter}</td>
                      <td className="px-4 py-3 text-muted-foreground">{f.spec_value}</td>
                      <td className="px-4 py-3 text-muted-foreground">{f.submittal_value}</td>
                      <td className="px-4 py-3">
                        <Badge text={f.severity} className={SEVERITY_STYLES[f.severity]} />
                      </td>
                      <td className="px-4 py-3">
                        <Badge text={f.verdict} className={`border-transparent ${VERDICT_STYLES[f.verdict]}`} />
                      </td>
                      <td className="px-4 py-3 text-xs text-muted-foreground">{f.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}

      {!busy && findings.length === 0 && !error && (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No compliance findings yet. Select a spec + submittal above and run the analysis.
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: DocumentItem[];
}) {
  return (
    <div className="space-y-1">
      <label className="text-xs font-medium text-muted-foreground">{label}</label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
      >
        <option value="">Select…</option>
        {options.map((d) => (
          <option key={d.document_id} value={d.document_id}>
            {d.filename}
          </option>
        ))}
      </select>
    </div>
  );
}

function ScoreCard({
  label,
  value,
  tone,
}: {
  label: string;
  value: string | number;
  tone: "primary" | "critical" | "major" | "pass";
}) {
  const tones: Record<string, string> = {
    primary: "text-foreground",
    critical: "text-red-600 dark:text-red-400",
    major: "text-amber-600 dark:text-amber-400",
    pass: "text-emerald-600 dark:text-emerald-400",
  };
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription>{label}</CardDescription>
        <CardTitle className={`text-3xl ${tones[tone]}`}>{value}</CardTitle>
      </CardHeader>
    </Card>
  );
}
