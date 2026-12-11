"use client";

import React, { useEffect, useState } from "react";
import { ScrollText, Search, Eye, UserCheck } from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, Modal, Select, SkeletonCard, StatusBanner } from "@/components/ui";

interface AuditLogRow {
  id: string;
  user_id: string;
  actor: string;
  event_type: string;
  action: string;
  resource_id: string;
  digest: string | null;
  tx_hash: string | null;
  timestamp: string;
  verification_status: string;
}

export default function AuditLogsPage() {
  const [loading, setLoading] = useState(true);
  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [eventType, setEventType] = useState("ALL");
  const [search, setSearch] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [selected, setSelected] = useState<AuditLogRow | null>(null);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [err, setErr] = useState("");

  async function loadLogs(forceSwitch = false) {
    setLoading(true);
    setErr("");
    try {
      const { mismatchRole } = await ensurePortalRole(["ADMIN", "AUDITOR", "TRUSTEE"], "admin@ghostpaper.org", forceSwitch);
      if (mismatchRole) {
        setRoleMismatch(mismatchRole);
        setLoading(false);
        return;
      }
      setRoleMismatch(null);

      const params = new URLSearchParams({ limit: "100" });
      if (eventType !== "ALL") params.set("event_type", eventType);
      if (search.trim()) params.set("q", search.trim());

      const rows = await apiRequest<AuditLogRow[]>(`/audit-logs?${params.toString()}`);
      setLogs(rows);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadLogs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [eventType]);

  const visibleLogs = dateFilter
    ? logs.filter((l) => l.timestamp.startsWith(dateFilter))
    : logs;

  return (
    <AppShell
      title="Cryptographic Audit Logs"
      subtitle="Chronological immutable governance timeline across Merkle anchors, trustee votes, papers & forensics"
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. Audit logs require Admin, Trustee, or Auditor.</span>
            <Button onClick={() => loadLogs(true)} className="px-3 py-1 text-xs">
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
              loadLogs();
            }}
            className="flex gap-2 md:col-span-2"
          >
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search actor, resource ID, or action..." />
            <Button type="submit" variant="secondary">
              <Search className="h-4 w-4" />
            </Button>
          </form>

          <Select value={eventType} onChange={(e) => setEventType(e.target.value)}>
            <option value="ALL">All Event Types</option>
            <option value="PAPER_GENERATED">PAPER_GENERATED</option>
            <option value="PAPER_COMMITMENT">PAPER_COMMITMENT</option>
            <option value="CENTRE_MANIFESTS_MERKLE">CENTRE_MANIFESTS_MERKLE</option>
            <option value="TRUSTEE_APPROVAL">TRUSTEE_APPROVAL</option>
            <option value="UNLOCK_EVENT">UNLOCK_EVENT</option>
            <option value="FORENSIC_TRACE">FORENSIC_TRACE</option>
          </Select>

          <Input type="date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} aria-label="Filter by date" />
        </div>

        {loading ? (
          <SkeletonCard lines={6} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Timestamp</th>
                  <th className="py-2 pr-3">Event Type</th>
                  <th className="py-2 pr-3">Actor / User ID</th>
                  <th className="py-2 pr-3">Action Performed</th>
                  <th className="py-2 pr-3">Resource ID</th>
                  <th className="py-2 pr-3">Verification</th>
                  <th className="py-2 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {visibleLogs.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-900/50">
                    <td className="py-2.5 pr-3 font-mono text-slate-400">
                      {new Date(row.timestamp).toLocaleString()}
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge tone="info">{row.event_type}</Badge>
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-slate-300">{row.actor}</td>
                    <td className="py-2.5 pr-3 text-slate-200">{row.action}</td>
                    <td className="py-2.5 pr-3 font-mono text-cyan-300">{String(row.resource_id).slice(0, 12)}</td>
                    <td className="py-2.5 pr-3">
                      <Badge tone={row.verification_status === "VERIFIED" ? "success" : "neutral"}>
                        {row.verification_status}
                      </Badge>
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => setSelected(row)}
                        className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-cyan-300"
                      >
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={Boolean(selected)} title="Audit Event Verification Record" onClose={() => setSelected(null)}>
        {selected && (
          <div className="space-y-3 text-xs">
            <div className="flex items-center gap-2">
              <ScrollText className="h-4 w-4 text-cyan-400" />
              <Badge tone="info">{selected.event_type}</Badge>
              <Badge tone="success">{selected.verification_status}</Badge>
            </div>
            <p className="text-sm font-semibold text-white">{selected.action}</p>
            <div className="space-y-1.5 rounded-lg border border-slate-800 bg-[#060B16] p-3 font-mono">
              <p><span className="text-slate-400">Actor:</span> {selected.actor}</p>
              <p><span className="text-slate-400">User ID:</span> {selected.user_id}</p>
              <p><span className="text-slate-400">Resource ID:</span> {selected.resource_id}</p>
              <p className="break-all"><span className="text-slate-400">Digest:</span> {selected.digest || "—"}</p>
              <p className="break-all"><span className="text-slate-400">Tx Hash:</span> {selected.tx_hash || "—"}</p>
              <p><span className="text-slate-400">Timestamp:</span> {new Date(selected.timestamp).toISOString()}</p>
            </div>
          </div>
        )}
      </Modal>
    </AppShell>
  );
}
