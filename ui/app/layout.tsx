import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = { title: "caregap", description: "Care gap call list" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-muted/40 antialiased">{children}</body>
    </html>
  );
}
