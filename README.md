# Internet Court × GenLayer × Kleros — BountyJudge Appeal Demo

**Mission:** GenLayer Portal, Builders Working Group — Internet Court:
Partner Demo Lab (ends Nov 30, 2026, 300 pts).

**One line:** GenLayer's AI jury is the first-instance judge for a bounty
dispute; a disputed verdict escalates to a Kleros human jury for appeal,
and the Kleros ruling executes back on GenLayer.

## The flow

```
Poster creates bounty (GEN locked in escrow)      GenLayer / Studionet
        │
Hunter submits deliverable + evidence URL          GenLayer / Studionet
        │
GenLayer AI jury judges (strict_eq JSON verdict)   GenLayer / Studionet
        │  status "judged" — escrow stays locked
        ├─ no appeal → finalize_bounty pays per GenLayer verdict
        │
        └─ appeal → relay creates a Kleros dispute
                        │
                   Kleros Court V2, Agentic Commerce Court (id 8)
                   Arbitrum Sepolia — 5 jurors, ~1–2h to a ruling
                   ruling 1 = refund poster, 2 = pay hunter
                        │
                   relay reads the ruling on-chain
                        │
                   resolve_appeal executes it on GenLayer
```

## Why this partner, why this court

- **Kleros** is an Internet Court consortium member (appeals layer).
- **Agentic Commerce Court (id 8)** is the live court for agent commerce:
  verified 2026-11-26 via the Kleros CLI — 152 active disputes, disputes
  created 2026-11-25 were ruled and executed the same day (~1h), 5 jurors,
  fee 0.00027 ETH/juror. The General Court (id 1) has 0 staked jurors and
  43 stuck disputes — it cannot rule on testnet. Court 8 is the one that
  actually resolves.
- **No custom arbitrable deployment needed.** Disputes are created through
  Kleros's already-deployed, whitelisted `DisputeResolver`
  (`0xed31bEE8b1F7cE89E93033C0d3B2ccF4cEb27652`) — it registers the dispute
  template on the fly and calls `KlerosCore.createDispute`. This sidesteps
  the V2 arbitrable-whitelisting requirement for custom contracts.
