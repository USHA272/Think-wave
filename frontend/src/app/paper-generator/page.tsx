"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Sparkles, FileCheck2, CheckCircle2, UserCheck, ArrowRight } from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import { DifficultyDonutChart, HorizontalBarList } from "@/components/Charts";
import { Badge, Button, Card, Input, MetricCard, Select, StatusBanner } from "@/components/ui";

interface ExamItem {
  id: string;
  exam_code: string;
  title: string;
  status: string;
}

interface TopicItem {
  id: number;
  code: string;
  name: string;
}

interface PaperProof {
  paper_id: string;
  exam_id: string;
  version_number: number;
  total_questions: number;
  counts_per_topic: Record<string, number>;
  difficulty_breakdown: Record<string, number>;
  comparability_score: number;
  max_questions_per_setter: number;
  distinct_setters_used: number;
  paper_key_hash: string;
  paper_manifest_hash: string;
  lock_status: string;
}

const PROFILES: Record<string, { label: string; easy: number; med: number; hard: number }> = {
  BALANCED: { label: "Balanced Assessment (27 Easy / 45 Medium / 18 Hard)", easy: 27, med: 45, hard: 18 },
  STANDARD: { label: "Standard Tier (30 Easy / 45 Medium / 15 Hard)", easy: 30, med: 45, hard: 15 },
  RIGOROUS: { label: "Rigorous Tier (18 Easy / 45 Medium / 27 Hard)", easy: 18, med: 45, hard: 27 },
};

