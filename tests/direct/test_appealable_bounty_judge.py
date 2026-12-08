"""Direct-mode tests for AppealableBountyJudge (v3, steward review 2026-12-06).

Deterministic paths (create / submit / cancel / appeal-state guards /
views) run without mocks. The judge path mocks the web fetch and the LLM
verdict; in Direct Mode the equivalence-principle leader is executed
directly (no validator consensus), so these tests prove the contract loads,
the judge wiring works, and the verdict is applied — the real
multi-validator consensus is a Studio/testnet concern (see README).

v3 additions over v2: resolve_appeal binds the ruling to the recorded
Kleros dispute (new 3-arg form), and _judge rejects an "accepted"
verdict that lists failed rubric items. Tests below cover both, plus the
v2 relay/window guards are kept and still pass.

Deterministic paths (create / submit / cancel / appeal-state guards /
views) run without mocks. The judge path mocks the web fetch and the LLM
verdict; in Direct Mode the equivalence-principle leader is executed
directly (no validator consensus), so these tests prove the contract loads,
the judge wiring works, and the verdict is applied — the real
multi-validator consensus is a Studio/testnet concern (see README).

LLM MOCK NOTE (gltest 0.30 / GenVM v0.4): gltest's _handle_llm_request
auto-parses a valid-JSON mock string into a dict and returns {"ok": dict},
while the v0.4 stdlib's exec_prompt(response_format="json") decodes via
_decode_nondet_json, which requires the "ok" value to be TEXT (it runs
json.loads itself). The fix used here is a DOUBLE-ENCODED mock: the mock
string is a JSON-encoded string literal, so gltest's json.loads unwraps
ONE layer and returns {"ok": "<inner JSON text>"} — exactly the TEXT the
stdlib expects, which it then parses. With this, the judge path works in
Direct Mode and the judge tests are real passes, not xfail.

SECURITY TESTS (steward request): the forged-dispute, forged-ruling and
premature-finalization attacks are called DIRECTLY against the contract
(no UI) and must revert, proving the reward cannot be redirected. The
legitimate relay path (appeal within the window, resolve, finalize after
the window) is tested alongside so the guards do not break honest use.
"""

import datetime
import json

import pytest

from tests.direct.conftest import to_hex

ONE_GEN = 10**18
CONTRACT = "contracts/AppealableBountyJudge.py"
# Must match the contract constant.
APPEAL_WINDOW_SECONDS = 2 * 24 * 60 * 60


def _warp_forward(direct_vm, days=0, seconds=0):
    """Move the VM clock forward from its current (warped) time.

    The test runs inside the VM activate() context, so datetime.now()
    returns the VM's warped clock — the same clock the contract reads.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    target = now + datetime.timedelta(days=days, seconds=seconds)
    direct_vm.warp(target.isoformat())


def _create(direct_vm, contract, sender, reward=ONE_GEN):
    direct_vm.sender = sender
    direct_vm.value = reward
    bounty_id = contract.create_bounty(
        "Build a landing page",
        "1) Page renders without errors. 2) Has a signup form. 3) Loads in under 2s.",
    )
    direct_vm.value = 0
    return bounty_id


def _submit(direct_vm, contract, sender):
    direct_vm.sender = sender
    contract.submit_deliverable(
        0, "Landing page built and deployed.", "https://example.com/landing"
    )


def _setup_judge_mocks(vm, verdict, met=(1, 2, 3), failed=()):
    """Mock the evidence page and the judge's LLM verdict.

    Double-encoded (see module docstring): the outer JSON is a string
    literal so gltest unwraps one layer and the stdlib gets TEXT.
    """
    vm.mock_web(
        r".*example\.com.*",
        {"status": 200, "body": "Evidence page: landing page live, signup form present, loads in 1.2s."},
    )
    inner = json.dumps({"verdict": verdict, "met": list(met), "failed": list(failed)})
    vm.mock_llm(r".*impartial judge.*", json.dumps(inner))


def _judge(direct_vm, contract, sender, verdict="accepted", met=(1, 2, 3), failed=()):
    """Create + submit + judge a bounty; returns the judged bounty dict."""
    _setup_judge_mocks(direct_vm, verdict, met, failed)
    direct_vm.sender = sender
    contract.judge_bounty(0)
    return contract.get_bounty(0)


def _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob, verdict="accepted", met=(1, 2, 3), failed=()):
    """Fresh contract with bounty 0 judged. Deployer (relay/owner) is the
    default sender (direct_owner)."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)
    _judge(direct_vm, contract, direct_alice, verdict, met, failed)
    return contract


