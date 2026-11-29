import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import { createServer } from "../../frontend/node_modules/vite/dist/node/index.js";

process.env.VITE_A2UI_PROTOTYPE = "1";
const server = await createServer({
  root: fileURLToPath(new URL("../../frontend", import.meta.url)),
  server: { host: "127.0.0.1", port: 4183, strictPort: true },
});
await server.listen();

const version = "v0.9.1";
const surfaceId = "plan-review";
const surface = [
  {
    version,
    createSurface: {
      surfaceId,
      catalogId:
        "https://a2ui.org/specification/v0_9/catalogs/basic/catalog.json",
      sendDataModel: false,
    },
  },
  {
    version,
    updateComponents: {
      surfaceId,
      components: [
        { id: "root", component: "Text", text: "Notes for the agent" },
      ],
    },
  },
];
let browser;
try {
  browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_EXECUTABLE_PATH,
    args: JSON.parse(process.env.CHROMIUM_ARGS_JSON || "[]"),
    headless: true,
  });
  const page = await browser.newPage();
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  const reviewUrl = "http://127.0.0.1:4183/prototypes/plan-review.html";
  for (const response of [
    { status: 503 },
    { status: 200, contentType: "text/html", body: "<p>Not the plan</p>" },
    { json: { summary: "Plan without a revision" } },
  ]) {
    await page.route("**/prototype/plan", (route) => route.fulfill(response));
    await page.goto(reviewUrl);
    await page.getByText("Could not load the plan review").waitFor();
    assert.equal(
      await page.getByRole("button", { name: "Approve" }).count(),
      0,
    );
    await page.unrouteAll();
  }
  for (const scenario of [
    { decision: "approve", name: "Approve", outcome: "Plan approved." },
    {
      decision: "request_changes",
      name: "Request changes",
      outcome: "Changes requested.",
    },
    {
      decision: "approve",
      name: "Approve",
      outcome: "The plan changed.",
      stale: true,
    },
    {
      decision: "approve",
      name: "Approve",
      outcome: "Reviewer access denied.",
      denied: true,
    },
    {
      decision: "request_changes",
      name: "Request changes",
      outcome: "Changes requested.",
      agentFields: true,
    },
    {
      decision: "request_changes",
      name: "Request changes",
      outcome: "Changes requested.",
      invalid: true,
    },
  ]) {
    let recorded;
    let attempts = 0;
    const suppliedSurface = structuredClone(surface);
    if (scenario.agentFields) {
      Object.assign(suppliedSurface[1].updateComponents.components[0], {
        action: {
          event: { name: "approve", context: { revision: "agent-revision" } },
        },
        revision: "agent-revision",
      });
    }
    await page.route("**/prototype/plan", (route) =>
      route.fulfill({
        json: {
          revision: "review-17",
          summary: "Verify the recovery procedure.",
          surface: JSON.stringify(
            scenario.invalid ? suppliedSurface.slice(0, 1) : suppliedSurface,
          ),
        },
      }),
    );
    await page.route("**/prototype/plan-decision", (route) => {
      attempts += 1;
      const submitted = route.request().postDataJSON();
      assert.deepEqual(submitted, {
        decision: scenario.decision,
        revision: "review-17",
        notes: "Keep the recovery evidence.",
      });
      // The test server owns reviewer eligibility and the current revision.
      const reviewerAllowed = !scenario.denied;
      const currentRevision = scenario.stale ? "review-18" : "review-17";
      if (!reviewerAllowed) return route.fulfill({ status: 403 });
      if (submitted.revision !== currentRevision || recorded)
        return route.fulfill({ status: 409 });
      recorded = submitted.decision;
      return route.fulfill({ status: 204 });
    });
    await page.goto(reviewUrl);
    await page.getByText("Verify the recovery procedure.").waitFor();
    const draft = page.getByRole("textbox", {
      name: scenario.invalid ? "Review notes" : "Notes for the agent",
    });
    await draft.fill("Keep the recovery evidence.");
    const action = page.getByRole("button", {
      name: scenario.name,
      exact: true,
    });
    await action.click();
    await page
      .getByText(scenario.outcome, { exact: !scenario.stale })
      .waitFor();
    assert.equal(await draft.inputValue(), "Keep the recovery evidence.");
    assert.equal(await action.isDisabled(), true);
    assert.equal(attempts, 1);
    assert.equal(
      recorded,
      scenario.denied || scenario.stale ? undefined : scenario.decision,
    );
    await page.unrouteAll();
  }
  assert.deepEqual(pageErrors, []);
  console.log(
    "Passed plan review: load errors, approve, changes requested, stale draft, denied reviewer, agent authority boundary and conventional fallback.",
  );
} finally {
  await browser?.close();
  await server.close();
}
