// Run with both local servers up. Neither probe creates a conversation or requires credentials.
import assert from "node:assert/strict";
import test from "node:test";

const base = "http://localhost:3000/api/v1";

test("next dev forwards slashless GET and POST requests without redirects", async () => {
  const prices = await fetch(`${base}/pricing?region=GB`, { redirect: "manual" });
  assert.equal(prices.status, 200);
  assert.equal((await prices.json()).currency, "GBP");

  const missing = await fetch(`${base}/conversations`, {
    method: "POST",
    redirect: "manual",
    headers: { "Content-Type": "application/json", "X-CiteHandoff-Workspace": "missing" },
    body: "{}",
  });
  assert.equal(missing.status, 404);
  assert.equal((await missing.json()).error.code, "workspace_not_found");
});
