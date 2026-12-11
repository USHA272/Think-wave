"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  SearchCheck,
  Upload,
  Download,
  Wand2,
  UserCheck,
  AlertTriangle,
  FileText,
  CheckCircle2,
} from "lucide-react";
import { API_BASE_URL, apiRequest, ensurePortalRole, loadSession } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import { HorizontalBarList } from "@/components/Charts";
import { Badge, Button, Card, MetricCard, Select, StatusBanner, Textarea } from "@/components/ui";

interface PaperSummary {
  paper_id: string;
  exam_title?: string;
  version_number: number;
  lock_status: string;
}

interface TraceVerdict {
  trace_id: string;
  paper_id: string;
  suspected_centre_id: number | null;
  confidence_score: number;
  matched_evidence: Record<string, unknown>;
  blockchain_tx_hash?: string | null;
  created_at?: string;
}

export default function LeakInvestigationPage() {
  const { pushToast } = useToast();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [papers, setPapers] = useState<PaperSummary[]>([]);
  const [paperId, setPaperId] = useState("");
  const [leakedText, setLeakedText] = useState("");
  const [leakFile, setLeakFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const [procStage, setProcStage] = useState<string>("");
  const [verdict, setVerdict] = useState<TraceVerdict | null>(null);
  const [traces, setTraces] = useState<TraceVerdict[]>([]);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function loadAll(forceSwitch = false) {
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(["AUDITOR", "ADMIN"], "auditor@ghostpaper.org", forceSwitch);
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        return;
      }
      setRoleMismatch(null);

      const [p, tr] = await Promise.all([
        apiRequest<PaperSummary[]>("/papers"),
        apiRequest<TraceVerdict[]>("/forensics/traces"),
      ]);
      setPapers(p);
      setTraces(tr);
      if (p.length > 0 && !paperId) {
        const unlocked = p.find((x) => x.lock_status === "UNLOCKED") || p[0];
        setPaperId(unlocked.paper_id);
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load Leak Investigation workspace.");
    }
  }

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function validateAndAttach(file: File | undefined) {
    if (!file) return;
    if (file.size > 15 * 1024 * 1024) {
      pushToast("File exceeds 15 MB upload limit.", "error");
      return;
    }
    setLeakFile(file);
    pushToast(`Attached "${file.name}" for forensic inspection.`, "info");
  }

  async function loadSampleLeak() {
    if (!paperId) return;
    setBusy(true);
    try {
      const res = await apiRequest<{ centre_id: number; watermarked_stem: string }>(
        `/dev/sample-leak-from-paper?paper_id=${paperId}&centre_id=1`
      );
      setLeakedText(res.watermarked_stem);
      pushToast(`Loaded genuine sample snippet from Centre #${res.centre_id}.`, "info");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Select an UNLOCKED paper first.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function runInvestigation() {
    if (!paperId) return;
    if (!leakedText.trim() && !leakFile) {
      pushToast("Upload a PDF/image or paste suspected leak text first.", "error");
      return;
    }
    setBusy(true);
    setErr("");
    try {
      setProcStage("Running OCR extraction & 3-layer forensic attribution (watermark + permutation + semantic)...");
      const fd = new FormData();
      fd.append("paper_id", paperId);
      if (leakedText.trim()) fd.append("leaked_text", leakedText);
      if (leakFile) fd.append("file", leakFile);

      const res = await apiRequest<TraceVerdict>("/forensics/trace", { method: "POST", body: fd });
      setVerdict(res);
      setProcStage("");
      pushToast("Forensic attribution analysis completed & anchored.", "success");
      await loadAll();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Investigation failed");
      setProcStage("");
    } finally {
      setBusy(false);
    }
  }

  async function exportReport() {
    const sess = loadSession();
    const res = await fetch(`${API_BASE_URL}/forensics/traces/export`, {
      headers: sess ? { Authorization: `Bearer ${sess.access_token}` } : {},
    });
    if (!res.ok) {
      pushToast("Failed to export forensic CSV report.", "error");
      return;
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "GHOST_PAPER_Forensic_Report.csv";
    a.click();
    URL.revokeObjectURL(url);
  }

  const uncertainty = verdict ? Math.max(0, Number((100 - verdict.confidence_score).toFixed(1))) : 0;

  return (
    <AppShell
      title="AI Digital Forensics & Leak Investigation"
      subtitle="Candidate source identification · Content alteration & semantic similarity · Evidence-based uncertainty reporting"
      actions={
        <Button variant="outline" className="text-xs" onClick={exportReport}>
          <Download className="h-3.5 w-3.5" /> Export Forensic CSV
        </Button>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Forensic tracing requires Auditor or Admin.</span>
            <Button onClick={() => loadAll(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Auditor
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      {/* Disclaimer ensuring evidence-based uncertainty language */}
      <div className="flex items-start gap-2.5 rounded-lg border border-amber-700/40 bg-amber-950/30 px-4 py-3 text-xs text-amber-200">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
        <span>
          <strong>Forensic Evidentiary Standard:</strong> AI similarity scores and watermark matches identify{" "}
          <em>candidate source papers and centres</em> along with reported statistical uncertainty margins—they support
          human investigation rather than replacing due process.
        </span>
      </div>

      {/* Upload & Evidence Input */}
      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="space-y-4 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold text-white">Submit Suspected Leak Evidence</h2>
            <Button variant="outline" className="px-2.5 py-1 text-xs" onClick={loadSampleLeak} disabled={busy || !paperId}>
              <Wand2 className="h-3.5 w-3.5 text-cyan-400" /> Load Sample Watermarked Leak
            </Button>
          </div>

          <Select value={paperId} onChange={(e) => setPaperId(e.target.value)}>
            {papers.map((p) => (
              <option key={p.paper_id} value={p.paper_id}>
                {p.exam_title || "Exam"} · v{p.version_number} · {p.lock_status}
              </option>
            ))}
          </Select>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              validateAndAttach(e.dataTransfer?.files?.[0]);
            }}
            onClick={() => fileRef.current?.click()}
            className={`cursor-pointer rounded-xl border border-dashed p-5 text-center transition ${
              dragging ? "border-cyan-400 bg-blue-950/40" : "border-slate-700 bg-[#060B16] hover:border-blue-500"
            }`}
          >
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,image/*"
              className="hidden"
              onChange={(e) => validateAndAttach(e.target.files?.[0])}
            />
            <Upload className="mx-auto mb-2 h-6 w-6 text-cyan-400" />
            <p className="text-xs font-medium text-white">
              {leakFile ? `Attached: ${leakFile.name} (${(leakFile.size / 1024).toFixed(1)} KB)` : "Drag & drop leaked PDF or screenshot image"}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">PDF, PNG, JPG supported (max 15 MB)</p>
          </div>

          <Textarea
            rows={4}
            value={leakedText}
            onChange={(e) => setLeakedText(e.target.value)}
            placeholder="Or paste leaked/paraphrased/partial text snippets here..."
          />

          {procStage && (
            <div className="rounded-lg border border-blue-600/50 bg-blue-950/60 px-3 py-2 text-xs text-cyan-200">
              {procStage}
            </div>
          )}

          <Button onClick={runInvestigation} disabled={busy || !paperId} className="w-full py-2.5">
            <SearchCheck className="h-4 w-4" />
            {busy ? "Analyzing Forensic Signals..." : "Run Multi-Layer Leak Investigation"}
          </Button>
        </Card>

        {/* Processing Pipeline Checklist & Recent Confidence Distribution */}
        <div className="space-y-4 lg:col-span-5">
          <Card className="space-y-3">
            <h2 className="text-base font-bold text-white">Investigation Processing Pipeline</h2>
            {[
              { label: "OCR Text Extraction (Gemini Vision)", ready: true },
              { label: "Zero-Width Watermark Decoding (Layer 1)", ready: true },
              { label: "Question & Option Permutation Match (Layer 2)", ready: true },
              { label: "Semantic Embedding & Uncertainty Analysis (Layer 3)", ready: true },
            ].map((step) => (
              <div key={step.label} className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#060B16] px-3 py-2 text-xs">
                <span className="text-slate-200">{step.label}</span>
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              </div>
            ))}
          </Card>

          <Card className="space-y-3">
            <h2 className="text-base font-bold text-white">Recent Confidence Distribution</h2>
            {traces.length === 0 ? (
              <p className="text-xs text-slate-400">No traces recorded yet.</p>
            ) : (
              <HorizontalBarList
                items={traces.slice(0, 5).map((t) => ({
                  label: `${t.trace_id.slice(0, 8)} (${t.suspected_centre_id ? `Candidate CTR-${t.suspected_centre_id}` : "Partial"})`,
                  value: t.confidence_score,
                  max: 100,
                  colorClass: t.confidence_score >= 85 ? "bg-emerald-500" : "bg-amber-500",
                }))}
                valueSuffix="%"
              />
            )}
          </Card>
        </div>
      </div>

      {/* Forensic Verdict & Uncertainty Report */}
      {verdict && (
        <Card className="space-y-4 border-cyan-500/40">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-mono text-xs uppercase text-cyan-400">Investigation ID: {verdict.trace_id}</span>
              <h2 className="text-lg font-bold text-white">Candidate Source &amp; Evidence Attribution Report</h2>
            </div>
            <Badge tone={verdict.suspected_centre_id ? "warning" : "info"}>
              {verdict.suspected_centre_id
                ? `Candidate Centre: CTR-${String(verdict.suspected_centre_id).padStart(3, "0")}`
                : "Mixed / Unattributed Partial Match"}
            </Badge>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <MetricCard
              label="Match Confidence"
              value={`${verdict.confidence_score}%`}
              sub="Composite attribution score"
              accent="text-emerald-400"
            />
            <MetricCard
              label="Uncertainty Margin"
              value={`±${uncertainty}%`}
              sub="Communicated statistical margin"
              accent="text-amber-300"
            />
            <MetricCard
              label="Primary Evidence Method"
              value={String(verdict.matched_evidence?.method || "semantic_match")}
              sub={verdict.blockchain_tx_hash ? `Anchored ${verdict.blockchain_tx_hash.slice(0, 12)}...` : "Recorded"}
              accent="text-cyan-300"
            />
          </div>

          {typeof verdict.matched_evidence?.leak_intelligence === "string" && (
            <div className="rounded-lg border border-slate-800 bg-[#060B16] p-4 text-xs leading-relaxed text-slate-200">
              <strong className="text-cyan-300">AI Forensic Interpretation: </strong>
              {verdict.matched_evidence.leak_intelligence}
            </div>
          )}
        </Card>
      )}

      {/* Historical Investigations Table */}
      <Card className="space-y-3">
        <h2 className="text-base font-bold text-white">Investigation Ledger ({traces.length})</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-slate-400">
              <tr>
                <th className="py-2 pr-4">Investigation ID</th>
                <th className="py-2 pr-4">Candidate Source</th>
                <th className="py-2 pr-4">Method</th>
                <th className="py-2 pr-4">Confidence</th>
                <th className="py-2">Uncertainty</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {traces.slice(0, 10).map((t) => (
                <tr key={t.trace_id} className="hover:bg-slate-900/50">
                  <td className="py-2.5 pr-4 font-mono text-cyan-300">
                    <span className="inline-flex items-center gap-1.5">
                      <FileText className="h-3.5 w-3.5" /> {t.trace_id.slice(0, 12)}
                    </span>
                  </td>
                  <td className="py-2.5 pr-4 font-semibold text-white">
                    {t.suspected_centre_id ? `Candidate Centre #${t.suspected_centre_id}` : "Partial / Mixed Source"}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-slate-300">
                    {String(t.matched_evidence?.method || "multi_layer")}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-emerald-300">{t.confidence_score}%</td>
                  <td className="py-2.5 font-mono text-amber-300">&plusmn;{Math.max(0, Number((100 - t.confidence_score).toFixed(1)))}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </AppShell>
  );
}
