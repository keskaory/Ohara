import assert from "node:assert/strict";
import test from "node:test";
import { libraryReady } from "./app/health.ts";

test("library requires a healthy response", async (t) => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ status: "ok" }));
  assert.equal(await libraryReady(), true);
  fetch.mock.mockImplementation(async () => Response.json({ status: "ok" }, { status: 503 }));
  assert.equal(await libraryReady(), false);
  fetch.mock.mockImplementation(async () => new Response("invalid json"));
  assert.equal(await libraryReady(), false);
  fetch.mock.mockImplementation(async () => { throw new TypeError("offline"); });
  assert.equal(await libraryReady(), false);
});
