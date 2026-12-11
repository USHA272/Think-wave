"use client";

import React from "react";

export function HorizontalBarList({
  items,
  valueSuffix = "",
}: {
  items: Array<{ label: string; value: number; max: number; colorClass?: string; hint?: string }>;
  valueSuffix?: string;
}) {
  return (
    <div className="space-y-2.5">
      {items.map((item) => {
        const pct = item.max > 0 ? Math.min(100, Math.round((item.value / item.max) * 100)) : 0;
        return (
          <div key={item.label} className="space-y-1 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="truncate font-medium text-slate-200">{item.label}</span>
              <span className="shrink-0 font-mono text-cyan-300">
                {item.value}
                {valueSuffix} {item.hint ? `(${item.hint})` : ""}
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
              <div
                className={`h-full rounded-full transition-all duration-300 ${item.colorClass || "bg-blue-500"}`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function DifficultyDonutChart({
  easy,
  medium,
  hard,
}: {
  easy: number;
  medium: number;
  hard: number;
}) {
  const total = Math.max(1, easy + medium + hard);
  const c = 251.33; // 2 * pi * 40
  const easyLen = (easy / total) * c;
  const medLen = (medium / total) * c;
  const hardLen = (hard / total) * c;

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row">
      <div className="relative h-36 w-36 shrink-0">
        <svg viewBox="0 0 100 100" className="h-full w-full">
          <circle cx="50" cy="50" r="40" fill="none" stroke="#1e293b" strokeWidth="14" />
          <circle
            cx="50"
            cy="50"
            r="40"
            fill="none"
            stroke="#10b981"
            strokeWidth="14"
            strokeDasharray={`${easyLen} ${c}`}
            strokeDashoffset="0"
            transform="rotate(-90 50 50)"
          />
          <circle
            cx="50"
            cy="50"
            r="40"
            fill="none"
            stroke="#2563eb"
            strokeWidth="14"
            strokeDasharray={`${medLen} ${c}`}
            strokeDashoffset={-easyLen}
            transform="rotate(-90 50 50)"
          />
          <circle
            cx="50"
            cy="50"
            r="40"
            fill="none"
            stroke="#8b5cf6"
            strokeWidth="14"
            strokeDasharray={`${hardLen} ${c}`}
            strokeDashoffset={-(easyLen + medLen)}
            transform="rotate(-90 50 50)"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-lg font-bold text-white">{easy + medium + hard}</span>
          <span className="font-mono text-[10px] text-slate-400">ITEMS</span>
        </div>
      </div>

      <div className="w-full space-y-2 text-xs">
        <div className="flex items-center justify-between rounded border border-slate-800 bg-[#060B16] px-3 py-2">
          <span className="flex items-center gap-2 text-slate-200">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Easy
          </span>
          <span className="font-mono text-emerald-300">
            {easy} ({Math.round((easy / total) * 100)}%)
          </span>
        </div>
        <div className="flex items-center justify-between rounded border border-slate-800 bg-[#060B16] px-3 py-2">
          <span className="flex items-center gap-2 text-slate-200">
            <span className="h-2.5 w-2.5 rounded-full bg-blue-600" /> Medium
          </span>
          <span className="font-mono text-cyan-300">
            {medium} ({Math.round((medium / total) * 100)}%)
          </span>
        </div>
        <div className="flex items-center justify-between rounded border border-slate-800 bg-[#060B16] px-3 py-2">
          <span className="flex items-center gap-2 text-slate-200">
            <span className="h-2.5 w-2.5 rounded-full bg-violet-500" /> Hard
          </span>
          <span className="font-mono text-violet-300">
            {hard} ({Math.round((hard / total) * 100)}%)
          </span>
        </div>
      </div>
    </div>
  );
}
