"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Shield,
  ArrowRight,
  Lock,
  Cpu,
  WifiOff,
  SearchCheck,
  FileCheck2,
  KeyRound,
  Sparkles,
  CheckCircle2,
  Menu,
  X,
} from "lucide-react";
import { checkBackendRootHealth } from "@/lib/api";
import { HeroShieldContainer } from "@/components/HeroShieldContainer";

export default function LandingPage() {
  const [backendUp, setBackendUp] = useState<boolean | null>(null);
  const [navOpen, setNavOpen] = useState(false);

  useEffect(() => {
    checkBackendRootHealth().then((r) => setBackendUp(Boolean(r?.status === "ok")));
  }, []);

  return (
    <div className="min-h-screen bg-[#060B16] text-slate-100">
      {/* 1. Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#060B16]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-blue-500/40 bg-blue-950/70">
              <Shield className="h-5 w-5 text-cyan-400" />
            </div>
            <span className="text-base font-bold tracking-wide text-white">GHOST PAPER</span>
          </Link>

          <nav className="hidden items-center gap-7 text-sm text-slate-300 md:flex">
            <a href="#intro" className="hover:text-cyan-300">Platform</a>
            <a href="#capabilities" className="hover:text-cyan-300">Capabilities</a>
            <a href="#architecture" className="hover:text-cyan-300">Security</a>
            <a href="#ai" className="hover:text-cyan-300">AI Engine</a>
            <a href="#forensics" className="hover:text-cyan-300">Forensics</a>
          </nav>

          <div className="hidden items-center gap-3 md:flex">
            <Link href="/login" className="px-3 py-1.5 text-sm font-medium text-slate-300 hover:text-white">
              Sign In
            </Link>
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
            >
              Get Started <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setNavOpen((v) => !v)}
            className="rounded-lg border border-slate-700 p-2 text-slate-300 md:hidden"
            aria-label="Toggle menu"
          >
            {navOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>

        {navOpen && (
          <div className="border-t border-slate-800 bg-[#0B1222] px-6 py-4 md:hidden">
            <div className="flex flex-col gap-3 text-sm">
              <a href="#intro" onClick={() => setNavOpen(false)}>Platform</a>
              <a href="#capabilities" onClick={() => setNavOpen(false)}>Capabilities</a>
              <a href="#architecture" onClick={() => setNavOpen(false)}>Security</a>
              <a href="#forensics" onClick={() => setNavOpen(false)}>Forensics</a>
              <div className="flex gap-3 pt-2">
                <Link href="/login" className="rounded-lg border border-slate-700 px-4 py-2">Sign In</Link>
                <Link href="/dashboard" className="rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white">
                  Explore Platform
                </Link>
              </div>
            </div>
          </div>
        )}
      </header>

      {/* 2. Hero Section */}
      <section className="cyber-grid-bg relative overflow-hidden border-b border-slate-800/80">
        <div className="animate-subtle-pulse pointer-events-none absolute -left-24 top-10 h-80 w-80 rounded-full bg-blue-600/15 blur-3xl" />
        <div className="animate-subtle-pulse pointer-events-none absolute -right-24 bottom-0 h-80 w-80 rounded-full bg-cyan-500/10 blur-3xl" />

        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-12 px-6 py-20 lg:grid-cols-12">
          <div className="space-y-6 lg:col-span-6">
            <div className="inline-flex items-center gap-2 rounded-full border border-blue-500/30 bg-blue-950/50 px-3.5 py-1 text-xs font-mono text-cyan-300">
              <span className={`h-2 w-2 rounded-full ${backendUp ? "bg-emerald-400" : "bg-blue-400"}`} />
              {backendUp ? "LIVE API & SUPABASE CONNECTED" : "ZERO-TRUST EXAMINATION PROTOCOL"}
            </div>

            <h1 className="text-4xl font-bold tracking-tight text-white sm:text-5xl">
              Secure Every Paper. Preserve Every Examination.
            </h1>

            <p className="max-w-2xl text-base leading-relaxed text-slate-300">
              An intelligent, secure and traceable examination ecosystem designed to prevent premature disclosure,
              preserve fairness and enable evidence-based leak investigation.
            </p>

            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                href="/login"
                className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-6 py-3 text-sm font-semibold text-white hover:bg-blue-500"
              >
                Get Started <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-[#0D1526] px-6 py-3 text-sm font-semibold text-slate-200 hover:border-cyan-400/60"
              >
                Explore Platform
              </Link>
            </div>
          </div>

          {/* 3D Rotating Shield Container with Functional Nodes */}
          <div className="lg:col-span-6">
            <HeroShieldContainer />
          </div>
        </div>
      </section>

      {/* 3. Product Introduction */}
      <section id="intro" className="mx-auto max-w-7xl px-6 py-16">
        <div className="max-w-3xl space-y-3">
          <span className="font-mono text-xs uppercase text-cyan-400">Why GHOST PAPER</span>
          <h2 className="text-2xl font-bold text-white sm:text-3xl">
            Eliminating Single-Point Trust Failures in High-Stakes Assessment
          </h2>
          <p className="text-sm leading-relaxed text-slate-300">
            Large-scale examinations suffer from insider leaks, identical paper exposure, and offline rural
            connectivity blackouts. GHOST PAPER enforces strict separation of duties across Setters, Admins,
            Trustees, Centres, and Forensic Auditors.
          </p>
        </div>
      </section>

      {/* 4. Core Capabilities */}
      <section id="capabilities" className="border-y border-slate-800/80 bg-[#0A1020] py-16">
        <div className="mx-auto max-w-7xl space-y-8 px-6">
          <h2 className="text-2xl font-bold text-white sm:text-3xl">Core Platform Capabilities</h2>
          <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {[
              {
                icon: Cpu,
                title: "Adaptive Paper Generation",
                desc: "ILP optimization guarantees 90 balanced questions (9 per topic, <= 6 per setter) and non-overlapping equivalent sets.",
                href: "/paper-generator",
              },
              {
                icon: KeyRound,
                title: "Controlled Disclosure (3-of-5)",
                desc: "Shamir secret sharing splits paper keys across 5 trustees so no individual can unlock questions early.",
                href: "/secure-release",
              },
              {
                icon: WifiOff,
                title: "Resilient Offline Retrieval",
                desc: "20% offline centres pre-sync encrypted bundles to IndexedDB and unlock locally via <= 200-byte tokens.",
                href: "/centres",
              },
              {
                icon: FileCheck2,
                title: "Verifiable Assignments",
                desc: "SHA-256 commitments and Merkle inclusion proofs immediately expose any retrospective modification.",
                href: "/paper-validation",
              },
              {
                icon: SearchCheck,
                title: "AI Leak Investigation",
                desc: "Traces altered, partial, or photographed leaks back to candidate centres with explicit uncertainty reporting.",
                href: "/leak-investigation",
              },
              {
                icon: Lock,
                title: "Immutable Audit Trail",
                desc: "Every generation, trustee vote, anchor, and forensic investigation is logged and verifiable.",
                href: "/audit-logs",
              },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.title}
                  href={item.href}
                  className="rounded-xl border border-slate-800 bg-[#0D1526] p-5 transition hover:border-blue-500/60"
                >
                  <Icon className="mb-3 h-5 w-5 text-cyan-400" />
                  <h3 className="text-base font-bold text-white">{item.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{item.desc}</p>
                </Link>
              );
            })}
          </div>
        </div>
      </section>

      {/* 5 & 6. Security Architecture & AI Engine */}
      <section id="architecture" className="mx-auto grid max-w-7xl gap-6 px-6 py-16 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-[#0D1526] p-6">
          <span className="font-mono text-xs uppercase text-cyan-400">Security Architecture</span>
          <h3 className="mt-2 text-xl font-bold text-white">Time-Bound Cryptographic Defense</h3>
          <ul className="mt-4 space-y-2.5 text-xs text-slate-300">
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              AES-256-GCM item-level encryption at rest inside Supabase Postgres &amp; private buckets.
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              X25519-wrapped GF(256) Shamir threshold shares requiring at least 3 of 5 trustees.
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              Ed25519-signed &le; 200-byte offline release payloads bound to centre ID and scheduled window.
            </li>
          </ul>
        </div>

        <div id="ai" className="rounded-xl border border-slate-800 bg-[#0D1526] p-6">
          <span className="font-mono text-xs uppercase text-indigo-300">Gemini AI Pipeline</span>
          <h3 className="mt-2 flex items-center gap-2 text-xl font-bold text-white">
            <Sparkles className="h-5 w-5 text-indigo-400" /> AI-Powered Examination Governance
          </h3>
          <ul className="mt-4 space-y-2.5 text-xs text-slate-300">
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
              Gemini Vision OCR extracts scanned photos/PDFs directly into structured encrypted items.
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
              384-dim semantic embeddings detect and block near-duplicate questions before assembly.
            </li>
            <li className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" />
              Automated difficulty calibration, quality scoring, and equivalent non-overlapping set balancing.
            </li>
          </ul>
        </div>
      </section>

      {/* 7 & 8. Leak Investigation & System Statistics */}
      <section id="forensics" className="border-t border-slate-800/80 bg-[#0A1020] py-16">
        <div className="mx-auto max-w-7xl space-y-10 px-6">
          <div className="rounded-xl border border-slate-800 bg-[#0D1526] p-6">
            <span className="font-mono text-xs uppercase text-rose-400">Digital Forensics</span>
            <h2 className="mt-2 text-2xl font-bold text-white">
              Evidence-Based Leak Attribution with Uncertainty Reporting
            </h2>
            <p className="mt-2 max-w-3xl text-sm text-slate-300">
              Combines invisible zero-width Unicode watermarks, per-centre question/option permutation matching, and
              semantic similarity analysis—identifying candidate source centres while transparently communicating
              confidence and statistical uncertainty.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            {[
              ["500", "Examination Centres"],
              ["20%", "Offline Resilience Cohort"],
              ["3,000", "Question Bank Target"],
              ["90", "Questions / Paper"],
              ["<= 200B", "Offline Unlock Payload"],
            ].map(([val, lbl]) => (
              <div key={lbl} className="rounded-xl border border-slate-800 bg-[#060B16] p-4 text-center">
                <p className="text-2xl font-bold text-cyan-300">{val}</p>
                <p className="mt-1 text-xs text-slate-400">{lbl}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 9 & 10. CTA & Footer */}
      <section className="mx-auto max-w-7xl px-6 py-16 text-center">
        <h2 className="text-2xl font-bold text-white sm:text-3xl">Ready to Operate the Security Command Centre?</h2>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link href="/dashboard" className="rounded-lg bg-blue-600 px-6 py-3 text-sm font-semibold text-white hover:bg-blue-500">
            Open Command Dashboard
          </Link>
          <Link href="/leak-investigation" className="rounded-lg border border-slate-700 bg-[#0D1526] px-6 py-3 text-sm font-semibold text-slate-200 hover:border-cyan-400">
            Launch Leak Investigation
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-800/80 bg-[#0A1020] py-6">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-3 px-6 text-xs text-slate-400 sm:flex-row">
          <span>GHOST PAPER — Secure, Resilient &amp; Traceable Examination Ecosystem</span>
          <span className="font-mono">FastAPI · Supabase · Gemini AI · Ed25519</span>
        </div>
      </footer>
    </div>
  );
}
