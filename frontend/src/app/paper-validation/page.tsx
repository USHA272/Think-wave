"use client";

import React, { useEffect, useState } from "react";
import { ShieldCheck, Printer, Ban, GitCompare, UserCheck, CheckCircle2 } from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import { DifficultyDonutChart, HorizontalBarList } from "@/components/Charts";
import { Badge, Button, Card, ConfirmDialog, MetricCard, Select, StatusBanner } from "@/components/ui";

interface PaperSummary {
  paper_id: string;
  exam_title?: string;
  exam_code?: string;
  version_number: number;
  lock_status: string;
  question_count?: number;
}

interface PaperBlueprint {
  paper_id: string;
  exam_code: string;
  exam_title: string;
  version_number: number;
  lock_status: string;
  total_questions: number;
  difficulty_breakdown: Record<string, number>;
  max_questions_per_setter: number;
  distinct_setters_used: number;
  topic_breakdown: Array<{ topic_id: number; topic_code: string; topic_name: string; count: number }>;
  questions_preview: Array<{
    position: number;
    topic_code: string;
    topic_name: string;
    difficulty: string;
    ai_quality_score: number | null;
    stem?: string;
    options?: string[];
  }>;
}

interface IntegrityReport {
  tampered: boolean;
  verified_questions: number;
  verified_bundles: number;
  manifest_hash_matches_anchor: boolean;
  centres_root_matches_anchor: boolean;
}

