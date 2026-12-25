"use client";
import { useEffect, useState } from "react";
import { Card } from "@/components/ui/card";
import { api, Run, Status } from "@/lib/api";

const LABELS: [string, string][] = [
  ["members", "Members"], ["in_worklist", "On the call list"], ["consent_needs_review", "Consent needs review"],
  ["contact_blocked", "Do not call"], ["col_e_open", "COL-E pending"], ["cbp_open", "CBP pending"],
  ["claims", "Claims"], ["rejected_records", "Rejected records"],
];

const time = (value: string | null) => (value ? new Date(value).toLocaleString("en-GB",
  { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–");
const count = (run: Run, key: string) => run.stats[key] ?? 0;

// Loading is automatic, so the screen only needs to refresh what it shows.
export function useStatus() {
  const [status, setStatus] = useState<Status | null>(null);
  useEffect(() => {
    const load = () => api<Status>("/admin/status").then(setStatus).catch(() => setStatus(null));
    load();
    const timer = setInterval(load, 30_000);
    return () => clearInterval(timer);
  }, []);
  return status;
}

export function LastLoad({ status }: { status: Status | null }) {
  const run = status?.recent_runs[0];
  if (!status) return null;
  if (!run) return <p className="text-sm text-muted-foreground">No data has been loaded yet.</p>;
  return (
    <p className={`text-sm ${run.status === "failed" || run.status === "stopped" ? "text-destructive" : "text-muted-foreground"}`}>
      Last data load: <b>{run.status}</b> · {time(run.finished_at ?? run.started_at)} ·{" "}
      {count(run, "members_rows")} member records and {count(run, "claims_rows")} claims read
      {status.load_every_minutes && ` · runs every ${status.load_every_minutes} minutes`}
    </p>
  );
}

export function AdminStatus({ status }: { status: Status | null }) {
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {LABELS.map(([key, label]) => (
          <Card key={key} className="gap-1 p-4">
            <span className="text-sm text-muted-foreground">{label}</span>
            <span className="text-2xl font-semibold">{status?.[key] ?? "…"}</span>
          </Card>
        ))}
      </div>
      <Card className="gap-2 p-4 text-sm">
        <h3 className="font-medium">Recent data loads</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="text-muted-foreground">
              <tr><th>Run</th><th>Result</th><th>Finished</th><th>Data of</th><th>Members read</th>
                <th>New or changed</th><th>Claims read</th><th>Rejected</th></tr>
            </thead>
            <tbody>
              {status?.recent_runs.map((r) => (
                <tr key={r.id} className="border-t">
                  <td className="py-1">{r.id}</td>
                  <td>{r.status}{r.error_type && ` (${r.error_type})`}</td>
                  <td>{time(r.finished_at)}</td><td>{r.snapshot_date ?? "–"}</td>
                  <td>{count(r, "members_rows")}</td><td>{count(r, "members_new_rows")}</td>
                  <td>{count(r, "claims_rows")}</td>
                  <td>{count(r, "members_rejected") + count(r, "claims_rejected")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
