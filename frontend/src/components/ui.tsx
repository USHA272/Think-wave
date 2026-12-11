import React from "react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import { Inbox, X } from "lucide-react";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-slate-800/90 bg-[#0D1526]/95 p-5 shadow-lg",
        className
      )}
      {...props}
    />
  );
}

export function Button({
  variant = "primary",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "success" | "danger" | "outline" | "violet";
}) {
  const styles = {
    primary: "bg-blue-600 hover:bg-blue-500 text-white font-semibold",
    secondary: "bg-slate-800 hover:bg-slate-700 text-slate-100 border border-slate-700",
    success: "bg-emerald-600 hover:bg-emerald-500 text-white font-semibold",
    danger: "bg-rose-600 hover:bg-rose-500 text-white font-semibold",
    violet: "bg-indigo-600 hover:bg-indigo-500 text-white font-semibold",
    outline:
      "border border-slate-700 bg-[#0B1222]/80 hover:border-cyan-400/60 hover:text-cyan-300 text-slate-200",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50",
        styles[variant],
        className
      )}
      {...props}
    />
  );
}

export function Badge({
  tone = "neutral",
  className,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & {
  tone?: "neutral" | "success" | "warning" | "danger" | "info" | "violet";
}) {
  const tones = {
    neutral: "bg-slate-800 text-slate-300 border-slate-700",
    success: "bg-emerald-950/90 text-emerald-300 border-emerald-700/60",
    warning: "bg-amber-950/90 text-amber-300 border-amber-700/60",
    danger: "bg-rose-950/90 text-rose-300 border-rose-700/60",
    info: "bg-blue-950/90 text-cyan-300 border-blue-700/60",
    violet: "bg-indigo-950/90 text-indigo-300 border-indigo-700/60",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium",
        tones[tone],
        className
      )}
      {...props}
    />
  );
}

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={cn(
        "w-full rounded-lg border border-slate-700 bg-[#060B16] px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500/40",
        props.className
      )}
    />
  );
}

export function Textarea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={cn(
        "w-full rounded-lg border border-slate-700 bg-[#060B16] px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500/40",
        props.className
      )}
    />
  );
}

export function Select(props: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={cn(
        "w-full rounded-lg border border-slate-700 bg-[#060B16] px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500/40",
        props.className
      )}
    />
  );
}

export function StatusBanner({
  tone,
  children,
}: {
  tone: "error" | "success" | "info";
  children: React.ReactNode;
}) {
  const styles = {
    error: "border-rose-700/60 bg-rose-950/75 text-rose-200",
    success: "border-emerald-700/60 bg-emerald-950/75 text-emerald-200",
    info: "border-blue-700/60 bg-blue-950/60 text-cyan-200",
  };
  return <div className={cn("rounded-lg border px-4 py-3 text-sm", styles[tone])}>{children}</div>;
}

export function MetricCard({
  label,
  value,
  sub,
  accent = "text-white",
}: {
  label: string;
  value: string | number;
  sub?: string;
  accent?: string;
}) {
  return (
    <Card className="flex flex-col justify-between gap-1.5">
      <span className="text-xs font-medium text-slate-400">{label}</span>
      <span className={cn("text-2xl font-bold tabular-nums", accent)}>{value}</span>
      {sub && <span className="font-mono text-[11px] text-slate-400">{sub}</span>}
    </Card>
  );
}

export function SkeletonCard({ lines = 3 }: { lines?: number }) {
  return (
    <Card className="animate-pulse space-y-3">
      <div className="h-4 w-1/3 rounded bg-slate-800" />
      {Array.from({ length: lines }).map((_, i) => (
        <div key={i} className="h-3 w-full rounded bg-slate-800/70" />
      ))}
    </Card>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <Card className="flex flex-col items-center justify-center py-10 text-center">
      <Inbox className="mb-3 h-8 w-8 text-slate-500" />
      <h3 className="text-sm font-semibold text-white">{title}</h3>
      <p className="mt-1 max-w-md text-xs text-slate-400">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </Card>
  );
}

export function Modal({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-slate-700 bg-[#0D1526] p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between border-b border-slate-800 pb-3">
          <h3 className="text-lg font-bold text-white">{title}</h3>
          <button type="button" onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel = "Confirm",
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  if (!open) return null;
  return (
    <Modal open={open} title={title} onClose={onCancel}>
      <p className="text-sm text-slate-300">{message}</p>
      <div className="mt-6 flex justify-end gap-3">
        <Button variant="outline" onClick={onCancel}>Cancel</Button>
        <Button variant="danger" onClick={onConfirm}>{confirmLabel}</Button>
      </div>
    </Modal>
  );
}
