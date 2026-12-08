// Orders kept in memory: enough for a demo shop.
const orders = new Map([
  ["o-1", { id: "o-1", items: ["tea"], status: "open" }],
  ["o-2", { id: "o-2", items: ["cake", "tea"], status: "open" }],
]);

export function listOrders() {
  return [...orders.values()];
}

export function getOrder(id) {
  return orders.get(id) ?? null;
}