def test_create_bounty(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    bounty_id = _create(direct_vm, contract, direct_alice)
    assert bounty_id == 0
    assert contract.get_bounty_count() == 1

    b = contract.get_bounty(0)
    assert b["title"] == "Build a landing page"
    assert b["status"] == "open"
    assert b["reward"] == ONE_GEN
    assert b["poster"] == to_hex(direct_alice)
    assert b["hunter"] == ""
    assert b["verdict"] == ""
    assert b["judged_at"] == 0
    assert b["appeal_deadline"] == 0
    assert b["kleros_dispute_id"] == 0
    assert b["kleros_ruling"] == 0


def test_deployer_is_owner_and_relay(direct_vm, direct_deploy, direct_owner):
    """The deployer is both owner and authorized relay at deployment."""
    contract = direct_deploy(CONTRACT)
    assert contract.get_owner() == to_hex(direct_owner)
    assert contract.get_relay() == to_hex(direct_owner)
    assert contract.get_appeal_window_seconds() == APPEAL_WINDOW_SECONDS


def test_create_bounty_zero_value_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    direct_vm.value = 0
    with direct_vm.expect_revert("Bounty reward must be greater than 0"):
        contract.create_bounty("Title", "Rubric")


def test_submit_deliverable(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    b = contract.get_bounty(0)
    assert b["status"] == "submitted"
    assert b["hunter"] == to_hex(direct_bob)


def test_poster_cannot_submit(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)

    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Poster cannot submit to their own bounty"):
        contract.submit_deliverable(0, "I did it myself.", "https://example.com/x")


def test_judge_without_submission_fails(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)

    with direct_vm.expect_revert("Bounty has no submission to judge"):
        contract.judge_bounty(0)


def test_judge_records_verdict_without_payout(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """Judge moves the bounty to 'judged' — escrow stays locked for appeal."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "accepted")
    direct_vm.sender = direct_alice
    contract.judge_bounty(0)

    b = contract.get_bounty(0)
    assert b["status"] == "judged"
    assert b["verdict"] == "accepted"
    assert b["reasons"] == "Rubric items met: 1, 2, 3. Items failed: none."
    assert b["reward"] == ONE_GEN  # still escrowed, not paid out
    assert b["judged_at"] > 0
    assert b["appeal_deadline"] == b["judged_at"] + APPEAL_WINDOW_SECONDS


def test_appeal_before_judge_fails(direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    direct_vm.sender = direct_owner  # the relay, so the status check is reached
    with direct_vm.expect_revert("Only a judged bounty can be appealed"):
        contract.appeal_bounty(0, 219)


def test_appeal_with_zero_dispute_id_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """A judged bounty appealed with dispute id 0 reverts: a real Kleros
    dispute id is required."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_owner  # the relay
    with direct_vm.expect_revert("A Kleros dispute id is required"):
        contract.appeal_bounty(0, 0)
    assert contract.get_bounty(0)["status"] == "judged"


def test_finalize_before_judge_fails(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    with direct_vm.expect_revert("Only a judged bounty can be finalized"):
        contract.finalize_bounty(0)


def test_resolve_without_appeal_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    direct_vm.sender = direct_owner  # the relay, so the status check is reached
    with direct_vm.expect_revert("Bounty has no open appeal to resolve"):
        contract.resolve_appeal(0, 219, 2)


def test_appeal_then_resolve_refund(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """Judge accepts, loser appeals, Kleros rules 1 (refund poster)."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "accepted")
    direct_vm.sender = direct_alice
    contract.judge_bounty(0)

    direct_vm.sender = direct_owner  # the authorized relay
    contract.appeal_bounty(0, 219)
    b = contract.get_bounty(0)
    assert b["status"] == "appealed"
    assert b["kleros_dispute_id"] == 219

    contract.resolve_appeal(0, 219, 1)
    b = contract.get_bounty(0)
    assert b["status"] == "resolved"
    assert b["kleros_ruling"] == 1


def test_appeal_then_resolve_pay_hunter(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """Judge rejects, hunter appeals, Kleros rules 2 (pay hunter)."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "rejected", met=(1,), failed=(2, 3))
    direct_vm.sender = direct_alice
    contract.judge_bounty(0)

    direct_vm.sender = direct_owner  # the authorized relay
    contract.appeal_bounty(0, 220)
    contract.resolve_appeal(0, 220, 2)
    b = contract.get_bounty(0)
    assert b["status"] == "resolved"
    assert b["kleros_ruling"] == 2


def test_finalize_pays_per_verdict(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """No appeal: after the window closes, finalize pays per the verdict."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "accepted")
    direct_vm.sender = direct_alice
    contract.judge_bounty(0)

    _warp_forward(direct_vm, days=2, seconds=1)
    contract.finalize_bounty(0)
    b = contract.get_bounty(0)
    assert b["status"] == "accepted"


def test_resolve_refuse_falls_back_to_verdict(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """Kleros ruling 0 (refuse) falls back to the GenLayer verdict."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "rejected", met=(1,), failed=(2, 3))
    direct_vm.sender = direct_alice
    contract.judge_bounty(0)

    direct_vm.sender = direct_owner  # the authorized relay
    contract.appeal_bounty(0, 221)
    contract.resolve_appeal(0, 221, 0)
    b = contract.get_bounty(0)
    assert b["status"] == "rejected"  # GenLayer verdict stands
    assert b["kleros_ruling"] == 0


def test_cancel_bounty(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)

    direct_vm.sender = direct_alice
    contract.cancel_bounty(0)

    b = contract.get_bounty(0)
    assert b["status"] == "cancelled"


def test_get_all_bounties(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _create(direct_vm, contract, direct_alice)

    assert contract.get_bounty_count() == 2
    all_b = contract.get_all_bounties()
    assert len(all_b) == 2
    assert all_b[0]["status"] == "open"
    assert all_b[1]["status"] == "open"


# ---------------------------------------------------------------------------
# Steward security tests: forged dispute, forged ruling, premature
# finalization. Each attack is a DIRECT contract call (no UI) and must
# revert, proving the reward cannot be redirected.
# ---------------------------------------------------------------------------


def test_forged_dispute_by_hunter_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """ATTACK: the hunter (loser) invents a Kleros dispute id and calls
    appeal_bounty directly. Must revert — only the relay may appeal."""
    contract = _judged_contract(
        direct_vm, direct_deploy, direct_alice, direct_bob, verdict="rejected",
        met=(1,), failed=(2, 3),
    )
    direct_vm.sender = direct_bob  # hunter, not the relay
    with direct_vm.expect_revert("Only the authorized relay can record an appeal"):
        contract.appeal_bounty(0, 999)
    b = contract.get_bounty(0)
    assert b["status"] == "judged"  # unchanged, reward still escrowed
    assert b["kleros_dispute_id"] == 0


def test_forged_dispute_by_poster_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """ATTACK: the poster invents a Kleros dispute id and calls
    appeal_bounty directly. Must revert — only the relay may appeal."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_alice  # poster, not the relay
    with direct_vm.expect_revert("Only the authorized relay can record an appeal"):
        contract.appeal_bounty(0, 999)
    b = contract.get_bounty(0)
    assert b["status"] == "judged"
    assert b["kleros_dispute_id"] == 0


def test_forged_dispute_by_stranger_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie
):
    """ATTACK: an unrelated third party invents a dispute id. Must revert.
    The relay check fires FIRST, before the status check, so even a
    non-judged bounty rejects a forged appeal from a non-relay."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)
    direct_vm.sender = direct_charlie  # stranger, not the relay
    with direct_vm.expect_revert("Only the authorized relay can record an appeal"):
        contract.appeal_bounty(0, 999)


def test_forged_ruling_by_hunter_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """ATTACK: the hunter tries to resolve an open appeal with a forged
    ruling (pay hunter) instead of waiting for Kleros. Must revert —
    only the relay may resolve."""
    contract = _judged_contract(
        direct_vm, direct_deploy, direct_alice, direct_bob, verdict="rejected",
        met=(1,), failed=(2, 3),
    )
    direct_vm.sender = direct_owner  # relay opens the appeal properly
    contract.appeal_bounty(0, 219)
    assert contract.get_bounty(0)["status"] == "appealed"

    direct_vm.sender = direct_bob  # hunter forges ruling 2 (pay hunter)
    with direct_vm.expect_revert("Only the authorized relay can resolve an appeal"):
        contract.resolve_appeal(0, 219, 2)
    b = contract.get_bounty(0)
    assert b["status"] == "appealed"  # unchanged, reward still escrowed
    assert b["kleros_ruling"] == 0


def test_forged_ruling_by_stranger_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_charlie
):
    """ATTACK: an unrelated third party tries to resolve an appeal with a
    forged ruling. Must revert. The relay check fires FIRST, before the
    status check."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)
    direct_vm.sender = direct_charlie  # stranger, not the relay
    with direct_vm.expect_revert("Only the authorized relay can resolve an appeal"):
        contract.resolve_appeal(0, 219, 2)


def test_premature_finalization_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """ATTACK: finalize immediately after judging, before the appeal
    window closes. Must revert — the window is enforced before payout."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Appeal window is still open"):
        contract.finalize_bounty(0)
    b = contract.get_bounty(0)
    assert b["status"] == "judged"  # unchanged, reward still escrowed
    assert b["reward"] == ONE_GEN


def test_premature_finalization_one_second_early_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """Boundary: one second before the window closes, finalize still
    reverts. The window is enforced to the second."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    _warp_forward(direct_vm, days=2, seconds=-1)
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Appeal window is still open"):
        contract.finalize_bounty(0)
    assert contract.get_bounty(0)["status"] == "judged"


def test_appeal_after_window_closed_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """After the window closes, even the relay cannot open an appeal —
    the verdict stands and finalize is the only path. This closes the
    hole where a late appeal could block payout indefinitely."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    _warp_forward(direct_vm, days=2, seconds=1)
    direct_vm.sender = direct_owner  # the relay, but too late
    with direct_vm.expect_revert("Appeal window has closed"):
        contract.appeal_bounty(0, 219)
    assert contract.get_bounty(0)["status"] == "judged"


def test_finalize_after_window_succeeds(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """Honest path: after the window closes with no appeal, finalize
    pays the hunter on an accepted verdict."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    _warp_forward(direct_vm, days=2, seconds=1)
    direct_vm.sender = direct_bob
    contract.finalize_bounty(0)
    b = contract.get_bounty(0)
    assert b["status"] == "accepted"


def test_set_relay_non_owner_fails(
    direct_vm, direct_deploy, direct_alice, direct_charlie
):
    """Only the owner may rotate the relay."""
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Only the contract owner can change the relay"):
        contract.set_relay(to_hex(direct_charlie))
    # Relay unchanged.
    assert contract.get_relay() != to_hex(direct_charlie)


def test_set_relay_invalid_address_fails(direct_vm, direct_deploy, direct_owner):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_owner
    with direct_vm.expect_revert("Invalid relay address"):
        contract.set_relay("not-an-address")


def test_set_relay_rotates_appeal_path(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner, direct_charlie
):
    """Owner rotates the relay to Charlie: Charlie can now appeal/resolve
    and the old relay (owner) can no longer do so."""
    contract = _judged_contract(
        direct_vm, direct_deploy, direct_alice, direct_bob, verdict="rejected",
        met=(1,), failed=(2, 3),
    )
    direct_vm.sender = direct_owner
    contract.set_relay(to_hex(direct_charlie))
    assert contract.get_relay() == to_hex(direct_charlie)

    direct_vm.sender = direct_owner  # old relay
    with direct_vm.expect_revert("Only the authorized relay can record an appeal"):
        contract.appeal_bounty(0, 219)

    direct_vm.sender = direct_charlie  # new relay
    contract.appeal_bounty(0, 219)
    assert contract.get_bounty(0)["status"] == "appealed"
    contract.resolve_appeal(0, 219, 2)
    assert contract.get_bounty(0)["status"] == "resolved"


# ---------------------------------------------------------------------------
# v3 tests (steward review 2026-12-06): ruling bound to the recorded
# dispute, and accepted-with-failed-rubric verdicts rejected.
# ---------------------------------------------------------------------------


def test_resolve_with_wrong_dispute_id_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """Steward point (1), dispute binding: even the RELAY cannot apply a
    ruling read from a different Kleros dispute. The relay opened dispute
    219 for this bounty; resolving with dispute 999 must revert."""
    contract = _judged_contract(
        direct_vm, direct_deploy, direct_alice, direct_bob, verdict="rejected",
        met=(1,), failed=(2, 3),
    )
    direct_vm.sender = direct_owner  # the authorized relay
    contract.appeal_bounty(0, 219)
    assert contract.get_bounty(0)["status"] == "appealed"

    with direct_vm.expect_revert("Ruling does not match the recorded dispute"):
        contract.resolve_appeal(0, 999, 2)
    b = contract.get_bounty(0)
    assert b["status"] == "appealed"  # unchanged, reward still escrowed
    assert b["kleros_dispute_id"] == 219
    assert b["kleros_ruling"] == 0


def test_resolve_with_zero_dispute_id_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """A ruling with dispute id 0 never matches a recorded dispute."""
    contract = _judged_contract(direct_vm, direct_deploy, direct_alice, direct_bob)
    direct_vm.sender = direct_owner  # the authorized relay
    contract.appeal_bounty(0, 219)

    with direct_vm.expect_revert("Ruling does not match the recorded dispute"):
        contract.resolve_appeal(0, 0, 2)
    b = contract.get_bounty(0)
    assert b["status"] == "appealed"
    assert b["kleros_ruling"] == 0


def test_resolve_with_correct_dispute_id_succeeds(
    direct_vm, direct_deploy, direct_alice, direct_bob, direct_owner
):
    """Positive binding test: the relay resolving with the SAME dispute id
    it recorded still executes the ruling normally."""
    contract = _judged_contract(
        direct_vm, direct_deploy, direct_alice, direct_bob, verdict="rejected",
        met=(1,), failed=(2, 3),
    )
    direct_vm.sender = direct_owner  # the authorized relay
    contract.appeal_bounty(0, 219)
    contract.resolve_appeal(0, 219, 2)
    b = contract.get_bounty(0)
    assert b["status"] == "resolved"
    assert b["kleros_dispute_id"] == 219
    assert b["kleros_ruling"] == 2


def test_judge_accepted_with_failed_items_fails(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """Steward point (3): a verdict of 'accepted' that also lists failed
    rubric items is self-contradictory and must revert — the reward must
    never pay out for a deliverable the judge itself says fails."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "accepted", met=(1, 2), failed=(3,))
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert(
        "Judge verdict is inconsistent: accepted with failed rubric items"
    ):
        contract.judge_bounty(0)
    b = contract.get_bounty(0)
    assert b["status"] == "submitted"  # unchanged, no verdict recorded
    assert b["verdict"] == ""
    assert b["judged_at"] == 0


def test_judge_rejected_with_failed_items_succeeds(
    direct_vm, direct_deploy, direct_alice, direct_bob
):
    """Guard: the consistency check must not break the normal rejected
    path — 'rejected' with failed items is a coherent verdict."""
    contract = direct_deploy(CONTRACT)
    _create(direct_vm, contract, direct_alice)
    _submit(direct_vm, contract, direct_bob)

    _setup_judge_mocks(direct_vm, "rejected", met=(1,), failed=(2, 3))
    direct_vm.sender = direct_alice
    contract.judge_bounty(0)
    b = contract.get_bounty(0)
    assert b["status"] == "judged"
    assert b["verdict"] == "rejected"
    assert b["reasons"] == "Rubric items met: 1. Items failed: 2, 3."
    assert b["judged_at"] > 0