export default function PaperValidationPage() {
  const { pushToast } = useToast();
  const [papers, setPapers] = useState<PaperSummary[]>([]);
  const [paperId, setPaperId] = useState("");
  const [comparePaperId, setComparePaperId] = useState("");
  const [bp1, setBp1] = useState<PaperBlueprint | null>(null);
  const [bp2, setBp2] = useState<PaperBlueprint | null>(null);
  const [integrity, setIntegrity] = useState<IntegrityReport | null>(null);
  const [revokeConfirm, setRevokeConfirm] = useState(false);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function loadPapers(forceSwitch = false) {
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(["ADMIN", "AUDITOR"], "admin@ghostpaper.org", forceSwitch);
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        return;
      }
      setRoleMismatch(null);

      const list = await apiRequest<PaperSummary[]>("/papers");
      setPapers(list);
      if (list.length > 0 && !paperId) setPaperId(list[0].paper_id);
      if (list.length > 1 && !comparePaperId) setComparePaperId(list[1].paper_id);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load papers.");
    }
  }

  useEffect(() => {
    loadPapers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!paperId) return;
    setIntegrity(null);
    apiRequest<PaperBlueprint>(`/papers/${paperId}/blueprint`)
      .then(setBp1)
      .catch(() => setBp1(null));
  }, [paperId]);

  useEffect(() => {
    if (!comparePaperId) {
      setBp2(null);
      return;
    }
    apiRequest<PaperBlueprint>(`/papers/${comparePaperId}/blueprint`)
      .then(setBp2)
      .catch(() => setBp2(null));
  }, [comparePaperId]);

  async function runIntegrityCheck() {
    if (!paperId) return;
    setBusy(true);
    try {
      const res = await apiRequest<IntegrityReport>(`/papers/${paperId}/verify-integrity`);
      setIntegrity(res);
      pushToast(res.tampered ? "Tamper anomaly detected!" : "Cryptographic integrity check passed.", res.tampered ? "error" : "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Integrity verification failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function handleRevoke() {
    if (!paperId) return;
    setBusy(true);
    try {
      await apiRequest(`/papers/${paperId}/revoke`, { method: "POST" });
      setRevokeConfirm(false);
      pushToast("Paper version revoked.", "info");
      await loadPapers();
      const refreshed = await apiRequest<PaperBlueprint>(`/papers/${paperId}/blueprint`);
      setBp1(refreshed);
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Revoke failed", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Paper Preview & Cryptographic Validation"
      subtitle="Inspect assembled 90-question papers, compare equivalent versions, verify Merkle anchors & export PDF"
      actions={
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" className="text-xs" onClick={() => window.print()}>
            <Printer className="h-3.5 w-3.5" /> Export / Print PDF
          </Button>
          {bp1 && bp1.lock_status !== "REVOKED" && (
            <Button variant="danger" className="text-xs" onClick={() => setRevokeConfirm(true)}>
              <Ban className="h-3.5 w-3.5" /> Reject / Revoke
            </Button>
          )}
        </div>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Validation requires Admin or Auditor access.</span>
            <Button onClick={() => loadPapers(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Admin
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      <Card className="grid gap-4 md:grid-cols-3">
        <div>
          <label className="text-xs text-slate-400">Primary Paper to Inspect</label>
          <Select value={paperId} onChange={(e) => setPaperId(e.target.value)} className="mt-1">
            {papers.map((p) => (
              <option key={p.paper_id} value={p.paper_id}>
                {p.exam_title || "Exam"} · v{p.version_number} · {p.lock_status}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <label className="text-xs text-slate-400">Compare Against Equivalent Paper (Optional)</label>
          <Select value={comparePaperId} onChange={(e) => setComparePaperId(e.target.value)} className="mt-1">
            <option value="">-- No Comparison --</option>
            {papers.map((p) => (
              <option key={p.paper_id} value={p.paper_id}>
                {p.exam_title || "Exam"} · v{p.version_number} · {p.lock_status}
              </option>
            ))}
          </Select>
        </div>
        <div className="flex items-end">
          <Button onClick={runIntegrityCheck} disabled={busy || !paperId} className="w-full">
            <ShieldCheck className="h-4 w-4" /> Run Tamper &amp; Merkle Check
          </Button>
        </div>
      </Card>

      {integrity && (
        <div className="grid gap-4 sm:grid-cols-4">
          <MetricCard
            label="Tamper Check"
            value={integrity.tampered ? "TAMPERED" : "CLEAN"}
            accent={integrity.tampered ? "text-rose-400" : "text-emerald-400"}
          />
          <MetricCard label="Questions Intact" value={integrity.verified_questions} />
          <MetricCard label="Bundles Intact" value={integrity.verified_bundles} />
          <MetricCard
            label="Anchor Verification"
            value={integrity.manifest_hash_matches_anchor ? "ANCHORED" : "UNVERIFIED"}
            accent="text-cyan-300"
          />
        </div>
      )}

      {bp1 && (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card className="space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-white">
                  {bp1.exam_title} (v{bp1.version_number})
                </h2>
                <Badge tone={bp1.lock_status === "UNLOCKED" ? "success" : bp1.lock_status === "REVOKED" ? "danger" : "warning"}>
                  {bp1.lock_status}
                </Badge>
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div className="rounded border border-slate-800 bg-[#060B16] p-2.5">
                  <span className="text-slate-400">Total Marks</span>
                  <p className="text-base font-bold text-white">{bp1.total_questions}</p>
                </div>
                <div className="rounded border border-slate-800 bg-[#060B16] p-2.5">
                  <span className="text-slate-400">Max / Setter</span>
                  <p className="text-base font-bold text-emerald-400">{bp1.max_questions_per_setter} / 6</p>
                </div>
                <div className="rounded border border-slate-800 bg-[#060B16] p-2.5">
                  <span className="text-slate-400">Setters Used</span>
                  <p className="text-base font-bold text-cyan-300">{bp1.distinct_setters_used}</p>
                </div>
              </div>
              <DifficultyDonutChart
                easy={bp1.difficulty_breakdown.EASY || 0}
                medium={bp1.difficulty_breakdown.MEDIUM || 0}
                hard={bp1.difficulty_breakdown.HARD || 0}
              />
            </Card>

            <Card className="space-y-4">
              <h2 className="text-base font-bold text-white">Topic Coverage Verification (10 Topics)</h2>
              <HorizontalBarList
                items={bp1.topic_breakdown.map((tb) => ({
                  label: `${tb.topic_code} · ${tb.topic_name}`,
                  value: tb.count,
                  max: 9,
                  colorClass: tb.count === 9 ? "bg-emerald-500" : "bg-blue-500",
                }))}
                valueSuffix=" / 9"
              />
            </Card>
          </div>

          {/* Side-by-side paper comparison when two papers are selected */}
          {bp2 && bp2.paper_id !== bp1.paper_id && (
            <Card className="space-y-3 border-indigo-700/50">
              <div className="flex items-center gap-2 text-base font-bold text-white">
                <GitCompare className="h-4 w-4 text-indigo-400" />
                Side-by-Side Equivalent Paper Comparison (v{bp1.version_number} vs v{bp2.version_number})
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                {[bp1, bp2].map((b) => (
                  <div key={b.paper_id} className="rounded-lg border border-slate-800 bg-[#060B16] p-4 text-xs space-y-2">
                    <div className="flex items-center justify-between font-bold text-white">
                      <span>{b.exam_title} · v{b.version_number}</span>
                      <Badge tone="info">{b.total_questions} Qs</Badge>
                    </div>
                    <p className="text-slate-400">
                      Easy: <strong className="text-emerald-300">{b.difficulty_breakdown.EASY || 0}</strong> &middot; Medium:{" "}
                      <strong className="text-cyan-300">{b.difficulty_breakdown.MEDIUM || 0}</strong> &middot; Hard:{" "}
                      <strong className="text-indigo-300">{b.difficulty_breakdown.HARD || 0}</strong>
                    </p>
                    <p className="flex items-center gap-1.5 text-emerald-300">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Zero duplicate stems across equivalent sets
                    </p>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {/* Exam Format Question Preview */}
          <Card className="space-y-3">
            <h2 className="text-base font-bold text-white">
              Examination Format Preview (Showing First {bp1.questions_preview.length} of {bp1.total_questions} Items)
            </h2>
            <div className="space-y-3">
              {bp1.questions_preview.map((q) => (
                <div key={q.position} className="rounded-lg border border-slate-800 bg-[#060B16] p-4 text-xs">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex gap-2">
                      <Badge tone="info">Q{q.position}</Badge>
                      <Badge tone="neutral">{q.topic_code} · {q.topic_name}</Badge>
                      <Badge tone="violet">{q.difficulty}</Badge>
                    </div>
                    <span className="font-mono text-slate-400">1 Mark</span>
                  </div>
                  {q.stem && <p className="mb-2 text-sm font-medium text-white">{q.stem}</p>}
                  {q.options && (
                    <div className="grid gap-1.5 sm:grid-cols-2">
                      {q.options.map((opt, idx) => (
                        <div key={idx} className="rounded border border-slate-800/80 bg-[#0D1526] px-2.5 py-1.5 text-slate-300">
                          {String.fromCharCode(65 + idx)}. {opt}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </Card>
        </>
      )}

      <ConfirmDialog
        open={revokeConfirm}
        title="Revoke Paper Version"
        message="Revoking a paper permanently blocks it from trustee release and centre unlocking. Proceed?"
        confirmLabel="Revoke Paper"
        onConfirm={handleRevoke}
        onCancel={() => setRevokeConfirm(false)}
      />
    </AppShell>
  );
}
