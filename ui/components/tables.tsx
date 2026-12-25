"use client";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";

const SIZE = 20;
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
      <div className="flex flex-wrap gap-2">
        {names.map((n) => (
          <Button key={n} size="sm" variant={n === name ? "default" : "outline"}
            onClick={() => { setName(n); setOffset(0); }}>{n}</Button>
        ))}
      </div>
      <Card className="gap-3 p-4">
        {error && <p className="text-sm text-destructive">{error}</p>}
        <p className="text-sm text-muted-foreground">
          {page ? `${name}: ${page.total} rows. Scroll sideways to see all columns.` : "Loading…"}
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