export default function PaperGeneratorPage() {
  const { pushToast } = useToast();
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [selectedExamId, setSelectedExamId] = useState("");
  const [examName, setExamName] = useState("National Cybersecurity Examination 2026");
  const [subject, setSubject] = useState("Computer Science & Cybersecurity");
  const [examDate, setExamDate] = useState("2026-12-15");
  const [durationMins, setDurationMins] = useState(90);
  const [profileKey, setProfileKey] = useState("BALANCED");
  const [versionNum, setVersionNum] = useState(1);

  const [progressStep, setProgressStep] = useState<string>("");
  const [generatedProof, setGeneratedProof] = useState<PaperProof | null>(null);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function init(forceSwitch = false) {
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(["ADMIN"], "admin@ghostpaper.org", forceSwitch);
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        return;
      }
      setRoleMismatch(null);

      const [ex, tp] = await Promise.all([
        apiRequest<ExamItem[]>("/exams"),
        apiRequest<TopicItem[]>("/topics"),
      ]);
      setExams(ex);
      setTopics(tp);
      if (ex.length > 0 && !selectedExamId) setSelectedExamId(ex[0].id);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to initialize Paper Generator.");
    }
  }

  useEffect(() => {
    init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function handleGeneratePaper() {
    setBusy(true);
    setErr("");
    try {
      let targetExamId = selectedExamId;
      if (!targetExamId || targetExamId === "__NEW__") {
        setProgressStep("Creating scheduled examination event...");
        const numId = Math.floor(Date.now() / 1000);
        const created = await apiRequest<ExamItem>("/exams", {
          method: "POST",
          body: JSON.stringify({
            exam_code: `GP-${numId}`,
            numeric_exam_id: numId,
            title: `${examName} (${subject})`,
            scheduled_start: "2026-01-01T00:00:00Z",
            scheduled_end: "2027-12-31T23:59:59Z",
          }),
        });
        targetExamId = created.id;
        setSelectedExamId(created.id);
      }

      const prof = PROFILES[profileKey];
      setProgressStep("Running MILP solver: balancing 90 questions (9/topic, <=6/setter)...");
      const proof = await apiRequest<PaperProof>("/papers/generate", {
        method: "POST",
        body: JSON.stringify({
          exam_id: targetExamId,
          version_number: versionNum,
          exclude_previous_versions: true,
          target_difficulty_profile: { EASY: prof.easy, MEDIUM: prof.med, HARD: prof.hard },
        }),
      });

      setProgressStep("Anchoring 500 watermarked centre manifests...");
      await apiRequest(`/papers/${proof.paper_id}/package-centres`, { method: "POST" });

      setGeneratedProof(proof);
      setProgressStep("");
      pushToast(`Generated sealed 90-question paper v${versionNum}!`, "success");
      await init();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to generate paper");
      setProgressStep("");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="AI Examination Paper Generator"
      subtitle="Constrained MILP Assembly · 90 Questions · 9 per Topic · 1 Mark Each · Max 6 per Setter"
      actions={
        <Link href="/paper-validation">
          <Button variant="outline" className="text-xs">
            Preview &amp; Validate Papers <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </Link>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Paper generation requires <strong>ADMIN</strong>.</span>
            <Button onClick={() => init(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Admin
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Configuration Panel */}
        <Card className="space-y-4 lg:col-span-7">
          <h2 className="text-base font-bold text-white">Examination Configuration</h2>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs text-slate-400">Target Examination Event</label>
              <Select value={selectedExamId} onChange={(e) => setSelectedExamId(e.target.value)} className="mt-1">
                <option value="__NEW__">+ Create New Exam Event Below</option>
                {exams.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.exam_code} — {ex.title}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="text-xs text-slate-400">Paper Version (Equivalent Set)</label>
              <Select value={versionNum} onChange={(e) => setVersionNum(Number(e.target.value))} className="mt-1">
                <option value={1}>Set v1 (Primary Paper)</option>
                <option value={2}>Set v2 (Non-Overlapping Backup)</option>
                <option value={3}>Set v3 (Contingency Set)</option>
              </Select>
            </div>
          </div>

          {selectedExamId === "__NEW__" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="text-xs text-slate-400">Examination Name</label>
                <Input value={examName} onChange={(e) => setExamName(e.target.value)} className="mt-1" />
              </div>
              <div>
                <label className="text-xs text-slate-400">Subject</label>
                <Input value={subject} onChange={(e) => setSubject(e.target.value)} className="mt-1" />
              </div>
            </div>
          )}

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="text-xs text-slate-400">Examination Date</label>
              <Input type="date" value={examDate} onChange={(e) => setExamDate(e.target.value)} className="mt-1" />
            </div>
            <div>
              <label className="text-xs text-slate-400">Duration (Minutes)</label>
              <Input
                type="number"
                value={durationMins}
                onChange={(e) => setDurationMins(Number(e.target.value) || 90)}
                className="mt-1"
              />
            </div>
            <div>
              <label className="text-xs text-slate-400">Total Marks</label>
              <Input value="90 Marks (1 / Question)" readOnly className="mt-1 opacity-75" />
            </div>
          </div>

          <div>
            <label className="text-xs text-slate-400">Target Difficulty Distribution</label>
            <Select value={profileKey} onChange={(e) => setProfileKey(e.target.value)} className="mt-1">
              {Object.entries(PROFILES).map(([k, v]) => (
                <option key={k} value={k}>
                  {v.label}
                </option>
              ))}
            </Select>
          </div>

          <div className="rounded-lg border border-slate-800 bg-[#060B16] p-3 text-xs text-slate-300">
            <strong className="text-cyan-300">Fixed Constraints Enforced:</strong>{" "}
            {topics.length || 10} topics &times; 9 questions = 90 total &middot; Maximum 6 questions per setter &middot;
            Automatic duplicate &amp; cross-version overlap exclusion.
          </div>

          {progressStep && (
            <div className="flex items-center gap-2 rounded-lg border border-blue-600/50 bg-blue-950/60 px-4 py-3 text-xs text-cyan-200">
              <Sparkles className="h-4 w-4 animate-spin text-cyan-400" />
              <span>{progressStep}</span>
            </div>
          )}

          <Button onClick={handleGeneratePaper} disabled={busy} className="w-full py-3 text-sm">
            <FileCheck2 className="h-4 w-4" />
            {busy ? "Generating Balanced Cryptographic Paper..." : `Generate Sealed 90-Q Paper (v${versionNum})`}
          </Button>
        </Card>

        {/* Fixed Rules Summary & Live Preview */}
        <div className="space-y-4 lg:col-span-5">
          <Card className="space-y-3">
            <h2 className="text-base font-bold text-white">Target Difficulty Preview</h2>
            <DifficultyDonutChart
              easy={PROFILES[profileKey].easy}
              medium={PROFILES[profileKey].med}
              hard={PROFILES[profileKey].hard}
            />
          </Card>

          <Card className="space-y-2 text-xs text-slate-300">
            <h3 className="font-bold text-white">AI Solver Guarantees</h3>
            <p className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              3,000-item pool across 10 topics (40 setters &times; 75 items).
            </p>
            <p className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              Distinct setter cap strictly &le; 6 items per paper.
            </p>
            <p className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              Key encrypted immediately under 3-of-5 Shamir Quorum.
            </p>
          </Card>
        </div>
      </div>

      {/* Live Output Proof after generation */}
      {generatedProof && (
        <Card className="space-y-4 border-emerald-700/50">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <Badge tone="success">SEALED &amp; ANCHORED ON-CHAIN</Badge>
              <h2 className="mt-1 text-lg font-bold text-white">
                Paper v{generatedProof.version_number} Constraint Proof
              </h2>
            </div>
            <Link href="/paper-validation">
              <Button variant="outline" className="text-xs">
                Open Paper Validation <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>

          <div className="grid gap-4 sm:grid-cols-4">
            <MetricCard label="Questions Selected" value={generatedProof.total_questions} sub="90 / 90 Target" />
            <MetricCard
              label="Max Questions / Setter"
              value={`${generatedProof.max_questions_per_setter} / 6`}
              sub={`${generatedProof.distinct_setters_used} Distinct Setters`}
              accent="text-emerald-400"
            />
            <MetricCard
              label="Comparability Score"
              value={`${Math.round(generatedProof.comparability_score * 100)}%`}
              sub="Difficulty Balance"
              accent="text-cyan-300"
            />
            <MetricCard label="Lock Status" value={generatedProof.lock_status} sub="Awaiting 3/5 Trustees" accent="text-amber-300" />
          </div>

          <HorizontalBarList
            items={Object.entries(generatedProof.counts_per_topic).map(([tid, cnt]) => {
              const tp = topics.find((t) => String(t.id) === tid);
              return {
                label: tp ? `${tp.code} · ${tp.name}` : `Topic ${tid}`,
                value: cnt,
                max: 9,
                colorClass: "bg-emerald-500",
              };
            })}
            valueSuffix=" / 9 Qs"
          />
        </Card>
      )}
    </AppShell>
  );
}
