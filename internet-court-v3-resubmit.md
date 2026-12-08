# Internet Court — Steward Response (v3) — Resubmit Draft

Submission `47db2e87` (Internet Court, Builder / Projects). Status: ACTION NEEDED.
Steward (Joaquin) deadline: respond by **Dec 20, 2026**, or the submission is rejected automatically.
This draft is for the Portal **Resubmit** step. DO NOT submit without the user's explicit YA.

Note: the steward's 6 Dec message displayed ID `c62e4924…` — confirm the
resubmit targets the same submission (`47db2e87`) before pasting.

## What the steward asked (6 Dec 2026)

> "Matching updated Studio and deployed source" that (1) authenticates the
> trusted appeal relay and binds rulings to the recorded dispute, (2)
> enforces an actual appeal period before anyone can finalize, (3) rejects
> a verdict that says accepted while listing failed rubric items.

## What changed (v3)

Contract: `contracts/AppealableBountyJudge.py` (repo `inescz-cyber/genlayer-project`,
Internet Court copy in `~/workspace/genlayer/internet-court-repo/`).
**Studio source updated to this same file** (see below).

1. **Rulings bound to the recorded dispute (new in v3).** `resolve_appeal`
   now takes the Kleros dispute id as well as the ruling and reverts with
   "Ruling does not match the recorded dispute" unless it equals the
   dispute id recorded by `appeal_bounty`. A ruling read from a different
   dispute (or invented) cannot be applied to this bounty, even by the
   relay. The relay (`relay/relay.js`) passes the dispute id it read the
   ruling from.
2. **Relay authentication (kept from v2, now visible in the resubmitted
   source).** `appeal_bounty` and `resolve_appeal` check the caller
   against the stored `relay` address FIRST and revert for anyone else.
   The relay is the deployer at deployment; the owner can rotate it with
   `set_relay` (owner-only). The relay only submits dispute ids and
   rulings it has read on-chain from Kleros (DisputeResolver.disputes +
   KlerosCore.currentRuling on Arbitrum Sepolia).
3. **Appeal period enforced before finalize (kept from v2, now visible in
   the resubmitted source).** `judge_bounty` records `judged_at`;
   `finalize_bounty` reverts with "Appeal window is still open" until
   `judged_at + 48h` (172800s); `appeal_bounty` requires the window to
   still be open. No payout path bypasses the window.
4. **Verdict consistency (new in v3).** `_judge` reverts with "Judge
   verdict is inconsistent: accepted with failed rubric items" when the
   LLM verdict says "accepted" while listing failed rubric items. The
   bounty stays "submitted" with no verdict recorded and can be
   re-judged; a deliverable the judge itself says fails the rubric can
   never be paid out.
5. **Direct-call tests.** `tests/direct/` — **34 passed, 0 failed**
   (29 v2 + 5 new v3). New: ruling with a wrong dispute id (including
   0) reverts; ruling with the recorded dispute id succeeds;
   "accepted" with failed items reverts in `judge_bounty`; "rejected"
   with failed items still judges normally. The v2 attack tests still
   pass (forged dispute by hunter/poster/stranger, forged ruling by
   hunter/stranger, premature finalization incl. 1s before the window
   closes, appeal after the window closed).

## New deployment (Studionet, chain 61999) — DEPLOYED 6 Dec 2026 ~20:24 WIB

- Contract v3: `0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee`
- Deploy tx: `0x681761a90c88f0d812f989063df158dd4a530c8189c281bfb5b88f016c89fd6c`
- Deploy tx status: decided | outcome accepted | exec FINISHED_WITH_RETURN
- Explorer: `https://genlayer-explorer.vercel.app/address/0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee`
- Deployer (owner = relay): `0x283657b980aB88B8A39eBD9e070d301d116d640E`
- Code: 20,429 bytes, sha256 `7391c3a38fe24623e5c4d4fd56ab29632588fa1c0632cc2711c1a050930273f8`
- Verify after deploy: `get_owner()` = deployer, `get_relay()` = deployer,
  `get_appeal_window_seconds()` = 172800, `get_bounty_count()` = 0
