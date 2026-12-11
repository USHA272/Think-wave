"use client";

import React, { useEffect, useState } from "react";
import {
  Plus,
  Search,
  Sparkles,
  Upload,
  RefreshCcw,
  Pencil,
  Archive,
  Eye,
  FileUp,
  UserCheck,
} from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  Input,
  Modal,
  Select,
  SkeletonCard,
  StatusBanner,
  Textarea,
} from "@/components/ui";

interface TopicItem {
  id: number;
  code: string;
  name: string;
}

interface QuestionRow {
  id: string;
  setter_id: string;
  setter_email: string;
  setter_name: string;
  topic_id: number;
  topic_code: string;
  topic_name: string;
  difficulty: "EASY" | "MEDIUM" | "HARD";
  marks: number;
  status: string;
  ai_quality_score: number | null;
  content_hash: string;
  decrypted_question: {
    stem: string;
    options: string[];
    correct_option_index: number;
    explanation?: string | null;
  };
}

interface AnalysisResult {
  is_duplicate: boolean;
  max_similarity: number;
  ai_quality_score: number;
  ai_feedback: string;
  estimated_difficulty: string;
  topic_alignment_score: number;
}

export default function QuestionBankPage() {
  const { pushToast } = useToast();
  const [loading, setLoading] = useState(true);
  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [items, setItems] = useState<QuestionRow[]>([]);
  const [total, setTotal] = useState(0);

  const [search, setSearch] = useState("");
  const [topicFilter, setTopicFilter] = useState<string>("");
  const [diffFilter, setDiffFilter] = useState<string>("");
  const [page, setPage] = useState(0);

  const [viewItem, setViewItem] = useState<QuestionRow | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<QuestionRow | null>(null);

  // Add / Edit Modal State
  const [editorOpen, setEditorOpen] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);
  const [topicId, setTopicId] = useState<number>(5);
  const [difficulty, setDifficulty] = useState<"EASY" | "MEDIUM" | "HARD">("MEDIUM");
  const [stem, setStem] = useState("");
  const [opt0, setOpt0] = useState("");
  const [opt1, setOpt1] = useState("");
  const [opt2, setOpt2] = useState("");
  const [opt3, setOpt3] = useState("");
  const [correctIdx, setCorrectIdx] = useState(0);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);

  // Bulk Import Modal State
  const [bulkOpen, setBulkOpen] = useState(false);
  const [bulkJson, setBulkJson] = useState(
    JSON.stringify(
      [
        {
          topic_id: 5,
          difficulty: "MEDIUM",
          question: {
            stem: "Which key exchange mechanism establishes forward secrecy using ephemeral elliptic-curve pairs?",
            options: ["ECDHE", "Static RSA", "ECB padding", "MD5 digest"],
            correct_option_index: 0,
          },
        },
      ],
      null,
      2
    )
  );

  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function loadBank(forceSwitch = false) {
    setLoading(true);
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(
        ["ADMIN", "SETTER", "AUDITOR"],
        "admin@ghostpaper.org",
        forceSwitch
      );
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        setLoading(false);
        return;
      }
      setRoleMismatch(null);

      const params = new URLSearchParams({ limit: "15", offset: String(page * 15) });
      if (topicFilter) params.set("topic_id", topicFilter);
      if (diffFilter) params.set("difficulty", diffFilter);
      if (search.trim()) params.set("q", search.trim());

      const [tp, qb] = await Promise.all([
        apiRequest<TopicItem[]>("/topics"),
        apiRequest<{ total: number; items: QuestionRow[] }>(`/questions?${params.toString()}`),
      ]);
      setTopics(tp);
      setItems(qb.items);
      setTotal(qb.total);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load Question Bank.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadBank();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [topicFilter, diffFilter, page]);

  function openNewQuestion() {
    setEditId(null);
    setTopicId(5);
    setDifficulty("MEDIUM");
    setStem("Which cryptographic construction guarantees both confidentiality and integrity simultaneously?");
    setOpt0("AES-256-GCM authenticated encryption");
    setOpt1("Raw ECB cipher block mode");
    setOpt2("Base64 URL encoding");
    setOpt3("SHA-1 unkeyed digest");
    setCorrectIdx(0);
    setAnalysis(null);
    setEditorOpen(true);
  }

  function openEditQuestion(row: QuestionRow) {
    setEditId(row.id);
    setTopicId(row.topic_id);
    setDifficulty(row.difficulty);
    setStem(row.decrypted_question.stem);
    setOpt0(row.decrypted_question.options[0] || "");
    setOpt1(row.decrypted_question.options[1] || "");
    setOpt2(row.decrypted_question.options[2] || "");
    setOpt3(row.decrypted_question.options[3] || "");
    setCorrectIdx(row.decrypted_question.correct_option_index || 0);
    setAnalysis(null);
    setEditorOpen(true);
  }

  async function runOcr(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiRequest<{
        structured_draft: { stem: string; options: string[]; correct_option_index: number };
      }>("/questions/ocr", { method: "POST", body: fd });
      setStem(res.structured_draft.stem);
      setOpt0(res.structured_draft.options[0] || "Option A");
      setOpt1(res.structured_draft.options[1] || "Option B");
      setOpt2(res.structured_draft.options[2] || "Option C");
      setOpt3(res.structured_draft.options[3] || "Option D");
      setCorrectIdx(res.structured_draft.correct_option_index || 0);
      pushToast("Extracted question from file via Gemini Vision OCR.", "success");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "OCR extraction failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function analyzeWithAI() {
    setBusy(true);
    try {
      const res = await apiRequest<AnalysisResult>("/questions/analyze", {
        method: "POST",
        body: JSON.stringify({
          topic_id: topicId,
          question: { stem, options: [opt0, opt1, opt2, opt3], correct_option_index: correctIdx },
        }),
      });
      setAnalysis(res);
      if (res.estimated_difficulty === "EASY" || res.estimated_difficulty === "MEDIUM" || res.estimated_difficulty === "HARD") {
        setDifficulty(res.estimated_difficulty);
      }
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "AI analysis failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function rephraseWithAI() {
    setBusy(true);
    try {
      const res = await apiRequest<{ stem: string; options: string[]; correct_option_index: number }>(
        "/questions/rephrase",
        {
          method: "POST",
          body: JSON.stringify({
            topic_id: topicId,
            question: { stem, options: [opt0, opt1, opt2, opt3], correct_option_index: correctIdx },
          }),
        }
      );
      setStem(res.stem);
      setOpt0(res.options[0]);
      setOpt1(res.options[1]);
      setOpt2(res.options[2]);
      setOpt3(res.options[3]);
      setCorrectIdx(res.correct_option_index);
      setAnalysis(null);
      pushToast("Rephrased item using Gemini AI.", "info");
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "AI rephrase failed", "error");
    } finally {
      setBusy(false);
    }
  }

  async function saveQuestion(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const payload = { stem, options: [opt0, opt1, opt2, opt3], correct_option_index: correctIdx };
      if (editId) {
        await apiRequest(`/questions/${editId}`, {
          method: "PATCH",
          body: JSON.stringify({ topic_id: topicId, difficulty, question: payload }),
        });
        pushToast("Question updated & re-encrypted (AES-256-GCM).", "success");
      } else {
        await apiRequest("/questions", {
          method: "POST",
          body: JSON.stringify({ topic_id: topicId, difficulty, question: payload }),
        });
        pushToast("Question encrypted & added to question bank.", "success");
      }
      setEditorOpen(false);
      await loadBank();
    } catch (e2) {
      pushToast(e2 instanceof Error ? e2.message : "Failed to save question", "error");
    } finally {
      setBusy(false);
    }
  }

  async function confirmArchive() {
    if (!archiveTarget) return;
    setBusy(true);
    try {
      await apiRequest(`/questions/${archiveTarget.id}`, { method: "DELETE" });
      pushToast("Question archived cleanly.", "success");
      setArchiveTarget(null);
      await loadBank();
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Failed to archive question", "error");
    } finally {
      setBusy(false);
    }
  }

  async function submitBulkImport() {
    setBusy(true);
    try {
      const parsed = JSON.parse(bulkJson);
      const res = await apiRequest<{ created: number; skipped_duplicates: number }>("/questions/bulk", {
        method: "POST",
        body: JSON.stringify(parsed),
      });
      pushToast(`Bulk import complete: ${res.created} added, ${res.skipped_duplicates} skipped.`, "success");
      setBulkOpen(false);
      await loadBank();
    } catch (e) {
      pushToast(e instanceof Error ? e.message : "Bulk import JSON failed", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Encrypted Question Bank"
      subtitle="3,000-item target · 10 topics · 40 setters × 75 items · AES-256-GCM encrypted at rest"
      actions={
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" className="text-xs" onClick={() => setBulkOpen(true)}>
            <FileUp className="h-3.5 w-3.5" /> Bulk Import
          </Button>
          <Button className="text-xs" onClick={openNewQuestion}>
            <Plus className="h-3.5 w-3.5" /> Add Question
          </Button>
        </div>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Question Bank requires Admin or Setter access.</span>
            <Button onClick={() => loadBank(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Admin
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      <Card className="space-y-4">
        <div className="grid gap-3 md:grid-cols-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setPage(0);
              loadBank();
            }}
            className="flex gap-2 md:col-span-2"
          >
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search question text or ID..."
            />
            <Button type="submit" variant="secondary">
              <Search className="h-4 w-4" />
            </Button>
          </form>

          <Select
            value={topicFilter}
            onChange={(e) => {
              setPage(0);
              setTopicFilter(e.target.value);
            }}
          >
            <option value="">All Topics (10)</option>
            {topics.map((t) => (
              <option key={t.id} value={t.id}>
                {t.code} — {t.name}
              </option>
            ))}
          </Select>

          <Select
            value={diffFilter}
            onChange={(e) => {
              setPage(0);
              setDiffFilter(e.target.value);
            }}
          >
            <option value="">All Difficulties</option>
            <option value="EASY">EASY</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="HARD">HARD</option>
          </Select>
        </div>

        {loading ? (
          <SkeletonCard lines={6} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No Questions Match Filters"
            description="Adjust topic/difficulty filters or add new AES-256-GCM encrypted items."
            action={<Button onClick={openNewQuestion}>Add Question</Button>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Question Text</th>
                  <th className="py-2 pr-3">Topic</th>
                  <th className="py-2 pr-3">Difficulty</th>
                  <th className="py-2 pr-3">Setter</th>
                  <th className="py-2 pr-3">Marks</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {items.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-900/50">
                    <td className="py-2.5 pr-3 font-mono text-cyan-300">{row.id.slice(0, 8)}</td>
                    <td className="max-w-xs py-2.5 pr-3 text-slate-200">{row.decrypted_question.stem}</td>
                    <td className="py-2.5 pr-3">
                      <Badge tone="info">{row.topic_code}</Badge>
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge
                        tone={
                          row.difficulty === "HARD"
                            ? "violet"
                            : row.difficulty === "EASY"
                            ? "success"
                            : "neutral"
                        }
                      >
                        {row.difficulty}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-slate-400">{row.setter_email.split("@")[0]}</td>
                    <td className="py-2.5 pr-3 font-mono">{row.marks}</td>
                    <td className="py-2.5 pr-3">
                      <Badge tone="success">{row.status}</Badge>
                    </td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex gap-1">
                        <button
                          type="button"
                          onClick={() => setViewItem(row)}
                          className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-cyan-300"
                          title="View Details"
                        >
                          <Eye className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => openEditQuestion(row)}
                          className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                          title="Edit"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setArchiveTarget(row)}
                          className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-rose-400"
                          title="Archive"
                        >
                          <Archive className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
          <span>
            Showing {items.length} of {total} encrypted items
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              className="px-3 py-1 text-xs"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              Previous
            </Button>
            <Button
              variant="outline"
              className="px-3 py-1 text-xs"
              disabled={(page + 1) * 15 >= total}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>

      {/* View Question Details Modal */}
      <Modal open={Boolean(viewItem)} title="Encrypted Question Record" onClose={() => setViewItem(null)}>
        {viewItem && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap gap-2">
              <Badge tone="info">{viewItem.topic_code} · {viewItem.topic_name}</Badge>
              <Badge tone="violet">{viewItem.difficulty}</Badge>
              <Badge tone="success">AI Quality: {viewItem.ai_quality_score ?? "—"}</Badge>
            </div>
            <p className="font-semibold text-white">{viewItem.decrypted_question.stem}</p>
            <div className="grid gap-2 sm:grid-cols-2">
              {viewItem.decrypted_question.options.map((o, idx) => (
                <div
                  key={idx}
                  className={`rounded-lg border p-2.5 text-xs ${
                    idx === viewItem.decrypted_question.correct_option_index
                      ? "border-emerald-600 bg-emerald-950/60 text-emerald-200"
                      : "border-slate-800 bg-[#060B16] text-slate-300"
                  }`}
                >
                  {String.fromCharCode(65 + idx)}. {o}
                </div>
              ))}
            </div>
            <p className="break-all font-mono text-[11px] text-slate-400">
              SHA-256 Digest: {viewItem.content_hash}
            </p>
          </div>
        )}
      </Modal>

      {/* Add / Edit Question Modal */}
      <Modal
        open={editorOpen}
        title={editId ? "Edit & Re-Encrypt Question" : "Author New Encrypted Question"}
        onClose={() => setEditorOpen(false)}
      >
        <form onSubmit={saveQuestion} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-cyan-300 hover:border-cyan-400">
              <Upload className="h-3.5 w-3.5" /> Extract via Gemini Vision OCR
              <input type="file" accept="image/*,.pdf" className="hidden" onChange={(e) => runOcr(e.target.files?.[0])} />
            </label>
            <div className="flex gap-2">
              <Button type="button" variant="violet" className="px-3 py-1 text-xs" onClick={analyzeWithAI} disabled={busy}>
                <Sparkles className="h-3.5 w-3.5" /> AI Analyze
              </Button>
              <Button type="button" variant="outline" className="px-3 py-1 text-xs" onClick={rephraseWithAI} disabled={busy}>
                <RefreshCcw className="h-3.5 w-3.5" /> AI Rephrase
              </Button>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="text-xs text-slate-400">Topic</label>
              <Select value={topicId} onChange={(e) => setTopicId(Number(e.target.value))} className="mt-1">
                {topics.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.code} — {t.name}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <label className="text-xs text-slate-400">Difficulty</label>
              <Select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value as "EASY" | "MEDIUM" | "HARD")}
                className="mt-1"
              >
                <option value="EASY">EASY</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="HARD">HARD</option>
              </Select>
            </div>
          </div>

          <div>
            <label className="text-xs text-slate-400">Question Stem</label>
            <Textarea rows={3} className="mt-1" value={stem} onChange={(e) => setStem(e.target.value)} required />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {[
              { val: opt0, set: setOpt0, label: "Option A" },
              { val: opt1, set: setOpt1, label: "Option B" },
              { val: opt2, set: setOpt2, label: "Option C" },
              { val: opt3, set: setOpt3, label: "Option D" },
            ].map((o, idx) => (
              <div key={o.label}>
                <label className="flex items-center justify-between text-xs text-slate-400">
                  <span>{o.label}</span>
                  <input type="radio" name="correctEdit" checked={correctIdx === idx} onChange={() => setCorrectIdx(idx)} />
                </label>
                <Input className="mt-1" value={o.val} onChange={(e) => o.set(e.target.value)} required />
              </div>
            ))}
          </div>

          {analysis && (
            <div className="rounded-lg border border-slate-700 bg-[#060B16] p-3 text-xs space-y-1">
              <div className="flex flex-wrap gap-2">
                <Badge tone={analysis.is_duplicate ? "danger" : "success"}>
                  {analysis.is_duplicate ? "Duplicate Risk" : "Unique"} ({analysis.max_similarity})
                </Badge>
                <Badge tone="info">Quality: {analysis.ai_quality_score}/100</Badge>
                <Badge tone="violet">Topic Alignment: {analysis.topic_alignment_score}%</Badge>
              </div>
              <p className="text-slate-300">{analysis.ai_feedback}</p>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setEditorOpen(false)}>Cancel</Button>
            <Button type="submit" variant="success" disabled={busy}>
              {busy ? "Encrypting..." : editId ? "Update Question" : "Encrypt & Save"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Bulk Import Modal */}
      <Modal open={bulkOpen} title="Bulk JSON Question Import" onClose={() => setBulkOpen(false)}>
        <div className="space-y-3">
          <p className="text-xs text-slate-400">
            Paste a JSON array (max 25 items per batch). Duplicates are automatically skipped.
          </p>
          <Textarea rows={10} className="font-mono text-xs" value={bulkJson} onChange={(e) => setBulkJson(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setBulkOpen(false)}>Cancel</Button>
            <Button variant="success" onClick={submitBulkImport} disabled={busy}>Import Batch</Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(archiveTarget)}
        title="Archive Question"
        message="Archived questions are removed from active bank selection while preserving historical paper audit trails. Continue?"
        confirmLabel="Archive"
        onConfirm={confirmArchive}
        onCancel={() => setArchiveTarget(null)}
      />
    </AppShell>
  );
}
