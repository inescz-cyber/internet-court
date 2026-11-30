/* Read-only Studionet check for the Internet Court frontend.
 * No keys, no signing — validates that the Studionet RPC serves contract
 * reads (get_bounty_count / get_all_bounties), the exact calls the
 * frontend makes on load. Run: node read-test.cjs */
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
  console.log("rpc:", chains.studionet.rpcUrls.default.http[0]);
  const count = await client.readContract({
    address: CONTRACT,
    functionName: "get_bounty_count",
    args: [],
  });
  console.log("get_bounty_count:", String(count));
  const all = await client.readContract({
    address: CONTRACT,
    functionName: "get_all_bounties",
    args: [],
  });
  console.log("get_all_bounties:", JSON.stringify(all, replacer, 2).slice(0, 3000));
})().catch((e) => {
  console.error("ERROR:", e.message);
  process.exit(1);
});
