import type { Metadata } from "next";
import "./globals.css";
import { ToastProvider } from "@/components/ToastProvider";

export const metadata: Metadata = {
  title: "GHOST PAPER — Secure, Resilient & Traceable Examination Ecosystem",
  description:
    "Enterprise cybersecurity examination management platform: adaptive paper generation, 3-of-5 trustee quorum release, <=200B offline resilience, and AI leak forensics.",
  manifest: "/manifest.json",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#060B16] text-[#F8FAFC] antialiased selection:bg-[#2563EB]/40 selection:text-white">
        <ToastProvider>{children}</ToastProvider>
      </body>
    </html>
  );
}
