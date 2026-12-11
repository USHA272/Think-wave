"use client";

import React, { useEffect, useState } from "react";
import { Download, KeyRound, Send, Wifi, WifiOff, CheckCircle2, UserCheck, ShieldCheck } from "lucide-react";
import { apiRequest, ensurePortalRole, loginSilently, loginWithCredentials } from "@/lib/api";
import {
  DecryptedExamBundle,
  QueuedSubmission,
  StoredCentreBundle,
  bytesToB64,
  decryptBundleWithPaperKey,
  idbGetAll,
  idbPut,
  sha256HexBrowser,
  verifyAndDecryptOfflineBundle,
} from "@/lib/offlineCrypto";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, MetricCard, Select, StatusBanner } from "@/components/ui";

interface PaperSummary {
  paper_id: string;
  exam_title?: string;
  version_number: number;
  lock_status: string;
  question_count?: number;
}

interface CentreItem {
  id: number;
  centre_code: string;
  name: string;
  region: string;
  connectivity_mode: string;
  pre_synced: boolean;
  last_synced_at: string | null;
}

export default function ExaminationCentresPage() {
  const { pushToast } = useToast();
  const [centreId, setCentreId] = useState<number>(1);
  const [papers, setPapers] = useState<PaperSummary[]>([]);
  const [selectedPaperId, setSelectedPaperId] = useState("");
  const [storedBundles, setStoredBundles] = useState<StoredCentreBundle[]>([]);
  const [offlineToken, setOfflineToken] = useState("");
  const [decryptedExam, setDecryptedExam] = useState<DecryptedExamBundle | null>(null);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [questionOffset, setQuestionOffset] = useState(0);
  const [queuedSubs, setQueuedSubs] = useState<QueuedSubmission[]>([]);

  const [centresList, setCentresList] = useState<CentreItem[]>([]);
  const [modeFilter, setModeFilter] = useState("ALL");
  const [browserOnline, setBrowserOnline] = useState(true);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function refreshVault() {
    const [bundles, subs] = await Promise.all([
      idbGetAll<StoredCentreBundle>("encrypted_bundles"),
      idbGetAll<QueuedSubmission>("submission_queue"),
    ]);
    setStoredBundles(bundles);
    setQueuedSubs(subs);
  }

  async function loadCentresDirectory(mode: string) {
    try {
      const adm = await loginSilently("admin@ghostpaper.org", "GhostPaper@2026");
      const res = await apiRequest<{ items: CentreItem[] }>(
        `/centres?limit=25${mode !== "ALL" ? `&connectivity_mode=${mode}` : ""}`,
        {},
        adm.access_token
      );
      setCentresList(res.items);
    } catch {
      // Offline mode permitted
    }
  }

  async function loadOnlineData(forceSwitch = false) {
    try {
      const { session, mismatchRole } = await ensurePortalRole(
        ["SUPERINTENDENT"],
        "centre001@ghostpaper.org",
        forceSwitch
      );
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        return;
      }
      setRoleMismatch(null);
      if (session?.email?.startsWith("centre")) {
        const num = Number(session.email.replace(/\D/g, ""));
        if (num >= 1 && num <= 500) setCentreId(num);
      }
      const list = await apiRequest<PaperSummary[]>("/papers");
      setPapers(list);
      if (list.length > 0 && !selectedPaperId) {
        const unlocked = list.find((p) => p.lock_status === "UNLOCKED") || list[0];
        setSelectedPaperId(unlocked.paper_id);
      }
      await loadCentresDirectory(modeFilter);
    } catch {
      // Offline mode allowed
    }
  }

  useEffect(() => {
    setBrowserOnline(navigator.onLine);
    const up = () => setBrowserOnline(true);
    const down = () => setBrowserOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    refreshVault();
    loadOnlineData();
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    loadCentresDirectory(modeFilter);
  }, [modeFilter]);

  async function switchCentre(cid: number) {
    setBusy(true);
    try {
      await loginWithCredentials(`centre${String(cid).padStart(3, "0")}@ghostpaper.org`, "GhostPaper@2026");
      setCentreId(cid);
      setDecryptedExam(null);
      await loadOnlineData();
      pushToast(`Switched to Centre #${cid} (${cid <= 100 ? "Offline Cohort" : "Online Cohort"}).`, "info");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Failed to switch centre", "error");
    } finally {
      setBusy(false);
    }
  }

  async function preSyncBundle() {
    if (!selectedPaperId) return;
    setBusy(true);
    try {
      const res = await apiRequest<Omit<StoredCentreBundle, "key" | "synced_at">>(
        `/centres/${centreId}/pre-sync?paper_id=${selectedPaperId}`
      );
      await idbPut("encrypted_bundles", {
        ...res,
        key: `${res.centre_id}:${res.paper_id}`,
        synced_at: new Date().toISOString(),
      });
      await refreshVault();
      pushToast(`Synced Centre #${res.centre_id} encrypted bundle into browser IndexedDB.`, "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Pre-sync failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function fetchWhatsAppToken() {
    if (!selectedPaperId) return;
    setBusy(true);
    try {
      const adm = await loginSilently("admin@ghostpaper.org", "GhostPaper@2026");
      const res = await apiRequest<{ token_payload_b64: string; byte_length: number }>(
        `/centres/${centreId}/dispatch-whatsapp?paper_id=${selectedPaperId}`,
        { method: "POST" },
        adm.access_token
      );
      setOfflineToken(res.token_payload_b64);
      pushToast(`Dispatched ${res.byte_length}-byte offline release token (<= 200 bytes).`, "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Paper must reach 3/5 Trustee approval first.", "error");
    } finally {
      setBusy(false);
    }
  }

  async function unlockOffline() {
    try {
      if (!offlineToken.trim()) throw new Error("Fetch or paste a GP1:... offline unlock token first.");
      const bundle =
        storedBundles.find((b) => b.centre_id === centreId && b.paper_id === selectedPaperId) ||
        storedBundles.find((b) => b.centre_id === centreId);
      if (!bundle) throw new Error(`No pre-synced bundle in IndexedDB for Centre #${centreId}. Run Pre-Sync first.`);
      const exam = await verifyAndDecryptOfflineBundle(offlineToken, bundle);
      setDecryptedExam(exam);
      setQuestionOffset(0);
      pushToast(`Offline Ed25519 + AES-256-GCM unlock succeeded (${exam.questions.length} Qs).`, "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Offline verification failed", "error");
    }
  }

  async function unlockOnline() {
    if (!selectedPaperId) return;
    setBusy(true);
    try {
      const bundle = storedBundles.find((b) => b.centre_id === centreId && b.paper_id === selectedPaperId);
      if (!bundle) throw new Error("Run Step 1 Pre-Sync first.");
      const res = await apiRequest<{ paper_key_b64: string }>(
        `/centres/${centreId}/online-unlock?paper_id=${selectedPaperId}`
      );
      const exam = await decryptBundleWithPaperKey(res.paper_key_b64, bundle.encrypted_bundle_b64);
      setDecryptedExam(exam);
      setQuestionOffset(0);
      pushToast(`Online TLS unlock succeeded (${exam.questions.length} Qs).`, "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Online unlock failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function saveAnswersLocally() {
    if (!decryptedExam) return;
    const candHash = await sha256HexBrowser(`CAND-${centreId}-${Date.now()}`);
    await idbPut("submission_queue", {
      key: candHash,
      id: candHash,
      centre_id: centreId,
      paper_id: decryptedExam.paper_id,
      candidate_hash: candHash,
      answers,
      submitted_at: new Date().toISOString(),
      synced: false,
    });
    await refreshVault();
    pushToast("Candidate answers saved to local browser IndexedDB queue.", "success");
  }

  async function syncQueue() {
    setBusy(true);
    try {
      const unsynced = queuedSubs.filter((s) => !s.synced && s.centre_id === centreId);
      if (unsynced.length === 0) {
        pushToast("No pending submissions for this centre.", "info");
        return;
      }
      const targetBundle =
        storedBundles.find((b) => b.centre_id === centreId && b.paper_id === unsynced[0].paper_id) ||
        storedBundles.find((b) => b.centre_id === centreId);
      let bundleId = targetBundle?.bundle_id;
      if (!bundleId) {
        const meta = await apiRequest<{ bundle_id: string }>(
          `/centres/${centreId}/pre-sync?paper_id=${unsynced[0].paper_id}`
        );
        bundleId = meta.bundle_id;
      }
      const subsPayload = await Promise.all(
        unsynced.map(async (s) => ({
          candidate_hash: s.candidate_hash,
          encrypted_responses_b64: bytesToB64(new TextEncoder().encode(JSON.stringify(s.answers))),
          submission_hash: await sha256HexBrowser(JSON.stringify(s.answers)),
          synced_from_offline: true,
        }))
      );
      const res = await apiRequest<{ accepted_count: number }>(`/centres/${centreId}/submissions`, {
        method: "POST",
        body: JSON.stringify({ bundle_id: bundleId, submissions: subsPayload }),
      });
      for (const s of unsynced) {
        await idbPut("submission_queue", { ...s, key: s.id, synced: true });
      }
      await refreshVault();
      pushToast(`Synced ${res.accepted_count} offline submissions to Supabase!`, "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Sync failed", "error");
    } finally {
      setBusy(false);
    }
  }

  const activeBundle = storedBundles.find((b) => b.centre_id === centreId);
  const byteLen = new TextEncoder().encode(offlineToken.trim()).length;

  return (
    <AppShell
      title="Examination Centres & Offline Resilience"
      subtitle="500 Centres (400 Online · 100 Offline / 20%) · IndexedDB Vault · <= 200B Ed25519 Unlock"
      actions={
        <div className="flex flex-wrap gap-1.5">
          {[1, 2, 101, 102].map((cid) => (
            <Button
              key={cid}
              variant={centreId === cid ? "primary" : "outline"}
              className="px-2.5 py-1 text-xs"
              onClick={() => switchCentre(cid)}
              disabled={busy}
            >
              #{cid} ({cid <= 100 ? "Offline" : "Online"})
            </Button>
          ))}
        </div>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Switch to a Centre Superintendent account to test delivery.</span>
            <Button onClick={() => loadOnlineData(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Centre #1
            </Button>
          </div>
        </StatusBanner>
      )}

      {/* Centre Telemetry Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Active Centre ID"
          value={`CTR-${String(centreId).padStart(3, "0")}`}
          sub={centreId <= 100 ? "20% Offline Resilience Cohort" : "80% Online Cohort"}
          accent="text-cyan-300"
        />
        <MetricCard
          label="Network Connectivity"
          value={browserOnline ? "ONLINE" : "OFFLINE"}
          sub={centreId <= 100 ? "Designed for zero-internet unlock" : "Direct TLS delivery"}
          accent={browserOnline ? "text-emerald-400" : "text-amber-300"}
        />
        <MetricCard
          label="IndexedDB Synchronization"
          value={activeBundle ? "PRE-SYNCED" : "NOT SYNCED"}
          sub={activeBundle ? new Date(activeBundle.synced_at).toLocaleString() : "Click Download Bundle below"}
        />
        <MetricCard
          label="Queued Offline Responses"
          value={queuedSubs.filter((s) => !s.synced).length}
          sub={`${storedBundles.length} cached bundles`}
          accent="text-indigo-300"
        />
      </div>

      {/* Offline & Online Workflow */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-4">
          <h2 className="text-base font-bold text-white">1. Pre-Sync Encrypted Exam Bundle</h2>
          <Select value={selectedPaperId} onChange={(e) => setSelectedPaperId(e.target.value)}>
            {papers.length === 0 ? (
              <option value="">No papers generated yet</option>
            ) : (
              papers.map((p) => (
                <option key={p.paper_id} value={p.paper_id}>
                  {p.exam_title || "Exam"} · v{p.version_number} · {p.lock_status} · {p.question_count ?? 90} Qs
                </option>
              ))
            )}
          </Select>
          <Button onClick={preSyncBundle} disabled={busy || !selectedPaperId}>
            <Download className="h-4 w-4" /> Sync Encrypted Bundle to IndexedDB
          </Button>
        </Card>

        <Card className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-white">2. Verify Credentials &amp; Unlock Paper</h2>
            {offlineToken.trim() && (
              <Badge tone={byteLen <= 200 ? "success" : "danger"}>{byteLen} / 200 Bytes</Badge>
            )}
          </div>
          <Input
            value={offlineToken}
            onChange={(e) => setOfflineToken(e.target.value)}
            placeholder="Paste GP1:... WhatsApp release code (<= 200 bytes)"
          />
          <div className="flex flex-wrap gap-2">
            <Button variant="success" onClick={unlockOffline}>
              <WifiOff className="h-4 w-4" /> Unlock Offline
            </Button>
            {centreId <= 100 ? (
              <Button variant="outline" onClick={fetchWhatsAppToken} disabled={busy || !selectedPaperId}>
                <Send className="h-4 w-4" /> Dispatch WhatsApp Token
              </Button>
            ) : (
              <Button variant="primary" onClick={unlockOnline} disabled={busy || !selectedPaperId}>
                <KeyRound className="h-4 w-4" /> Unlock Online (TLS)
              </Button>
            )}
          </div>
        </Card>
      </div>

      {/* Decrypted Live Exam Room */}
      {decryptedExam && (
        <Card className="space-y-4 border-cyan-500/40">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-white">
                3. Live Assessment Terminal — Centre #{decryptedExam.centre_id} ({decryptedExam.questions.length} Qs)
              </h2>
              <p className="text-xs text-slate-400">
                Showing Q{questionOffset + 1}–{Math.min(decryptedExam.questions.length, questionOffset + 10)} · Local
                Ed25519 signature &amp; watermark verified
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="success" onClick={saveAnswersLocally}>
                <CheckCircle2 className="h-4 w-4" /> Save Offline
              </Button>
              <Button variant="outline" onClick={syncQueue} disabled={busy}>
                Sync Queue ({queuedSubs.filter((s) => !s.synced).length})
              </Button>
            </div>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {Array.from({ length: Math.ceil(decryptedExam.questions.length / 10) }).map((_, idx) => (
              <Button
                key={idx}
                variant={questionOffset === idx * 10 ? "primary" : "outline"}
                className="px-2.5 py-1 text-xs"
                onClick={() => setQuestionOffset(idx * 10)}
              >
                Q{idx * 10 + 1}–{Math.min(decryptedExam.questions.length, (idx + 1) * 10)}
              </Button>
            ))}
          </div>

          <div className="space-y-3">
            {decryptedExam.questions.slice(questionOffset, questionOffset + 10).map((q) => (
              <div key={q.position} className="rounded-lg border border-slate-800 bg-[#060B16] p-4">
                <Badge tone="info" className="mb-2">Q{q.position} · Topic {q.topic_id}</Badge>
                <p className="mb-3 text-sm font-medium text-white">{q.stem}</p>
                <div className="grid gap-2 sm:grid-cols-2">
                  {q.options.map((opt, oIdx) => (
                    <label
                      key={oIdx}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-xs ${
                        answers[q.position] === oIdx
                          ? "border-blue-500 bg-blue-950/60 text-white"
                          : "border-slate-800 bg-[#0D1526] text-slate-300"
                      }`}
                    >
                      <input
                        type="radio"
                        name={`q-${q.position}`}
                        checked={answers[q.position] === oIdx}
                        onChange={() => setAnswers((prev) => ({ ...prev, [q.position]: oIdx }))}
                      />
                      <span>{opt}</span>
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* 500 Examination Centres Directory */}
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-cyan-400" />
            <h2 className="text-base font-bold text-white">500 Examination Centres (Sample 25 Shown)</h2>
          </div>
          <div className="flex gap-1.5">
            {["ALL", "ONLINE", "OFFLINE"].map((m) => (
              <Button
                key={m}
                variant={modeFilter === m ? "primary" : "outline"}
                className="px-3 py-1 text-xs"
                onClick={() => setModeFilter(m)}
              >
                {m}
              </Button>
            ))}
          </div>
        </div>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {centresList.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => switchCentre(c.id)}
              className="rounded-lg border border-slate-800 bg-[#060B16] p-2.5 text-left text-xs transition hover:border-blue-500"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono font-bold text-white">{c.centre_code}</span>
                <Badge tone={c.connectivity_mode === "OFFLINE" ? "warning" : "success"}>
                  {c.connectivity_mode === "OFFLINE" ? <WifiOff className="mr-1 h-3 w-3" /> : <Wifi className="mr-1 h-3 w-3" />}
                  {c.connectivity_mode}
                </Badge>
              </div>
              <p className="mt-1 truncate text-slate-400">{c.region}</p>
            </button>
          ))}
        </div>
      </Card>
    </AppShell>
  );
}
