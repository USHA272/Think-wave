"use client";

import React from "react";
import Link from "next/link";
import { ShieldAlert, ArrowLeft } from "lucide-react";
import { Button, Card } from "@/components/ui";

export default function AccessDeniedPage() {
  return (
    <div className="cyber-grid-bg flex min-h-screen items-center justify-center bg-[#060B16] px-4">
      <Card className="max-w-md space-y-4 border-rose-700/60 text-center">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-rose-950 text-rose-400">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <h1 className="text-xl font-bold text-white">Access Denied (403 RBAC)</h1>
        <p className="text-sm text-slate-400">
          Your active role does not have authorization for this module under GHOST PAPER separation-of-duties policy.
        </p>
        <div className="flex justify-center gap-3 pt-2">
          <Link href="/login">
            <Button>Switch Account</Button>
          </Link>
          <Link href="/">
            <Button variant="outline">
              <ArrowLeft className="h-4 w-4" /> Home
            </Button>
          </Link>
        </div>
      </Card>
    </div>
  );
}
