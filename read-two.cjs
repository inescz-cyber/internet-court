const { createClient } = require("genlayer-js");
const chains = require("genlayer-js/chains");
const CONTRACT = "0x24Dac525620FEf55A65508B6F26Bf6B2DE03516b";
function replacer(_k, v) {
  if (typeof v === "bigint") return v.toString() + "n";
  if (v instanceof Map) return Object.fromEntries(v);
  return v;
}
(async () => {
  const client = createClient({ chain: chains.studionet });
  const count = await client.readContract({ address: CONTRACT, functionName: "get_bounty_count", args: [] });
  console.log("count:", String(count));
  const b = await client.readContract({ address: CONTRACT, functionName: "get_bounty", args: [2] });
  console.log("bounty 2:", JSON.stringify(b, replacer, 2));
})().catch((e) => { console.error("ERROR:", e.message); process.exit(1); });
