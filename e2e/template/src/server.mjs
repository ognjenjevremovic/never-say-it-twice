import { createServer } from "node:http";
import { listOrders } from "./api/orders.mjs";
import { banner } from "./web/banner.mjs";

const port = Number(process.env.PORT ?? 3000);

createServer((req, res) => {
  if (req.url === "/orders") {
    res.setHeader("content-type", "application/json");
    res.end(JSON.stringify(listOrders()));
    return;
  }
  res.end(banner("Demo Shop"));
}).listen(port, () => console.log(`Listening on http://localhost:${port}`));
