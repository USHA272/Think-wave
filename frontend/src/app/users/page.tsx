"use client";

import React, { useEffect, useState } from "react";
import { Users, Search, UserCheck } from "lucide-react";
import { apiRequest, ensurePortalRole } from "@/lib/api";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, MetricCard, SkeletonCard, StatusBanner } from "@/components/ui";

interface UserRow {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export default function UsersPage() {
  const [loading, setLoading] = useState(true);
  const [users, setUsers] = useState<UserRow[]>([]);
  const [total, setTotal] = useState(0);
  const [roleCounts, setRoleCounts] = useState<Record<string, number>>({});
  const [roleFilter, setRoleFilter] = useState("ALL");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [roleMismatch, setRoleMismatch] = useState<string | null>(null);
  const [err, setErr] = useState("");

  async function loadUsers(forceSwitch = false) {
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

      const params = new URLSearchParams({
        limit: "25",
        offset: String(page * 25),
      });
      if (roleFilter !== "ALL") params.set("role", roleFilter);
      if (search.trim()) params.set("q", search.trim());

      const res = await apiRequest<{
        total: number;
        role_counts: Record<string, number>;
        items: UserRow[];
      }>(`/users?${params.toString()}`);
      setUsers(res.items);
      setTotal(res.total);
      setRoleCounts(res.role_counts || {});
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load user directory.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadUsers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roleFilter, page]);

  return (
    <AppShell
      title="User Management & RBAC Directory"
      subtitle="Manage Examination Controllers, 40 Question Setters, 5 Release Trustees, 500 Superintendents, and Auditors"
    >
      {roleMismatch && (
        <StatusBanner tone="info">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span>Signed in as <strong>{roleMismatch}</strong>. User directory requires <strong>ADMIN</strong>.</span>
            <Button onClick={() => loadUsers(true)} className="px-3 py-1 text-xs">
              <UserCheck className="h-3.5 w-3.5" /> Switch to Admin
            </Button>
          </div>
        </StatusBanner>
      )}

      {err && <StatusBanner tone="error">{err}</StatusBanner>}

      <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-5">
        {["ADMIN", "SETTER", "TRUSTEE", "SUPERINTENDENT", "AUDITOR"].map((r) => (
          <MetricCard key={r} label={r} value={roleCounts[r] ?? 0} sub="Active RBAC Role" />
        ))}
      </div>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {["ALL", "ADMIN", "SETTER", "TRUSTEE", "SUPERINTENDENT", "AUDITOR"].map((r) => (
              <Button
                key={r}
                variant={roleFilter === r ? "primary" : "outline"}
                className="px-3 py-1 text-xs"
                onClick={() => {
                  setPage(0);
                  setRoleFilter(r);
                }}
              >
                {r}
              </Button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setPage(0);
              loadUsers();
            }}
            className="flex gap-2"
          >
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name or email..."
              className="w-56"
            />
            <Button type="submit" variant="secondary" className="text-xs">
              <Search className="h-3.5 w-3.5" /> Search
            </Button>
          </form>
        </div>

        {loading ? (
          <SkeletonCard lines={6} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Email</th>
                  <th className="py-2 pr-4">Role</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Provisioned</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-900/50">
                    <td className="py-2.5 pr-4 font-semibold text-white">
                      <span className="inline-flex items-center gap-2">
                        <Users className="h-3.5 w-3.5 text-cyan-400" /> {u.full_name}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-slate-300">{u.email}</td>
                    <td className="py-2.5 pr-4">
                      <Badge tone="info">{u.role}</Badge>
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? "ACTIVE" : "DISABLED"}</Badge>
                    </td>
                    <td className="py-2.5 font-mono text-slate-400">
                      {new Date(u.created_at).toLocaleDateString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
          <span>
            Showing {users.length} of {total} matching users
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
              disabled={(page + 1) * 25 >= total}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>
    </AppShell>
  );
}
