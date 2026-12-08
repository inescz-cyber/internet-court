# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }

"""AppealableBountyJudge — BountyJudge with a Kleros appeal layer (GenLayer Intelligent Contract).

First instance: the GenLayer AI judge (same as BountyJudge). A poster creates
a bounty with a rubric and locks testnet GEN in escrow; a hunter submits a
deliverable (summary + evidence URL); anyone can call judge_bounty and the
contract's LLM jury records a structured verdict (accepted / rejected).

The verdict does NOT pay out immediately. Instead the bounty enters
status "judged" and an appeal window opens (APPEAL_WINDOW_SECONDS, 48h):

- finalize_bounty — callable only AFTER the appeal window has closed:
  pays out per the GenLayer verdict (accepted -> hunter, rejected -> poster)
  and closes the bounty. Calling it while the window is still open reverts,
  so the reward can never be paid out before the loser had a chance to appeal.
- appeal_bounty — callable ONLY by the authorized relay, and only while
  the appeal window is still open: records the Kleros dispute id and moves
  the bounty to status "appealed". The relay creates the Kleros dispute
  through the already-deployed Kleros DisputeResolver in the Agentic
  Commerce Court (court 8), with the GenLayer verdict + bounty data as
  evidence and ruling options 1 = refund poster, 2 = pay hunter.
- resolve_appeal — callable ONLY by the authorized relay, once Kleros
  jurors have ruled, and ONLY for the recorded Kleros dispute: the
  relay passes the dispute id it read the ruling from, and the contract
  reverts unless it matches the dispute id recorded by appeal_bounty.
  Pays per the Kleros ruling (1 -> refund poster, 2 -> pay hunter,
  0 -> GenLayer verdict stands) and closes the bounty.

SECURITY MODEL (v3, steward review 2026-12-06):

1. Appeal window enforced before payout. judge_bounty records judged_at
   (unix seconds from the transaction datetime, which GenVM pins
   deterministically — see _now_unix). finalize_bounty reverts with
   "Appeal window is still open" until judged_at + APPEAL_WINDOW_SECONDS.
   A premature finalization attempt cannot redirect the reward.
2. Appeal creation AND resolution are restricted to the authorized relay
   path. appeal_bounty and resolve_appeal both check the caller against
   the stored relay address FIRST (before any state check) and revert with
   "Only the authorized relay can ..." for anyone else. There is no way
   for a third party to forge a dispute (invent a Kleros dispute id) or
   forge a ruling (invent a Kleros ruling): the contract only accepts
   those values from the relay, and the relay only submits values it has
   read on-chain from Kleros (DisputeResolver.disputes +
   KlerosCore.currentRuling on Arbitrum Sepolia) — see relay/relay.js.
   The relay is set to the deployer at deployment; the owner can rotate
   it with set_relay (owner-only).
3. Reward cannot be redirected by a forged dispute, a forged ruling, or
   a premature finalization: every payout path is gated by the checks
   above (relay-only appeal/resolve, window-enforced finalize, and the
   existing status machine). Direct-call tests in tests/direct/ prove
   each attack reverts.
4. Rulings are bound to the recorded dispute. resolve_appeal takes the
   Kleros dispute id as well as the ruling and reverts with "Ruling
   does not match the recorded dispute" unless it equals the dispute id
   recorded by appeal_bounty. A ruling read from a different dispute
   (or invented) cannot be applied to this bounty, even by the relay.
5. Verdict consistency is enforced in _judge: a verdict of "accepted"
   with a non-empty "failed" rubric list reverts ("Judge verdict is
   inconsistent: accepted with failed rubric items"). The LLM cannot
   pay out a deliverable it also says fails the rubric.

Trust model (demo): GenLayer cannot read Arbitrum, so the relay is a
trusted off-chain bridge. It reads the Kleros ruling on-chain
(DisputeResolver.disputes + KlerosCore.currentRuling) and submits it here.
A production version would verify the ruling with a light client or an
attestation instead of trusting the relayer.

Judging uses gl.eq_principle.strict_eq over a strictly-structured verdict,
exactly as in BountyJudge: the leader's LLM returns ONLY JSON (verdict +
rubric item numbers met / failed), normalised with json.dumps(sort_keys=True)
before consensus; human-readable reasons are built deterministically
in-contract. Non-deterministic work (web fetch, LLM call) happens inside the
function the equivalence principle invokes.
"""

import datetime
import json
from dataclasses import dataclass

import genlayer as gl
from genlayer.types import *

# Appeal window after a verdict is recorded (48 hours, in seconds). During
# this window the loser may appeal (via the relay -> Kleros) and the reward
# cannot be paid out. After the window closes with no appeal, anyone may
# call finalize_bounty to pay per the GenLayer verdict.
APPEAL_WINDOW_SECONDS = 2 * 24 * 60 * 60


