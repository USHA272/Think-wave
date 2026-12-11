"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Mail, ArrowLeft } from "lucide-react";
import { Button, Card, Input, StatusBanner } from "@/components/ui";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitted, setSubmitted] = useState(false);

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!email.includes("@")) return;
    setSubmitted(true);
  }

  return (
    <div className="cyber-grid-bg flex min-h-screen flex-col items-center justify-center bg-[#060B16] px-4 py-8">
      <Card className="w-full max-w-md space-y-5">
        <Link href="/login" className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
        </Link>

        <div>
          <h1 className="text-lg font-bold text-white">Reset Access Request</h1>
          <p className="text-xs text-slate-400">
            Account recovery is coordinated through your Examination Security Administrator.
          </p>
        </div>

        {submitted ? (
          <StatusBanner tone="info">
            If <strong>{email}</strong> is registered, contact your Security Operations Controller or proceed with a
            provisioned recovery token on the{" "}
            <Link href="/reset-password" className="underline">
              Reset Password
            </Link>{" "}
            page.
          </StatusBanner>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-300">Registered Email</label>
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="user@ghostpaper.org" />
            </div>
            <Button type="submit" className="w-full">
              <Mail className="h-4 w-4" /> Submit Recovery Request
            </Button>
          </form>
        )}
      </Card>
    </div>
  );
}
