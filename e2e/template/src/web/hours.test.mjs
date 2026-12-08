import { test } from "node:test";
import assert from "node:assert/strict";
import { hourOf } from "./hours.mjs";

test("shows the hour the shop opens", () => {
  assert.equal(hourOf("2026-03-02T08:15:00Z"), "08:00");
});