def _now_unix() -> u256:
    """Current transaction time as a unix timestamp (seconds).

    Deterministic: GenVM pins the stdlib clock to the transaction datetime,
    so every validator re-executing the transaction sees the same value
    (GenLayer docs, "Transaction Context"). The raw ISO datetime from the
    message is used as a fallback; if neither source is available the call
    fails closed — a time-sensitive check that cannot be answered must not
    silently pass.
    """
    try:
        return u256(int(datetime.datetime.now(datetime.timezone.utc).timestamp()))
    except Exception:
        pass
    raw = None
    try:
        raw = gl.message.raw.get("datetime")
    except Exception:
        raw = None
    if raw is None or str(raw).strip() == "":
        try:
            raw = getattr(gl.message, "datetime", None)
        except Exception:
            raw = None
    if raw is None or str(raw).strip() == "":
        try:
            raw = gl.message_raw.get("datetime")
        except Exception:
            raw = None
    if raw is None or str(raw).strip() == "":
        raise Exception("Transaction datetime unavailable")
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return u256(int(dt.timestamp()))


@gl.storage.allow
@dataclass
class Bounty:
    id: u256
    poster: str  # hex address of the poster
    title: str
    rubric: str
    reward: u256  # GEN in wei, locked in escrow
    status: str  # open | submitted | judged | appealed | accepted | rejected | resolved | cancelled
    hunter: str  # hex address of the hunter ("" when none)
    deliverable: str
    evidence_url: str
    verdict: str  # accepted | rejected | ""
    reasons: str
    judged_at: u256  # unix seconds the verdict was recorded (0 until judged)
    kleros_dispute_id: u256  # Kleros dispute id on Arbitrum Sepolia (0 = none)
    kleros_ruling: u256  # 0 = none/refuse, 1 = refund poster, 2 = pay hunter