- **Arbitration cost** (court 8, 5 jurors, Classic kit): **0.00135 ETH**
  on Arbitrum Sepolia testnet. Verified by `arbitrationCost` eth_call.
  extraData encoding is `abi.encode(uint256 court, uint256 minJurors,
  uint256 kit)` — verified empirically (the packed-uint96 encoding in some
  Kleros docs returns the wrong court's fee on this deployment).

## Steward fix (v2, 2026-12-05) — appeal window + authorized relay

The Portal steward asked (submission 47db2e87, respond by Dec 16, 2026):
enforce an appeal window before payout, restrict appeal creation and
resolution to a verified Kleros result or an authorized relay path, and add
direct-call tests showing forged disputes, forged rulings, and premature
finalization cannot redirect the reward. v2 implements all three:

1. **Appeal window enforced before payout (48h).** `judge_bounty` records
   `judged_at` (unix seconds, GenVM-pinned transaction datetime — the
   proven `_now_unix` helper from BountyJudge). `finalize_bounty` reverts
   with "Appeal window is still open" until `judged_at + 48h`. A premature
   finalization cannot pay out. `appeal_bounty` also requires the window
   to still be open ("Appeal window has closed" after it lapses), so a
   late appeal cannot block payout indefinitely.
2. **Relay-only appeal creation and resolution, bound to the recorded
   dispute.** The contract stores an `owner` and a `relay` (both =
   deployer at deployment). `appeal_bounty` and `resolve_appeal` check
   the caller against `relay` FIRST (before any state check) and revert
   for anyone else. There is no way to forge a dispute id or a ruling:
   the contract only accepts those values from the relay, and the relay
   only submits values it read on-chain from Kleros
   (DisputeResolver.disputes + KlerosCore.currentRuling). v3 adds the
   binding: `resolve_appeal` takes the Kleros dispute id as well as the
   ruling and reverts ("Ruling does not match the recorded dispute")
   unless it equals the dispute id recorded by `appeal_bounty` — a
   ruling from a different dispute cannot be applied, even by the
   relay. The owner can rotate the relay with `set_relay` (owner-only,
   address validated). New views: `get_owner`, `get_relay`,
   `get_appeal_window_seconds`; `get_bounty` / `get_all_bounties` also
   expose `judged_at` and `appeal_deadline`.
3. **Direct-call security tests.** `tests/direct/` now has 34 tests, all
   passing (0 xfailed). The three attacks are called DIRECTLY against
   the contract and must revert: forged dispute by hunter / poster /
   stranger, forged ruling by hunter / stranger (including the relay
   check firing before the status check), premature finalization
   (immediately after judging, and 1s before the window closes), and
   appeal after the window closed. v3 adds: ruling with a wrong dispute
   id (including 0) reverts, ruling with the recorded dispute id
   succeeds, and an "accepted" verdict listing failed rubric items
   reverts in `judge_bounty`. The honest paths are tested too
   (relay appeal + resolve, finalize after the window, relay rotation).
   Bonus fix: the judge path now works in Direct Mode — the LLM mock is
   double-encoded (see the test module docstring), so the 5 formerly
   xfailed judge tests are real passes. Run: `pytest tests/ -q`.

Deployed v2 on Studionet: `0x2aebA5ea85966Fed27577040369f117413Bf8E8f`
(deploy tx `0x5d7830b80ae44970294663f8f2e16b6ef83923e54cb2a93ca1efba5fdcfe7b69`,
FINALIZED, Consensus Accepted; deployer
`0x283657b980aB88B8A39eBD9e070d301d116d640E`, fee ~0.1 GEN).
The relay must sign with the deployer keystore (see relay/relay.js).
Frontend: set `VITE_CONTRACT_ADDRESS` to the v2 address (see
frontend/.env.example) and rebuild/redeploy the site so the demo uses v2.
Resubmit draft: `internet-court-v2-resubmit.md`.

v3 (steward review 2026-12-06, deadline 20 Dec 2026): contract source
`contracts/AppealableBountyJudge.py` (20,429 bytes, sha256
`7391c3a38fe24623e5c4d4fd56ab29632588fa1c0632cc2711c1a050930273f8`),
34 direct-call tests passing. DEPLOYED 6 Dec 2026 ~20:24 WIB on Studionet:
`0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee` (deploy tx
`0x681761a90c88f0d812f989063df158dd4a530c8189c281bfb5b88f016c89fd6c`,
fee ~0.1 GEN). After deploy, update the Studio source to this file, the frontend
`VITE_CONTRACT_ADDRESS` to the v3 address, and this README's Links
section (it still points at the v1 Studio address).

## Contracts

| Piece | Chain | Address / file |
|---|---|---|
| AppealableBountyJudge v3 (GenVM v0.4) | GenLayer Studionet (61999) | `0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee` |
| AppealableBountyJudge v2 (GenVM v0.4) | GenLayer Studionet (61999) | `0x2aebA5ea85966Fed27577040369f117413Bf8E8f` |
| AppealableBountyJudge v1 (superseded) | GenLayer Studionet (61999) | `0x24Dac525620FEf55A65508B6F26Bf6B2DE03516b` |
| KlerosCore (V2 proxy) | Arbitrum Sepolia (421614) | `0xE8442307d36e9bf6aB27F1A009F95CE8E11C3479` |
| DisputeResolver | Arbitrum Sepolia (421614) | `0xed31bEE8b1F7cE89E93033C0d3B2ccF4cEb27652` |
| Dispute template (JSON) | — | `contracts/BountyJudgeAppeal.template.json` |
| Dispute policy | — | `POLICY.md` |

GenLayer contract source: `contracts/AppealableBountyJudge.py`.
Direct-mode tests: `tests/` — 29 passed, 0 xfailed (see the steward-fix
section above; judge path now works in Direct Mode via the double-encoded
LLM mock).

## Relay

`relay/relay.js` (Node, ethers v6 + genlayer CLI + genlayer-js SDK).

```
# one-time: fund the relay key with ~0.01 Arbitrum Sepolia testnet ETH
export ARBITRUM_SEPOLIA_PRIVATE_KEY=<testnet-only key>
export GENLAYER_CONTRACT=0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee

node relay.js cost                 # arbitration cost (0.00135 ETH)
node relay.js status <bountyId>    # GenLayer + Kleros state
node relay.js appeal <bountyId>    # create Kleros dispute + record appeal
node relay.js resolve <bountyId>   # read Kleros ruling, execute on GenLayer
node relay.js finalize <bountyId>  # no appeal: pay per GenLayer verdict
```

`relay/genlayer-write.js` — payable GenLayer writes via the genlayer-js
SDK (the `genlayer` CLI has no `--value` flag). It decrypts the
bountyjudge-deployer keystore in memory; the private key is never printed.

`relay/verify-kleros.js` and `relay/verify-extradata.js` — the live
verifications behind the numbers above (court list, dispute 219, fee
encoding). Re-run them any time to re-check the court.

## Demo run (testnet)

1. Create a bounty (1 GEN reward) on Studionet:
   `node relay/genlayer-write.js <contract> create_bounty 1 "Build a landing page" "1) Page renders. 2) Has a signup form. 3) Loads in under 2s."`
2. Submit a deliverable (a second account / the hunter):
   `genlayer write <contract> submit_deliverable --args 0 "Landing page built." "https://example.com/landing"`
3. Judge: `genlayer write <contract> judge_bounty --args 0` → status "judged".
4. Appeal: `node relay.js appeal 0` → Kleros dispute created (tx hash +
   case URL printed), GenLayer status "appealed".
5. Wait ~1–2h for the Kleros jurors. `node relay.js status 0` to poll.
6. Resolve: `node relay.js resolve 0` → Kleros ruling executes on GenLayer.

## Trust model (demo)

GenLayer cannot read Arbitrum, so the relay is a trusted off-chain bridge.
It reads the Kleros ruling **on-chain** (DisputeResolver.disputes +
KlerosCore.currentRuling) before submitting it to GenLayer, and prints
every transaction hash so each step is independently verifiable. A
production version would verify the ruling with a light client or an
attestation instead of trusting the relayer.

## Budget

Zero. Testnet only — GenLayer Studionet (gasless) + Arbitrum Sepolia
testnet ETH (free faucet). No mainnet, no paid services.

## Links

- Kleros Court V2 docs: https://docs.kleros.io
- KlerosCore (Arbitrum Sepolia): https://sepolia.arbiscan.io/address/0xE8442307d36e9bf6aB27F1A009F95CE8E11C3479
- DisputeResolver (Arbitrum Sepolia): https://sepolia.arbiscan.io/address/0xed31bEE8b1F7cE89E93033C0d3B2ccF4cEb27652
- GenLayer contract (Studionet): https://studio.genlayer.com (contract 0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee)
- BountyJudge repo: https://github.com/inescz-cyber/genlayer-project
