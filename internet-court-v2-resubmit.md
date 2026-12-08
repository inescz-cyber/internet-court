# Internet Court — Steward Response (v2) — Resubmit Draft

Submission ID `47db2e87` (Internet Court, Builder / Projects). Status: ACTION NEEDED.
Steward deadline: respond by **Dec 16, 2026**, or the submission is rejected automatically.
This draft is for the Portal **Resubmit** step. DO NOT submit without the user's explicit YA.

## What the steward asked (verbatim)

> "Please enforce an appeal window before payout and restrict appeal creation and resolution to a verified Kleros result or an authorized relay path. Add direct-call tests showing forged disputes, forged rulings, and premature finalization cannot redirect the reward."

## What changed (v2)

Contract: `contracts/AppealableBountyJudge.py` (repo `inescz-cyber/genlayer-project`,
Internet Court copy in `~/workspace/genlayer/internet-court-repo/`).

1. **Appeal window enforced before payout (48h).** `judge_bounty` records
   `judged_at` (unix seconds from the GenVM-pinned transaction datetime —
   the proven `_now_unix` helper from BountyJudge). `finalize_bounty`
   reverts with "Appeal window is still open" until
   `judged_at + APPEAL_WINDOW_SECONDS` (48h = 172800s). `appeal_bounty`
   also requires the window to still be open ("Appeal window has closed"
   after it lapses), so a late appeal cannot block payout indefinitely.
2. **Relay-only appeal creation and resolution.** The contract stores
   `owner` and `relay` (both = deployer at deployment).
   `appeal_bounty` and `resolve_appeal` check the caller against `relay`
   FIRST (before any state check) and revert for anyone else. There is no
   way to forge a dispute id or a ruling: the contract only accepts those
   values from the relay, and the relay only submits values it read
   on-chain from Kleros (DisputeResolver.disputes +
   KlerosCore.currentRuling on Arbitrum Sepolia). The owner can rotate
   the relay with `set_relay` (owner-only, address validated). New views:
   `get_owner`, `get_relay`, `get_appeal_window_seconds`; `get_bounty` /
   `get_all_bounties` also expose `judged_at` and `appeal_deadline`.
3. **Direct-call security tests.** `tests/direct/` — **29 passed, 0 xfailed**.
   The three attacks are called DIRECTLY against the contract and must
   revert: forged dispute by hunter / poster / stranger, forged ruling by
   hunter / stranger (relay check fires before the status check),
   premature finalization (immediately after judging, and 1s before the
   window closes), and appeal after the window closed. Honest paths are
   tested too (relay appeal + resolve, finalize after the window, relay
   rotation). Bonus: the judge path now works in Direct Mode (double-
   encoded LLM mock), so the 5 formerly xfailed judge tests are real passes.

## New deployment (Studionet, chain 61999)

- Contract v2: `0x2aebA5ea85966Fed27577040369f117413Bf8E8f`
- Deploy tx: `0x5d7830b80ae44970294663f8f2e16b6ef83923e54cb2a93ca1efba5fdcfe7b69`
- Deploy tx status: **FINALIZED, Consensus Accepted** (exec FINISHED_WITH_RETURN)
- Explorer: https://genlayer-explorer.vercel.app/address/0x2aebA5ea85966Fed27577040369f117413Bf8E8f
- Deployer (owner = relay): `0x283657b980aB88B8A39eBD9e070d301d116d640E`
- Deploy fee: ~0.100000 GEN (deployer balance was ~2.298772 GEN)
- Code: 18,551 bytes, sha256 `8b85aecc5da906cba050f27cedcb3e6652c4f750f69c78bd1dda1e25a9f3a2fa`
- Verified on-chain: `get_owner()` = deployer, `get_relay()` = deployer,
  `get_appeal_window_seconds()` = 172800, `get_bounty_count()` = 0
- v1 (superseded, do not use): `0x24Dac525620FEf55A65508B6F26Bf6B2DE03516b`
- Deploy script: `~/workspace/genlayer/studionet-call/deploy-studionet-internet-court-v2.mjs`
- Verify script: `~/workspace/genlayer/studionet-call/verify-studionet-internet-court-v2.mjs`

## Suggested resubmit text (Portal)

Title: (keep "Internet Court")

Description / response to steward (paste into the submission update):

> Steward feedback addressed in v2 (deployed on Studionet at
> 0x2aebA5ea85966Fed27577040369f117413Bf8E8f):
>
> 1. Appeal window enforced before payout: judge_bounty records judged_at
>    and finalize_bounty reverts with "Appeal window is still open" until
>    judged_at + 48h, so the reward cannot be paid out before the loser
>    had a chance to appeal. appeal_bounty also requires the window to
>    still be open.
> 2. Appeal creation and resolution restricted to the authorized relay
>    path: appeal_bounty and resolve_appeal check the caller against the
>    stored relay address first and revert for anyone else. The relay
>    only submits Kleros dispute ids and rulings it has read on-chain
>    from the DisputeResolver / KlerosCore on Arbitrum Sepolia; the
>    contract owner can rotate the relay with set_relay (owner-only).
> 3. Direct-call tests (tests/direct/, 29 passed, 0 xfailed) prove the
>    attacks fail: forged dispute by hunter/poster/stranger reverts,
>    forged ruling by hunter/stranger reverts, premature finalization
>    (including 1s before the window closes) reverts, and appeal after
>    the window closed reverts — while the honest relay appeal/resolve
>    and post-window finalize paths still work.
>
> Deploy tx 0x5d7830b80ae44970294663f8f2e16b6ef83923e54cb2a93ca1efba5fdcfe7b69
> (FINALIZED, Consensus Accepted). Contract source:
> contracts/AppealableBountyJudge.py. Test report: tests/direct/.

Evidence links (attach / paste):
- Contract (Studionet explorer): https://genlayer-explorer.vercel.app/address/0x2aebA5ea85966Fed27577040369f117413Bf8E8f
- Deploy tx: https://genlayer-explorer.vercel.app/tx/0x5d7830b80ae44970294663f8f2e16b6ef83923e54cb2a93ca1efba5fdcfe7b69
- Frontend (uses the v2 address after rebuild): https://inescz-cyber.github.io/genlayer-project/internet-court/

## Still to do (user / separate step)

- [ ] Click **Resubmit** in the Portal for submission 47db2e87 and paste the
      text above (needs the user's explicit YA — do not do it from here).
- [ ] Frontend: rebuild with `VITE_CONTRACT_ADDRESS` = the v2 address
      (frontend/.env.example already updated) and redeploy the site so the
      live demo points at v2. The currently deployed site still points at v1.
- [ ] Optional live demo: run the full flow against the v2 contract
      (create -> submit -> judge -> relay appeal -> Kleros ruling ->
      resolve, or wait 48h -> finalize). The relay must sign GenLayer
      writes with the deployer keystore (bountyjudge-deployer).
- [ ] Note: `~/workspace/genlayer/internet-court-demo/` and
      `~/workspace/genlayer/build/internet-court-demo/` are stale snapshots
      of the pre-v2 code; refresh them from this repo before any demo run.
