import { capture } from "./artifacts.mjs";
import { chromium } from "playwright";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
const server = spawn(
  process.execPath,
  [
    "node_modules/vite/bin/vite.js",
    "preview",
    "--host",
    "127.0.0.1",
    "--port",
    "4178",
  ],
  {
    cwd: fileURLToPath(new URL("../../frontend", import.meta.url)),
    stdio: "ignore",
  },
);
for (let i = 0; i < 100; i++) {
  try {
    await fetch("http://127.0.0.1:4178");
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
let sendAttempts = 0,
  releaseSend;
let threadStatus = "awaiting_human";
let conversationMessages = [
  {
    type: "ai",
    content: "**Choose an option:**\n1. Summary\n2. Details",
    timestamp: new Date().toISOString(),
  },
];
let jobStatus = "interrupted";
const checks = [];
page.on("pageerror", (e) => errors.push(e.message));
const now = new Date().toISOString();
let jobRevision = now;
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
  status: "awaiting_human",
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
    body: route.request().postDataJSON(),
  });
  if (u.pathname === "/prod/chats/thread-1/messages") {
    sendAttempts++;
    if (sendAttempts === 1)
      return route.fulfill({ status: 500, json: { error: "Mocked failure" } });
    const message = route.request().postDataJSON().message;
    await new Promise((resolve) => (releaseSend = resolve));
    conversationMessages = [
      ...conversationMessages,
      { type: "human", content: message, timestamp: now },
      { type: "ai", content: "Continuation accepted", timestamp: now },
    ];
    threadStatus = "idle";
    return route.fulfill({
      json: {
        threadId: "thread-1",
        sessionId: "session-1",
        status: "busy",
        message: "Accepted",
      },
    });
  }
  if (u.pathname === "/prod/jobs/job-1/execute") {
    if (
      route.request().postDataJSON().humanResponse === "Stale clarification"
    ) {
      jobRevision = new Date(Date.parse(now) + 1000).toISOString();
      return route.fulfill({
        status: 409,
        json: { error: "Clarification is no longer pending" },
      });
    }
    if (route.request().postDataJSON().humanResponse === "Full clarification") {
      jobStatus = "error";
      return route.fulfill({
        status: 422,
        json: { error: "Conversation is full" },
      });
    }
    jobStatus = "completed";
    conversationMessages = [
      ...conversationMessages,
      {
        type: "human",
        content: route.request().postDataJSON().humanResponse,
        timestamp: now,
      },
      { type: "ai", content: "Job continuation accepted", timestamp: now },
    ];
    return route.fulfill({
      json: {
        status: "completed",
        result: "Job continuation accepted",
        sessionId: "session-1",
      },
    });
  }
  let data;
  switch (u.pathname) {
    case "/prod/agents":
      data = { agents: [agent], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/jobs":
      data = { jobs: [job], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/jobs/job-1":
      data = {
        ...job,
        status: jobStatus,
        requiresAction: jobStatus === "interrupted",
        updatedAt: jobRevision,
      };
      break;
    case "/prod/signals":
      data = { signals: [signal], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/signals/signal-1":
      data = signal;
      break;
    case "/prod/chats":
      data = { threads: [{ ...thread, status: threadStatus }], total: 1 };
      break;
    case "/prod/chats/thread-1":
      data = { ...thread, status: threadStatus };
      break;
    case "/prod/conversations/session-1":
      data = {
        sessionId: "session-1",
        agentId: "agent-1",
        agentName: "Smoke Agent",
        messages: conversationMessages,
        totalMessages: conversationMessages.length,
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
try {
  await page.goto("http://127.0.0.1:4178/#/chat/thread-1");
  const composer = page.getByPlaceholder("Answer the agent's question...");
  await composer.waitFor();
  await page.getByText("Choose an option:", { exact: true }).waitFor();
  assert.equal(await composer.isEnabled(), true);
  checks.push("awaiting-human question renders and composer is enabled");
  await composer.fill("2");
  await composer.press("Shift+Enter");
  await composer.type("More detail");
  assert.equal(sendAttempts, 0);
  assert.equal(await composer.inputValue(), "2\nMore detail");
  checks.push("Shift+Enter inserts newline without submitting");
  await composer.press("Enter");
  await page
    .getByRole("button", { name: "Send message", exact: true })
    .waitFor({ state: "visible" });
  await page.waitForFunction(
    () => !document.querySelector("textarea").disabled,
  );
  assert.equal(await composer.inputValue(), "2\nMore detail");
  assert.equal(await page.locator(".chat-bubble-human").count(), 0);
  checks.push("failed send retains draft and rolls back optimistic human turn");
  await composer.press("Enter");
  await page.waitForFunction(() => document.querySelector("textarea").disabled);
  await page
    .locator(".chat-bubble-human")
    .getByText("2", { exact: false })
    .waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "Send message", exact: true })
      .isDisabled(),
    true,
  );
  assert.equal(sendAttempts, 2);
  releaseSend();
  await page.getByText("Continuation accepted", { exact: true }).waitFor();
  await page.waitForFunction(
    () => !document.querySelector("textarea").disabled,
  );
  assert.equal(await page.locator("textarea").first().inputValue(), "");
  assert.deepEqual(
    requests.filter((r) => r.path.endsWith("/messages")).map((r) => r.body),
    [{ message: "2\nMore detail" }, { message: "2\nMore detail" }],
  );
  checks.push(
    "retry posts typed message, optimistic turn locks composer, polling restores ready state",
  );
  await page.goto("http://127.0.0.1:4178/#/jobs?jobId=job-1");
  const jobComposer = page.getByPlaceholder("Answer the agent's question...");
  await jobComposer.waitFor();
  await jobComposer.fill("Stale clarification");
  await jobComposer.press("Enter");
  await page
    .getByRole("alert")
    .filter({ hasText: "This clarification is no longer pending." })
    .waitFor();
  assert.equal(await jobComposer.inputValue(), "Stale clarification");
  assert.equal(
    await page.getByRole("button", { name: "Send message" }).isDisabled(),
    true,
  );
  await jobComposer.press("Enter");
  assert.equal(
    requests.filter((r) => r.path === "/prod/jobs/job-1/execute").length,
    1,
  );
  await page.reload();
  await jobComposer.waitFor();
  assert.equal(await jobComposer.inputValue(), "");
  await jobComposer.fill("Approve details");
  await jobComposer.press("Enter");
  await page.getByText("Job continuation accepted", { exact: true }).waitFor();
  await page.reload();
  const freshJobComposer = page.getByPlaceholder(/^Message /);
  await freshJobComposer.fill("Fresh job prompt");
  await Promise.all([
    page.waitForResponse((response) =>
      response.url().endsWith("/jobs/job-1/execute"),
    ),
    freshJobComposer.press("Enter"),
  ]);
  assert.deepEqual(
    requests
      .filter((r) => r.path === "/prod/jobs/job-1/execute")
      .map((r) => r.body),
    [
      { humanResponse: "Stale clarification", expectedHandoverRevision: now },
      {
        humanResponse: "Approve details",
        expectedHandoverRevision: jobRevision,
      },
      { humanResponse: "Fresh job prompt" },
    ],
  );
  checks.push(
    "a stale inline clarification retains its draft, blocks resending and requires reopening",
    "interrupted job chat sends a revision and fresh job chat omits it",
  );
  jobStatus = "interrupted";
  conversationMessages = Array.from({ length: 16 }, (_, index) => ({
    type: index % 2 === 0 ? "human" : "ai",
    content:
      index === 0 ? "Earlier **Markdown** — 保留" : `Stored turn ${index + 1}`,
    timestamp: now,
  }));
  await page.reload();
  await page.getByText("Stored turn 16", { exact: true }).waitFor();
  await jobComposer.fill("Full clarification");
  await jobComposer.press("Enter");
  await page
    .getByRole("alert")
    .filter({
      hasText: "Copy your draft, export the history, and start a new session.",
    })
    .waitFor();
  assert.equal(await jobComposer.inputValue(), "Full clarification");
  assert.equal(await jobComposer.isEnabled(), true);
  assert.equal(
    await page.getByRole("button", { name: "Send message" }).isDisabled(),
    true,
  );
  await jobComposer.press("Enter");
  assert.equal(
    requests.filter((r) => r.body?.humanResponse === "Full clarification")
      .length,
    1,
  );
  const beforeDownload = requests.length;
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download history" }).click(),
  ]);
  assert.equal(download.suggestedFilename(), "job-conversation.json");
  assert.deepEqual(
    JSON.parse(await readFile(await download.path(), "utf8")),
    conversationMessages,
  );
  assert.equal(await jobComposer.inputValue(), "Full clarification");
  assert.equal(requests.length, beforeDownload);
  checks.push(
    "full inline clarification keeps its editable draft and blocks resending",
    "Jobs downloads all stored turns and omits the draft using the loaded history",
  );
  assert.deepEqual(errors, []);
  assert.deepEqual(blocked, []);
  console.log(
    JSON.stringify(
      {
        status: "pass",
        checks,
        pageErrors: errors,
        externalRequests: blocked,
        requests,
      },
      null,
      2,
    ),
  );
  await capture(page, "chat");
} finally {
  await browser.close();
  server.kill();
}
