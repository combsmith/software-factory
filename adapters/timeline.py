"""The facts a pull request's timeline and reviews give: who acted, of what kind and with what access, every label
event, every review with who dismissed it and what it was before, when a person with write access last acted, and how
many acts the Factory has made since (design section 3.3, decision 0003).

An actor's kind comes from GitHub's account type and the configuration the caller gives, by account id, never from a
name's spelling (decision 0005, L-57): `machine_user` is the User the caller names as the approver and no other; `lens`
is a Bot the caller names as a Lens's App, read as that Lens's name; any other Bot is `app`; any other User is `human`.
An event a User made through an App, one that names `performed_via_github_app`, is the App's act, made with that
person's token, and no person's: its label event or its dismissal is read as `app`, named by the User's login, and
writes nothing; but an approval it dismissed is read as dismissed by that person, so it ends, the reading that lets
nothing through. What names the App is read strictly: null or absent is none, an App with its id is one, and
anything else cannot be read (issue 368). A User's write access is read from the repository's collaborator permission, `admin`,
`maintain` or `write`, never `triage`, once a login for the snapshot and never from an association (the Maintainer's
ruling on #222); the machine user's too, since its approval stands only while it can write. An App's write access is
never asked; the same read types a thread's resolver by its id where its comments cannot (decision 0067). A User whose
login ends `[bot]`, or is no login GitHub gives, is refused: the read was wrong.

The timeline and the reviews are read page by page, following the `link` header's next page, and are whole only when
the last page names no next one, never by a page's length (section 3.3). An item that is not an object is refused,
never skipped. No text of GitHub's reaches a part: a review's body, a dismissal's message and a comment are never read.
"""
from __future__ import annotations

import concurrent.futures
import copy
import datetime
import hashlib
import re
import urllib.parse

from adapters.github import DIFF, Unanswered, raw, request
from adapters.pull import blobs, canonical
from kernel.terms import BOT_SUFFIX

PAGE = 100
# The pages read at most, a thousand items, of an issue's timeline or of a pull request it lists as linked, and of a pull
# request's own timeline and its reviews. Anyone can comment or review, so each read is bounded; past the bound it is not
# whole, and said to be cut: an issue's own, and the pull request's as `timeline_bounded` (decisions 0234 and 1150). The
# seen port reads its comments, and the timelines and reviews it reads itself, to the same bound (decision 1151).
BOUND = 10
WRITE = {"admin", "maintain", "write"}
PERMISSIONS = WRITE | {"triage", "read", "none"}
STATES = {"APPROVED": "approved", "CHANGES_REQUESTED": "changes_requested", "COMMENTED": "commented",
          "DISMISSED": "dismissed"}
BEFORE = {"approved", "changes_requested", "commented"}
SHA = re.compile(r"^[0-9a-f]{40}$")
LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
NEXT = re.compile(r'<[^>]*>;\s*rel="next"')
# The acts that move work on, which the act ceiling counts when a Factory identity made them (decision 0003).
QUEUE = {"added_to_merge_queue", "removed_from_merge_queue"}
LABELS = {"labeled", "unlabeled"}
# What an actor on the timeline did themselves. `mentioned` and `subscribed` name whom an act touched, not who acted,
# and `committed` names a commit's author, which whoever makes the commit writes: none is anyone's action.
ACTIONS = LABELS | QUEUE | {"commented", "reviewed", "review_dismissed", "review_requested", "review_request_removed",
                            "head_ref_force_pushed", "head_ref_restored", "ready_for_review", "convert_to_draft",
                            "closed", "reopened", "merged", "renamed", "assigned", "unassigned", "locked", "unlocked"}