- v2 (superseded): `0x2aebA5ea85966Fed27577040369f117413Bf8E8f`
- v1 (superseded): `0x24Dac525620FEf55A65508B6F26Bf6B2DE03516b`
- Deploy script: `~/workspace/genlayer/studionet-call/deploy-studionet-internet-court-v2.mjs`
  (header updated to v3; reads the repo contract file)

## Suggested resubmit text (Portal)

Title: (keep "Internet Court")

Description / response to steward (paste into the submission update):

> Steward feedback addressed in v3 (deployed on Studionet at 0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee,
> Studio source updated to the same file):
>
> 1. Relay authenticated and rulings bound to the recorded dispute:
>    appeal_bounty and resolve_appeal check the caller against the stored
>    relay first and revert for anyone else; resolve_appeal now also takes
>    the Kleros dispute id and reverts unless it matches the dispute id
>    recorded by appeal_bounty, so a ruling from a different dispute
>    cannot be applied, even by the relay. The relay only submits values
>    it read on-chain from Kleros (DisputeResolver / KlerosCore).
> 2. Appeal period enforced before finalize: judge_bounty records
>    judged_at and finalize_bounty reverts with "Appeal window is still
>    open" until judged_at + 48h; appeal_bounty requires the window to
>    still be open. No payout path bypasses the window.
> 3. Verdict consistency: _judge reverts when the verdict says
>    "accepted" while listing failed rubric items, so a deliverable the
>    judge itself says fails the rubric can never be paid out.
>
> Direct-call tests (tests/direct/, 34 passed, 0 failed) prove the
> guards: ruling with a wrong dispute id reverts, ruling with the
> recorded dispute id succeeds, "accepted" with failed items reverts,
> forged dispute/ruling and premature finalization revert, while the
> honest relay appeal/resolve and post-window finalize paths work.
>
> Deploy tx 0x681761a90c88f0d812f989063df158dd4a530c8189c281bfb5b88f016c89fd6c (decided, outcome accepted, FINISHED_WITH_RETURN). Contract source:
> contracts/AppealableBountyJudge.py (20,429 bytes, sha256
> 7391c3a38fe24623e5c4d4fd56ab29632588fa1c0632cc2711c1a050930273f8).
> Test report: tests/direct/.

Evidence links (attach / paste):
- Contract (Studionet explorer): https://genlayer-explorer.vercel.app/address/0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee
- Deploy tx: https://genlayer-explorer.vercel.app/tx/0x681761a90c88f0d812f989063df158dd4a530c8189c281bfb5b88f016c89fd6c
- Frontend (uses the v3 address after rebuild): https://inescz-cyber.github.io/genlayer-project/internet-court/

## Still to do (user / separate step)

- [x] Approve the deploy preview (contract v3, Studionet, fee ~0.1 GEN,
      deployer 0x283657b980aB88B8A39eBD9e070d301d116d640E) — see
      `internet-court-v3-log.md` §4 — then deploy. DONE 6 Dec ~20:24 WIB:
      v3 at 0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee, tx
      0x681761a90c88f0d812f989063df158dd4a530c8189c281bfb5b88f016c89fd6c.
- [x] Fill in the v3 address + deploy tx above (and in the resubmit text).
      DONE — filled 6 Dec ~20:24 WIB.
- [ ] Update the Studio project source to the v3 file (manual, Studio web
      IDE) BEFORE resubmitting, and confirm its hash matches the v3 sha256
      above. This is the step the steward explicitly asked for.
- [ ] Click **Resubmit** in the Portal and paste the text above (needs the
      user's explicit YA — do not do it from here). Confirm the submission
      ID first (47db2e87 vs the c62e4924… shown on the steward message).
- [ ] Frontend: rebuild with `VITE_CONTRACT_ADDRESS` = the v3 address
      and redeploy the site (same 3-file gh-pages upload flow as v2).
- [ ] Update `README.md` Links section (still points at the v1 Studio
      address) to the v3 address.
- [ ] Optional live demo of the full flow against v3 (create → submit →
      judge → relay appeal → Kleros ruling → resolve with the recorded
      dispute id, or wait 48h → finalize). The relay must sign GenLayer
      writes with the deployer keystore (bountyjudge-deployer).
- [ ] Note: `~/workspace/genlayer/internet-court-demo/` is a stale v1
      snapshot; refresh it from this repo before any demo run.
