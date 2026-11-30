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
  for (const id of [0, 1]) {
    try {
      const b = await client.readContract({ address: CONTRACT, functionName: "get_bounty", args: [id] });
      console.log("get_bounty(" + id + "):", JSON.stringify(b, replacer, 2).slice(0, 1200));
    } catch (e) {
      console.log("get_bounty(" + id + ") ERROR:", e.message.split("\n")[0]);
    }
  }
})().catch((e) => { console.error("ERROR:", e.message); process.exit(1); });
