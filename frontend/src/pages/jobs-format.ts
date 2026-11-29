// Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
// SPDX-License-Identifier: MIT-0
import { Job } from "../types/multi-agent";
import { ChatPanelStatus } from "../components/chat-panel";
/**
 * Map a job's status + requiresAction flag onto the ChatPanel status states.
 * - `busy` / `scheduled_for_execution` -> "busy" (agent is working)
 * - interrupted or requiresAction=true -> "awaiting_human"
 * - otherwise                          -> "idle"
 */
export function jobStatusToChatStatus(job: Job): ChatPanelStatus {
  if (job.status === "busy" || job.status === "scheduled_for_execution") {
    return "busy";
  }
  if (job.status === "interrupted" || job.requiresAction) {
    return "awaiting_human";
  }
  return "idle";
}

export function clarificationBlockedReason(error: Error): string | undefined {
  if (!("status" in error)) return undefined;
  if (error.status === 409) {
    return "This clarification is no longer pending. Copy your draft, then reopen the job to review the latest state.";
  }
  if (error.status === 422) {
    return "This conversation is full. Copy your draft, export the history, and start a new session.";
  }
}

type JobType = Job["jobType"];

export function jobTypeBadgeColor(
  jobType: JobType | string
): "blue" | "green" | "grey" {
  switch (jobType) {
    case "scheduled":
      return "blue";
    case "signal_triggered":
      return "green";
    default:
      return "grey";
  }
}

export function jobTypeLabel(jobType: JobType | string): string {
  switch (jobType) {
    case "signal_triggered":
      return "signal triggered";
    case "user_initiated":
      return "user initiated";
    case "scheduled":
      return "scheduled";
    default:
      return String(jobType).replace(/_/g, " ");
  }
}
