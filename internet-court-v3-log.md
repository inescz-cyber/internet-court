# Internet Court v3 — Investigation + Implementation Log

Built 6 Dec 2026 ~20:15–20:45 WIB by subagent (parent: main agent). User agreed
to start v3 after ethpq stabilized (ethpq PR #178 submitted, monitored by cron).
**DO NOT deploy, DO NOT submit to the Portal, DO NOT sign anything from this
log — deploy and resubmit need the user's explicit approval after the preview.**

Steward deadline: **respond by 20 Dec 2026 or auto-rejected**.

## 1. Which contract was actually submitted — VERIFIED ON-CHAIN

Two candidate addresses:

| Address | Code on Studionet (verified 6 Dec 2026, read-only) | Verdict |
|---|---|---|
| `0x24Dac525620FEf55A65508B6F26Bf6B2DE03516b` | `get_owner()` / `get_relay()` / `get_appeal_window_seconds()` all ERROR ("Missing or invalid parameters" — methods do not exist); `get_bounty_count()` = **3** | **v1 code** (pre-fix) |
| `0x2aebA5ea85966Fed27577040369f117413Bf8E8f` | `get_owner()` = `0x283657b980aB88B8A39eBD9e070d301d116d640E`, `get_relay()` = same, `get_appeal_window_seconds()` = 172800, `get_bounty_count()` = 0; deploy tx `0x5d7830b80ae44970294663f8f2e16b6ef83923e54cb2a93ca1efba5fdcfe7b69` FINALIZED / accepted / FINISHED_WITH_RETURN | **v2 code** |

Local file check:
- `internet-court-repo/contracts/AppealableBountyJudge.py` — 18,551 bytes (v2) →
  now 20,429 bytes (v3); v2 sha256 `8b85aecc5da906cba050f27cedcb3e6652c4f750f69c78bd1dda1e25a9f3a2fa`
  matches the v2 resubmit draft exactly. **The repo file IS the v2 source.**
- `internet-court-demo/contracts/AppealableBountyJudge.py` — 11,762 bytes,
  sha256 `4ecd8a80759cf3f4b7988023780a94b783daef14a873fd9d28cb58d55331b7ae`.
  **The demo dir is the v1 source** (no relay, no window, no judged_at).
  It is a stale snapshot; do not use it for v3 work or demos.

History (from `~/memory/2026-12-05.md` / `2026-12-06.md`):
- 5 Dec ~20:30 WIB: v2 deployed at `0x2aebA5ea…`.
- 5 Dec ~20:50 WIB: v2 resubmitted to the Portal (submission `47db2e87`) —
  the user pasted a shortened 588-character resubmit text and confirmed it
  was sent.
- 5 Dec ~22:38 WIB: frontend rebuilt for v2 and verified live.
- 6 Dec ~16:26 WIB: steward Joaquin replied — "Action needed" (Portal
  displayed ID `c62e4924…`), asking for "matching updated Studio and
  deployed source" and listing 3 problems, deadline **20 Dec 2026**.

### Finding: the steward's flaws (1) and (2) describe v1, not v2

The steward wrote that (1) any caller can record an appeal and choose its
payout and (2) anyone can finalize before an appeal is possible. That is
an exact description of the **v1** code (`appeal_bounty` / `resolve_appeal`
with no caller check; `finalize_bounty` with no window check). The deployed
v2 code already fixes both — proven by the on-chain reads above
(`get_relay` / `get_appeal_window_seconds` exist and return the deployer /
172800) and by the 29 direct-call tests that passed on 5 Dec.

Most likely cause: the submission's evidence links and/or the **Studio
project source still point at v1**. Evidence for this:
- The repo `README.md` Links section still says "GenLayer contract
  (Studionet): https://studio.genlayer.com (contract
  0x24Dac525620FEf55A65508B6F26Bf6B2DE03516b)" — the v1 address.
- The steward explicitly asked for "matching updated Studio and deployed
  source", i.e. the Studio source does not match the deployed source.
- The 588-char resubmit text the user pasted was a shortened version of
  the full draft; whether it carried the v2 explorer links is unverified.

