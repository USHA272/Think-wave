"use client";

import React, { useEffect, useState } from "react";
import { RefreshCw, UserCheck } from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { AppShell } from "@/components/AppShell";
import { DifficultyDonutChart, HorizontalBarList } from "@/components/Charts";
import { Button, Card, MetricCard, SkeletonCard, StatusBanner } from "@/components/ui";

interface AnalyticsData {
  topic_distribution: Array<{ topic_id: number; code: string; name: string; count: number; target: number }>;
  difficulty_distribution: { EASY: number; MEDIUM: number; HARD: number };
  setter_contributions: Array<{ email: string; full_name: string; question_count: number; quota: number }>;
  centre_connectivity: { total: number; online: number; offline: number; pre_synced: number };
  paper_stats: { total_exams: number; total_papers: number; sealed: number; unlocked: number; revoked: number };
  investigation_stats: { total_traces: number; attributed_count: number; avg_confidence: number };
}

export default function AnalyticsPage() {
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [err, setErr] = useState("");

  async function loadAnalytics(forceSwitch = false) {
    setLoading(true);
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(["ADMIN", "AUDITOR"], "admin@ghostpaper.org", forceSwitch);
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        setLoading(false);
        return;
      }
      setRoleMismatch(null);
      const res = await apiRequest<AnalyticsData>("/analytics/summary");
      setData(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load Analytics.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAnalytics();
  }, []);

  return (
    <AppShell
      title="Analytics & Operational Reports"
      subtitle="Real-time metrics across Question Bank, Setter Quotas, 500 Centres, Papers & Forensics"
      actions={
        <Button variant="outline" className="text-xs" onClick={() => loadAnalytics()}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </Button>
      }
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Analytics require Admin or Auditor access.</span>
            <Button onClick={() => loadAnalytics(true)} className="px-3 py-1 text-xs">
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
        data && (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="Total Examinations"
                value={data.paper_stats.total_exams}
                sub={`${data.paper_stats.total_papers} Generated Paper Versions`}
              />
              <MetricCard
                label="Papers Unlocked vs Sealed"
                value={`${data.paper_stats.unlocked} / ${data.paper_stats.sealed}`}
                sub={`${data.paper_stats.revoked} Revoked`}
                accent="text-emerald-400"
              />
              <MetricCard
                label="Forensic Investigations"
                value={data.investigation_stats.total_traces}
                sub={`${data.investigation_stats.attributed_count} Attributed`}
                accent="text-cyan-300"
              />
              <MetricCard
                label="Avg Attribution Confidence"
                value={`${data.investigation_stats.avg_confidence}%`}
                sub="Across forensic traces"
                accent="text-indigo-300"
              />
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card className="space-y-4">
                <h2 className="text-base font-bold text-white">Topic Coverage vs 300-Item Target</h2>
                <HorizontalBarList
                  items={data.topic_distribution.map((t) => ({
                    label: `${t.code} · ${t.name}`,
                    value: t.count,
                    max: t.target,
                    colorClass: "bg-blue-500",
                  }))}
                />
              </Card>

              <Card className="space-y-4">
                <h2 className="text-base font-bold text-white">Setter Contributions (Top 12 · Quota 75)</h2>
                <HorizontalBarList
                  items={data.setter_contributions.map((s) => ({
                    label: `${s.full_name} (${s.email.split("@")[0]})`,
                    value: s.question_count,
                    max: s.quota,
                    colorClass: "bg-indigo-500",
                  }))}
                  valueSuffix=" / 75"
                />
              </Card>
            </div>

            <div className="grid gap-6 lg:grid-cols-2">
              <Card className="space-y-4">
                <h2 className="text-base font-bold text-white">Difficulty Balance Across Question Bank</h2>
                <DifficultyDonutChart
                  easy={data.difficulty_distribution.EASY}
                  medium={data.difficulty_distribution.MEDIUM}
                  hard={data.difficulty_distribution.HARD}
                />
              </Card>

              <Card className="space-y-4">
                <h2 className="text-base font-bold text-white">Examination Centre Network Distribution</h2>
                <HorizontalBarList
                  items={[
                    { label: "Online Centres", value: data.centre_connectivity.online, max: data.centre_connectivity.total || 500, colorClass: "bg-emerald-500" },
                    { label: "Offline Centres (20%)", value: data.centre_connectivity.offline, max: data.centre_connectivity.total || 500, colorClass: "bg-amber-500" },
                    { label: "Bundles Pre-Synced", value: data.centre_connectivity.pre_synced, max: data.centre_connectivity.total || 500, colorClass: "bg-cyan-400" },
                  ]}
                />
              </Card>
            </div>
          </>
        )
      )}
    </AppShell>
  );
}
