import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Alert,
  Button,
  Container,
  FormField,
  Header,
  SpaceBetween,
  Textarea,
} from "@cloudscape-design/components";
import "@cloudscape-design/global-styles/index.css";
import {
  readSurfaceComponents,
  record,
} from "../src/pages/jobs-clarification-surface";

type Decision = "approve" | "request_changes";
type Plan = { revision: string; summary: string; surface?: unknown };

function reviewPrompt(payload: unknown) {
  const components = readSurfaceComponents(payload, "plan-review", 1);
  const prompt = components?.[0];
  if (
    prompt?.id === "root" &&
    prompt.component === "Text" &&
    typeof prompt.text === "string" &&
    prompt.text.trim().length > 0 &&
    prompt.text.length <= 240
  ) {
    return prompt.text;
  }
}

export function PlanReview({ plan }: { plan: Plan }) {
  const [draft, setDraft] = useState("");
  const [state, setState] = useState<
    "ready" | "sending" | "conflict" | "denied" | "failed" | Decision
  >("ready");

  async function submit(decision: Decision) {
    if (state !== "ready") return;
    setState("sending");
    try {
      const response = await fetch("/prototype/plan-decision", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision,
          revision: plan.revision,
          notes: draft,
        }),
      });
      setState(
        response.ok
          ? decision
          : response.status === 409
            ? "conflict"
            : response.status === 403
              ? "denied"
              : "failed"
      );
    } catch {
      setState("failed");
    }
  }

  const blocked = state !== "ready";
  return (
    <Container header={<Header variant="h1">Offline plan review</Header>}>
      <SpaceBetween size="m">
        <p>{plan.summary}</p>
        <FormField label={reviewPrompt(plan.surface) ?? "Review notes"}>
          <Textarea
            value={draft}
            onChange={({ detail }) => setDraft(detail.value)}
          />
        </FormField>
        <SpaceBetween direction="horizontal" size="s">
          <Button disabled={blocked} onClick={() => submit("request_changes")}>
            Request changes
          </Button>
          <Button
            disabled={blocked}
            variant="primary"
            onClick={() => submit("approve")}
          >
            Approve
          </Button>
        </SpaceBetween>
        {state === "conflict" && (
          <Alert type="warning">
            The plan changed. Copy your draft and reopen the latest plan.
          </Alert>
        )}
        {state === "denied" && (
          <Alert type="error">Reviewer access denied.</Alert>
        )}
        {state === "failed" && (
          <Alert type="error">Could not record the decision.</Alert>
        )}
        {state === "approve" && <Alert type="success">Plan approved.</Alert>}
        {state === "request_changes" && (
          <Alert type="success">Changes requested.</Alert>
        )}
      </SpaceBetween>
    </Container>
  );
}

const root = createRoot(document.getElementById("root")!);
if (import.meta.env.VITE_A2UI_PROTOTYPE === "1") {
  root.render(<p role="status">Loading plan review…</p>);
  try {
    const response = await fetch("/prototype/plan");
    if (!response.ok) throw new Error("Plan request failed");
    const { revision, summary, surface } = record(await response.json());
    if (
      typeof revision !== "string" ||
      !revision ||
      typeof summary !== "string"
    ) {
      throw new Error("Plan response is missing the revision or summary");
    }
    root.render(<PlanReview plan={{ revision, summary, surface }} />);
  } catch {
    root.render(
      <Alert type="error" header="Could not load the plan review">
        Reopen the offline harness to load the plan.
      </Alert>
    );
  }
}