Point (3) — a verdict saying "accepted" while listing failed rubric items —
is a **genuine new finding that applies to v2 as well**: both v1 and v2
`_judge` accept the LLM verdict without checking it against the met/failed
lists. v3 fixes it (see §2c).

**Conclusion for v3:** implement all three steward points in the contract
(v3), deploy v3, and — critically — update the **Studio source to the v3
file** and the **evidence links to the v3 deployment** in the resubmit, so
the steward reviews v3 code, not v1.

## 2. The three fixes (v3)

Base: the v2 repo contract (relay auth + 48h window already in place and
already proven by tests). All edits in
`contracts/AppealableBountyJudge.py` (20,429 bytes, sha256
`7391c3a38fe24623e5c4d4fd56ab29632588fa1c0632cc2711c1a050930273f8`).

### (a) Authenticate the trusted appeal relay AND bind rulings to the recorded dispute

- Relay auth was already in v2 (`_require_relay` first in `appeal_bounty`
  and `resolve_appeal`; relay = deployer at deployment; owner-only
  `set_relay`). Kept unchanged.
- **NEW in v3 — dispute binding:** `resolve_appeal` signature changed
  from `(bounty_id, kleros_ruling)` to
  `(bounty_id, kleros_dispute_id, kleros_ruling)`. After the relay check
  and the status check, it now verifies
  `kleros_dispute_id == bounty.kleros_dispute_id` and reverts with
  "Ruling does not match the recorded dispute" otherwise. A ruling read
  from a different Kleros dispute (or invented) cannot be applied to
  this bounty, even by the relay. (Status "appealed" implies a non-zero
  recorded id, so the equality check also rejects dispute id 0.)
- `relay/relay.js` `cmdResolve` updated to pass the dispute id it read
  the ruling from (`kId`): `genlayerWrite("resolve_appeal", bountyId,
  kId.toString(), String(ruling))`. The relay already had `kId` in hand
  from `get_bounty`. No other relay flow changes.
- Frontend needs NO change: it never calls `appeal_bounty` /
  `resolve_appeal` (relay-only by design; `frontend/src/lib/internetCourt.ts`
  only calls create/submit/judge/finalize/cancel).

### (b) Enforce an actual appeal period before anyone can finalize

