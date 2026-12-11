"use client";

import React, { useEffect, useState } from "react";
import { Save, Shield, Bell, User } from "lucide-react";
import {
  apiRequest,
  isDemoAutoSwitchEnabled,
  loadSession,
  saveSession,
  setDemoAutoSwitchEnabled,
} from "@/lib/api";
import { useToast } from "@/components/ToastProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, StatusBanner } from "@/components/ui";

export default function SettingsPage() {
  const { pushToast } = useToast();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("");
  const [whatsapp, setWhatsapp] = useState("");
  const [autoSwitch, setAutoSwitch] = useState(true);
  const [emailAlerts, setEmailAlerts] = useState(true);
  const [waAlerts, setWaAlerts] = useState(true);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const sess = loadSession();
    setAutoSwitch(isDemoAutoSwitchEnabled());
    if (sess) {
      setFullName(sess.full_name);
      setEmail(sess.email);
      setRole(sess.role);
    }
  }, []);

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await apiRequest<{ full_name: string; email: string; role: string }>("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName, phone_whatsapp: whatsapp }),
      });
      const sess = loadSession();
      if (sess) {
        saveSession({ ...sess, full_name: updated.full_name });
      }
      pushToast("Profile preferences saved to Supabase.", "success");
    } catch (err) {
      pushToast(err instanceof Error ? err.message : "Failed to save profile (sign in first).", "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell title="Settings & System Configuration" subtitle="Profile, RBAC session mode, notification channels & protocol limits">
      {!email && (
        <StatusBanner tone="info">Sign in first to edit and persist your user profile settings.</StatusBanner>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="space-y-4">
          <div className="flex items-center gap-2 text-base font-bold text-white">
            <User className="h-4 w-4 text-cyan-400" /> User Profile
          </div>
          <form onSubmit={saveProfile} className="space-y-3">
            <div>
              <label className="text-xs text-slate-400">Display Name</label>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} className="mt-1" required />
            </div>
            <div>
              <label className="text-xs text-slate-400">Account Email (Read-only)</label>
              <Input value={email || "Not signed in"} readOnly className="mt-1 opacity-75" />
            </div>
            <div>
              <label className="text-xs text-slate-400">WhatsApp Alert Number (Optional)</label>
              <Input value={whatsapp} onChange={(e) => setWhatsapp(e.target.value)} placeholder="+91-XXXXXXXXXX" className="mt-1" />
            </div>
            <div className="flex items-center justify-between pt-2">
              <Badge tone="info">Role: {role || "GUEST"}</Badge>
              <Button type="submit" disabled={busy || !email}>
                <Save className="h-4 w-4" /> {busy ? "Saving..." : "Save Profile"}
              </Button>
            </div>
          </form>
        </Card>

        <div className="space-y-4">
          <Card className="space-y-3">
            <div className="flex items-center gap-2 text-base font-bold text-white">
              <Shield className="h-4 w-4 text-cyan-400" /> Security &amp; Access Preferences
            </div>
            <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-[#060B16] p-3 text-xs">
              <span>
                <strong className="block text-white">Auto-Role Demo Switching</strong>
                <span className="text-slate-400">Automatically switch seeded role when navigating portals</span>
              </span>
              <input
                type="checkbox"
                checked={autoSwitch}
                onChange={(e) => {
                  setAutoSwitch(e.target.checked);
                  setDemoAutoSwitchEnabled(e.target.checked);
                }}
              />
            </label>
          </Card>

          <Card className="space-y-3">
            <div className="flex items-center gap-2 text-base font-bold text-white">
              <Bell className="h-4 w-4 text-cyan-400" /> Notification Channels
            </div>
            <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-[#060B16] p-3 text-xs">
              <span className="text-slate-200">Security &amp; Leak Alerts</span>
              <input type="checkbox" checked={emailAlerts} onChange={(e) => setEmailAlerts(e.target.checked)} />
            </label>
            <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-[#060B16] p-3 text-xs">
              <span className="text-slate-200">WhatsApp &le;200B Offline Key Dispatch</span>
              <input type="checkbox" checked={waAlerts} onChange={(e) => setWaAlerts(e.target.checked)} />
            </label>
          </Card>
        </div>
      </div>

      <Card className="space-y-2 text-xs text-slate-300">
        <h2 className="text-sm font-bold text-white">Immutable Protocol Constants</h2>
        <p className="font-mono">
          500 Centres (20% Offline) &middot; 3,000 Questions (10 Topics &middot; 40 Setters &times; 75) &middot; 90
          Questions/Paper (9/Topic, 1 Mark, Max 6/Setter) &middot; 3-of-5 Trustees &middot; Max 200B Offline Payload
        </p>
      </Card>
    </AppShell>
  );
}
