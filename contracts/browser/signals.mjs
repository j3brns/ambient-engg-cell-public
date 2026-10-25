import { capture } from "./artifacts.mjs";
import { chromium } from "playwright";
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
    "4184",
  ],
  {
    cwd: fileURLToPath(new URL("../../frontend", import.meta.url)),
    stdio: "ignore",
  },
);
for (let i = 0; i < 100; i++) {
  try {
    await fetch("http://127.0.0.1:4184");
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
page.on("pageerror", (e) => errors.push(e.message));
const now = new Date().toISOString();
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
  if (u.pathname === "/prod/signals" && route.request().method() === "POST")
    return route.fulfill({
      json: { ...signal, ...route.request().postDataJSON() },
    });
  if (
    u.pathname === "/prod/signals/signal-1" &&
    route.request().method() === "PUT"
  )
    return route.fulfill({
      json: { ...signal, ...route.request().postDataJSON() },
    });
  let data;
  switch (u.pathname) {
    case "/prod/agents":
      data = { agents: [agent], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/jobs":
      data = { jobs: [job], total: 1, page: 1, pageSize: 100 };
      break;
    case "/prod/jobs/job-1":
      data = job;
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
  await page.goto("http://127.0.0.1:4184/#/signals");
  await page.getByText("Smoke Signal", { exact: true }).waitFor();
  checks.push("signal table renders fixture and active state");
  await page
    .getByRole("button", { name: "Create New Signal", exact: true })
    .click();
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  await dialog.getByRole("textbox").first().fill("Created signal");
  await dialog.getByRole("button", { name: "Choose an agent" }).click();
  await page.getByRole("option", { name: "Smoke Agent" }).click();
  assert.equal(
    await dialog.getByRole("textbox").nth(3).inputValue(),
    "smoke-uploads",
  );
  await dialog
    .getByRole("button", { name: "Create Signal", exact: true })
    .click();
  await dialog.waitFor({ state: "hidden" });
  const created = requests.find(
    (r) => r.method === "POST" && r.path === "/prod/signals",
  ).body;
  assert.equal(created.signalName, "Created signal");
  assert.equal(created.agentId, "agent-1");
  assert.equal(created.autoExecute, false);
  assert.equal(created.configuration.bucketName, "smoke-uploads");
  checks.push(
    "create signal preserves default manual mode and managed bucket request",
  );
  await page.getByRole("checkbox").last().check();
  await page.getByRole("button", { name: "Edit Selected" }).click();
  await dialog.waitFor();
  assert.equal(
    await dialog.getByRole("textbox").first().inputValue(),
    "Smoke Signal",
  );
  await dialog.getByRole("textbox").first().fill("Edited signal");
  await dialog.getByRole("button", { name: "Save Changes" }).click();
  await dialog.waitFor({ state: "hidden" });
  const edited = requests.find(
    (r) => r.method === "PUT" && r.body?.signalName === "Edited signal",
  ).body;
  assert.equal(edited.autoExecute, false);
  assert.equal("agentId" in edited, false);
  checks.push("edit prefill and accepted update fields preserved");
  await page.getByText("Smoke Signal", { exact: true }).click();
  await page.getByRole("button", { name: "Back to Signals" }).waitFor();
  assert.match(page.url(), /signalId=signal-1/);
  checks.push("signal detail URL and back navigation preserved");
  await page.getByRole("button", { name: "Back to Signals" }).click();
  await page
    .getByRole("button", { name: "Create New Signal", exact: true })
    .waitFor();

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
  await capture(page, "signals");
} finally {
  await browser.close();
  server.kill();
}