- Already enforced in v2 and kept unchanged in v3: `judge_bounty`
  records `judged_at` (unix seconds, GenVM-pinned transaction datetime
  via `_now_unix`); `finalize_bounty` reverts with "Appeal window is
  still open" until `judged_at + APPEAL_WINDOW_SECONDS` (48h = 172800s);
  `appeal_bounty` requires the window to still be open ("Appeal window
  has closed" after it lapses). No payout path bypasses the window:
  `_pay_per_verdict` is only reached from window-gated `finalize_bounty`
  or relay-gated `resolve_appeal` (ruling 0 fallback).
- Verified by the existing tests (premature finalize immediately after
  judging reverts; 1s before the window closes reverts; finalize after
  the window succeeds; appeal after the window closes reverts). The
  steward's point (2) describes the v1 code the submission still pointed
  at (§1) — v3's job for this point is to make the enforced window
  visible in the resubmitted Studio source + deployed v3 contract.

### (c) Reject a verdict that says "accepted" while listing failed rubric items

- **NEW in v3 — in `_judge`, after parsing the LLM verdict JSON:**
  ```python
  if verdict == "accepted" and failed:
      raise Exception(
          "Judge verdict is inconsistent: accepted with failed rubric items"
      )
  ```
  The check runs on the consensus verdict (after `strict_eq`), so a
  self-contradictory verdict reverts `judge_bounty` instead of recording
  an "accepted" verdict that pays out for a deliverable the judge itself
  says fails the rubric. The bounty stays "submitted" with no verdict
  recorded and can be re-judged. "Rejected" with failed items is
  unaffected (coherent verdict).

## 3. Tests — 34 passed, 0 failed

Suite: `tests/direct/test_appealable_bounty_judge.py`, run with
`~/workspace/genlayer/test-venv/bin/python -m pytest tests/direct/ -q`.
Baseline before edits: 29 passed (v2). After v3 edits: **34 passed in
43.14s** (29 v2 + 5 new v3, 0 xfailed, 0 failures).

Updated for the new `resolve_appeal` signature (7 existing calls, each
now passing the recorded dispute id):
`test_resolve_without_appeal_fails`, `test_appeal_then_resolve_refund`,
`test_appeal_then_resolve_pay_hunter`, `test_resolve_refuse_falls_back_to_verdict`,
`test_forged_ruling_by_hunter_fails`, `test_forged_ruling_by_stranger_fails`,
`test_set_relay_rotates_appeal_path`.

New v3 tests:
- `test_resolve_with_wrong_dispute_id_fails` — relay appeals with 219,
  resolves with 999 → reverts "Ruling does not match the recorded
  dispute"; status stays "appealed", ruling stays 0.
- `test_resolve_with_zero_dispute_id_fails` — relay resolves with dispute
  id 0 → same revert.
- `test_resolve_with_correct_dispute_id_succeeds` — relay resolves with
  the recorded 219 → "resolved", ruling 2 (positive binding test).
- `test_judge_accepted_with_failed_items_fails` — mock LLM verdict
  "accepted", met=(1,2), failed=(3,) → `judge_bounty` reverts "Judge
  verdict is inconsistent: accepted with failed rubric items"; status
  stays "submitted", verdict "", judged_at 0.
- `test_judge_rejected_with_failed_items_succeeds` — mock "rejected",
  met=(1,), failed=(2,3) → judges normally (guard: the new check does
  not break the rejected path).

## 4. Deploy PREVIEW (NOT executed — needs user approval)

Command (when approved):
`node ~/workspace/genlayer/studionet-call/deploy-studionet-internet-court-v2.mjs`
(dry-run verified 6 Dec ~20:40 WIB; script header updated to v3, it reads
the repo contract file).

| Item | Value |
|---|---|
| Contract source | `contracts/AppealableBountyJudge.py` (v3), 20,429 bytes, sha256 `7391c3a38fe24623e5c4d4fd56ab29632588fa1c0632cc2711c1a050930273f8` |
| Chain | Studionet 61999, https://studio.genlayer.com/api |
| Deployer (owner = relay) | `0x283657b980aB88B8A39eBD9e070d301d116d640E` (bountyjudge-deployer keystore, same as v1/v2) |
| Deployer balance | ~2.298693 GEN (verified read-only 6 Dec ~20:40 WIB) |
| Estimated fee | ~0.100000 GEN (100000000000010352 wei; leader TU 100, validator TU 200) |
| Fee cap rule | ≤ 1 GEN on all sends (fee 0.1 GEN is inside the cap) |
| Expected result | New contract address (v3); owner = relay = deployer; `get_appeal_window_seconds()` = 172800; `get_bounty_count()` = 0 |
| Verify after deploy | `node ~/workspace/genlayer/studionet-call/verify-studionet-internet-court-v2.mjs <new-address> <deploy-tx>` (script defaults still point at v2 — pass the new address + tx explicitly) |

## 5. Studio update needed (after deploy)

The steward asked for "matching updated Studio and deployed source". The
Studio project (https://studio.genlayer.com) must be updated to the v3
file `contracts/AppealableBountyJudge.py` so the source the steward
reviews is the same code as the deployed v3 contract. This is a manual
step in the Studio web IDE (paste/replace the contract source in the
Internet Court project) — it cannot be done from this VM, and it is the
most likely reason the steward's 6 Dec review still saw v1 flaws. Do it
BEFORE resubmitting, and confirm the Studio source hash matches the v3
sha256 above.

Also update after deploy:
- `README.md` Links section (still points at the v1 Studio address
  `0x24Dac525…`) → v3 address.
- `frontend/.env.example` `VITE_CONTRACT_ADDRESS` → v3 address, then
  rebuild + redeploy the site (same 3-file gh-pages upload flow as v2).
- `internet-court-demo/` (stale v1 snapshot) — refresh from the repo
  before any demo run.

## 6. Resubmit draft

See `internet-court-v3-resubmit.md` (draft, DO NOT submit without the
user's explicit YA). It addresses each steward point, gives the new
deployment + test evidence, and lists the Studio-update step.

## 7. What was NOT done (needs user approval)

- [ ] Deploy v3 to Studionet (preview in §4).
- [ ] Update the Studio project source to v3 (manual, Studio web IDE).
- [ ] Frontend rebuild + redeploy with the v3 address.
- [ ] Click Resubmit in the Portal (submission `47db2e87`; Portal also
  showed ID `c62e4924…` on the 6 Dec steward message — confirm which ID
  the resubmit targets) and paste the v3 text.
- [ ] Optional live demo of the full flow against v3 (create → submit →
  judge → relay appeal → Kleros ruling → resolve with the recorded
  dispute id, or wait 48h → finalize).

## 8. DEPLOY EXECUTED — v3 live on Studionet (6 Dec 2026 ~20:24 WIB)

User approved "Ya, deploy v3" 20:22 WIB. Executed by subagent.

- Source hash re-verified before deploy: sha256
  `7391c3a38fe24623e5c4d4fd56ab29632588fa1c0632cc2711c1a050930273f8`
  (20,429 B) — MATCHED the preview. Dry-run fee ~0.100000 GEN.
- Deploy tx: `0x681761a90c88f0d812f989063df158dd4a530c8189c281bfb5b88f016c89fd6c`
  — state decided | outcome accepted | exec FINISHED_WITH_RETURN.
- **New v3 contract address: `0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee`**
  (explorer: https://genlayer-explorer.vercel.app/address/0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee)
- Fee paid: ~0.100000 GEN (feeValue 100000000000010352 wei) — inside the
  1 GEN cap. Deployer `0x283657b980aB88B8A39eBD9e070d301d116d640E`,
  balance ~2.298693 GEN at deploy time.
- Verification (`verify-studionet-internet-court-v2.mjs <new-address>
  <deploy-tx>`, new values passed explicitly): `get_owner()` =
  deployer, `get_relay()` = deployer, `get_appeal_window_seconds()` =
  172800, `get_bounty_count()` = 0. All match v3 expectations.
  Note: these getters confirm v2-family code (not v1, which lacks the
  methods); the deployed code is the hash-verified v3 file by
  construction (deploy script printed sha256 `7391c3a3…` at deploy time
  and read that exact file).
- NOT done in this step (separate, per task): Portal submit, Studio
  source update, frontend rebuild. Next: update Studio to the v3 file,
  README Links + `VITE_CONTRACT_ADDRESS` → v3 address, rebuild +
  redeploy frontend, then Portal resubmit with the v3 text
  (`internet-court-v3-resubmit.md` — fill in the v3 address +
  deploy tx first).

## 9. FRONTEND REBUILD for v3 (6 Dec 2026 ~20:38 WIB) — build done, gh-pages upload PENDING

User approved "Ya, deploy v3" for the frontend rebuild ("ya ndan, gass" 20:34 WIB). Executed by subagent.

### Updated
- `frontend/.env` + `frontend/.env.example`: `VITE_CONTRACT_ADDRESS` → `0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee` (v3). Comments updated (v2/v1 listed as superseded).
- `README.md`: Links section GenLayer contract → v3 address; Contracts table + v3 row; deployment paragraph updated (v3 DEPLOYED 6 Dec ~20:24 WIB, tx `0x681761a9…`).

### Build (verified)
- Command: `npm run build -- --base /genlayer-project/internet-court/` (the `--base` override is required — `vite.config.ts` base is `/internet-court/` but the live site is served under `/genlayer-project/internet-court/`; the v2 dist already carried the `/genlayer-project/` prefix).
- Result: `tsc -b && vite build` OK. dist: `index.html` (587 B), `assets/index-CLYQFuBa.js` (889,713 B), `assets/ccip-BfzNjRlI.js` (4,331 B), `assets/index-CS5dROQu.css` (unchanged hash).
- Bundle check: v3 address present 1× in `index-CLYQFuBa.js`; v2 address 0×; v1 address 0×. `index.html` references the new hashes with the correct `/genlayer-project/internet-court/` base.

### Redeploy — direct MCP push FAILED, ZIP fallback prepared (v2 method)
- **Attempted:** `/opt/hatch/bin/github call-tool --name push_files` with RAW TEXT (per task instruction). FAILED before any network call: `OSError: [Errno 7] Argument list too long` — the 889,627-char JS bundle as a `--arguments-json` value exceeds the OS per-argument limit (MAX_ARG_STRLEN 128 KiB). The method cannot push the main bundle, however it is invoked. No files were pushed; the live site is untouched (still serves v2).
- **NOT retried:** `github push-files` CLI, per the task's explicit standing rule ("broken for the genlayer-project repo — do NOT retry"). Note for the parent: the MCP *read* path to this repo works (verified `get_file_contents` with `ref: gh-pages` returns the live `index.html`; the earlier read failure was a wrong `branch` param, not an access failure). Whether the CLI write path works was not tested, per the rule.
- **Fallback (proven v2 route):** ZIP `internet-court-deploy-v3.zip` (210,963 B) with the 3 changed files at the correct paths (`internet-court/index.html`, `internet-court/assets/index-CLYQFuBa.js`, `internet-court/assets/ccip-BfzNjRlI.js`). Uploaded to remote storage: https://muse.ai/files/1321834644356904/2285222605758479/19upq30a55tfthdfggesqvym/internet-court-deploy-v3.zip (expires 8 Dec 2026 ~20:41 WIB).
- **Upload steps (same as v2):** download + extract the ZIP on the phone, then upload the 3 files via the GitHub web UI to branch `gh-pages`, folder `internet-court/` (index.html) and `internet-court/assets/` (the 2 JS files). The CSS file needs no upload (hash unchanged, already live).

### Live verification — PENDING upload
- The live site https://inescz-cyber.github.io/genlayer-project/internet-court/ still serves the v2 build (`index-aVwXgfBE.js`, v2 address) until the 3 files are uploaded. After upload, verify by fetching the live bundle and grepping for `0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee` (must appear 1×) and confirming `0x2aebA5ea…` is gone.

### Still open after this step
- gh-pages upload (3 files) → live verify → Portal resubmit (draft `internet-court-v3-resubmit.md` already has the v3 address + deploy tx) + Studio source update (manual, user in Studio web IDE).

## §10 — gh-pages upload via browser + live verification (6 Dec ~20:52 WIB)
- Upload method: browser task (cloud browser, GitHub web UI "Add file > Upload files") — worked smoothly, no file-picker issues. call-tool push_files CANNOT push the 890 KB bundle (OS MAX_ARG_STRLEN 128 KiB) — browser web-UI upload is the working route for gh-pages.
- Commits on gh-pages: acef7bb (internet-court/index.html), 8b718ae (internet-court/assets/index-CLYQFuBa.js + ccip-BfzNjRlI.js). No PR, no other branch/file touched. Old index-aVwXgfBE.js still present (superseded, not deleted); CSS index-CS5dROQu.css untouched.
- Live verification (curl, 20:52 WIB): live index.html references index-CLYQFuBa.js; live bundle 889,713 B — v3 address 0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee appears 1x, v2 address 0x, v1 address 0x. Frontend v3 is LIVE and verified.
- Remaining: Studio source update to v3 (manual, user in Studio web IDE) + Portal resubmit (draft filled with v3 address + tx). Deadline 20 Dec 2026.

## §11 — Studio source update BLOCKED: project not in any reachable browser (6 Dec ~21:07 WIB)
- Cloud browser (cloud 1): Studio session 0x03B2...eDb5, "Your Contracts" = only 9 built-in templates, no Internet Court project. Stopped, changed nothing.
- Device browser (Muse in-app, Android): Studio session 0x8Aca...4F41, "Your Contracts" = only 6 built-in templates, no Internet Court project. Stopped, changed nothing.
- Root cause: GenLayer Studio stores contracts LOCALLY in the browser (local storage). The Internet Court project lives only in the browser where the user originally created it in Studio — most likely his phone's Chrome browser, NOT the Muse in-app browser and NOT the cloud browser. No reachable browser holds the project.
- Consequence: the Studio source update to v3 can only be done by the user himself in that original browser (open studio.genlayer.com → Internet Court project → replace source with the v3 file → save), or by the user telling Muse which browser/profile holds it.
- v3 file link (expires 8 Dec ~20:34 WIB): https://muse.ai/files/1321834644356904/3308472549350505/0eupnx1umy5wb8qdkhis0mz2/AppealableBountyJudge.py
- The deployed v3 contract (0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee) and the live v3 frontend are unaffected; only the Studio source still points at v1. Portal resubmit waits on the Studio update. Deadline 20 Dec 2026.

## §12 — Studio source updated to v3 by USER (6 Dec ~21:16 WIB, verified from screenshot)
- User uploaded AppealableBountyJudge.py v3 to Studio himself in his phone Chrome browser (the only browser holding his Studio local storage). Screenshot confirms: new tab "AppealableBountyJudge.py" open, content shows the v3 docstring — Kleros appeal layer, 48h APPEAL_WINDOW_SECONDS, finalize_bounty reverts until judged_at + window, resolve_appeal ONLY for the recorded Kleros dispute (matches dispute id recorded by appeal_bounty), relay-only checks, "steward review 2026-12-06" note.
- Studio source is now v3, matching the deployed v3 contract (0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee) and the live v3 frontend. All three steward points are now addressed in code + Studio + deployment.
- Remaining: Portal resubmit (user submits via Portal; draft internet-court-v3-resubmit.md has v3 address + tx filled in). Deadline 20 Dec 2026. Open question: confirm resubmit target ID (steward message c62e4924… vs submission 47db2e87).

## §13 — Portal resubmit DONE (6 Dec ~21:24 WIB, user submitted, Portal confirmed)
- User resubmitted via Portal on his phone: submission **c52e4924-541b-43fb-815b-5bb9f35a77da** (Intelligent Contracts, "AppealableBountyJudge: AI jury first, Kleros human jury on appeal"). The earlier 47db2e87 reference was NOT the submission ID — c52e4924 is confirmed correct (full UUID from the Edit URL).
- Evidence links updated to v3 BEFORE resubmit (via Edit): explorer-studio.genlayer.com/address/0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee + studio.genlayer.com/?import-contract=0xe02af0BE0b6E1433370290eA0239Bfeda9824Dee — both verified green in the Edit form.
- Response field has a 1000-char limit; the long draft (~1630 chars) did NOT fit. Shortened version used: **705/1000 chars** (v3 address + Studio updated, 3 fixes, tests 34 passed, deploy tx). Verified pasted exactly (Mises clipboard toast, 705/1000 shown).
- Portal confirmation banner: "Your response was sent and the submission is back in review."
- Status: AWAITING steward re-review. 20 Dec deadline now satisfied (response sent). Remaining small follow-ups: README.md Links still lists v1 (update to v3); refresh stale internet-court-demo/ (v1) before any demo.

## §13a — Resubmit CONFIRMED in My submissions list (6 Dec ~21:24 WIB, screenshot)
- AppealableBountyJudge (BUILDER · INTELLIGENT CONTRACTS), ID c52e4924…, now **PENDING REVIEW** — "Your submission is in the steward review queue." Evidence: 2 items (the updated v3 Explorer + Studio links). Resubmit is fully confirmed.
- ID clarification RESOLVED: 47db2e87 is the separate **Internet Court PROJECT** submission (BUILDER · PROJECTS, also PENDING REVIEW, 1 evidence item) — NOT the Intelligent Contract. c52e4924 is the Intelligent Contract the steward's request targeted. Both are pending review; no action needed.
- Milestone v1 (e8a6b549) still REJECTED (known). Clarke submission (828b9a57…) PENDING REVIEW.
- Status: awaiting steward re-review on c52e4924. 20 Dec deadline satisfied.
