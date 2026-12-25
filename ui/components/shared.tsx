import { Badge } from "@/components/ui/badge";

export const selectClass = "h-8 rounded-lg border bg-background px-2 text-sm";

export const words = (value: string | null | undefined) => (value ? value.replaceAll("_", " ") : "–");
export const when = (value: string | null) => (value ? new Date(value).toLocaleDateString("en-GB",
  { day: "numeric", month: "short", year: "numeric" }) : "never");

export function Gap({ status }: { status: string | null }) {
  if (!status) return <span className="text-muted-foreground">–</span>;
  return (
    <Badge className={status === "OPEN" ? "bg-amber-100 text-amber-900" : "bg-emerald-100 text-emerald-900"}>
      {status === "OPEN" ? "Pending" : "Done"}
    </Badge>
  );
}

export function Consent({ consent, reason }: { consent: string; reason: string | null }) {
  if (consent === "allowed") return <Badge variant="outline">OK to call</Badge>;
  return <Badge variant="destructive">Do not call: {words(reason)}</Badge>;
}
