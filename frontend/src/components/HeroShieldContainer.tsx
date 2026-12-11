"use client";

import React, { useRef, useState } from "react";
import Link from "next/link";
import { Box, KeyRound, WifiOff, ShieldCheck, SearchCheck, RotateCcw } from "lucide-react";

const SHIELD_NODES = [
  {
    label: "3-of-5 Quorum",
    href: "/secure-release",
    pos: "top-14 left-3",
    icon: KeyRound,
    tone: "text-emerald-300 border-emerald-500/40 bg-emerald-950/75",
  },
  {
    label: "<=200B Offline",
    href: "/centres",
    pos: "top-14 right-3",
    icon: WifiOff,
    tone: "text-amber-300 border-amber-500/40 bg-amber-950/75",
  },
  {
    label: "Merkle Integrity",
    href: "/paper-validation",
    pos: "bottom-14 left-3",
    icon: ShieldCheck,
    tone: "text-cyan-300 border-cyan-500/40 bg-cyan-950/75",
  },
  {
    label: "Leak Forensics",
    href: "/leak-investigation",
    pos: "bottom-14 right-3",
    icon: SearchCheck,
    tone: "text-indigo-300 border-indigo-500/40 bg-indigo-950/75",
  },
];

export function HeroShieldContainer() {
  const [rot, setRot] = useState({ rx: 0, ry: 0 });
  const draggingRef = useRef(false);
  const lastPosRef = useRef({ x: 0, y: 0 });

  function handleMouseMove(e: React.MouseEvent<HTMLDivElement>) {
    if (draggingRef.current) {
      const dx = e.clientX - lastPosRef.current.x;
      const dy = e.clientY - lastPosRef.current.y;
      lastPosRef.current = { x: e.clientX, y: e.clientY };
      setRot((prev) => ({
        rx: Math.max(-35, Math.min(35, prev.rx - dy * 0.45)),
        ry: Math.max(-55, Math.min(55, prev.ry + dx * 0.55)),
      }));
      return;
    }
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width - 0.5;
    const y = (e.clientY - rect.top) / rect.height - 0.5;
    setRot({ rx: -y * 28, ry: x * 36 });
  }

  return (
    <div className="relative flex min-h-[460px] items-center justify-center">
      {/* Subtle Blue & Purple Ambient Lighting matching stitchghostpapersecurityecosystem.vercel.app */}
      <div
        className="pointer-events-none absolute inset-0 rounded-xl bg-[#2563EB]/15 blur-3xl"
        aria-hidden="true"
      />
      <div
        className="pointer-events-none absolute -bottom-6 right-8 h-72 w-72 rounded-full bg-[#8B5CF6]/20 blur-3xl"
        aria-hidden="true"
      />

      <div
        id="spline-shield-container"
        onMouseDown={(e) => {
          draggingRef.current = true;
          lastPosRef.current = { x: e.clientX, y: e.clientY };
        }}
        onMouseUp={() => {
          draggingRef.current = false;
        }}
        onMouseMove={handleMouseMove}
        onMouseLeave={() => {
          draggingRef.current = false;
          setRot({ rx: 0, ry: 0 });
        }}
        aria-label="Interactive 3D Cybersecurity Shield Scene"
        className="spline-stage relative flex min-h-[460px] w-full cursor-grab flex-col items-center justify-between overflow-hidden rounded-xl border border-[#2B3A5C] bg-[#101A2E]/75 p-5 backdrop-blur-md active:cursor-grabbing"
      >
        {/* Top Bar */}
        <div className="z-20 flex w-full items-center justify-between">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#2B3A5C] bg-[#16223B] px-3 py-1 font-mono text-[11px] text-[#22D3EE]">
            <Box className="h-3.5 w-3.5" />
            SPLINE 3D SHIELD
          </span>
          <span className="font-mono text-[11px] text-[#A6AABE]">Drag or hover to rotate</span>
        </div>

        {/* Functional Security Nodes linked to live modules */}
        {SHIELD_NODES.map((node) => {
          const Icon = node.icon;
          return (
            <Link
              key={node.href}
              href={node.href}
              onClick={(e) => e.stopPropagation()}
              className={`absolute z-20 hidden items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono text-[10px] font-medium transition hover:scale-105 sm:inline-flex ${node.pos} ${node.tone}`}
            >
              <Icon className="h-3 w-3" />
              {node.label}
            </Link>
          );
        })}

        {/* Interactive 3D Shield Reference Geometry (Cyan Shield, White Padlock, Purple Orbital Base) */}
        <div
          id="spline-3d-object"
          className="spline-object relative my-auto flex h-72 w-72 items-center justify-center"
          style={{ transform: `rotateY(${rot.ry}deg) rotateX(${rot.rx}deg)` }}
        >
          {/* Purple 3D Orbital Disc Base */}
          <div
            className="absolute bottom-4 h-24 w-64 rounded-full border-2 border-[#8B5CF6]/80 bg-[#8B5CF6]/40 shadow-[0_0_40px_rgba(139,92,246,0.45)]"
            style={{ transform: "rotateX(72deg) translateZ(-20px)" }}
          />

          {/* Cyan 3D Shield Body */}
          <div
            className="relative flex h-52 w-44 items-center justify-center"
            style={{ transform: "translateZ(24px)" }}
          >
            <svg
              viewBox="0 0 180 210"
              className="h-full w-full drop-shadow-[0_0_24px_rgba(34,211,238,0.35)]"
              aria-hidden="true"
            >
              <path
                d="M12 16 L168 16 L168 108 L90 198 L12 108 Z"
                fill="#67E8F9"
                fillOpacity="0.88"
                stroke="#22D3EE"
                strokeWidth="4"
              />
              <path
                d="M12 16 L24 16 L24 108 L90 186 L90 198 L12 108 Z"
                fill="#0891B2"
                fillOpacity="0.55"
              />
            </svg>

            {/* Glowing White 3D Padlock */}
            <div
              className="absolute inset-0 flex flex-col items-center justify-center pb-4"
              style={{ transform: "translateZ(36px)" }}
            >
              <div className="-mb-1 h-10 w-12 rounded-t-full border-4 border-b-0 border-[#F8FAFC] shadow-[0_0_16px_rgba(248,250,252,0.5)]" />
              <div className="flex h-14 w-16 flex-col items-center justify-center rounded-md bg-[#F8FAFC] shadow-lg">
                <div className="h-3.5 w-3.5 rounded-full bg-[#2563EB]" />
                <div className="-mt-0.5 h-2.5 w-2 rounded-b-sm bg-[#2563EB]" />
              </div>
            </div>
          </div>
        </div>

        {/* Bottom Control Bar */}
        <div className="z-20 flex w-full items-center justify-between border-t border-[#1E2942] pt-2.5">
          <span className="font-mono text-[11px] text-[#A6AABE]">
            AES-256-GCM · Ed25519 · 3/5 Quorum
          </span>
          <button
            type="button"
            id="reset-3d-btn"
            onClick={() => setRot({ rx: 0, ry: 0 })}
            className="inline-flex items-center gap-1 font-mono text-[11px] text-[#22D3EE] hover:underline"
          >
            <RotateCcw className="h-3 w-3" /> Reset Orientation
          </button>
        </div>
      </div>
    </div>
  );
}
