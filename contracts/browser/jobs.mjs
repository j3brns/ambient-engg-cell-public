import { readFileSync } from "node:fs";
import { capture } from "./artifacts.mjs";
import { chromium } from "playwright";
import { fileURLToPath } from "node:url";

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
const a2ui = process.env.A2UI_BROWSER_CONTRACT === "1";
const server = spawn(
  process.execPath,
  [
    "node_modules/vite/bin/vite.js",
    "preview",
    "--host",
    "127.0.0.1",
    "--port",
    "4181",
    ...(a2ui ? ["--outDir", "../dist/verification/a2ui-site"] : []),
  ],
  {
    cwd: fileURLToPath(new URL("../../frontend", import.meta.url)),
    stdio: "ignore",
  },
);
for (let i = 0; i < 100; i++) {
  try {
    await fetch("http://127.0.0.1:4181");
    break;
  } catch {
    await new Promise((r) => setTimeout(r, 100));
  }
}
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_EXECUTABLE_PATH,
  args: JSON.parse(process.env.CHROMIUM_ARGS_JSON || "[]"),
  headless: true,
});
const page = await browser.newPage();
const errors = [];
const requests = [];
const blocked = [];
let detailResponded = false;
let queueAcknowledged = false;
let malformedReceipt = false;
page.on("pageerror", (e) => errors.push(e.message));
const capturePath = a2ui && process.env.A2UI_JOB_CAPTURE;
const producerCapture = capturePath
  ? JSON.parse(readFileSync(capturePath, "utf8"))
  : undefined;
