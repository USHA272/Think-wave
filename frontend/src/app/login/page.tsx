"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Eye, EyeOff, Shield, ArrowLeft } from "lucide-react";
import { loginWithCredentials } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { Badge, Button, Card, Input, StatusBanner } from "@/components/ui";

const PRESETS = [
  { label: "Admin", email: "admin@ghostpaper.org" },
  { label: "Setter 01", email: "setter01@ghostpaper.org" },
  { label: "Trustee 1", email: "trustee1@ghostpaper.org" },
  { label: "Centre #1 (Offline)", email: "centre001@ghostpaper.org" },
  { label: "Centre #101 (Online)", email: "centre101@ghostpaper.org" },
  { label: "Auditor", email: "auditor@ghostpaper.org" },
];

export default function LoginPage() {
  const router = useRouter();
  const { pushToast } = useToast();
  const [email, setEmail] = useState("admin@ghostpaper.org");
  const [password, setPassword] = useState("GhostPaper@2026");
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!email.includes("@") || password.length < 4) {
      setError("Enter a valid email address and password.");
      return;
    }
    setLoading(true);
    try {
      const session = await loginWithCredentials(email, password);
      pushToast(`Signed in as ${session.full_name} (${session.role})`, "success");
      const map: Record<string, string> = {
        ADMIN: "/dashboard",
        SETTER: "/question-bank",
        TRUSTEE: "/secure-release",
        SUPERINTENDENT: "/centres",
        AUDITOR: "/leak-investigation",
      };
      router.push(map[session.role] || "/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="cyber-grid-bg flex min-h-screen flex-col bg-[#060B16] px-4 py-8">
      <div className="mx-auto mb-6 flex w-full max-w-md items-center justify-between">
        <Link href="/" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Landing
        </Link>
        <Badge tone="info">ROLE-BASED ACCESS</Badge>
      </div>

      <Card className="mx-auto w-full max-w-md space-y-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-blue-500/40 bg-blue-950/60">
            <Shield className="h-5 w-5 text-cyan-400" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white">Sign in to GHOST PAPER</h1>
            <p className="text-xs text-slate-400">JWT PBKDF2 authentication &amp; role routing</p>
          </div>
        </div>

        {error && <StatusBanner tone="error">{error}</StatusBanner>}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Email</label>
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>

          <div className="space-y-1">
            <div className="flex items-center justify-between">
              <label className="text-xs font-medium text-slate-300">Password</label>
              <Link href="/forgot-password" className="text-xs text-cyan-400 hover:underline">
                Forgot password?
              </Link>
            </div>
            <div className="relative">
              <Input
                type={showPw ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="pr-10"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-2.5 top-2.5 text-slate-400 hover:text-white"
                aria-label="Toggle password visibility"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <Button type="submit" className="w-full" disabled={loading}>
            <Lock className="h-4 w-4" />
            {loading ? "Authenticating..." : "Sign In"}
          </Button>
        </form>

        <div className="border-t border-slate-800 pt-4">
          <p className="mb-2 font-mono text-[11px] text-slate-400">
            Seeded Demo Presets (password: <span className="text-cyan-300">GhostPaper@2026</span>)
          </p>
          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <Button
                key={p.email}
                type="button"
                variant={email === p.email ? "primary" : "outline"}
                className="px-2.5 py-1 text-xs"
                onClick={() => {
                  setEmail(p.email);
                  setPassword("GhostPaper@2026");
                }}
              >
                {p.label}
              </Button>
            ))}
          </div>
        </div>

        <p className="text-center text-xs text-slate-400">
          Need a Setter or Centre account?{" "}
          <Link href="/register" className="text-cyan-400 hover:underline">
            Register here
          </Link>
        </p>
      </Card>
    </div>
  );
}
