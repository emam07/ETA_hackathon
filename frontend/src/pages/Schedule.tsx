import { useEffect, useState } from "react";
import { Loader2, AlertCircle } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, getDefaultProject, type ScheduleActivity } from "@/lib/api";

function riskBadge(score: number | null) {
  const s = score ?? 0;
  if (s >= 0.75) return { label: "High", cls: "bg-red-500/15 text-red-600 dark:text-red-400 border-red-500/30" };
  if (s >= 0.5) return { label: "Medium", cls: "bg-amber-500/15 text-amber-600 dark:text-amber-400 border-amber-500/30" };
  return { label: "Low", cls: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border-emerald-500/30" };
}

export function Schedule() {
  const [activities, setActivities] = useState<ScheduleActivity[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getDefaultProject().then((p) => {
      if (!p) {
        setError("No project found. Seed the demo data first.");
        setLoading(false);
        return;
      }
      api.getSchedule(p.id)
        .then((r) => setActivities(r.activities))
        .catch((e) => setError(String(e)))
        .finally(() => setLoading(false));
    });
  }, []);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Schedule Risk</h1>
        <p className="text-muted-foreground">
          Project activities ranked by risk — slipped finishes and blocked dependencies surface first.
        </p>
      </header>

      {loading && (
        <Card>
          <CardContent className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading schedule…
          </CardContent>
        </Card>
      )}

      {error && (
        <Card>
          <CardContent className="flex items-center gap-2 py-6 text-sm text-muted-foreground">
            <AlertCircle className="h-4 w-4" /> {error}
          </CardContent>
        </Card>
      )}

      {!loading && !error && (
        <Card>
          <CardHeader>
            <CardTitle>Activity Risk Register</CardTitle>
            <CardDescription>{activities.length} activities</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border text-left text-xs uppercase text-muted-foreground">
                  <th className="px-6 py-3">Activity</th>
                  <th className="px-6 py-3">Planned Finish</th>
                  <th className="px-6 py-3">Actual Finish</th>
                  <th className="px-6 py-3">Dependency</th>
                  <th className="px-6 py-3">Risk</th>
                </tr>
              </thead>
              <tbody>
                {activities.map((a) => {
                  const badge = riskBadge(a.risk_score);
                  return (
                    <tr key={a.id} className="border-b border-border/60">
                      <td className="px-6 py-3 font-medium">{a.task_name}</td>
                      <td className="px-6 py-3 text-muted-foreground">{a.planned_finish ?? "—"}</td>
                      <td className="px-6 py-3 text-muted-foreground">{a.actual_finish ?? "—"}</td>
                      <td className="px-6 py-3 text-muted-foreground">{a.dependency ?? "—"}</td>
                      <td className="px-6 py-3">
                        <span className={`inline-flex items-center gap-2 rounded-full border px-2 py-0.5 text-xs font-medium ${badge.cls}`}>
                          {badge.label} · {Math.round((a.risk_score ?? 0) * 100)}%
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
