import { test } from "node:test";
import assert from "node:assert/strict";
import { getOrder, listOrders } from "./orders.mjs";

test("lists the open orders", () => {
  assert.equal(listOrders().length, 2);
});

test("finds an order by id", () => {
  assert.deepEqual(getOrder("o-1").items, ["tea"]);
  assert.equal(getOrder("missing"), null);
});
