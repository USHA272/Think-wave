"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, ArrowRight, UserCheck, Database, Cpu } from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { AppShell } from "@/components/AppShell";
import { DifficultyDonutChart, HorizontalBarList } from "@/components/Charts";
import { Badge, Button, Card, MetricCard, SkeletonCard, StatusBanner } from "@/components/ui";

interface ConstraintsSummary {
  total_centres: number;
  online_centres: number;
  offline_centres: number;
  offline_percentage: number;
  total_questions: number;
  target_questions: number;
  active_setters: number;
  active_topics: number;
  active_trustees: number;
  required_approvals: number;
}

interface AnalyticsSummary {
  topic_distribution: Array<{ topic_id: number; code: string; name: string; count: number; target: number }>;
  difficulty_distribution: { EASY: number; MEDIUM: number; HARD: number };
  centre_connectivity: { total: number; online: number; offline: number; pre_synced: number };
  paper_stats: { total_exams: number; total_papers: number; sealed: number; unlocked: number; revoked: number };
  investigation_stats: { total_traces: number; attributed_count: number; avg_confidence: number };
}

interface AuditEvent {
  id: string;
  actor: string;
  event_type: string;
  action: string;
  resource_id: string;
  timestamp: string;
  verification_status: string;
}

interface AnomalyData {
  overall_risk_level: string;
  alerts: string[];
}

