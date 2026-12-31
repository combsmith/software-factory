"""How the acceptance contract stands at the head of the draft the Factory opened for an issue: `contract` of a linked
pull request in `issue-facts/1`, read only where the issue rule would admit a round on it, its checks failing, or mark
it ready, its checks passing (decisions 2632 and 2646, I-29).

The word is the Kernel's own: `kernel/derive.py`'s `contract_reading` on the draft's reviews, content and contract,
with the Kernel's configuration. The contract is that of the issue being read, and only for a draft on a work branch
of that issue, as `kernel/issue.py`'s `draft_head` holds it (decision 2641). A read not whole or
cut, a diff read short, a review that cannot be read, or any reading but the four words, leaves it null, and the
Kernel defers. `contracts` keeps by the draft's number the approved commit's contract, whatever the word.
"""
from __future__ import annotations

from adapters import acceptance, contract, pull as pulls, timeline
from adapters.github import Unanswered
from kernel import derive, issue as rule

READINGS = {"contract_not_approved": "not_approved", "contract_changed": "changed"}


def word(facts: dict, kernel: dict):
    """`approved`, `none`, `not_approved`, `changed` or None, from the draft's facts as `facts/1` names them."""
    if any(facts["complete"].get(part) is not True for part in ("acceptance", "reviews")):
        return None
    if derive.unreadable_reviews(facts, kernel):
        return None
    if facts["acceptance"] is None:
        return "none"
    reading = derive.contract_reading(facts, kernel)
    if reading is None:
        return "approved"
    return READINGS.get(reading["reason"])


def read(transport, pull: dict, number: int, head, events: list, whole: bool, accounts: timeline.Accounts, own: dict,
         kernel: dict, nodes: dict, contracts=None):
    """The draft's `contract` for issue `number`, from REST's read of it, `pull`, its `head` as
    `adapters/draft_checks.head` tells it, its timeline `events`, whether read `whole`, and `nodes`, the check runs its
    checks were read with; else None."""
    try:
        if not rule.draft_head({"head": head}, number):
            return None
        repo = pull["base"]["repo"]["full_name"]
        asked, asked_whole, asked_cut = acceptance.asks(transport, repo, number,
                                                        acceptance.labelled(transport, repo, number), accounts)
        if not asked_whole or asked_cut:
            return None
        branch = pulls.base(transport, pull)
        reviews, reviews_whole, reviews_cut = timeline.reviews(transport, pull, events, accounts, branch["head"], None,
                                                               whole)
        if not reviews_whole or reviews_cut:
            return None
        found, found_whole, content, kept = None, True, None, {}
        if asked:
            diffed = pulls.diff(transport, pull, branch["head"])
            if diffed["complete"] is not True:
                return None
            content = diffed["content_id"]
            found, found_whole = contract.read(transport, repo, number, reviews, head["sha"],
                                               nodes["check_runs"] + (content,), kept)
        facts = {"class": own["class"], "author": own["author"], "acceptance": found, "reviews": reviews,
                 "content_id": content, "last_reopened_at": timeline.reopened_at(events),
                 "complete": {"acceptance": found_whole, "reviews": reviews_whole}}
        said = word(facts, kernel)
        if contracts is not None and "approved" in kept:
            contracts[pull["number"]] = kept["approved"]
        return said
    except (Unanswered, KeyError, TypeError, AttributeError):
        return None