def _time(value) -> str:
    try:
        datetime.datetime.strptime(str(value), "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise Unanswered("a time on the timeline cannot be read") from None
    return value


def _object(item, what: str) -> dict:
    if not isinstance(item, dict):
        raise Unanswered("an item of %s is not one GitHub gives" % what)
    return item


def _kind(event: dict) -> dict:
    """An event whose kind can be read: one with none could be a label's, so it is refused, never passed over."""
    if not isinstance(event.get("event"), str) or not event["event"]:
        raise Unanswered("an event of the timeline names no kind")
    return event


class Accounts:
    """Who an actor is, read once a login for one snapshot: its kind, its name and whether it can write.

    `approver` is the machine user, `(id, "User")`; `lenses` maps each Lens's App, `(id, "Bot")`, to the Lens's name;
    `factory` is every App account of the Factory's, `(id, "Bot")`, whose acts the act ceiling counts; `queue` is the
    queue App's, `(id, "Bot")`, or None while it has none, which types no account queue (issue 389). `apps` maps each
    Factory App whose account the configuration holds, `(id, "Bot")`, to the name it is configured under, as REST spells
    a Bot's login, `[bot]` and all: that App is named by its id, as a Lens is, never by the login it shows. `reserved`
    names, as REST spells them, Apps the configuration declares by name though it may hold no account of theirs: no
    account but one `apps` names by its id may show one (Carbon). `roles` is each Role App's account, `(id, "Bot")`: a
    comment of its on an issue is that Role's, and, held under `roles` alone, no act of its is counted against the act
    ceiling, which counts the acts made with no model Run; one that is also a Lens's App is counted as a Lens's (issue 901)."""

    def __init__(self, transport, repo: str, approver: tuple, lenses: dict, factory=(), queue=None, apps=None,
                 reserved=(), roles=()):
        self.transport, self.repo, self.approver = transport, repo, tuple(approver)
        self.lenses, self.factory, self.answers, self.roles = dict(lenses), set(factory), {}, set(roles)
        self.queue = tuple(queue) if queue is not None else None
        self.apps, self.reserved = dict(apps or {}), set(reserved)
        # The first thread to ask a login asks it; the rest wait on and read its answer (decision 1138).
        self.asked = {}

    def named(self, login: str, ident: int, kind: str) -> str:
        """A Bot's name: the one configured for its id, else the login it shows. A User's login, which holds no bracket,
        can never be an App's configured name with its `[bot]`. Another account showing that name, or a reserved one, as
        a slug reused after a rename could, is refused: it is no App the configuration holds, and the read cannot say
        whose act it was. The names are compared without the suffix, so a login GraphQL spells with none, as
        `adapters/threads.py` passes it on, is refused as REST's is; a User's login is compared as it is, since a person
        may hold an App's name without its suffix (issue 965)."""
        if (ident, kind) in self.apps:
            return self.apps[(ident, kind)]
        self.unclaimed(login, ident, kind)
        return login

    def unclaimed(self, login: str, ident: int, kind: str) -> str:
        """`login`, refused where it shows a name the configuration holds for another id, or one it reserves that is not
        this account's own (issue 965)."""
        spell = _plain if kind == "Bot" else (lambda name: name)
        mine = self.apps.get((ident, kind))
        others = [name for held, name in self.apps.items() if held != (ident, kind)] \
            + [name for name in self.reserved if name != mine]
        if spell(login) in map(spell, others):
            raise Unanswered("an account shows the name of an App the configuration holds by another id")
        return login

    def _permission(self, login: str) -> dict:
        """The repo's permission answer for `login`, read once a login for all the reader serves."""
        mine = concurrent.futures.Future()
        held = self.asked.setdefault(login, mine)       # one step, so one thread alone finds its own
        if held is mine:
            try:
                self._ask(login)
            finally:
                mine.set_result(None)
        held.result()
        found = self.answers.get(login, "no answer")      # none where the first ask failed but for want of an answer
        if not isinstance(found, dict):
            raise Unanswered("the permission of %s answered %s" % (login, found))
        return found

    def _ask(self, login: str) -> None:
        path = "/repos/%s/collaborators/%s/permission" % (self.repo, urllib.parse.quote(login, safe=""))
        # An answer that failed is kept too, one that never came among them, so a login is asked once however often it
        # appears.
        try:
            answer = self.transport.send(request("GET", path))
        except Unanswered:
            answer = {"status": "no answer", "body": None}
        ok = answer["status"] == 200 and isinstance(answer["body"], dict)
        self.answers[login] = answer["body"] if ok else answer["status"]

    def through(self, transport) -> "Accounts":
        """This reader asking by `transport`, sharing its answers and asks under way (decision 1138)."""
        view = copy.copy(self)
        view.transport = transport
        return view

    def _can_write(self, login: str) -> bool:
        level = self._permission(login).get("permission")
        if level not in PERMISSIONS:
            raise Unanswered("a permission GitHub does not give: %r" % (level,))
        return level in WRITE

    def typed(self, login, ident):
        """The type, a User or a Bot, of the account `ident` by the repo's permission read of `login`, which answers
        the account with its id and type (trials/P-53.json); None where that read fails, or answers another id, or no
        type GitHub gives. The login only asks: what answers is held to the id."""
        if not (isinstance(login, str) and login and isinstance(ident, int) and not isinstance(ident, bool)
                and ident >= 1):
            return None
        try:
            user = self._permission(login).get("user")
        except Unanswered:
            return None
        if not isinstance(user, dict) or type(user.get("id")) is not int or user.get("id") != ident \
                or user.get("type") not in ("User", "Bot"):
            return None
        return user["type"]

    @staticmethod
    def account(raw_actor) -> tuple:
        """`(login, id, type)` of a GitHub user object; refused when it cannot be read."""
        if not isinstance(raw_actor, dict):
            raise Unanswered("an actor cannot be read")
        login, ident, kind = raw_actor.get("login"), raw_actor.get("id"), raw_actor.get("type")
        if not isinstance(login, str) or not login or not isinstance(ident, int) or isinstance(ident, bool) \
                or kind not in ("User", "Bot"):
            raise Unanswered("an actor cannot be read")
        return login, ident, kind

    def actor(self, raw_actor) -> dict:
        """`{kind, name, can_write}` for a GitHub user object; refused when it cannot be read or contradicts itself."""
        login, ident, kind = self.account(raw_actor)
        if kind == "Bot":
            # A Lens is told by its id and read as the Lens's own name whatever login it shows, so no name it shows is
            # read as an App's (issue 901).
            if (ident, kind) in self.lenses:
                return {"kind": "lens", "name": self.lenses[(ident, kind)], "can_write": False}
            # The queue App's name is the login it shows, held to the refusal an App's is, whether or not its id is held
            # among the Apps: renamed onto a name the configuration holds or reserves, it could be read as that App
            # (issue 965).
            if (ident, kind) == self.queue:
                return {"kind": "queue", "name": self.unclaimed(login, ident, kind), "can_write": False}
            return {"kind": "app", "name": self.named(login, ident, kind), "can_write": False}
        _user(login)
        if (ident, kind) == self.approver:
            return {"kind": "machine_user", "name": login, "can_write": self._can_write(login)}
        return {"kind": "human", "name": login, "can_write": self._can_write(login)}

    def acted(self, event: dict) -> dict:
        """Who made a timeline event, as `actor` reads its account. An App acting with a person's token, which the
        event's `performed_via_github_app` names, is an App, never that person: it cannot write, and its write access
        is never asked (issue 368). The machine user, a Lens and any Bot are read as `actor` reads them."""
        raw = event.get("actor")
        if via_app(event):
            login, ident, kind = self.account(raw)
            if kind == "User" and (ident, kind) != self.approver:
                return {"kind": "app", "name": _user(login), "can_write": False}
        return self.actor(raw)

    def factory_made(self, raw_actor) -> bool:
        """Whether an act was the Factory's: the machine user's, or one of the Factory's Apps'."""
        _, ident, kind = self.account(raw_actor)
        return (ident, kind) == self.approver or (ident, kind) in self.factory


def _plain(name: str) -> str:
    """A Bot's name without the suffix REST spells its login with, as GraphQL spells it."""
    return name[:-len(BOT_SUFFIX)] if isinstance(name, str) and name.endswith(BOT_SUFFIX) else name


def _user(login: str) -> str:
    """A User's login, refused where it is none GitHub gives: the read was wrong."""
    if login.endswith("[bot]") or not LOGIN.match(login):
        raise Unanswered("a User whose login is none GitHub gives: the read was wrong")
    return login


def via_app(event: dict) -> bool:
    """Whether a timeline event was made through an App, as its `performed_via_github_app` names one: null or absent
    is not; an App, an object with its id, is; anything else cannot be read, so no event of it is read as a person's
    for want of an App (issue 368)."""
    app = event.get("performed_via_github_app")
    if app is None:
        return False
    if isinstance(app, dict) and type(app.get("id")) is int and app["id"] > 0:
        return True
    raise Unanswered("an event names the App it was made through in a way that cannot be read")


def _pages(transport, path: str) -> tuple:
    """Every item of a list, page by page, each page the one the last named as next; whole only when the last page
    names no next one."""
    items, whole, _ = _paged(transport, path, None)
    return items, whole


def _paged(transport, path: str, most) -> tuple:
    """`(items, whole, bounded)`: `_pages`, but with `most` no page past that many is asked, and a last page read that
    still names a next one leaves the list not whole and `bounded`."""
    items, page = [], 1
    while True:
        answer = transport.send(request("GET", path if page == 1 else "%s&page=%d" % (path, page)))
        if answer["status"] != 200:
            raise Unanswered("%s answered %d" % (path.split("?")[0], answer["status"]))
        if not isinstance(answer["body"], list):
            return items, False, False
        items += answer["body"]
        if not NEXT.search(str((answer.get("headers") or {}).get("link", ""))):
            return items, True, False
        if most is not None and page >= most:
            return items, False, True
        page += 1


def events(transport, pull: dict) -> tuple:
    """The pull request's timeline, as GitHub lists it, oldest first, and whether it was read whole."""
    repo = pull["base"]["repo"]["full_name"]
    return _pages(transport, "/repos/%s/issues/%d/timeline?per_page=%d" % (repo, pull["number"], PAGE))


def bounded(transport, pull: dict) -> tuple:
    """`(events, whole, bounded)`: the timeline as `events` reads it, but no more than `BOUND` pages of it; one that
    names a page past them is not whole, and bounded (decision 0234)."""
    repo = pull["base"]["repo"]["full_name"]
    return _paged(transport, "/repos/%s/issues/%d/timeline?per_page=%d" % (repo, pull["number"], PAGE), BOUND)


def reopened_at(timeline: list):
    """When the pull request was last reopened, from its timeline's `reopened` events, or None if it never was
    (trials/P-7.reopened.json). A reopening whose time cannot be read refuses the read."""
    found = None
    for event in timeline:
        event = _object(event, "the timeline")
        if event.get("event") == "reopened":
            at = _time(event.get("created_at"))
            found = at if found is None or at > found else found
    return found


def label_events(timeline: list, accounts: Accounts) -> list:
    """Every labeled and unlabeled event, with its label, who made it and when, as the timeline lists them. One an App
    made with a person's token is the App's: it ends no Hold, hands-off or admission of a person's (L-02, issue 368)."""
    found = []
    for event in timeline:
        event = _kind(_object(event, "the timeline"))
        if event["event"] not in LABELS:
            continue
        name = (event.get("label") or {}).get("name") if isinstance(event.get("label"), dict) else None
        if not isinstance(name, str) or not name:
            raise Unanswered("a label event names no label")
        found.append({"label": name, "action": event["event"], "by": accounts.acted(event),
                      "at": _time(event.get("created_at"))})
    return found


def _content(transport, repo: str, base_head: str, commit: str) -> str:
    """The content id of a commit, as the pull request's own is: the sha256 of the bytes of its diff against its merge
    base, each index line cut as `adapters/pull.py` cuts it. A diff GitHub will not serve, `too_large`, or one of a
    commit no longer there, is the commit's own id hashed, as `adapters/pull.py` does for the head: never the same as a
    served diff's, so never read as unchanged."""
    if not SHA.match(str(commit)) or not SHA.match(str(base_head)):
        raise Unanswered("a review's commit or the base's head cannot be read")
    path = "/repos/%s/compare/%s...%s" % (repo, base_head, commit)
    answer = transport.send(request("GET", path, accept=DIFF))
    if answer["status"] == 404 or (answer["status"] == 406 and isinstance(answer["body"], dict) and any(
            isinstance(e, dict) and e.get("code") == "too_large" for e in answer["body"].get("errors") or ())):
        return "sha256:" + hashlib.sha256(commit.encode()).hexdigest()
    if answer["status"] != 200 or not isinstance(answer["body"], str):
        raise Unanswered("the content of %s answered %d" % (commit, answer["status"]))
    return "sha256:" + hashlib.sha256(raw(canonical(answer["body"], blobs(transport, path, answer["body"])))).hexdigest()


def _dismissals(timeline: list) -> dict:
    """Each dismissed review's id, with the event that dismissed it and what it was before, from the timeline."""
    found = {}
    for event in timeline:
        event = _object(event, "the timeline")
        if event.get("event") == "review_dismissed":
            what = event.get("dismissed_review") if isinstance(event.get("dismissed_review"), dict) else {}
            found[what.get("review_id")] = (event, what.get("state"))
    return found


def reviews(transport, pull: dict, timeline: list, accounts: Accounts, base_head: str, kept=None,
            timeline_whole=True) -> tuple:
    """`(reviews, whole, cut)`: every submitted review, with who submitted it, its state as GitHub holds it now, its
    commit and that commit's content id, and, from the timeline, who dismissed it and what it was before; whether the
    list was read whole; and whether it was cut at its bound. `kept`, where given, keeps the list as GitHub gave it, for
    reconciliation (`adapters/seen.py`). Anyone can review a pull request, so the list is read to `BOUND` pages, as its
    timeline is (issue 1009, decision 0234). A dismissal a timeline not read whole does not hold may be past its end, so
    the reviews are then not whole, where one read whole refuses the read."""
    repo = pull["base"]["repo"]["full_name"]
    listed, whole, cut = _paged(transport, "/repos/%s/pulls/%d/reviews?per_page=%d" % (repo, pull["number"], PAGE),
                                BOUND)
    if kept is not None:
        kept["reviews"] = (listed, whole)
    dismissals = _dismissals(timeline)
    contents, found = {}, []
    for review in listed:
        review = _object(review, "the reviews")
        if review.get("state") == "PENDING":
            continue
        state = STATES.get(review.get("state"))
        if state is None:
            raise Unanswered("a review state GitHub does not give: %r" % (review.get("state"),))
        # One dismissed past a timeline not read whole is left out before its commit is asked, so no read for it can
        # refuse the snapshot (Astra).
        if state == "dismissed" and review.get("id") not in dismissals and timeline_whole is not True:
            whole = False
            continue
        commit = review.get("commit_id")
        if commit not in contents:
            contents[commit] = _content(transport, repo, base_head, commit)
        dismissed_by = dismissed_from = None
        if state == "dismissed":
            if review.get("id") not in dismissals:
                raise Unanswered("a dismissed review whose dismissal the timeline does not hold")
            dismissal, before = dismissals[review["id"]]
            if before not in BEFORE:
                raise Unanswered("a dismissed review whose state before cannot be read")
            # A dismissal an App made with a person's token is the App's, so a request for changes it dismissed still
            # stands; but an approval it dismissed is read as that person's, and ends: each reading lets nothing
            # through that the other would hold (issue 368).
            acted = accounts.acted(dismissal)
            dismissed_by = accounts.actor(dismissal.get("actor")) if before == "approved" else acted
            dismissed_from = before
        found.append({"by": accounts.actor(review.get("user")), "state": state, "commit": commit,
                      "content_id": contents[commit], "submitted_at": _time(review.get("submitted_at")),
                      "dismissed_by": dismissed_by, "dismissed_from": dismissed_from})
    return found, whole, cut


def since_writer(timeline: list, accounts: Accounts) -> dict:
    """When a person with write access last acted on the timeline, and how many acts the Factory made since: each
    approval by the machine user, a dismissed one among them, since a dismissal takes nothing back of the act; each
    label and each entry to or exit from the merge queue the machine user or a Factory App made (decision 0003). An
    act in the same second as a writer's action is counted, the reading that stops work. An action an App took with a
    person's token is no action of that person's."""
    dismissals = _dismissals(timeline)
    last, acts = None, []
    for event in timeline:
        event = _object(event, "the timeline")
        kind = event.get("event")
        if kind not in ACTIONS:
            continue
        who = event.get("actor") or event.get("user")
        at = _time(event.get("created_at") or event.get("submitted_at"))
        actor = accounts.actor(who)
        if actor["kind"] == "human" and actor["can_write"] and not via_app(event):
            last = at if last is None or at > last else last
            continue
        if not accounts.factory_made(who):
            continue
        state = str(event.get("state")).lower()
        approval = kind == "reviewed" and actor["kind"] == "machine_user" and (
            state == "approved" or (state == "dismissed" and (dismissals.get(event.get("id")) or (None, None))[1] == "approved"))
        if approval or kind in LABELS | QUEUE:
            acts.append(at)
    return {"last_writer_action_at": last, "acts_since_writer": sum(1 for at in acts if last is None or at >= last)}