class AppealableBountyJudge(gl.contract.Contract):
    bounties: gl.storage.TreeMap[u256, Bounty]
    bounty_count: u256
    owner: str  # hex address of the deployer; may rotate the relay
    relay: str  # hex address authorized to record appeals and rulings

    def __init__(self):
        self.bounty_count = 0
        deployer = gl.message.sender_address.as_hex
        self.owner = deployer
        # The deployer is the authorized relay. The relay is the off-chain
        # bridge that creates Kleros disputes and submits verified rulings;
        # only it may call appeal_bounty / resolve_appeal.
        self.relay = deployer

    @gl.public.write.payable
    def create_bounty(self, title: str, rubric: str) -> u256:
        reward = gl.message.value
        if reward <= 0:
            raise Exception("Bounty reward must be greater than 0")
        if len(title) == 0 or len(rubric) == 0:
            raise Exception("Title and rubric are required")
        bounty_id = self.bounty_count
        self.bounty_count += 1
        self.bounties[bounty_id] = Bounty(
            id=bounty_id,
            poster=gl.message.sender_address.as_hex,
            title=title,
            rubric=rubric,
            reward=reward,
            status="open",
            hunter="",
            deliverable="",
            evidence_url="",
            verdict="",
            reasons="",
            judged_at=0,
            kleros_dispute_id=0,
            kleros_ruling=0,
        )
        return bounty_id

    @gl.public.write
    def submit_deliverable(
        self, bounty_id: u256, deliverable: str, evidence_url: str
    ) -> None:
        bounty = self.bounties[bounty_id]
        if bounty.status != "open":
            raise Exception("Bounty is not open")
        if gl.message.sender_address.as_hex == bounty.poster:
            raise Exception("Poster cannot submit to their own bounty")
        if len(deliverable) == 0 or len(evidence_url) == 0:
            raise Exception("Deliverable and evidence URL are required")
        bounty.hunter = gl.message.sender_address.as_hex
        bounty.deliverable = deliverable
        bounty.evidence_url = evidence_url
        bounty.status = "submitted"
        self.bounties[bounty_id] = bounty

    def _judge(self, rubric: str, deliverable: str, evidence_url: str) -> dict:
        """Run the AI judge. Returns {"verdict": ..., "reasons": ...}."""

        def get_verdict() -> str:
            evidence = gl.nondet.web.render(evidence_url, mode="text")
            task = (
                "You are an impartial judge. The rubric lists numbered "
                "requirements. Decide whether the deliverable satisfies "
                "the rubric, using the evidence page text.\n\n"
                "Rubric:\n"
                + rubric
                + "\n\nDeliverable summary:\n"
                + deliverable
                + "\n\nEvidence page text:\n"
                + evidence[:4000]
                + "\n\nRespond with JSON only, no other text: "
                '{"verdict": "accepted" or "rejected", '
                '"met": [numbers of rubric items satisfied], '
                '"failed": [numbers of rubric items not satisfied]}. '
                "Accept only if every rubric item is satisfied."
            )
            result = gl.nondet.exec_prompt(task, response_format="json")
            return json.dumps(result, sort_keys=True)

        verdict_json = gl.eq_principle.strict_eq(get_verdict)
        try:
            result = json.loads(verdict_json)
        except Exception:
            raise Exception("Judge returned output that is not valid JSON")
        verdict = result.get("verdict", "")
        if verdict not in ("accepted", "rejected"):
            raise Exception("Judge returned an invalid verdict")
        met = result.get("met", [])
        failed = result.get("failed", [])
        if verdict == "accepted" and failed:
            # A verdict that pays out must not also list failed rubric
            # items: the LLM verdict is self-contradictory. Reject it
            # (revert) so the bounty can be re-judged instead of paying
            # for a deliverable the judge itself says fails the rubric.
            raise Exception(
                "Judge verdict is inconsistent: accepted with failed rubric items"
            )
        met_s = ", ".join(str(x) for x in met) if met else "none"
        failed_s = ", ".join(str(x) for x in failed) if failed else "none"
        reasons = "Rubric items met: " + met_s + ". Items failed: " + failed_s + "."
        return {"verdict": verdict, "reasons": reasons}

    @gl.public.write
    def judge_bounty(self, bounty_id: u256) -> None:
        bounty = self.bounties[bounty_id]
        if bounty.status != "submitted":
            raise Exception("Bounty has no submission to judge")
        result = self._judge(bounty.rubric, bounty.deliverable, bounty.evidence_url)
        bounty.verdict = result["verdict"]
        bounty.reasons = result["reasons"]
        # Verdict recorded, but NO payout yet — the appeal window opens.
        bounty.judged_at = _now_unix()
        bounty.status = "judged"
        self.bounties[bounty_id] = bounty

    @gl.public.write
    def set_relay(self, new_relay: str) -> None:
        """Rotate the authorized relay. Owner-only.

        Lets the owner point the appeal/resolve path at a new relay key
        without redeploying. The relay is the only caller allowed to
        record a Kleros dispute id (appeal_bounty) or execute a Kleros
        ruling (resolve_appeal).
        """
        if gl.message.sender_address.as_hex != self.owner:
            raise Exception("Only the contract owner can change the relay")
        if len(new_relay) != 42 or not new_relay.startswith("0x"):
            raise Exception("Invalid relay address")
        self.relay = new_relay

    def _require_relay(self, action: str) -> None:
        """Gate appeal creation / resolution to the authorized relay.

        Checked FIRST, before any state check, so a forged call from any
        other address is rejected even before the bounty state is read.
        """
        if gl.message.sender_address.as_hex != self.relay:
            raise Exception("Only the authorized relay can " + action)

    @gl.public.write
    def appeal_bounty(self, bounty_id: u256, kleros_dispute_id: u256) -> None:
        """Record that a Kleros appeal has been opened for a judged bounty.

        Callable ONLY by the authorized relay, and only while the appeal
        window is still open. The relay calls this AFTER it creates the
        Kleros dispute on Arbitrum Sepolia (Agentic Commerce Court) via
        the DisputeResolver. A forged dispute id from anyone else is
        rejected by the relay check.
        """
        self._require_relay("record an appeal")
        bounty = self.bounties[bounty_id]
        if bounty.status != "judged":
            raise Exception("Only a judged bounty can be appealed")
        if kleros_dispute_id <= 0:
            raise Exception("A Kleros dispute id is required")
        if bounty.judged_at == 0:
            raise Exception("Bounty has no judgement time recorded")
        if _now_unix() >= bounty.judged_at + APPEAL_WINDOW_SECONDS:
            raise Exception("Appeal window has closed")
        bounty.kleros_dispute_id = kleros_dispute_id
        bounty.status = "appealed"
        self.bounties[bounty_id] = bounty

    @gl.public.write
    def resolve_appeal(
        self, bounty_id: u256, kleros_dispute_id: u256, kleros_ruling: u256
    ) -> None:
        """Execute the Kleros ruling and close the bounty.

        Callable ONLY by the authorized relay, after it has read the
        ruling on-chain from the DisputeResolver / KlerosCore on Arbitrum
        Sepolia. A forged ruling from anyone else is rejected by the
        relay check. The ruling is BOUND to the recorded dispute: the
        relay must pass the Kleros dispute id it read the ruling from,
        and the call reverts unless it matches the dispute id recorded
        by appeal_bounty — so a ruling from a different dispute (or an
        invented one) cannot be applied to this bounty, even by the
        relay. There is no time window here: once an appeal is open, it
        must stay resolvable whenever Kleros rules.

        kleros_dispute_id: must equal the dispute recorded by
        appeal_bounty for this bounty.
        kleros_ruling: 1 = refund poster, 2 = pay hunter,
        0 = refuse to arbitrate -> GenLayer verdict stands.
        """
        self._require_relay("resolve an appeal")
        bounty = self.bounties[bounty_id]
        if bounty.status != "appealed":
            raise Exception("Bounty has no open appeal to resolve")
        if kleros_dispute_id != bounty.kleros_dispute_id:
            raise Exception("Ruling does not match the recorded dispute")
        if kleros_ruling not in (0, 1, 2):
            raise Exception("Invalid Kleros ruling")
        bounty.kleros_ruling = kleros_ruling
        if kleros_ruling == 1:
            # Kleros: refund the poster.
            bounty.status = "resolved"
            self.bounties[bounty_id] = bounty
            gl.chain.Account(Address(bounty.poster)).emit_transfer(bounty.reward)
        elif kleros_ruling == 2:
            # Kleros: pay the hunter.
            bounty.status = "resolved"
            self.bounties[bounty_id] = bounty
            gl.chain.Account(Address(bounty.hunter)).emit_transfer(bounty.reward)
        else:
            # Refuse to arbitrate: fall back to the GenLayer verdict.
            self._pay_per_verdict(bounty)

    @gl.public.write
    def finalize_bounty(self, bounty_id: u256) -> None:
        """Close a judged bounty with no appeal: pay per GenLayer verdict.

        Enforces the appeal window: reverts while the window is still
        open, so the reward cannot be paid out before the loser had a
        chance to appeal. Only after judged_at + APPEAL_WINDOW_SECONDS
        may anyone finalize.
        """
        bounty = self.bounties[bounty_id]
        if bounty.status != "judged":
            raise Exception("Only a judged bounty can be finalized")
        if bounty.judged_at == 0:
            raise Exception("Bounty has no judgement time recorded")
        if _now_unix() < bounty.judged_at + APPEAL_WINDOW_SECONDS:
            raise Exception("Appeal window is still open")
        self._pay_per_verdict(bounty)

    def _pay_per_verdict(self, bounty: Bounty) -> None:
        if bounty.verdict == "accepted":
            bounty.status = "accepted"
            self.bounties[bounty.id] = bounty
            gl.chain.Account(Address(bounty.hunter)).emit_transfer(bounty.reward)
        else:
            bounty.status = "rejected"
            self.bounties[bounty.id] = bounty
            gl.chain.Account(Address(bounty.poster)).emit_transfer(bounty.reward)

    @gl.public.write
    def cancel_bounty(self, bounty_id: u256) -> None:
        bounty = self.bounties[bounty_id]
        if bounty.status != "open":
            raise Exception("Only an open bounty can be cancelled")
        if gl.message.sender_address.as_hex != bounty.poster:
            raise Exception("Only the poster can cancel")
        bounty.status = "cancelled"
        self.bounties[bounty_id] = bounty
        gl.chain.Account(Address(bounty.poster)).emit_transfer(bounty.reward)

    @gl.public.view
    def get_bounty(self, bounty_id: u256) -> dict:
        b = self.bounties[bounty_id]
        return {
            "id": b.id,
            "poster": b.poster,
            "title": b.title,
            "rubric": b.rubric,
            "reward": b.reward,
            "status": b.status,
            "hunter": b.hunter,
            "deliverable": b.deliverable,
            "evidence_url": b.evidence_url,
            "verdict": b.verdict,
            "reasons": b.reasons,
            "judged_at": b.judged_at,
            "appeal_deadline": b.judged_at + APPEAL_WINDOW_SECONDS if b.judged_at != 0 else 0,
            "kleros_dispute_id": b.kleros_dispute_id,
            "kleros_ruling": b.kleros_ruling,
        }

    @gl.public.view
    def get_bounty_count(self) -> u256:
        return self.bounty_count

    @gl.public.view
    def get_relay(self) -> str:
        return self.relay

    @gl.public.view
    def get_owner(self) -> str:
        return self.owner

    @gl.public.view
    def get_appeal_window_seconds(self) -> u256:
        return APPEAL_WINDOW_SECONDS

    @gl.public.view
    def get_all_bounties(self) -> dict:
        return {
            bounty_id: {
                "id": b.id,
                "poster": b.poster,
                "title": b.title,
                "rubric": b.rubric,
                "reward": b.reward,
                "status": b.status,
                "hunter": b.hunter,
                "deliverable": b.deliverable,
                "evidence_url": b.evidence_url,
                "verdict": b.verdict,
                "reasons": b.reasons,
                "judged_at": b.judged_at,
                "appeal_deadline": b.judged_at + APPEAL_WINDOW_SECONDS if b.judged_at != 0 else 0,
                "kleros_dispute_id": b.kleros_dispute_id,
                "kleros_ruling": b.kleros_ruling,
            }
            for bounty_id, b in self.bounties.items()
        }
