"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { UserPlus, Eye, EyeOff, ArrowLeft } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { Button, Card, Input, Select, StatusBanner } from "@/components/ui";

export default function RegisterPage() {
  const router = useRouter();
  const { pushToast } = useToast();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<"SETTER" | "SUPERINTENDENT">("SETTER");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    if (password.length < 8) {
      setErr("Password must be at least 8 characters long.");
      return;
    }
    setLoading(true);
    try {
      await apiRequest(
        "/auth/register",
        {
          method: "POST",
          body: JSON.stringify({ full_name: fullName, email, password, role }),
        },
        ""
      );
      pushToast("Account registered! Sign in with your new credentials.", "success");
      router.push("/login");
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="cyber-grid-bg flex min-h-screen flex-col items-center justify-center bg-[#060B16] px-4 py-8">
      <Card className="w-full max-w-md space-y-5">
        <Link href="/login" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
        </Link>

        <div>
          <h1 className="text-lg font-bold text-white">Register Portal Account</h1>
          <p className="text-xs text-slate-400">
            Self-registration supports Setter &amp; Centre Superintendent onboarding.
          </p>
        </div>

        {err && <StatusBanner tone="error">{err}</StatusBanner>}

        <form onSubmit={handleRegister} className="space-y-4">
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Full Name</label>
            <Input value={fullName} onChange={(e) => setFullName(e.target.value)} required placeholder="Dr. R. Nair" />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Email</label>
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="name@institution.edu" />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Portal Role</label>
            <Select value={role} onChange={(e) => setRole(e.target.value as "SETTER" | "SUPERINTENDENT")}>
              <option value="SETTER">Question Setter</option>
              <option value="SUPERINTENDENT">Centre Superintendent</option>
            </Select>
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Password (min 8 characters)</label>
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
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <Button type="submit" className="w-full" disabled={loading}>
            <UserPlus className="h-4 w-4" />
            {loading ? "Registering..." : "Create Account"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