const now = producerCapture?.updatedAt ?? new Date().toISOString();
const agent = {
  agentId: "agent-1",
  userId: "test",
  agentName: "Smoke Agent",
  agentArn: "arn:aws:bedrock-agentcore:us-east-1:111111111111:runtime/test",
  agentType: "user_initiated",
  description: "Offline test agent",
  capabilities: "Smoke tests",
  status: "active",
  platformCompatibility: "full",
  createdAt: now,
  updatedAt: now,
};
const job = {
  jobId: "job-1",
  userId: "test",
  agentId: "agent-1",
  jobName: "Smoke Job",
  jobType: "user_initiated",
  status: "interrupted",
  sessionId: "session-1",
  prompt: "Inspect example",
  requiresAction: true,
  createdAt: now,
  updatedAt: now,
  executionLogs: [],
};
const signal = {
  signalId: "signal-1",
  userId: "test",
  signalName: "Smoke Signal",
  signalType: "s3_file_upload",
  agentId: "agent-1",
  description: "Offline test signal",
  configuration: { bucketName: "smoke-uploads" },
  enabled: true,
  autoExecute: false,
  createdAt: now,
  updatedAt: now,
};
const thread = {
  threadId: "thread-1",
  userId: "test",
  agentId: "agent-1",
  agentName: "Smoke Agent",
  title: "Smoke Chat",
  sessionId: "session-1",
  status: "idle",
  createdAt: now,
  updatedAt: now,
};
await page.addInitScript(() => {
  const payload = {
    sub: "test",
    username: "test",
    "cognito:username": "test",
    exp: Math.floor(Date.now() / 1000) + 86400,
    iat: Math.floor(Date.now() / 1000),
    auth_time: Math.floor(Date.now() / 1000),
  };
  const jwt =
    btoa(JSON.stringify({ alg: "none" })) +
    "." +
    btoa(JSON.stringify(payload)) +
    ".test";
  localStorage.setItem(
    "CognitoIdentityServiceProvider.i-am-fake.LastAuthUser",
    "test",
  );
  for (const k of ["idToken", "accessToken"])
    localStorage.setItem(
      "CognitoIdentityServiceProvider.i-am-fake.test." + k,
      jwt,
    );
  localStorage.setItem(
    "CognitoIdentityServiceProvider.i-am-fake.test.clockDrift",
    "0",
  );
});
let clarificationSurface;
await page.route("**/*", async (route) => {
  const u = new URL(route.request().url());
  if (u.hostname !== "127.0.0.1") {
    blocked.push(u.origin);
    return route.abort();
  }
  if (u.pathname === "/aws-exports.json")
    return route.fulfill({
      json: {
        Auth: {
          Cognito: {
            userPoolId: "us-east-1_fake",
            userPoolClientId: "i-am-fake",
          },
        },
        signalUploadsBucket: "smoke-uploads",
      },
    });
  if (!u.pathname.startsWith("/prod/")) return route.continue();
  requests.push({
    method: route.request().method(),
    path: u.pathname,
    body: route.request().postData(),
  });
  let data;
  switch (u.pathname) {
    case "/prod/agents":
      data = { agents: [agent], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/jobs":
      data =
        route.request().method() === "POST"
          ? { ...job, ...route.request().postDataJSON(), jobId: "job-created" }
          : { jobs: [job], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/jobs/job-1/execute":
      if (route.request().postDataJSON()?.humanResponse === "Full approval") {
        const hadEarlierAttempt = requests
          .slice(0, -1)
          .some(
            (request) =>
              request.path === u.pathname &&
              JSON.parse(request.body)?.humanResponse === "Full approval",
          );
        return route.fulfill({
          status: hadEarlierAttempt ? 409 : 422,
          json: { error: "Conversation is full" },
        });
      }
      if (route.request().postDataJSON()?.humanResponse === "Stale approval") {
        return route.fulfill({
          status: 409,
          json: { error: "Handover changed" },
        });
      }
      data = { status: "completed", result: "Done", requiresAction: false };
      detailResponded ||=
        route.request().postDataJSON()?.humanResponse === "Detail approval";
      break;
    case "/prod/jobs/job-1":
      job.clarificationSurface = clarificationSurface;
      data = detailResponded
        ? {
            ...job,
            status: "completed",
            requiresAction: false,
            handoverDelivery: {
              revision: now,
              phase: queueAcknowledged ? "acknowledged" : "sending",
              recordedAt: "2026-11-28T21:00:00",
              admissionId: "admission-17",
              messageId: queueAcknowledged ? "sender-message-17" : undefined,
              observedMessageId: "worker-message-17",
              observedAt: "2026-11-28T21:00:01",
              responseText: "internal response must not appear",
            },
          }
        : malformedReceipt
          ? {
              ...job,
              handoverDelivery: {
                revision: now,
                phase: "sending",
                recordedAt: "invalid timestamp",
              },
            }
          : job;
      break;
    case "/prod/signals":
      data = { signals: [signal], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/signals/signal-1":
      data = signal;
      break;
    case "/prod/chats":
      data = { threads: [thread], total: 1 };
      break;
    case "/prod/chats/thread-1":
      data = thread;
      break;
    case "/prod/conversations/session-1":
      data = {
        sessionId: "session-1",
        agentId: "agent-1",
        agentName: "Smoke Agent",
        messages: [
          { type: "human", content: "Review the example", timestamp: now },
          { type: "ai", content: "**Approve this change?**", timestamp: now },
        ],
        totalMessages: 2,
        hasMore: false,
        createdAt: now,
        updatedAt: now,
      };
      break;
    default:
      throw new Error("Unhandled mocked API " + u.pathname);
  }
  return route.fulfill({ json: data });
});
const checks = [];
try {
  await page.goto("http://127.0.0.1:4181/#/jobs");
  await page.getByText("Smoke Job", { exact: true }).first().waitFor();
  checks.push("jobs list renders mocked job and agent");
  await page
    .getByRole("button", { name: "Create New Job", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  await dialog
    .getByPlaceholder("Analyze quarterly report")
    .fill("Created smoke");
  await dialog
    .getByPlaceholder(
      "Please analyze the quarterly sales data and provide insights on...",
    )
    .fill("Test prompt");
  await dialog.getByRole("button", { name: "Choose an agent" }).click();
  await page.getByRole("option", { name: "Smoke Agent" }).click();
  await dialog.getByRole("button", { name: "User Initiated" }).click();
  await page.getByRole("option", { name: "Scheduled", exact: true }).click();
  await dialog.getByLabel("Enable scheduling").check();
  await dialog
    .getByPlaceholder("daily at 9am, every 6 hours, weekly")
    .fill("daily at 9am");
  await dialog.getByRole("button", { name: "Create Job", exact: true }).click();
  await dialog.waitFor({ state: "hidden" });
  assert(requests.some((r) => r.method === "POST" && r.path === "/prod/jobs"));
  assert.equal(
    JSON.parse(
      requests.find((r) => r.method === "POST" && r.path === "/prod/jobs").body,
    ).schedule.pattern,
    "daily at 9am",
  );
  checks.push("scheduled create dialog submits schedule payload");
  const listRespond = page
    .getByRole("button", { name: "Respond", exact: true })
    .first();
  await listRespond.click();
  const listResponse = dialog.getByPlaceholder("Enter your response here...");
  const listSubmit = dialog.getByRole("button", {
    name: "Send Response",
    exact: true,
  });
  await listResponse.fill("Stale approval");
  await listSubmit.click();
  await dialog
    .getByText("This clarification is no longer pending.", { exact: false })
    .waitFor();
  assert.equal(await listResponse.inputValue(), "Stale approval");
  assert.equal(await listSubmit.isDisabled(), true);
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await dialog.waitFor({ state: "hidden" });
  checks.push(
    "list clarification conflict keeps its draft and disables repeat submission",
  );
  await page
    .getByRole("button", { name: "Respond", exact: true })
    .first()
    .click();
  await dialog.getByPlaceholder("Enter your response here...").fill("Approved");
  await dialog
    .getByRole("button", { name: "Send Response", exact: true })
    .click();
  await dialog.waitFor({ state: "hidden" });
  assert(
    requests.some(
      (r) =>
        r.method === "POST" &&
        r.path === "/prod/jobs/job-1/execute" &&
        JSON.parse(r.body).humanResponse === "Approved",
    ),
  );
  checks.push("human response dialog submits execution");
  await page.goto("http://127.0.0.1:4181/#/jobs?jobId=job-1");
  await page.getByRole("button", { name: "Back to Jobs" }).waitFor();
  await page.getByText("Approve this change?", { exact: true }).waitFor();
  await page.getByRole("tab", { name: "Execution Logs" }).click();
  await page.getByText("No execution logs available yet.").waitFor();
  assert.equal(
    await page.getByRole("heading", { name: "Clarification delivery" }).count(),
    0,
  );
  checks.push("detail chat history and execution logs tabs render");
  malformedReceipt = true;
  await page.reload();
  await page.getByText("Approve this change?", { exact: true }).waitFor();
  assert.equal(
    await page.getByRole("heading", { name: "Clarification delivery" }).count(),
    0,
  );
  const executeRequests = () =>
    requests.filter(
      ({ method, path }) =>
        method === "POST" && path === "/prod/jobs/job-1/execute",
    );
  const beforeFull = executeRequests().length;
  await page.getByRole("button", { name: "Provide Response" }).click();
  const fullDraft = dialog.getByPlaceholder("Enter your response here...");
  const fullSubmit = dialog.getByRole("button", { name: "Send Response" });
  await fullDraft.fill("Full approval");
  await fullSubmit.click();
  await dialog
    .getByText(
      "Copy your draft, export the history, and start a new session.",
      {
        exact: false,
      },
    )
    .waitFor();
  assert.equal(await fullDraft.inputValue(), "Full approval");
  assert.equal(await fullSubmit.isDisabled(), true);
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await dialog.waitFor({ state: "hidden" });
  assert.equal(executeRequests().length, beforeFull + 1);
  checks.push(
    "full clarification keeps its dialog draft and sends one request",
  );
  const beforeDetail = executeRequests().length;
  await page.getByRole("button", { name: "Provide Response" }).click();
  const responseInput = dialog.getByPlaceholder("Enter your response here...");
  const defaultSubmit = dialog.getByRole("button", {
    name: "Send Response",
    exact: true,
  });
  assert.equal(await defaultSubmit.isDisabled(), true);
  await responseInput.fill("Stale approval");
  await defaultSubmit.click();
  await dialog
    .getByText("This clarification is no longer pending.", { exact: false })
    .waitFor();
  assert.equal(await responseInput.inputValue(), "Stale approval");
  assert.equal(await defaultSubmit.isDisabled(), true);
  assert.deepEqual(JSON.parse(executeRequests().at(-1).body), {
    humanResponse: "Stale approval",
    expectedHandoverRevision: now,
  });
  await dialog.getByRole("button", { name: "Close", exact: true }).click();
  await dialog.waitFor({ state: "hidden" });
  assert.equal(executeRequests().length, beforeDetail + 1);
  checks.push(
    "a rejected clarification retains its draft and sends one request",
  );
  const beforeRetry = executeRequests().length;
  const fixture = JSON.parse(
    readFileSync(
      new URL("../fixtures/jobs-clarification.json", import.meta.url),
      "utf8",
    ),
  );
  const installFixture = async (messages) => {
    clarificationSurface = JSON.stringify(messages);
    await page.reload();
    await page.getByRole("button", { name: "Provide Response" }).waitFor();
  };
  if (a2ui) {
    const invalidComponent = structuredClone(fixture);
    invalidComponent[1].updateComponents.components[1].component = "Image";
    const invalidAction = structuredClone(fixture);
    invalidAction[1].updateComponents.components[2].action.event.name =
      "navigate";
    const invalidBinding = structuredClone(fixture);
    invalidBinding[1].updateComponents.components[2].action.event.context.response.path =
      "/other";
    for (const invalid of [
      fixture.slice(0, 1),
      invalidComponent,
      invalidAction,
      invalidBinding,
    ]) {
      await installFixture(invalid);
      await page.getByRole("button", { name: "Provide Response" }).click();
      await dialog.getByText("Your Response", { exact: true }).waitFor();
      await dialog
        .getByRole("button", { name: "Send Response", exact: true })
        .waitFor();
      assert.equal(
        await dialog
          .getByRole("button", { name: "Submit clarification" })
          .count(),
        0,
      );
      await dialog.getByRole("button", { name: "Cancel" }).click();
      await dialog.waitFor({ state: "hidden" });
      assert.equal(executeRequests().length, beforeRetry);
    }
  }
  await installFixture(
    producerCapture
      ? JSON.parse(producerCapture.clarificationSurface)
      : fixture,
  );
  if (a2ui) {
    await page.getByRole("button", { name: "Provide Response" }).click();
    const input = dialog.getByPlaceholder("Enter your response here...");
    const submit = dialog.getByRole("button", { name: "Submit clarification" });
    await input.fill("Stale approval");
    await submit.click();
    await dialog
      .getByText("This clarification is no longer pending.", { exact: false })
      .waitFor();
    assert.equal(await input.inputValue(), "Stale approval");
    assert.equal(await submit.isDisabled(), true);
    assert.equal(executeRequests().length, beforeRetry + 1);
    await dialog.getByRole("button", { name: "Close", exact: true }).click();
    await dialog.waitFor({ state: "hidden" });
    await page.reload();
  }
  const beforeAccepted = executeRequests().length;
  await page.getByRole("button", { name: "Provide Response" }).click();
  await dialog
    .getByText(a2ui ? "Agent clarification" : "Your Response", { exact: true })
    .waitFor();
  await dialog
    .getByPlaceholder("Enter your response here...")
    .fill("Detail approval");
  if (a2ui) await capture(page, "jobs-a2ui-clarification");
  await dialog
    .getByRole("button", {
      name: a2ui ? "Submit clarification" : "Send Response",
      exact: true,
    })
    .press("Enter");
  await dialog.waitFor({ state: "hidden" });
  assert.deepEqual(
    executeRequests()
      .slice(beforeAccepted)
      .map(({ body }) => JSON.parse(body)),
    [{ humanResponse: "Detail approval", expectedHandoverRevision: now }],
  );
  await page.reload();
  await page.getByText("completed", { exact: true }).first().waitFor();
  await page.getByRole("heading", { name: "Clarification delivery" }).waitFor();
  await page
    .getByText("Queue acknowledgement unresolved", { exact: true })
    .waitFor();
  await page.getByText("admission-17", { exact: true }).waitFor();
  await page.getByText("worker-message-17", { exact: true }).waitFor();
  await page.getByText("2026-11-28T21:00:01.000Z", { exact: true }).waitFor();
  assert.equal(
    await page
      .getByText("Acknowledged SQS message ID", { exact: true })
      .count(),
    0,
  );
  assert.equal(
    await page
      .getByText("internal response must not appear", { exact: true })
      .count(),
    0,
  );
  queueAcknowledged = true;
  await page.reload();
  await page.getByText("Queue acknowledged", { exact: true }).waitFor();
  await page.getByText("sender-message-17", { exact: true }).waitFor();
  await page.getByText("worker-message-17", { exact: true }).waitFor();
  checks.push(
    "clarification delivery separates worker observations, acknowledgement, and job status",
  );
  assert.equal(
    await page.getByRole("button", { name: "Provide Response" }).count(),
    0,
  );
  assert.equal(executeRequests().length, beforeAccepted + 1);
  checks.push("detail response submits once and reload reflects server state");
  checks.push(
    a2ui
      ? "A2UI fixture renders and incomplete, unsupported, or misbound input falls back"
      : "standard build ignores a valid A2UI fixture",
  );
  await page.getByRole("button", { name: "Back to Jobs" }).click();
  await page.getByText("Job Management", { exact: true }).waitFor();
  checks.push("detail navigation returns to jobs list");

  assert.equal(errors.length, 0, errors.join("\n"));
  assert.equal(blocked.length, 0, blocked.join("\n"));
  console.log(
    JSON.stringify(
      {
        status: "pass",
        checks,
        errors,
        requests,
        externalRequestsBlocked: blocked,
      },
      null,
      2,
    ),
  );
  await capture(page, "jobs");
} finally {
  await browser.close();
  server.kill();
}
