"use client";

import React, { useState } from "react";
import Link from "next/link";
import { KeyRound, ArrowLeft, Eye, EyeOff } from "lucide-react";
import { Button, Card, Input, StatusBanner } from "@/components/ui";

export default function ResetPasswordPage() {
  const [token, setToken] = useState("");
  const [pw1, setPw1] = useState("");
  const [pw2, setPw2] = useState("");
  const [show, setShow] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErr("");
    setMsg("");
    if (pw1.length < 8 || pw1 !== pw2) {
      setErr("Passwords must match and be at least 8 characters.");
      return;
    }
    setMsg(
      "Offline password self-reset is disabled under Zero-Trust governance. Have your Admin update credentials or sign in using your seeded credentials."
    );
  }

  return (
    <div className="cyber-grid-bg flex min-h-screen flex-col items-center justify-center bg-[#060B16] px-4 py-8">
      <Card className="w-full max-w-md space-y-5">
        <Link href="/login" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
        </Link>

        <div>
          <h1 className="text-lg font-bold text-white">Reset Password</h1>
          <p className="text-xs text-slate-400">Enter your governance recovery token and new password.</p>
        </div>

        {err && <StatusBanner tone="error">{err}</StatusBanner>}
        {msg && <StatusBanner tone="info">{msg}</StatusBanner>}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Recovery Token</label>
            <Input value={token} onChange={(e) => setToken(e.target.value)} required placeholder="Paste recovery code" />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">New Password</label>
            <div className="relative">
              <Input type={show ? "text" : "password"} value={pw1} onChange={(e) => setPw1(e.target.value)} required className="pr-10" />
              <button type="button" onClick={() => setShow((v) => !v)} className="absolute right-2.5 top-2.5 text-slate-400">
                {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-300">Confirm Password</label>
            <Input type={show ? "text" : "password"} value={pw2} onChange={(e) => setPw2(e.target.value)} required />
          </div>
          <Button type="submit" className="w-full">
            <KeyRound className="h-4 w-4" /> Update Password
          </Button>
        </form>
      </Card>
    </div>
  );
}
