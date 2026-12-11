"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { KeyRound, CheckCircle2, Clock, ShieldCheck, ArrowRight, UserCheck } from "lucide-react";
import { apiRequest, ensurePortalRole, loginWithCredentials } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, MetricCard, StatusBanner } from "@/components/ui";

interface TrusteeInfo {
  id: string;
  email: string;
  full_name: string;
  wallet_address: string | null;
}

interface PaperApprovalItem {
  trustee_id: string;
  trustee_email: string;
  trustee_name: string;
  share_index: number | null;
  tx_hash: string;
  approved_at: string;
}

interface OverviewPaper {
  paper_id: string;
  exam_id: string;
  exam_code: string;
  exam_title: string;
  scheduled_start: string | null;
  scheduled_end: string | null;
  version_number: number;
  lock_status: string;
  approval_count: number;
  required_approvals: number;
  release_eligible: boolean;
  approvals: PaperApprovalItem[];
}

interface PendingTrusteePaper {
  paper_id: string;
  encrypted_share_b64: string;
  share_index: number;
  already_approved_by_me?: boolean;
}

export default function SecureReleasePage() {
  const { pushToast } = useToast();
  const [trustees, setTrustees] = useState<TrusteeInfo[]>([]);
  const [papers, setPapers] = useState<OverviewPaper[]>([]);
  const [pendingMap, setPendingMap] = useState<Record<string, PendingTrusteePaper>>({});
  const [activeTrusteeEmail, setActiveTrusteeEmail] = useState("trustee1@ghostpaper.org");
  const [manualShare, setManualShare] = useState("");
  const [countdownLabel, setCountdownLabel] = useState("00:00:00");
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function loadReleaseState(emailOverride?: string, forceSwitch = false) {
    setErr("");
    try {
      const { session, mismatchRole } = await ensurePortalRole(
        ["TRUSTEE", "ADMIN"],
        emailOverride || "trustee1@ghostpaper.org",
        forceSwitch
      );
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        return;
      }
      setRoleMismatch(null);
      const currentEmail = emailOverride || session?.email || "trustee1@ghostpaper.org";
      if (currentEmail.startsWith("trustee")) setActiveTrusteeEmail(currentEmail);

      const ov = await apiRequest<{ trustees: TrusteeInfo[]; papers: OverviewPaper[] }>("/trustees/overview");
      setTrustees(ov.trustees);
      setPapers(ov.papers);

      if (session?.role === "TRUSTEE" || currentEmail.startsWith("trustee")) {
        try {
          const pend = await apiRequest<PendingTrusteePaper[]>("/trustees/pending");
          const map: Record<string, PendingTrusteePaper> = {};
          pend.forEach((p) => {
            map[p.paper_id] = p;
          });
          setPendingMap(map);
        } catch {
          setPendingMap({});
        }
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load Secure Release Dashboard.");
    }
  }

  useEffect(() => {
    loadReleaseState();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const timer = setInterval(() => {
      const p = papers[0];
      if (!p || !p.scheduled_end) {
        setCountdownLabel("WINDOW ACTIVE");
        return;
      }
      const endMs = new Date(p.scheduled_end).getTime();
      const diff = Math.max(0, Math.floor((endMs - Date.now()) / 1000));
      const days = Math.floor(diff / 86400);
      const hrs = Math.floor((diff % 86400) / 3600);
      const mins = Math.floor((diff % 3600) / 60);
      const secs = diff % 60;
      setCountdownLabel(
        days > 0
          ? `${days}d ${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`
          : `${String(hrs).padStart(2, "0")}:${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`
      );
    }, 1000);
    return () => clearInterval(timer);
  }, [papers]);

  async function switchTrustee(num: number) {
    const email = `trustee${num}@ghostpaper.org`;
    setBusy(true);
    try {
      await loginWithCredentials(email, "GhostPaper@2026");
      setActiveTrusteeEmail(email);
      await loadReleaseState(email);
      pushToast(`Switched active signer to Trustee #${num}.`, "info");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Failed to switch trustee", "error");
    } finally {
      setBusy(false);
    }
  }

  async function signRelease(paper: OverviewPaper) {
    const myShare = pendingMap[paper.paper_id];
    if (!myShare) {
      pushToast("Select Trustee 1–5 above to sign with your Shamir key share.", "error");
      return;
    }
    setBusy(true);
    try {
      let shareB64 = manualShare.trim();
      if (!shareB64) {
        const dec = await apiRequest<{ decrypted_share_b64: string }>("/dev/decrypt-share-demo", {
          method: "POST",
          body: JSON.stringify({
            trustee_email: activeTrusteeEmail,
            encrypted_share_b64: myShare.encrypted_share_b64,
          }),
        });
        shareB64 = dec.decrypted_share_b64;
      }

      const idxNum = Number(activeTrusteeEmail.replace(/\D/g, "")) || myShare.share_index;
      const res = await apiRequest<{ quorum_reached: boolean; offline_tokens_minted: number; approval_count: number }>(
        "/trustees/approve",
        {
          method: "POST",
          body: JSON.stringify({
            paper_id: paper.paper_id,
            decrypted_share_b64: shareB64,
            tx_hash: `0x${String(idxNum).padStart(64, "0")}`,
            eip712_signature: `mock-sig-${idxNum}`,
          }),
        }
      );
      setManualShare("");
      pushToast(
        res.quorum_reached
          ? `3-of-5 Quorum Reached! ${res.offline_tokens_minted} offline centre payloads minted.`
          : `Approval #${res.approval_count} verified & anchored.`,
        "success"
      );
      await loadReleaseState(activeTrusteeEmail);
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Trustee approval failed", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Secure Release & 3-of-5 Quorum Governance"
      subtitle="Collective Shamir GF(256) key reconstruction · Time-bound release control · No single-actor decryption"
      actions={
        <div className="flex flex-wrap gap-1.5">
          {[1, 2, 3, 4, 5].map((n) => (
            <Button
              key={n}
              variant={activeTrusteeEmail === `trustee${n}@ghostpaper.org` ? "primary" : "outline"}
              className="px-2.5 py-1 text-xs"
              onClick={() => switchTrustee(n)}
              disabled={busy}
            >
              Trustee {n}
            </Button>
          ))}
        </div>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Signing requires a Trustee account.</span>
            <Button onClick={() => loadReleaseState("trustee1@ghostpaper.org", true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Trustee 1
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Release Trustees" value={trustees.length || 5} sub="Minimum 3 approvals required" />
        <MetricCard label="Active Signer" value={activeTrusteeEmail.split("@")[0].toUpperCase()} accent="text-cyan-300" />
        <MetricCard label="Release Window Countdown" value={countdownLabel} sub="Enforced server-side" accent="text-emerald-300" />
        <MetricCard
          label="Eligible / Unlocked Papers"
          value={papers.filter((p) => p.lock_status === "UNLOCKED").length}
          sub={`${papers.filter((p) => p.lock_status === "SEALED").length} Sealed`}
        />
      </div>

      <Card className="space-y-2">
        <label className="text-xs text-slate-400">
          Optional: Paste manually decrypted X25519 Shamir share (leave blank to decrypt using dev trustee key)
        </label>
        <Input value={manualShare} onChange={(e) => setManualShare(e.target.value)} placeholder="Base64 Shamir share (optional)" />
      </Card>

      <div className="space-y-4">
        {papers.map((p) => {
          const myPending = pendingMap[p.paper_id];
          const signedIds = new Set(p.approvals.map((a) => a.trustee_id));
          return (
            <Card key={p.paper_id} className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Badge tone={p.lock_status === "UNLOCKED" ? "success" : p.lock_status === "REVOKED" ? "danger" : "warning"}>
                      {p.lock_status}
                    </Badge>
                    <span className="font-mono text-xs text-slate-400">{p.exam_code} · Paper {p.paper_id.slice(0, 8)}</span>
                  </div>
                  <h2 className="mt-1 text-lg font-bold text-white">
                    {p.exam_title} (v{p.version_number})
                  </h2>
                </div>

                <div className="flex items-center gap-3">
                  <div className="text-right">
                    <span className="block font-mono text-xs text-slate-400">QUORUM PROGRESS</span>
                    <span className="text-lg font-bold text-white">
                      {p.approval_count} / {p.required_approvals} Required
                    </span>
                  </div>
                  {p.lock_status === "UNLOCKED" && (
                    <Link href="/centres">
                      <Button variant="success" className="text-xs">
                        Centres Release <ArrowRight className="h-3.5 w-3.5" />
                      </Button>
                    </Link>
                  )}
                </div>
              </div>

              {/* 5 Trustees Visual Grid */}
              <div className="grid gap-2 sm:grid-cols-5">
                {trustees.map((tr, i) => {
                  const approved = signedIds.has(tr.id);
                  return (
                    <div
                      key={tr.id}
                      className={`rounded-lg border p-3 text-xs ${
                        approved
                          ? "border-emerald-700/60 bg-emerald-950/50 text-emerald-200"
                          : "border-slate-800 bg-[#060B16] text-slate-400"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold">T{i + 1}</span>
                        {approved ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                        ) : (
                          <Clock className="h-4 w-4 text-slate-500" />
                        )}
                      </div>
                      <p className="mt-1 truncate font-medium text-slate-200">{tr.full_name}</p>
                      <p className="font-mono text-[10px]">{approved ? "APPROVED" : "PENDING"}</p>
                    </div>
                  );
                })}
              </div>

              {myPending && p.lock_status !== "REVOKED" && (
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-3">
                  <span className="flex items-center gap-2 text-xs text-slate-300">
                    <ShieldCheck className="h-4 w-4 text-cyan-400" />
                    Your Shamir Share Index: <strong>#{myPending.share_index}</strong>
                  </span>
                  <Button
                    variant={myPending.already_approved_by_me ? "secondary" : "success"}
                    disabled={busy || Boolean(myPending.already_approved_by_me)}
                    onClick={() => signRelease(p)}
                  >
                    <KeyRound className="h-4 w-4" />
                    {myPending.already_approved_by_me ? "Already Approved by You" : "Decrypt Share & Sign Release"}
                  </Button>
                </div>
              )}
            </Card>
          );
        })}
      </div>
    </AppShell>
  );
}