export default function AdminDashboardPage() {
  const [loading, setLoading] = useState(true);
  const [constraints, setConstraints] = useState<ConstraintsSummary | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsSummary | null>(null);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [anomaly, setAnomaly] = useState<AnomalyData | null>(null);
  const [supaStatus, setSupaStatus] = useState<{ db_latency_ms: number; storage_bucket_ready: boolean } | null>(null);
  const [aiStatus, setAiStatus] = useState<{ configured?: boolean; model?: string } | null>(null);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [err, setErr] = useState("");

  async function loadDashboard(forceSwitch = false) {
    setLoading(true);
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(["ADMIN"], "admin@ghostpaper.org", forceSwitch);
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        setLoading(false);
        return;
      }
      setRoleMismatch(null);

      const [c, anl, aud, anom, supa, ai] = await Promise.all([
        apiRequest<ConstraintsSummary>("/health/constraints"),
        apiRequest<AnalyticsSummary>("/analytics/summary"),
        apiRequest<AuditEvent[]>("/audit-logs?limit=8"),
        apiRequest<AnomalyData>("/forensics/anomaly-report"),
        apiRequest<{ db_latency_ms: number; storage_bucket_ready: boolean }>("/health/supabase"),
        apiRequest<{ configured?: boolean; model?: string }>("/health/ai"),
      ]);
      setConstraints(c);
      setAnalytics(anl);
      setAudit(aud);
      setAnomaly(anom);
      setSupaStatus(supa);
      setAiStatus(ai);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load Admin Overview.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadDashboard();
  }, []);

  return (
    <AppShell
      title="Administration Overview"
      subtitle="Enterprise Security Command Centre · Live Telemetry Across 500 Centres & Question Bank"
      actions={
        <div className="flex gap-2">
          <Button variant="outline" className="text-xs" onClick={() => loadDashboard()}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
          <Link href="/paper-generator">
            <Button className="text-xs">
              Generate Paper <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </Link>
        </div>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>
              Signed in as <strong>{roleMismatch}</strong>. Command Overview requires <strong>ADMIN</strong>.
            </span>
            <Button onClick={() => loadDashboard(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Admin
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
      ) : (
        constraints &&
        analytics && (
          <>
            {/* 7 Key Metrics */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="Total Questions"
                value={constraints.total_questions}
                sub={`Target: ${constraints.target_questions} across ${constraints.active_topics} topics`}
                accent="text-cyan-300"
              />
              <MetricCard
                label="Total Examination Centres"
                value={constraints.total_centres}
                sub={`${constraints.online_centres} Online · ${constraints.offline_centres} Offline (${constraints.offline_percentage}%)`}
              />
              <MetricCard
                label="Registered Setters"
                value={constraints.active_setters}
                sub="Quota: 75 items / setter"
              />
              <MetricCard
                label="Examinations & Papers"
                value={`${analytics.paper_stats.total_exams} / ${analytics.paper_stats.total_papers}`}
                sub={`${analytics.paper_stats.unlocked} Unlocked · ${analytics.paper_stats.sealed} Sealed`}
                accent="text-emerald-300"
              />
              <MetricCard
                label="Pending Approvals"
                value={analytics.paper_stats.sealed}
                sub={`Requires ${constraints.required_approvals} of ${constraints.active_trustees} Trustees`}
                accent="text-amber-300"
              />
              <MetricCard
                label="Security Alerts"
                value={anomaly?.alerts.length ?? 0}
                sub={`Risk Level: ${anomaly?.overall_risk_level || "LOW"}`}
                accent={anomaly?.overall_risk_level === "LOW" ? "text-emerald-400" : "text-amber-300"}
              />
              <MetricCard
                label="Supabase DB & Storage"
                value={supaStatus ? `${supaStatus.db_latency_ms} ms` : "Ready"}
                sub={supaStatus?.storage_bucket_ready ? "Bucket ghost-paper-bundles Ready" : "Postgres Connected"}
                accent="text-blue-300"
              />
              <MetricCard
                label="Gemini AI Engine"
                value={aiStatus?.configured ? "Active" : "Fallback"}
                sub={aiStatus?.model || "gemini-3.5-flash-lite"}
                accent="text-indigo-300"
              />
            </div>

            {/* Visualizations */}
            <div className="grid gap-6 lg:grid-cols-12">
              <Card className="space-y-4 lg:col-span-7">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-bold text-white">Question Distribution by Topic (10 Topics)</h2>
                  <Badge tone="info">Target 300 / Topic</Badge>
                </div>
                <HorizontalBarList
                  items={analytics.topic_distribution.map((t) => ({
                    label: `${t.code} · ${t.name}`,
                    value: t.count,
                    max: t.target,
                    colorClass: "bg-blue-500",
                  }))}
                />
              </Card>

              <div className="flex flex-col gap-6 lg:col-span-5">
                <Card className="space-y-4">
                  <h2 className="text-base font-bold text-white">Bank Difficulty Distribution</h2>
                  <DifficultyDonutChart
                    easy={analytics.difficulty_distribution.EASY}
                    medium={analytics.difficulty_distribution.MEDIUM}
                    hard={analytics.difficulty_distribution.HARD}
                  />
                </Card>

                <Card className="space-y-3">
                  <h2 className="text-base font-bold text-white">Centre Connectivity &amp; Pre-Sync</h2>
                  <HorizontalBarList
                    items={[
                      {
                        label: "Online Centres (80%)",
                        value: analytics.centre_connectivity.online,
                        max: analytics.centre_connectivity.total || 500,
                        colorClass: "bg-emerald-500",
                      },
                      {
                        label: "Offline Centres (20%)",
                        value: analytics.centre_connectivity.offline,
                        max: analytics.centre_connectivity.total || 500,
                        colorClass: "bg-amber-500",
                      },
                      {
                        label: "Pre-Synced Bundles",
                        value: analytics.centre_connectivity.pre_synced,
                        max: analytics.centre_connectivity.total || 500,
                        colorClass: "bg-cyan-400",
                      },
                    ]}
                  />
                </Card>
              </div>
            </div>

            {/* Recent System Activity Table */}
            <Card className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-cyan-400" />
                  <h2 className="text-base font-bold text-white">Recent System &amp; Governance Activity</h2>
                </div>
                <Link href="/audit-logs" className="text-xs font-medium text-cyan-400 hover:underline">
                  View Full Audit Trail &rarr;
                </Link>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-2 pr-4 font-medium">Event Type</th>
                      <th className="py-2 pr-4 font-medium">Actor</th>
                      <th className="py-2 pr-4 font-medium">Action</th>
                      <th className="py-2 pr-4 font-medium">Status</th>
                      <th className="py-2 font-medium">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {audit.map((ev) => (
                      <tr key={ev.id} className="hover:bg-slate-900/50">
                        <td className="py-2.5 pr-4 font-mono text-cyan-300">{ev.event_type}</td>
                        <td className="py-2.5 pr-4 text-slate-300">{ev.actor}</td>
                        <td className="py-2.5 pr-4 text-slate-200">{ev.action}</td>
                        <td className="py-2.5 pr-4">
                          <Badge tone={ev.verification_status === "VERIFIED" ? "success" : "info"}>
                            {ev.verification_status}
                          </Badge>
                        </td>
                        <td className="py-2.5 font-mono text-slate-400">
                          {new Date(ev.timestamp).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        )
      )}
    </AppShell>
  );
}
