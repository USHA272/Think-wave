"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  LayoutDashboard,
  Users,
  Database,
  Sparkles,
  FileCheck2,
  ShieldAlert,
  Building2,
  SearchCheck,
  ScrollText,
  BarChart3,
  Settings,
  Bell,
  LogOut,
  Wifi,
  WifiOff,
  Shield,
  Menu,
  X,
  Home,
} from "lucide-react";
import {
  AuthSession,
  apiRequest,
  clearSession,
  isDemoAutoSwitchEnabled,
  loadSession,
  setDemoAutoSwitchEnabled,
} from "@/lib/api";

const SIDEBAR_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
  { href: "/users", label: "User Management", icon: Users },
  { href: "/question-bank", label: "Question Bank", icon: Database },
  { href: "/paper-generator", label: "AI Paper Generator", icon: Sparkles },
  { href: "/paper-validation", label: "Paper Validation", icon: FileCheck2 },
  { href: "/secure-release", label: "Secure Release", icon: ShieldAlert },
  { href: "/centres", label: "Examination Centres", icon: Building2 },
  { href: "/leak-investigation", label: "Leak Investigation", icon: SearchCheck },
  { href: "/audit-logs", label: "Audit Logs", icon: ScrollText },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [online, setOnline] = useState(true);
  const [session, setSession] = useState<AuthSession | null>(null);
  const [autoRole, setAutoRole] = useState(true);
  const [menuOpen, setMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [alerts, setAlerts] = useState<string[]>([]);

  useEffect(() => {
    const sync = () => {
      setSession(loadSession());
      setAutoRole(isDemoAutoSwitchEnabled());
    };
    setOnline(navigator.onLine);
    sync();
    setMenuOpen(false);
    setNotifOpen(false);

    const onUp = () => setOnline(true);
    const onDown = () => setOnline(false);
    window.addEventListener("online", onUp);
    window.addEventListener("offline", onDown);
    window.addEventListener("ghost-session-changed", sync);
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => undefined);
    }

    const s = loadSession();
    if (s && (s.role === "ADMIN" || s.role === "AUDITOR")) {
      apiRequest<{ alerts: string[] }>("/forensics/anomaly-report")
        .then((res) => setAlerts(res.alerts || []))
        .catch(() => undefined);
    }

    return () => {
      window.removeEventListener("online", onUp);
      window.removeEventListener("offline", onDown);
      window.removeEventListener("ghost-session-changed", sync);
    };
  }, [pathname]);

  function signOut() {
    clearSession();
    setSession(null);
    router.push("/login");
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#060B16] text-slate-100 lg:flex-row">
      {/* Persistent Enterprise SaaS Sidebar */}
      <aside className="flex w-full shrink-0 flex-col justify-between border-b border-slate-800/90 bg-[#0A1020] p-4 lg:min-h-screen lg:w-64 lg:border-b-0 lg:border-r">
        <div className="space-y-5">
          <div className="flex items-center justify-between px-2">
            <Link href="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-500/40 bg-blue-950/60">
                <Shield className="h-5 w-5 text-cyan-400" />
              </div>
              <div>
                <span className="block text-sm font-bold tracking-wide text-white">GHOST PAPER</span>
                <span className="block font-mono text-[10px] text-cyan-400">ENTERPRISE SOC</span>
              </div>
            </Link>
            <button
              type="button"
              onClick={() => setMenuOpen((v) => !v)}
              className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-300 lg:hidden"
              aria-label="Toggle sidebar menu"
            >
              {menuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>

          <nav className={`${menuOpen ? "flex" : "hidden"} flex-col gap-1 lg:flex`}>
            <Link
              href="/"
              className="mb-1 flex items-center gap-3 rounded-lg px-3 py-2 text-xs font-medium text-slate-400 hover:bg-slate-800/60 hover:text-white"
            >
              <Home className="h-4 w-4 text-cyan-400" />
              <span>Public Portal Home</span>
            </Link>
            {SIDEBAR_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    active
                      ? "border border-blue-500/40 bg-blue-600/20 text-cyan-300"
                      : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
                  }`}
                >
                  <Icon className={`h-4 w-4 shrink-0 ${active ? "text-cyan-400" : ""}`} />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="mt-4 hidden space-y-3 border-t border-slate-800 pt-4 lg:block">
          <div className="flex items-center justify-between px-1">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-mono text-[10px] ${
                online ? "bg-emerald-950 text-emerald-300" : "bg-amber-950 text-amber-300"
              }`}
            >
              {online ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
              {online ? "ONLINE" : "OFFLINE"}
            </span>
            <button
              type="button"
              onClick={() => setDemoAutoSwitchEnabled(!autoRole)}
              title="Toggle automatic role switching across demo portals"
              className={`rounded-full border px-2 py-0.5 font-mono text-[10px] ${
                autoRole
                  ? "border-blue-600/50 bg-blue-950/60 text-cyan-300"
                  : "border-slate-700 bg-slate-900 text-slate-400"
              }`}
            >
              Auto-Role: {autoRole ? "ON" : "OFF"}
            </button>
          </div>

          <div className="flex items-center justify-between px-2">
            <div className="min-w-0">
              <p className="truncate text-xs font-semibold text-white">
                {session?.full_name || "Guest User"}
              </p>
              <p className="truncate font-mono text-[10px] text-slate-400">
                {session ? `${session.role} · ${session.email.split("@")[0]}` : "Not signed in"}
              </p>
            </div>
            <button
              type="button"
              onClick={signOut}
              title="Sign out"
              className="rounded p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="cyber-grid-bg flex flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0A1020]/90 px-6 py-3.5 backdrop-blur-md lg:px-8">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h1 className="text-lg font-bold tracking-tight text-white sm:text-xl">{title}</h1>
              <p className="text-xs text-slate-400">{subtitle}</p>
            </div>

            <div className="relative flex flex-wrap items-center gap-2">
              {actions}
              <button
                type="button"
                onClick={() => setNotifOpen((v) => !v)}
                className="relative rounded-lg border border-slate-700 bg-[#0D1526] p-2 text-slate-300 hover:border-cyan-400/60 hover:text-cyan-300"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {alerts.length > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-amber-500 text-[10px] font-bold text-black">
                    {alerts.length}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 top-12 z-50 w-80 rounded-xl border border-slate-700 bg-[#0D1526] p-4 shadow-2xl">
                  <div className="mb-2 flex items-center justify-between border-b border-slate-800 pb-2">
                    <span className="text-xs font-bold uppercase text-cyan-300">System Advisories</span>
                    <button
                      type="button"
                      onClick={() => setNotifOpen(false)}
                      className="text-xs text-slate-400 hover:text-white"
                    >
                      Close
                    </button>
                  </div>
                  {alerts.length === 0 ? (
                    <p className="text-xs text-slate-400">All security subsystems nominal.</p>
                  ) : (
                    <ul className="space-y-2">
                      {alerts.map((al, idx) => (
                        <li key={idx} className="rounded-lg border border-slate-800 bg-[#060B16] p-2.5 text-xs text-amber-200">
                          {al}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
