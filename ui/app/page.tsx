"use client";
import { useCallback, useEffect, useState } from "react";
import { MemberDetail } from "@/components/detail";
import { AdminTables } from "@/components/tables";
import { Members } from "@/components/members";
import { AdminStatus, LastLoad, useStatus } from "@/components/status";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, Me, setKey } from "@/lib/api";

const TABS = [["worklist", "Call list"], ["today", "Today's 20"], ["search", "Search all members"], ["status", "Status"], ["admin", "Admin view"]] as const;

// Only rendered for staff, so agent keys never ask for status.
function StatusArea({ full }: { full: boolean }) {
  const status = useStatus();
  return full ? <AdminStatus status={status} /> : <LastLoad status={status} />;
}

export default function Home() {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<(typeof TABS)[number][0]>("worklist");
  // The open member is kept in memory, not in the address bar.
  const [open, setOpen] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [keyText, setKeyText] = useState("");

  const signIn = useCallback(() => {
    api<Me>("/me").then((user) => { setMe(user); setError(""); })
      .catch((e) => { setMe(null); setError(e.message); });
  }, []);
  useEffect(signIn, [signIn]);

  function use(key: string) {
    setKey(key); setKeyText(""); setOpen(null); setMe(null); setTab("worklist"); signIn();
  }

  const staff = me && me.role !== "agent";

  return (
    <main className="mx-auto grid max-w-6xl gap-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold">caregap</h1>
        <span className="text-sm text-muted-foreground">{me && `${me.name} · ${me.role.replace("_", " ")}`}</span>
        <form className="ml-auto flex gap-2" onSubmit={(e) => { e.preventDefault(); use(keyText.trim()); }}>
          <Input type="password" className="w-48" placeholder="API key (optional)" value={keyText}
            onChange={(e) => setKeyText(e.target.value)} autoComplete="off" />
          <Button type="submit" variant="outline" disabled={!keyText.trim()}>Sign in</Button>
          {me && !me.demo && <Button type="button" variant="ghost" onClick={() => use("")}>Sign out</Button>}
        </form>
      </header>
      {me?.demo && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Open demo with made-up data. No sign-in needed. Call results you save are kept and seen by others.
        </p>
      )}
      {error && <p className="text-sm text-destructive">{error}</p>}
      {staff && (
        <>
          <StatusArea key={me.name} full={false} />
          <nav className="flex gap-2">
            {TABS.filter(([value]) => value !== "admin" || me.demo || me.role === "admin").map(([value, label]) => (
              <Button key={value} variant={tab === value ? "default" : "outline"}
                onClick={() => { setTab(value); setOpen(null); }}>{label}</Button>
            ))}
          </nav>
          {open && <MemberDetail id={open} canRecord onBack={() => setOpen(null)} onChange={() => setVersion((v) => v + 1)} />}
          {/* The list stays mounted so filters and page survive opening a member. */}
          {(tab === "today" || tab === "worklist" || tab === "search") && (
            <div hidden={!!open}>
              <Members key={tab} mode={tab} onOpen={setOpen} version={version} />
            </div>
          )}
          {tab === "status" && <StatusArea full />}
          {tab === "admin" && <AdminTables demo={me.demo} />}
        </>
      )}
      {me && !staff && <p className="text-sm">This key is for programs. Use the API at /docs.</p>}
    </main>
  );
}
