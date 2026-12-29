import { useEffect, useState } from "react";
import { Loader2, Activity, ShieldCheck, CalendarClock, FileText, AlertCircle } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, getDefaultProject, type DashboardData } from "@/lib/api";

function scoreTone(score: number | null): string {
  if (score === null || !Number.isFinite(score)) return "text-muted-foreground";
  if (score >= 80) return "text-emerald-600 dark:text-emerald-400";
  if (score >= 60) return "text-amber-600 dark:text-amber-400";
  return "text-red-600 dark:text-red-400";
}

export function Dashboard() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getDefaultProject().then((p) => {
      if (!p) {
        setError("No project found. Seed the demo data first.");
        return;
      }
      api.getDashboard(p.id).then(setData).catch((e) => setError(String(e)));
    });
  }, []);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <p className="text-muted-foreground">
          {data ? `${data.project.name} · ${data.project.client ?? ""}` : "Project health overview"}
        </p>
      </header>

      {error && (
        <Card>
          <CardContent className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
            <AlertCircle className="h-4 w-4" /> {error}
          </CardContent>
        </Card>
      )}

      {!data && !error && (
        <Card>
          <CardContent className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading project metrics…
          </CardContent>
        </Card>
      )}

      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              icon={Activity}
              label="Health Score"
              value={data.health_score === null ? "—" : `${data.health_score}%`}
              tone={scoreTone(data.health_score)}
              sub={data.health_score === null ? "Not enough data to evaluate" : "Weighted compliance + schedule"}
            />
            <MetricCard
              icon={ShieldCheck}
              label="Compliance Score"
              value={data.compliance_score === null ? "—" : `${data.compliance_score}%`}
              tone={scoreTone(data.compliance_score)}
              sub={data.compliance_score === null
                ? "No completed compliance analysis"
                : `${data.critical_findings} critical · ${data.major_findings} major`}
            />
            <MetricCard
              icon={CalendarClock}
              label="Schedule Health"
              value={data.schedule_score === null ? "—" : `${data.schedule_score}%`}
              tone={scoreTone(data.schedule_score)}
              sub={data.schedule_score === null
                ? "No schedule activities"
                : `${data.at_risk_activities} activities at risk`}
            />
            <MetricCard
              icon={FileText}
              label="Documents"
              value={data.document_count}
              tone="text-foreground"
              sub={`${data.open_rfis} open RFIs`}
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Activity className="h-5 w-5 text-primary" /> AI Daily Briefing
              </CardTitle>
              <CardDescription>Generated summary of open issues and risks</CardDescription>
            </CardHeader>
            <CardContent className="text-sm leading-relaxed">{data.briefing}</CardContent>
          </Card>

          {data.top_risk_activities.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Top Schedule Risks</CardTitle>
                <CardDescription>Highest-risk activities on the critical path</CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border text-left text-xs uppercase text-muted-foreground">
                      <th className="px-6 py-3">Activity</th>
                      <th className="px-6 py-3">Dependency</th>
                      <th className="px-6 py-3">Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.top_risk_activities.map((a) => (
                      <tr key={a.id} className="border-b border-border/60">
                        <td className="px-6 py-3 font-medium">{a.task_name}</td>
                        <td className="px-6 py-3 text-muted-foreground">{a.dependency ?? "—"}</td>
                        <td className="px-6 py-3">
                          <span className={scoreTone(100 - (a.risk_score ?? 0) * 100)}>
                            {Math.round((a.risk_score ?? 0) * 100)}%
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}

function MetricCard({
  icon: Icon,
  label,
  value,
  tone,
  sub,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string | number;
  tone: string;
  sub: string;
}) {
  return (
    <Card>
      <CardHeader className="pb-2">
        <CardDescription className="flex items-center gap-2">
          <Icon className="h-4 w-4" /> {label}
        </CardDescription>
        <CardTitle className={`text-3xl ${tone}`}>{value}</CardTitle>
      </CardHeader>
      <CardContent className="text-xs text-muted-foreground">{sub}</CardContent>
    </Card>
  );
}
