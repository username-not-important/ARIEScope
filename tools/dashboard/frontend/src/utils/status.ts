import type { RunSummary, TaskOutcomeSummary } from "../types/api";

export type BadgeTone = "ok" | "warn" | "err" | "info" | "neutral";

export function statusTone(status: string | null | undefined): BadgeTone {
  const s = (status || "").toLowerCase();
  if (["succeeded", "confirmed", "passed", "completed", "ok", "healthy"].includes(s)) return "ok";
  if (["running", "starting", "in_progress", "info"].includes(s)) return "info";
  if (["failed", "error", "preflight_failed", "refused", "rejected"].includes(s)) return "err";
  if (["unsupported", "warn", "warning", "stopped", "incomplete", "skipped"].includes(s)) return "warn";
  return "neutral";
}

export function statusLabel(status: string | null | undefined): string {
  if (!status) return "Unknown";
  return status.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
}

/**
 * Generates a plain-language summary sentence that faithfully distinguishes
 * ARIES's four independent lifecycle gates: harness, isolation, evaluation, and cleanup.
 */
export function buildPlainLanguageVerdict(
  summary: RunSummary,
  task?: TaskOutcomeSummary | null
): { headline: string; detail: string; tone: BadgeTone } {
  if (summary.is_active || summary.status === "running") {
    return {
      headline: "Experiment is running live",
      detail: `Streaming lifecycle logs, bridge tool calls, and resource telemetry from disk for ${summary.name}.`,
      tone: "info",
    };
  }
  if (summary.status === "preflight_failed") {
    return {
      headline: "Blocked at model preflight validation",
      detail:
        summary.error ||
        `Model validation failed (${summary.live_validation_category || "endpoint check"}) before any sandbox or harness was started.`,
      tone: "err",
    };
  }
  if (task) {
    const harnessOk = task.harness_status === "succeeded";
    const isoOk = task.isolation.status === "confirmed";
    const evalOk = task.evaluation_status === "succeeded" && (task.reward === null || task.reward > 0);
    const cleanupOk = task.cleanup_status === "succeeded";

    if (harnessOk && isoOk && evalOk && cleanupOk) {
      return {
        headline: "Task passed benchmark verification cleanly",
        detail: `Harness completed, isolation was positively confirmed (harness stopped and bridge revoked), independent evaluation awarded reward ${task.reward ?? "pass"}, and all runtimes were removed.`,
        tone: "ok",
      };
    }
    if (harnessOk && isoOk && !evalOk) {
      return {
        headline: "Harness completed, but benchmark evaluation did not pass",
        detail: `The agent finished its run and ARIES confirmed sandbox isolation before scoring, but the independent verifier recorded ${task.evaluation_status} (reward ${task.reward ?? 0}).`,
        tone: "warn",
      };
    }
    if (!isoOk) {
      return {
        headline: "Isolation gate did not confirm — evaluation withheld",
        detail:
          task.isolation.error ||
          "ARIES withheld private verifier tests because harness termination or bridge revocation was not confirmed.",
        tone: "err",
      };
    }
    return {
      headline: `Task ended with harness ${task.harness_status} and evaluation ${task.evaluation_status}`,
      detail: task.error || "Inspect the timeline and evaluation logs below for full diagnostic evidence.",
      tone: "err",
    };
  }

  return {
    headline: `${summary.evaluation_passed_count} of ${summary.task_count} task(s) passed benchmark verification`,
    detail: `Harness succeeded on ${summary.harness_succeeded_count}/${summary.task_count}, isolation confirmed on ${summary.isolation_confirmed_count}/${summary.task_count}, and cleanup confirmed on ${summary.cleanup_succeeded_count}/${summary.task_count}.`,
    tone: summary.evaluation_passed_count === summary.task_count && summary.task_count > 0 ? "ok" : "warn",
  };
}

export const PHASE_META: Record<string, { label: string; color: string }> = {
  preflight: { label: "Preflight", color: "#1f5582" },
  infrastructure: { label: "Infrastructure", color: "#4c6478" },
  sandbox: { label: "Sandbox", color: "#c06a1b" },
  harness: { label: "Harness", color: "#0f6d6e" },
  model: { label: "Model", color: "#245f8c" },
  tool: { label: "Tool Call", color: "#b86b11" },
  evaluation: { label: "Evaluation", color: "#5a4ba3" },
  cleanup: { label: "Cleanup", color: "#6b7280" },
};

export function componentColor(component: string): string {
  switch (component) {
    case "harness":
      return "var(--series-harness)";
    case "sandbox":
      return "var(--series-sandbox)";
    case "evaluation-sandbox":
      return "var(--series-eval)";
    case "bridge":
      return "var(--series-bridge)";
    case "gpu":
      return "var(--series-gpu)";
    default:
      return "var(--series-model)";
  }
}

