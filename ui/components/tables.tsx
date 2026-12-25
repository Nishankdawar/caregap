"use client";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";

const SIZE = 20;
const PURPOSE: Record<string, [string, string]> = {
  golden_member: ["The one clean record per member, built by us. The screen and call list read this.", "bg-emerald-50 border-emerald-300"],
  member_source: ["Member data exactly as the vendor sent it. Never changed, so we can always rebuild.", "bg-blue-50 border-blue-300"],
  claim: ["Claims from the vendor: visits and tests. A claim can mark a check as done.", "bg-cyan-50 border-cyan-300"],
  outreach_outcome: ["Call results saved by care managers: who called, when and what happened.", "bg-orange-50 border-orange-300"],
  ingest_run: ["One row for each run of the data loading job: result, time and counts.", "bg-violet-50 border-violet-300"],
  ingest_checkpoint: ["Which steps of a run are finished, so a crashed job continues from there.", "bg-pink-50 border-pink-300"],
  ingest_reject: ["Bad records that could not be loaded, set aside to be checked. Empty is good.", "bg-red-50 border-red-300"],
  app_user: ["People and programs that can sign in, and their role. Secret keys are not shown.", "bg-amber-50 border-amber-300"],
  tenant: ["The organisation (health plan) this data belongs to.", "bg-slate-100 border-slate-300"],
};
type Page = { columns: string[]; total: number; rows: (string | null)[][] };

export function AdminTables({ demo }: { demo: boolean }) {
  const [names, setNames] = useState<string[]>([]);
  const [name, setName] = useState("golden_member");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Page | null>(null);
  const [error, setError] = useState("");

  useEffect(() => { api<string[]>("/admin/tables").then(setNames).catch((e) => setError(e.message)); }, []);
  useEffect(() => {
    let current = true; // ignore a slow reply for a table no longer selected
    setPage(null);
    setError("");
    api<Page>(`/admin/tables/${name}?limit=${SIZE}&offset=${offset}`)
      .then((data) => { if (current) { setPage(data); setError(""); } })
      .catch((e) => { if (current) setError(e.message); });
    return () => { current = false; };
  }, [name, offset]);

  return (
    <div className="grid gap-3">
      <p className="rounded-lg border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">
        <b>For admins only.</b> {demo && "In this demo it has not been put behind sign-in. "}View only: nothing here can be changed.
      </p>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {names.map((n) => (
          <button key={n} aria-pressed={n === name} onClick={() => { setName(n); setOffset(0); setError(""); }}
            className={`rounded-lg border p-3 text-left ${PURPOSE[n]?.[1] ?? ""} ${n === name ? "ring-2 ring-foreground" : ""}`}>
            <span className="block text-sm font-semibold">{n}</span>
            <span className="block text-xs text-muted-foreground">{PURPOSE[n]?.[0]}</span>
          </button>
        ))}
      </div>
      <Card className="gap-3 p-4">
        {error && <p className="text-sm text-destructive">{error}</p>}
        <p className="text-sm text-muted-foreground">
          {page ? `${name}: ${page.total} rows. Scroll sideways to see all columns.` : error ? "" : "Loading…"}
        </p>
        <div className="overflow-x-auto">
          <table className="text-left text-xs">
            <thead>
              <tr>{page?.columns.map((c) => <th key={c} className="whitespace-nowrap px-2 py-1">{c}</th>)}</tr>
            </thead>
            <tbody>
              {page?.rows.map((row, i) => (
                <tr key={i} className="border-t">
                  {row.map((value, j) => (
                    <td key={j} title={value ?? ""} className="max-w-64 truncate whitespace-nowrap px-2 py-1">
                      {value ?? <span className="text-muted-foreground">empty</span>}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="outline" disabled={!offset} onClick={() => setOffset(offset - SIZE)}>Previous</Button>
          <Button variant="outline" disabled={!page || offset + SIZE >= page.total}
            onClick={() => setOffset(offset + SIZE)}>Next</Button>
        </div>
      </Card>
    </div>
  );
}
