"""The facts port's reads of a pull request, replayed from the trials' fixtures through the one transport.

Each test feeds a part of `adapters/pull.py` the exchanges a fixture recorded, through `adapters.github.Replay`, which
answers nothing a fixture does not hold, and holds the part to what the fixture shows GitHub said. Nothing here reaches
the network: the live transport is held by what it refuses before it sends anything.
"""
from __future__ import annotations

import base64
import concurrent.futures
import copy
import datetime
import email.utils
import hashlib
import io
import json
import os
import pathlib
import re
import unittest
import urllib.parse
import zipfile
from unittest import mock

from adapters import acceptance, applied, artifacts, base, branches, checks, closed, draft_checks, edits, effects, facts, github, heldout, issues, items, keyword_spans, linked, \
    opening, passes, pull, push, records, pause, rules, texts, threads, timeline
from controller import shared
from guards import patch
from guards import push as guard
from harness import apply, task
from kernel import brakes, terms
from tests.support import pending

ROOT = pathlib.Path(__file__).resolve().parent.parent


def exchanges(name: str) -> list:
    return json.loads((ROOT / "trials" / ("%s.json" % name)).read_text())["exchanges"]


def rollup(name: str, at: int) -> list:
    """The check runs of a head, as a fixture's GraphQL read of its status rollup gave them."""
    return body(name, at)["data"]["repository"]["object"]["statusCheckRollup"]["contexts"]["nodes"]


def body(name: str, at: int):
    return copy.deepcopy(exchanges(name)[at]["response"]["body"])


def replay(name: str, *at: int) -> github.Replay:
    found = exchanges(name)
    return github.Replay([found[i] for i in at])


MAINTAINER = 36422719      # the Maintainer's account id, as the fixtures record it


def person(ident: int = MAINTAINER) -> dict:
    return {"maintainer": {(ident, "User")}}


class Transport(unittest.TestCase):
    def test_a_replay_answers_only_what_the_fixture_holds_and_each_once(self):
        # L-51: the shared stub that answered empty for calls it did not know let real flags go untested.
        repo = json.loads((ROOT / "trials" / "P-29.base.json").read_text())["repo"]
        transport = replay("P-29.base", 9)
        branch = transport.send(github.request("GET", "/repos/%s/branches/main" % repo))
        self.assertEqual((branch["status"], branch["body"]["protected"]), (200, False))
        with self.assertRaises(github.Unanswered):
            transport.send(github.request("GET", "/repos/%s/branches/main" % repo))
        with self.assertRaises(github.Unanswered):
            replay("P-29.base", 9).send(github.request("GET", "/repos/%s/branches/other" % repo))
        # The Accept is part of the request: the diff and the pull request are two answers on one path.
        with self.assertRaises(github.Unanswered):
            replay("P-29.base", 2).send(github.request("GET", "/repos/%s/pulls/26" % repo))
        # A request asked out of the order recorded is refused, and so is one whose body differs in a variable.
        with self.assertRaises(github.Unanswered):
            replay("P-29.base", 1, 9).send(github.request("GET", "/repos/%s/branches/main" % repo))
        asked = exchanges("P-7")[10]["request"]
        path = asked["call"].split()[1]
        accept = asked["headers"]["accept"]
        self.assertEqual(replay("P-7", 10).send(github.request("POST", path, accept, asked["body"]))["status"], 200)
        other = copy.deepcopy(asked["body"])
        other["variables"]["n"] = 999
        with self.assertRaises(github.Unanswered):
            replay("P-7", 10).send(github.request("POST", path, accept, other))
        # A step taken by git or the command line is no request the transport sends, and is never an answer.
        self.assertEqual(github.Replay(exchanges("P-29.base")[:1])._left, [])

    def test_a_request_stays_on_githubs_api(self):
        for path in ("https://example.com/x", "//example.com/x", "example.com/x", "/x\\..\\y", "http://api.github.com/x"):
            with self.assertRaises(github.Unanswered, msg=path):
                github.request("GET", path)
        with self.assertRaises(github.Unanswered):
            github.request("TRACE", "/x")
        self.assertEqual(github.request("GET", "/repos/o/r")["accept"], github.JSON)
        # A caller may add the two headers a read of runs needs, each one line, and nothing else.
        self.assertEqual(github.request("GET", "/x", headers={"Cache-Control": "no-cache"})["headers"],
                         {"Cache-Control": "no-cache"})
        for headers in ({"Authorization": "Bearer x"}, {"Cache-Control": "no-cache\r\nX-Evil: 1"},
                        {"If-None-Match": None}):
            with self.assertRaises(github.Unanswered, msg=headers):
                github.request("GET", "/x", headers=headers)

    def test_the_storage_is_any_productionresults_account_numbered_in_one_to_three_digits(self):
        # Decision 0151, the Maintainer's ruling of 2026-11-06: GitHub serves an artifact from sa32, so the storage is
        # productionresultssa and one to three digits, with no leading zero; the rest of 0045's row stands.
        for number in ("0", "7", "10", "19", "20", "32", "99", "100", "199", "999"):
            url = "https://productionresultssa%s.blob.core.windows.net/actions-results/0a1b/outcome.zip?sig=redacted" % number
            self.assertEqual(github.storage(url), url)
        for host in ("productionresultssa1000", "productionresultssa0000", "productionresultssa00", "productionresultssa032",
                     "productionresultssa", "productionresultssax", "productionresultssa32b", "productionresultssa3x2",
                     "productionresultssa-32", "productionresultssa32-", "productionresultssa٣٢",
                     "productionresultssb32", "productionresults32", "evilproductionresultssa32", "productionresultsa32"):
            with self.assertRaises(github.Unanswered, msg=host):
                github.storage("https://%s.blob.core.windows.net/actions-results/x" % host)
        # A fragment is refused: the path read ends at the first "#", and all but what follows the last is sent.
        for url in ("https://productionresultssa32.blob.core.windows.net/actions-results/a#/../x#y",
                    "https://productionresultssa32.blob.core.windows.net/actions-results/x#y"):
            with self.assertRaises(github.Unanswered, msg=url):
                github.storage(url)
        for url in ("https://productionresultssa32.queue.core.windows.net/actions-results/x",
                    "https://productionresultssa32.blob.core.chinacloudapi.cn/actions-results/x",
                    "https://productionresultssa32.blob.core.windows.net.evil.com/actions-results/x",
                    "https://evil.com/productionresultssa32.blob.core.windows.net/actions-results/x",
                    "http://productionresultssa32.blob.core.windows.net/actions-results/x",
                    "https://productionresultssa32.blob.core.windows.net:8443/actions-results/x",
                    "https://productionresultssa32.blob.core.windows.net/other/x"):
            with self.assertRaises(github.Unanswered, msg=url):
                github.storage(url)

    def test_only_an_artifacts_download_follows_its_redirect_and_only_to_githubs_storage(self):
        # Decision 0045, the Maintainer's ruling on #192: the one redirect is an artifact's download, to GitHub's
        # artifact storage alone, over HTTPS on its own port.
        self.assertTrue(github.download("/repos/o/r/actions/artifacts/9/zip")["follow"])
        for path in ("/repos/o/r/actions/artifacts/9", "/repos/o/r/actions/runs/9/logs", "/repos/o/r/zipball/main",
                     "/repos/o/r/actions/artifacts/09/zip", "/repos/o/r/actions/artifacts/9/zip?x=1"):
            with self.assertRaises(github.Unanswered, msg=path):
                github.download(path)
        for asked in ({"method": "POST"}, {"body": {}}, {"headers": {"Cache-Control": "no-cache"}}, {"follow": 1}):
            with self.assertRaises(github.Unanswered, msg=asked):
                github.request(**dict({"method": "GET", "path": "/repos/o/r/actions/artifacts/9/zip", "follow": True},
                                      **asked))
        self.assertNotIn("follow", github.request("GET", "/repos/o/r/actions/artifacts/9/zip"))
        self.assertEqual(github.storage(STORE), STORE)
        for url in ("http://productionresultssa7.blob.core.windows.net/actions-results/x", "https://evil.blob.core.windows.net/actions-results/x",
                    "https://productionresultssa7.blob.core.windows.net:8443/actions-results/x",
                    "https://u@productionresultssa7.blob.core.windows.net/actions-results/x",
                    "https://productionresultssa7.blob.core.windows.net.evil.com/actions-results/x",
                    "https://PRODUCTIONRESULTSSA7.blob.core.windows.net/actions-results/x", "https://pipelines.actions.githubusercontent.com/actions-results/x",
                    "https://productionresultssa7.blob.core.windows.net/actions-results/x\r\nHost: e", "https://api.github.com/actions-results/x",
                    "https://productionresultssa7.blob.core.windows.net\\@evil.com/actions-results/x", None, 7,
                    "https://productionresultssa07.blob.core.windows.net/actions-results/x",
                    # Under /actions-results/ alone, and no segment that climbs out, plain or percent-encoded.
                    "https://productionresultssa7.blob.core.windows.net/other/x?sig=1",
                    "https://productionresultssa7.blob.core.windows.net/actions-resultsx/x",
                    "https://productionresultssa7.blob.core.windows.net/actions-results",
                    "https://productionresultssa7.blob.core.windows.net/actions-results/../x",
                    "https://productionresultssa7.blob.core.windows.net/actions-results/./x",
                    "https://productionresultssa7.blob.core.windows.net/actions-results/%2e%2e/x",
                    "https://productionresultssa7.blob.core.windows.net/actions-results/a%2Fb"):
            with self.assertRaises(github.Unanswered, msg=url):
                github.storage(url)
        # The replay does as the live transport does: a redirect is refused to any other request, and followed for
        # the download only to the storage exchange recorded next, at the address redirected to.
        zipped = outcome_zip("{}")
        found = stored("o/r", 7, zipped)
        with self.assertRaises(github.Unanswered):
            github.Replay(found[1:]).send(github.request("GET", "/repos/o/r/actions/artifacts/9/zip"))
        self.assertEqual(github.raw(github.Replay(found[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
                                    ["body"]), zipped)
        elsewhere = stored("o/r", 7, zipped, store="https://evil.example/x")
        with self.assertRaises(github.Unanswered):
            github.Replay(elsewhere[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        other = stored("o/r", 7, zipped)
        other[2]["request"]["call"] = "GET " + STORE.replace("0a1b", "ffff")
        with self.assertRaises(github.Unanswered):
            github.Replay(other[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        # The storage's answer is bounded, and a redirect off it refused, as the live transport does.
        for answer in ({"status": 302, "headers": {"location": STORE}, "body": None},
                       {"status": 200, "headers": {}, "body": "z" * (github.STORED + 1)}):
            off = stored("o/r", 7, zipped)
            off[2]["response"] = answer
            with self.assertRaises(github.Unanswered):
                github.Replay(off[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        # No error the replay raises holds the signed address.
        try:
            github.Replay(found[1:]).send(github.request("GET", "/repos/o/r/actions/artifacts/9/zip"))
        except github.Unanswered as err:
            self.assertNotIn("sig=", held(err))

    def test_a_commits_tarball_alone_follows_one_redirect_and_only_to_its_archive_on_codeload(self):
        # Decision 0138, the Maintainer's "Tarball, allow codeload": a commit's tarball, by its whole sha, follows one
        # redirect, to codeload over HTTPS on its own port, at that repo's and that commit's archive alone (P-60).
        sha = "7737f8f9e4c4e0d61313e1aed108a44f3ec23929"
        path = "/repos/o/r/tarball/" + sha
        archive = "https://codeload.github.com/o/r/legacy.tar.gz/" + sha
        self.assertEqual((github.tarball(path)["follow"], github.tarball(path)["bound"]), (True, github.TARRED))
        for other in ("/repos/o/r/tarball/main", "/repos/o/r/tarball/" + sha[:7], "/repos/o/r/tarball/" + sha.upper(),
                      "/repos/../r/tarball/" + sha, "/repos/o/../tarball/" + sha, "/repos/./r/tarball/" + sha,
                      "/repos/o/./tarball/" + sha,
                      "/repos/o/r/zipball/" + sha, "/repos/o/r/tarball/%s?x=1" % sha, "/repos/o/r/tarball/%s/x" % sha):
            with self.assertRaises(github.Unanswered, msg=other):
                github.tarball(other)
        for bound in (github.STORED, github.TARRED + 1, "32"):
            with self.assertRaises(github.Unanswered, msg=bound):
                github.request("GET", path, follow=True, bound=bound)
        with self.assertRaises(github.Unanswered):
            github.request("GET", "/repos/o/r/actions/artifacts/9/zip", follow=True, bound=github.TARRED)
        self.assertEqual(github.codeload(archive, path), archive)
        self.assertEqual(github.codeload(archive + "?token=redacted", path), archive + "?token=redacted")
        for url in ("http://codeload.github.com/o/r/legacy.tar.gz/" + sha, "https://codeload.github.com:443/o/r/legacy.tar.gz/" + sha,
                    "https://u@codeload.github.com/o/r/legacy.tar.gz/" + sha, "https://codeload.github.com.evil.com/o/r/legacy.tar.gz/" + sha,
                    "https://CODELOAD.github.com/o/r/legacy.tar.gz/" + sha, "https://evil.example/o/r/legacy.tar.gz/" + sha,
                    "https://codeload.github.com/o/other/legacy.tar.gz/" + sha, "https://codeload.github.com/o/r/legacy.tar.gz/" + "e" * 40,
                    "https://codeload.github.com/o/r/legacy.zip/" + sha, "https://codeload.github.com/o/r/legacy.tar.gz/%s/../x" % sha,
                    archive + "#x", archive + " b", archive + "\r\nHost: e", None, 7):
            with self.assertRaises(github.Unanswered, msg=url):
                github.codeload(url, path)
        with self.assertRaises(github.Unanswered):
            github.codeload(archive, "/repos/o/r/actions/artifacts/9/zip")
        # The replay answers the trial's two exchanges in turn: the API's redirect, then codeload's archive, the bytes it
        # sent, as the live transport would hand them back.
        p60 = exchanges("P-60")
        asked = p60[0]["request"]["call"].split()[1]
        answer = github.Replay(p60[:2]).send(github.tarball(asked))
        self.assertEqual((answer["status"], github.raw(answer["body"])[:2]), (200, b"\x1f\x8b"))
        self.assertEqual(github.raw(answer["body"]), github.base64.b64decode(p60[1]["response"]["body"]["base64"]))
        with self.assertRaises(github.Unanswered):
            github.Replay(p60[:2]).send(github.request("GET", asked))
        # A codeload answer that redirects again is refused: there is no second hop. P-60 saw codeload redirect only
        # from plain HTTP, which the transport never asks.
        again = copy.deepcopy(p60[:2])
        again[1]["response"] = {"status": 301, "headers": {"location": archive}, "body": None}
        with self.assertRaises(github.Unanswered) as refused:
            github.Replay(again).send(github.tarball(asked))
        self.assertIn("no second", str(refused.exception))
        # An archive kept as base64 is read so where a followed redirect led alone, and one that is not base64 refused;
        # an answer GitHub's API gave as JSON is the JSON (Muse's read).
        bad = copy.deepcopy(p60[:2])
        bad[1]["response"]["body"] = {"base64": "not base64!"}
        with self.assertRaises(github.Unanswered):
            github.Replay(bad).send(github.tarball(asked))
        api = [{"request": {"via": "rest", "call": "GET /repos/o/r", "headers": {}},
                "response": {"status": 200, "headers": {}, "body": {"base64": "aGVsbG8="}}}]
        self.assertEqual(github.Replay(api).send(github.request("GET", "/repos/o/r"))["body"], {"base64": "aGVsbG8="})
        # Over its bound, it is refused, never cut short.
        big = copy.deepcopy(p60[:2])
        big[1]["response"]["body"] = "z" * (github.TARRED + 1)
        with self.assertRaises(github.Unanswered):
            github.Replay(big).send(github.tarball(asked))

    def test_the_live_transport_sends_no_token_to_codeload_and_follows_no_second_hop(self):
        sha = "7737f8f9e4c4e0d61313e1aed108a44f3ec23929"
        path, archive = "/repos/o/r/tarball/" + sha, "https://codeload.github.com/o/r/legacy.tar.gz/" + sha
        sent = []

        class Gzip(io.BytesIO):
            status, headers = 200, {"Content-Type": "application/x-gzip"}

        class Opener:
            def __init__(self, size, moved=archive, again=False):
                self.size, self.moved, self.again = size, moved, again

            def open(self, req, timeout=None):
                sent.append(req)
                if len(sent) % 2 or self.again:
                    raise github.Redirected(302, self.moved)
                return Gzip(b"z" * self.size)
        for live, token in ((github.Live("t"), "Bearer t"), (github.Live.anonymous(), None)):
            sent.clear()
            live.opener = Opener(github.TARRED)
            got = live.send(github.tarball(path))
            self.assertEqual((got["status"], len(github.raw(got["body"]))), (200, github.TARRED))
            first, second = sent
            self.assertEqual((first.full_url, first.get_header("Authorization")), ("https://api.github.com" + path, token))
            self.assertEqual((second.full_url, second.get_method()), (archive, "GET"))
            self.assertEqual({k.lower() for k, _ in second.header_items()}, {"user-agent"})
            live.opener = Opener(github.TARRED + 1)
            with self.assertRaises(github.Unanswered):
                live.send(github.tarball(path))
            # A redirect off codeload's archive is refused before it is followed, naming no address.
            sent.clear()
            live.opener = Opener(1, moved="https://evil.example/o/r/legacy.tar.gz/%s?token=secret" % sha)
            with self.assertRaises(github.Unanswered) as refused:
                live.send(github.tarball(path))
            self.assertEqual(len(sent), 1)
            self.assertNotIn("secret", held(refused.exception))
            # And codeload's own redirect is refused: no second hop, and no address named.
            sent.clear()
            live.opener = Opener(1, moved=archive + "?token=secret", again=True)
            with self.assertRaises(github.Unanswered) as refused:
                live.send(github.tarball(path))
            self.assertEqual(len(sent), 2)
            self.assertNotIn("secret", held(refused.exception))

    def test_a_transport_with_no_token_sends_a_commits_tarball_alone(self):
        # Decision 0138: the eval job and the canary read the public cases' repo's heads with no credential at all, and
        # a transport made for that sends nothing else, so no other read is ever made with no token by mistake.
        anonymous = github.Live.anonymous()
        sent = []

        class Opener:
            def open(self, req, timeout=None):
                sent.append(req)
                raise AssertionError("nothing is sent")
        anonymous.opener = Opener()
        # Nor a commit's tree, which the live review reads with the reader's token and the eval does not read (decision
        # 0142).
        for req in (github.request("GET", "/repos/o/r"), github.request("GET", "/repos/o/r/tarball/" + "a" * 40),
                    github.download("/repos/o/r/actions/artifacts/9/zip"), github.request("POST", "/repos/o/r/issues", body={}),
                    github.request("GET", "/repos/o/r/git/trees/%s?recursive=1" % ("a" * 40))):
            with self.assertRaises(github.Unanswered, msg=req["path"]):
                anonymous.send(req)
        self.assertEqual(sent, [])
        # And a transport given a token still needs one: no token is never taken for an anonymous one.
        for token in ("", None):
            with self.assertRaises(github.Unanswered):
                github.Live(token)

    def test_a_redirects_address_is_read_alike_by_both_transports_and_never_named_when_refused(self):
        # A malformed address is refused, never let through as another error, and the refusal does not name it.
        for url in ("https://[productionresultssa7.blob.core.windows.net&sig=secret]/actions-results/x",
                    "https://[::1/actions-results/x?sig=secret"):
            with self.assertRaises(github.Unanswered) as refused:
                github.storage(url)
            self.assertNotIn("sig=", held(refused.exception))
        # The live transport reads a redirect's address as the replay does, joined to the address asked and never
        # quoted first, as urllib's own handler would: an address with a space is refused by both.
        asked = github.urllib.request.Request("https://api.github.com/repos/o/r/actions/artifacts/9/zip")
        relative = "//productionresultssa7.blob.core.windows.net/actions-results/0a1b/outcome.zip?sig=redacted"
        for location, joined in ((relative, "https:" + relative), (STORE + " b", STORE + " b")):
            with self.assertRaises(github.Redirected) as moved:
                github._NoRedirect().http_error_302(asked, None, 302, "Found", {"Location": location})
            self.assertEqual(moved.exception.location, joined)
        found = stored("o/r", 7, outcome_zip("{}"))
        found[1]["response"]["headers"]["location"] = relative
        found[2]["request"]["call"] = "GET https:" + relative
        self.assertEqual(github.Replay(found[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))["status"],
                         200)
        spaced = stored("o/r", 7, outcome_zip("{}"), store=STORE + "%20b")
        spaced[1]["response"]["headers"]["location"] = STORE + " b"
        with self.assertRaises(github.Unanswered):
            github.Replay(spaced[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        # A redirect whose address cannot be read is refused by both, naming nothing: the replay here, the live
        # transport below.
        self.assertIsNone(github._moved("https://api.github.com/x", "https://[::1/actions-results/x?sig=secret"))
        broken = stored("o/r", 7, outcome_zip("{}"))
        broken[1]["response"]["headers"]["location"] = "https://[::1/actions-results/x?sig=secret"
        with self.assertRaises(github.Unanswered) as refused:
            github.Replay(broken[1:]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        self.assertNotIn("sig=", held(refused.exception))
        # Dot segments are never resolved away before the storage's path is checked, by either transport.
        climbing = STORE.replace("/actions-results/", "/other/../actions-results/")
        self.assertEqual(github._moved("https://api.github.com/x", climbing), climbing)
        with self.assertRaises(github.Unanswered):
            github.storage(climbing)
        # A download GitHub answers itself, with no redirect, is bounded as the storage's answer is, by both.
        big = {"request": {"via": "rest", "call": "GET /repos/o/r/actions/artifacts/9/zip", "headers": {}},
               "response": {"status": 200, "headers": {}, "body": "z" * (github.STORED + 1)}}
        with self.assertRaises(github.Unanswered):
            github.Replay([big]).send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        # The replay checks a request as the live transport does: one built by hand to follow elsewhere is refused.
        elsewhere = copy.deepcopy(stored("o/r", 7, outcome_zip("{}")))
        elsewhere[1]["request"]["call"] = "GET /repos/o/r/pulls/1"
        with self.assertRaises(github.Unanswered):
            github.Replay(elsewhere[1:]).send({"method": "GET", "path": "/repos/o/r/pulls/1", "accept": github.JSON,
                                               "body": None, "follow": True})

    def test_the_live_transport_sends_no_token_to_the_storage_and_bounds_what_it_holds(self):
        sent = []

        class Zip(io.BytesIO):
            status, headers = 200, {"Content-Type": "application/zip"}

        class Opener:
            def __init__(self, size):
                self.size = size

            def open(self, req, timeout=None):
                sent.append(req)
                if len(sent) % 2:
                    raise github.Redirected(302, STORE)
                return Zip(b"z" * self.size)
        live = github.Live("t")
        live.opener = Opener(github.STORED)
        got = live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        self.assertEqual((got["status"], len(github.raw(got["body"]))), (200, github.STORED))
        first, second = sent
        self.assertEqual((first.full_url, first.get_header("Authorization")),
                         ("https://api.github.com/repos/o/r/actions/artifacts/9/zip", "Bearer t"))
        self.assertEqual((second.full_url, second.get_method()), (STORE, "GET"))
        self.assertEqual({k.lower() for k, _ in second.header_items()}, {"user-agent"})
        live.opener = Opener(github.STORED + 1)
        with self.assertRaises(github.Unanswered):
            live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))

        class Direct(Opener):
            def open(self, req, timeout=None):
                sent.append(req)
                return Zip(b"z" * self.size)
        live.opener = Direct(github.STORED + 1)
        with self.assertRaises(github.Unanswered):
            live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        # Any other request that GitHub redirects is refused; and so is a redirect off the storage.
        sent.clear()
        live.opener = Opener(1)
        with self.assertRaises(github.Unanswered):
            live.send(github.request("GET", "/repos/o/r/actions/artifacts/9/zip"))
        self.assertEqual(len(sent), 1)

        # A 308, which Python before 3.11 hands on as an error, is followed the same way, and refused the same way.
        class Permanent(Opener):
            def open(self, req, timeout=None):
                sent.append(req)
                if len(sent) % 2:
                    raise github.urllib.error.HTTPError(req.full_url, 308, "Permanent", {"Location": STORE}, io.BytesIO())
                return Zip(b"z")
        sent.clear()
        live.opener = Permanent(1)
        self.assertEqual(live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))["status"], 200)
        self.assertEqual(sent[1].full_url, STORE)

        # ... and its address is read as the 302's is, joined to the address asked.
        class Relative(Opener):
            def open(self, req, timeout=None):
                sent.append(req)
                if len(sent) % 2:
                    raise github.urllib.error.HTTPError(req.full_url, 308, "Permanent",
                                                        {"Location": STORE[len("https:"):]}, io.BytesIO())
                return Zip(b"z")
        sent.clear()
        live.opener = Relative(1)
        self.assertEqual(live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))["status"], 200)
        self.assertEqual(sent[1].full_url, STORE)

        class Unreadable(Opener):
            def open(self, req, timeout=None):
                raise github.urllib.error.HTTPError(req.full_url, 308, "Permanent",
                                                    {"Location": "https://[::1/actions-results/x?sig=secret"}, io.BytesIO())
        live.opener = Unreadable(1)
        with self.assertRaises(github.Unanswered) as refused:
            live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        self.assertNotIn("sig=", held(refused.exception))
        with self.assertRaises(github.Unanswered) as refused:
            live.send(github.request("GET", "/repos/o/r/actions/artifacts/9/zip"))
        self.assertNotIn("sig=", held(refused.exception))

        class Elsewhere(Opener):
            def open(self, req, timeout=None):
                sent.append(req)
                if len(sent) % 2:
                    raise github.Redirected(302, "https://evil.example/x")
                return Zip(b"z")
        sent.clear()
        live.opener = Elsewhere(1)
        with self.assertRaises(github.Unanswered) as refused:
            live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        self.assertEqual(len(sent), 1)
        self.assertNotIn("evil", held(refused.exception))

        # A redirect off the storage is refused, and no error raised holds the signed address, nor is chained to one.
        class Again(Opener):
            def open(self, req, timeout=None):
                sent.append(req)
                raise github.Redirected(302, STORE)
        sent.clear()
        live.opener = Again(1)
        with self.assertRaises(github.Unanswered) as refused:
            live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))
        self.assertEqual(len(sent), 2)
        self.assertNotIn("sig=", held(refused.exception))
        with self.assertRaises(github.Unanswered) as refused:
            live.send(github.request("GET", "/repos/o/r/actions/artifacts/9/zip"))
        self.assertNotIn("sig=", held(refused.exception))

        # An error the storage answers, cut short or over the bound, raises a refusal chained to no error that holds
        # the address: urllib names it as each error's filename.
        class Cut(io.BytesIO):
            def read(self, *a):
                raise github.http.client.IncompleteRead(b"")

        for answer in (lambda req: Cut(), lambda req: io.BytesIO(b"z" * (github.STORED + 1)),
                       lambda req: (_ for _ in ()).throw(ValueError("unknown url type: %s" % req.full_url))):
            class Failing(Opener):
                def open(self, req, timeout=None, answer=answer):
                    sent.append(req)
                    if len(sent) % 2:
                        raise github.Redirected(302, STORE)
                    found = answer(req)
                    raise github.urllib.error.HTTPError(req.full_url, 500, "x", {}, found)
            sent.clear()
            live.opener = Failing(1)
            with self.assertRaises(github.Unanswered) as refused:
                live.send(github.download("/repos/o/r/actions/artifacts/9/zip"))
            self.assertNotIn("sig=", held(refused.exception))

    def test_the_live_transport_takes_its_token_from_its_caller_and_follows_no_redirect(self):
        for token in ("", " ", "a b", None):
            with self.assertRaises(github.Unanswered, msg=repr(token)):
                github.Live(token)
        sent = github.urllib.request.Request("https://api.github.com/x")
        with self.assertRaises(github.Unanswered):
            github._NoRedirect().redirect_request(sent, None, 302, "Found", {}, "https://example.com/")
        # The opener follows no redirect and takes no proxy from the environment.
        kept = {k: os.environ.get(k) for k in ("https_proxy", "HTTPS_PROXY")}
        try:
            os.environ["https_proxy"] = os.environ["HTTPS_PROXY"] = "http://proxy.invalid:1"
            handlers = github.Live("t").opener.handlers
        finally:
            for k, v in kept.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertTrue(any(isinstance(h, github._NoRedirect) for h in handlers))
        self.assertFalse(any(type(h) is github.urllib.request.HTTPRedirectHandler for h in handlers))
        self.assertFalse(any(isinstance(h, github.urllib.request.ProxyHandler) and h.proxies for h in handlers))
        # GitHub out of reach is an answer refused, never an exception of another kind.
        live = github.Live("t")

        class Down:
            def open(self, *a, **k):
                raise github.urllib.error.URLError("down")
        live.opener = Down()
        with self.assertRaises(github.Unanswered):
            live.send(github.request("GET", "/x"))
        # An answer cut short while it is read, a body's or an error's, is refused, never another exception.
        class Short:
            def open(self, *a, **k):
                raise github.http.client.IncompleteRead(b"")
        live.opener = Short()
        with self.assertRaises(github.Unanswered):
            live.send(github.request("GET", "/x"))

        class Broken(io.BytesIO):
            def read(self, *a):
                raise github.http.client.IncompleteRead(b"")

        class Error:
            def open(self, *a, **k):
                raise github.urllib.error.HTTPError("https://api.github.com/x", 500, "x", {}, Broken())
        live.opener = Error()
        with self.assertRaises(github.Unanswered):
            live.send(github.request("GET", "/x"))
        # What it sends: HTTPS to GitHub's API, the path asked, and the caller's token as the bearer.
        sent = []

        class Answer(io.BytesIO):
            status = 200
            headers = {"Content-Type": "application/json"}

        class Capture:
            def open(self, request, timeout=None):
                sent.append((request, timeout))
                return Answer(b'{"ok": true}')
        live = github.Live("the-token")
        live.opener = Capture()
        self.assertEqual(live.send(github.request("GET", "/repos/o/r", headers={"Cache-Control": "no-cache"}))["body"],
                         {"ok": True})
        request, timeout = sent[0]
        self.assertEqual((request.full_url, request.get_header("Authorization"), timeout),
                         ("https://api.github.com/repos/o/r", "Bearer the-token", github.TIMEOUT))
        self.assertEqual(request.get_header("Cache-control"), "no-cache")
        # A request built by hand is held to the same rules before anything is opened.
        opened = []

        class Record:
            def open(self, *a, **k):
                opened.append(a)
        live.opener = Record()
        for path in ("//example.com/x", "https://example.com/x"):
            with self.assertRaises(github.Unanswered):
                live.send({"method": "GET", "path": path, "accept": github.JSON, "body": None})
        self.assertEqual(opened, [])
        # The answer it builds keeps the headers and reads JSON as JSON, and anything else as text.
        answer = github._answer(200, {"Content-Type": "application/json; charset=utf-8"}, b'{"a": 1}')
        self.assertEqual(answer, {"status": 200, "headers": {"content-type": "application/json; charset=utf-8"},
                                  "body": {"a": 1}})
        self.assertEqual(github._answer(200, {"Content-Type": github.DIFF}, b"diff --git")["body"], "diff --git")
        # A body that is not UTF-8 is kept without loss: two that differ in one byte stay two.
        one, two = (github._answer(200, {"Content-Type": github.DIFF}, b"+caf" + c + b"\n")["body"] for c in (b"\xe9", b"\xe8"))
        self.assertNotEqual(one, two)
        self.assertEqual(github.raw(one), b"+caf\xe9\n")
        # Nothing is opened for a path a segment of which is "." or "..", plain or percent-encoded, behind an encoded slash
        # or backslash or not: GitHub resolves them in a contents path, so a part no caller held would name another file
        # (decision 0209, issue 725). Each is built by hand, as a port that held nothing would build it.
        class Never:
            def open(self, *a, **k):
                raise AssertionError("opened")
        live.opener = Never()
        for path in ("/repos/o/r/contents/../x", "/repos/o/r/contents/./x", "/repos/o/r/..", "/repos/o/r/.", "/..",
                     "/repos/o/r/contents/%2e%2e/x", "/repos/o/r/contents/%2E%2e/x", "/repos/o/r/contents/.%2e/x",
                     "/repos/o/r/contents/%2e/x", "/repos/o/r/contents/a%2f..%2fb", "/repos/o/r/contents/a%2F.%2Fb",
                     "/repos/o/r/contents/a%5c..%5cb", "/repos/o/r/contents/x/..?ref=y", "/repos/../r/issues/7",
                     # An encoded question mark or hash is part of a name, so what follows it is still path.
                     "/repos/o/r/contents/a%3f/../x", "/repos/o/r/contents/a%23/../x",
                     # What follows the last "#" is dropped as the request is made, so no path holds one; nor a space or a
                     # control character, which is stripped before the path is read; nor what cannot be read as a path.
                     "/repos/o/r/contents/a#/../x#y", "/repos/o/r/contents/a#b", "/x?ref=a#b", "/repos/o/r/contents/a b",
                     "/\t/[x", "/repos/o/r/contents/.\t./x", "/repos/o/r/contents/a\n/../x", "/x\x00y", "//[x",
                     "/x?ref=a b", "/x?ref=a\x00b",          # in the query as in the path
                     "/repos/o/r/contents/a\tb", "/repos/o/r/contents/a\nb", "/repos/o/r/contents/a\rb"):
            with self.assertRaises(github.Unanswered, msg=path):
                live.send(dict(github.request("GET", "/x"), path=path))
        # A write's path is held as a read's is, whatever its body or its caller's header, and a download's before it is
        # followed: a resolved dot segment would act on another thing than the one its caller named.
        for req in (github.request("PUT", "/repos/o/r/pulls/7/../8/merge", body={"sha": "a"}),
                    github.request("DELETE", "/repos/o/r/git/refs/heads/%2e%2e/tags/x"),
                    github.request("PATCH", "/repos/o/r/issues/7/../8", body={"state": "closed"}),
                    github.request("POST", "/repos/o/r/issues/../pulls", body={}),
                    github.request("GET", "/repos/o/r/contents/../x", headers={"Cache-Control": "no-cache"}),
                    github.download("/repos/../x/actions/artifacts/1/zip")):
            with self.assertRaises(github.Unanswered, msg=req["path"]):
                live.send(req)
        with self.assertRaises(github.Unanswered):
            github.request("GET", "//[x")       # what cannot be read as a path is refused where it is built, too
        # A dot that is part of a name is no segment, a query is no path, and an encoded mark is part of a name.
        live.opener = Capture()
        for path in ("/repos/o/r/compare/a...b", "/repos/o/r/contents/.github/x.yml", "/repos/o/r/contents/a..b",
                     "/repos/o/r/contents/...", "/repos/o/.r", "/repos/o/r/contents/x?ref=..", "/repos/o/r/contents/x?a=/../b",
                     "/repos/o/r/contents/%2e%2e%2e", "/repos/o/r/contents/x%2e", "/repos/o/r/contents/a%23b",
                     "/repos/o/r/contents/a%20b", "/repos/o/r/contents/a%3fb"):
            live.send(github.request("GET", path))
            self.assertEqual(sent[-1][0].full_url, "https://api.github.com" + path)
        # No rule is silenced on a line of the transport: Sonar's traversal rule is set aside for the file, by rule. Read
        # as Sonar reads it: no key is written twice, so none overrides another; the entry is on the list; and the rule
        # is set aside for the transport's file and no other.
        self.assertNotIn("NOSONAR", (ROOT / "adapters" / "github.py").read_text())
        lines = [line for line in (ROOT / "sonar-project.properties").read_text().splitlines() if line and line[0] != "#"]
        # Each line is a plain key, "=" and a value with no space or backslash, so that Sonar reads no line as another
        # key than this does; and what the file sets aside is this list, each by one rule and one file, and no more: the
        # file is held whole, so a change to it is a change to this test (Astra's, Muse's and the Claude reads).
        self.assertEqual([line for line in lines if not re.fullmatch(r"[A-Za-z0-9_.]+=[^\s\\]+", line)], [])
        said, on = dict(line.split("=", 1) for line in lines), "sonar.issue.ignore.multicriteria"
        self.assertEqual(len(said), len(lines))
        aside = {name: (said.pop("%s.%s.ruleKey" % (on, name)), said.pop("%s.%s.resourceKey" % (on, name)))
                 for name in said.pop(on).split(",")}
        self.assertEqual(aside, {"p50stubhttp": ("python:S5332", "tools/trial_p50_stub.py"),
                                 "p50stubxss": ("pythonsecurity:S5131", "tools/trial_p50_stub.py"),
                                 "contexttest": ("shell:S7688", "tools/context_eval.sh"),
                                 "trialapptest": ("shell:S7688", "tools/trial_as_app.sh"),
                                 "transportpath": ("pythonsecurity:S7044", "adapters/github.py"),
                                 "headsfolder": ("pythonsecurity:S8707", "tools/heads_into_home.py")})
        # Nor is the transport's file, or any other, left out of what Sonar reads: the rest of the file is these.
        self.assertEqual(said, {"sonar.projectKey": "combsmith_software-factory", "sonar.organization": "combsmith",
                                "sonar.sources": ".", "sonar.exclusions": "**/node_modules/**,**/vendor/**,**/dist/**",
                                "sonar.coverage.exclusions": "**/*"})
        # An answer over the bound is refused, never cut short silently.
        largest = github.LARGEST
        try:
            github.LARGEST = 4
            self.assertEqual(github._bounded(io.BytesIO(b"1234")), b"1234")
            with self.assertRaises(github.Unanswered):
                github._bounded(io.BytesIO(b"12345"))
        finally:
            github.LARGEST = largest

    def test_a_refused_redirect_keeps_its_status_never_its_address(self):
        # Issue 1095: both transports raise `RedirectRefused`, an Unanswered, with the status alone.
        moved = "https://api.github.com/repositories/77/issues/12"
        self.assertTrue(issubclass(github.RedirectRefused, github.Unanswered))
        path = "/repos/o/r/issues/12"
        for status, location in ((301, moved), (301, "/repositories/77/issues/12"), (302, moved),
                                 (301, "https://api.github.com/repos/o/s/issues/12"), (307, None), (301, None), (301, "")):
            exchange = {"request": {"via": "rest", "call": "GET " + path, "headers": {}},
                        "response": {"status": status, "headers": {} if location is None else {"Location": location},
                                     "body": None}}
            with self.assertRaises(github.RedirectRefused) as refused:
                github.Replay([exchange]).send(github.request("GET", path))
            self.assertEqual(vars(refused.exception), {"status": status})
            self.assertEqual(str(refused.exception), "GitHub answered %d, a redirect; the transport follows none" % status)
            self.assertFalse(any(word in held(refused.exception) for word in ("repositories", "issues", "o/s", "12", "77")))
        # Headers a fixture holds as no object are refused alike.
        exchange["response"]["headers"] = [["Location", moved]]
        with self.assertRaises(github.RedirectRefused) as refused:
            github.Replay([exchange]).send(github.request("GET", path))
        self.assertEqual(vars(refused.exception), {"status": 301})
        # The live transport, at each way a redirect reaches it: the handler's, and a 308 handed on as an error.
        asked = github.urllib.request.Request("https://api.github.com" + path)
        with self.assertRaises(github.Redirected) as caught:
            github._NoRedirect().http_error_302(asked, None, 301, "Moved", {"Location": "/repositories/77/issues/12"})
        self.assertEqual((caught.exception.code, caught.exception.location), (301, moved))
        with self.assertRaises(github.Redirected) as caught:
            github._NoRedirect().http_error_302(asked, None, 301, "Moved", {})
        self.assertEqual((caught.exception.code, caught.exception.location), (301, None))
        with self.assertRaises(github.Redirected) as caught:
            github._NoRedirect().http_error_302(asked, None, 307, "Temporary", {"Location": "repositories/77/issues/12"})
        self.assertEqual((caught.exception.code, caught.exception.location),
                         (307, "https://api.github.com/repos/o/r/issues/repositories/77/issues/12"))
        with self.assertRaises(github.Redirected) as caught:
            github._NoRedirect().redirect_request(asked, None, 302, "Found", {}, moved)
        self.assertEqual(caught.exception.code, 302)
        live = github.Live("t")

        class Opener:
            def __init__(self, raised):
                self.raised = raised

            def open(self, req, timeout=None):
                raise self.raised(req)
        for raised, status in (
                (lambda req: github.Redirected(302, moved), 302),
                (lambda req: github.Redirected(301, "https://api.github.com/repos/o/s/issues/12"), 301),
                (lambda req: github.Redirected(301, None), 301),
                (lambda req: github.urllib.error.HTTPError(req.full_url, 308, "Permanent",
                                                           {"Location": "/repositories/77/issues/12"}, io.BytesIO()),
                 308)):
            live.opener = Opener(raised)
            with self.assertRaises(github.RedirectRefused) as refused:
                live.send(github.request("GET", path))
            self.assertEqual(vars(refused.exception), {"status": status})
            self.assertEqual(str(refused.exception), "GitHub answered %d, a redirect; the transport follows none" % status)
            self.assertFalse(any(word in held(refused.exception) for word in ("repositories", "issues", "o/s", "12", "77")))

    def test_a_header_sent_on_two_lines_is_read_as_both(self):  # issue 1218
        # GitHub may send a notice's Link on a line of its own beside the one that pages a list: both are read, joined
        # as RFC 9110 joins a list's lines, in the order sent, so a read never loses its next page to the other.
        paging = '<https://api.github.com/x?page=2>; rel="next", <https://api.github.com/x?page=3>; rel="last"'
        notice = '<https://docs.github.com/en/rest>; rel="deprecation"; type="text/html"'

        def lines(*links):
            text = "Content-Type: application/json\r\n" + "".join("Link: %s\r\n" % one for one in links) + "\r\n"
            return github.http.client.parse_headers(io.BytesIO(text.encode("latin-1")))

        class Answer(io.BytesIO):
            status = 200

        class Opener:
            def __init__(self, headers, error=False):
                self.headers, self.error = headers, error

            def open(self, req, timeout=None):
                if self.error:
                    raise github.urllib.error.HTTPError(req.full_url, 404, "x", self.headers, io.BytesIO(b"{}"))
                answer = Answer(b"[]")
                answer.headers = self.headers
                return answer
        live = github.Live("t")
        before = '<https://api.github.com/x?page=1>; rel="prev"'
        for links in ((paging, notice), (notice, paging), (paging,), (before, paging, notice)):
            for error in (False, True):
                live.opener = Opener(lines(*links), error)
                got = live.send(github.request("GET", "/x"))
                self.assertEqual((got["status"], got["headers"]["link"]), (404 if error else 200, ", ".join(links)))
                self.assertTrue(pause.NEXT.search(got["headers"]["link"]), links)
        # One line of each name is read as GitHub sent it, whatever its case; and two lines of one name in two cases
        # are both read (Astra).
        live.opener = Opener({"Content-Type": "application/json", "LINK": paging})
        self.assertEqual(live.send(github.request("GET", "/x"))["headers"], {"content-type": "application/json",
                                                                             "link": paging})
        mixed = "Content-Type: application/json\r\nLink: %s\r\nlink: %s\r\n\r\n" % (paging, notice)
        live.opener = Opener(github.http.client.parse_headers(io.BytesIO(mixed.encode("latin-1"))))
        self.assertEqual(live.send(github.request("GET", "/x"))["headers"]["link"], paging + ", " + notice)
        # A type sent twice is neither, the same twice too, as is one line that names two: its body is read as text,
        # never as JSON (Astra, Muse, cubic).
        for types in (("application/json; charset=utf-8", "text/plain"), ("text/plain", "application/json"),
                      ("application/json", "application/json"), ("text/plain,application/json",)):
            text = "".join("Content-Type: %s\r\n" % one for one in types) + "\r\n"
            live.opener = Opener(github.http.client.parse_headers(io.BytesIO(text.encode("latin-1"))))
            self.assertEqual(live.send(github.request("GET", "/x"))["body"], "[]", types)
        # One type whose quoted parameter holds a comma is one type (Kimi, cubic).
        live.opener = Opener({"Content-Type": 'application/json; profile="https://example.test/a,b"'})
        self.assertEqual(live.send(github.request("GET", "/x"))["body"], [])


class Own(unittest.TestCase):
    def test_the_pull_requests_own_facts_and_the_title_beside_them(self):
        # Decision 0039: the title comes back beside the facts, from the same read, and is never in them.
        data = body("P-29.base", 1)
        part, title = pull.own(data, person())
        self.assertEqual(part, {"item": {"repo": data["base"]["repo"]["full_name"], "type": "pull_request",
                                         "number": 26},
                                "state": "open", "is_draft": False, "author": "don-petry", "class": "maintainer",
                                "mergeable": True})
        self.assertEqual(title, data["title"])
        self.assertNotIn(title, json.dumps(part))

    def test_the_class_is_the_account_named_or_outside(self):
        # Decisions 0005 and 0026: an account is told by its login and its type, never its spelling alone; a fork is
        # always outside; anyone the caller does not name is outside, which asks for a person.
        data = body("P-29.base", 1)
        self.assertEqual(pull.own(data, {})[0]["class"], "outside")
        self.assertEqual(pull.own(data, {"maintainer": {(MAINTAINER, "Bot")}})[0]["class"], "outside")
        self.assertEqual(pull.own(data, person(MAINTAINER + 1))[0]["class"], "outside")
        # An App's class needs a Bot: a person named as the Factory's App or a dependency bot is outside.
        self.assertEqual(pull.own(data, {"agent": {(MAINTAINER, "User")}})[0]["class"], "outside")
        self.assertEqual(pull.own(data, {"dependency": {(MAINTAINER, "User")}})[0]["class"], "outside")
        bot = copy.deepcopy(data)
        bot["user"].update(login="dependabot[bot]", id=49699333, type="Bot")
        self.assertEqual(pull.own(bot, {"dependency": {(49699333, "Bot")}})[0]["class"], "dependency")
        self.assertEqual(pull.own(bot, {"agent": {(49699333, "Bot")}})[0]["class"], "agent")
        # A rename keeps the account's id, and a new account under the old login is someone else.
        renamed = copy.deepcopy(data)
        renamed["user"]["id"] = MAINTAINER + 1
        self.assertEqual(pull.own(renamed, person())[0]["class"], "outside")
        fork = copy.deepcopy(data)
        fork["head"]["repo"]["id"] += 1
        self.assertEqual(pull.own(fork, person())[0]["class"], "outside")
        gone = copy.deepcopy(data)
        gone["head"]["repo"] = None
        self.assertEqual(pull.own(gone, person())[0]["class"], "outside")

    def test_a_merge_a_state_and_an_unknown_mergeable_are_read_as_github_gives_them(self):
        data = body("P-29.base", 1)
        data["state"], data["merged_at"] = "closed", "2026-10-18T02:00:00Z"
        self.assertEqual(pull.own(data, {})[0]["state"], "merged")
        data["merged_at"], data["mergeable"] = None, None
        self.assertEqual(pull.own(data, {})[0]["state"], "closed")
        self.assertIsNone(pull.own(data, {})[0]["mergeable"])
        for broken in ({"state": "reopened"}, {"draft": None}, {"user": None}, {"user": {"login": "x", "type": "Org", "id": 1}},
                       {"user": {"login": "x", "type": "User", "id": "1"}}):
            bad = dict(copy.deepcopy(data), **broken)
            with self.assertRaises(github.Unanswered, msg=broken):
                pull.own(bad, {})

    def test_the_base_branchs_protection_is_read_from_the_branch(self):
        self.assertIs(pull.targets_protected(replay("P-29.base", 9), body("P-29.base", 1)), False)
        unread = copy.deepcopy(exchanges("P-29.base")[9])
        del unread["response"]["body"]["protected"]
        with self.assertRaises(github.Unanswered):
            pull.targets_protected(github.Replay([unread]), body("P-29.base", 1))
        # A branch's name is a name: a # or & in it is never a fragment or a parameter.
        odd = copy.deepcopy(exchanges("P-29.base")[9])
        odd["request"]["call"] = odd["request"]["call"].replace("/branches/main", "/branches/a%23b%26c")
        named = body("P-29.base", 1)
        named["base"]["ref"] = "a#b&c"
        self.assertIs(pull.targets_protected(github.Replay([odd]), named), False)

    def test_the_pull_request_is_read_once_and_must_be_the_one_asked_for(self):
        repo = json.loads((ROOT / "trials" / "P-29.base.json").read_text())["repo"]
        self.assertEqual(pull.read(replay("P-29.base", 1), repo, 26)["head"]["sha"], body("P-29.base", 1)["head"]["sha"])
        other = copy.deepcopy(exchanges("P-29.base")[1])
        other["response"]["body"]["number"] = 27
        with self.assertRaises(github.Unanswered):
            pull.read(github.Replay([other]), repo, 26)
        with self.assertRaises(github.Unanswered):
            pull.read(replay("P-29.base", 1), repo, 27)

    def test_a_head_that_moved_while_it_was_read_is_refused(self):
        # trials/P-29.base.json: read again after the base moved, the head is the same; after the plain push, it is not.
        self.assertIs(pull.same_head(replay("P-29.base", 6), body("P-29.base", 1)), True)
        self.assertIs(pull.same_head(replay("P-29.base", 12), body("P-29.base", 1)), False)
        # A retarget that keeps the head is a different pull request to read.
        retargeted = copy.deepcopy(exchanges("P-29.base")[6])
        retargeted["response"]["body"]["base"]["ref"] = "other"
        self.assertIs(pull.same_head(github.Replay([retargeted]), body("P-29.base", 1)), False)
        moved = copy.deepcopy(exchanges("P-29.base")[6])
        moved["response"]["body"]["base"]["repo"]["id"] += 1
        self.assertIs(pull.same_head(github.Replay([moved]), body("P-29.base", 1)), False)
        no_head = copy.deepcopy(exchanges("P-29.base")[6])
        no_head["response"]["body"]["head"]["sha"] = "1234"
        with self.assertRaises(github.Unanswered):
            pull.same_head(github.Replay([no_head]), body("P-29.base", 1))


class LastPusher(unittest.TestCase):
    def test_the_newest_push_to_the_head_names_its_pusher_a_person_or_an_app(self):
        # Decision 0026, trials/P-28.json and trials/P-28.app.json: the entry's actor when its after is the head.
        self.assertEqual(pull.last_pusher(replay("P-28", 7), body("P-28", 10)), "don-petry")
        self.assertEqual(pull.last_pusher(replay("P-28.app", 1), body("P-28.app", 0)),
                         "combsmith-sf-trial-author[bot]")

    def test_an_activity_that_has_not_caught_up_with_the_head_names_no_one(self):
        # The activity read after the plain push, against the head after the force push: the newest entry is not the
        # head, so the last pusher is unreadable, never the older entry's actor.
        self.assertIsNone(pull.last_pusher(replay("P-28", 3), body("P-28", 10)))
        empty = {"request": exchanges("P-28")[7]["request"], "response": {"status": 200, "headers": {}, "body": []}}
        self.assertIsNone(pull.last_pusher(github.Replay([empty]), body("P-28", 10)))

    def test_only_the_newest_entry_is_read(self):
        # trials/P-28.json, after the force push: the plain push's entry is still listed, second. A head at that
        # commit is not what the newest entry pushed, so no one is read, never the older entry's actor.
        moved = body("P-28", 10)
        moved["head"]["sha"] = exchanges("P-28")[7]["response"]["body"][1]["after"]
        self.assertIsNone(pull.last_pusher(replay("P-28", 7), moved))

    def test_a_fork_is_read_as_no_one_and_its_activity_is_never_asked(self):
        fork = body("P-28", 10)
        fork["head"]["repo"]["id"] += 1
        self.assertIsNone(pull.last_pusher(github.Replay([]), fork))


PINNED_BASE = "b" * 40      # a base branch's head the compare names; a replay matches the call it is given


def as_compare(exchange: dict, data: dict, base: str = PINNED_BASE) -> dict:
    """A recorded answer to the pull request's own diff, or to a page of its files, replayed as the compare of `base`
    with the head of `data`, as the port now asks it (issue 284): P-29 shows the diff's bytes equal the compare's
    (`trials/P-29.base.json`), and a compare lists its files under `files`, as P-29's exchange 10 does."""
    found = copy.deepcopy(exchange)
    call = found["request"]["call"]
    found["request"]["call"] = "GET /repos/%s/compare/%s...%s" % (data["base"]["repo"]["full_name"], base,
                                                                 data["head"]["sha"])
    if "/files" in call:
        found["request"]["headers"] = dict(found["request"]["headers"], accept="application/vnd.github+json")
        found["response"] = dict(found["response"], body={"files": found["response"]["body"]})
    return found


def compared(name: str, at: int, data: dict, base: str = PINNED_BASE) -> github.Replay:
    return github.Replay([as_compare(exchanges(name)[at], data, base)])


class Diff(unittest.TestCase):
    def test_a_diff_read_at_another_commit_cannot_give_the_snapshots_content(self):  # issue 284
        # The diff is read by compare at the head of the pull request's first read, never off the pull request: a head
        # pushed away and back between the reads still gives the content of the first read's head, and an answer for
        # another commit is not one the port asks for.
        data = body("P-29.base", 1)
        at_head = pull.diff(compared("P-29.base", 2, data), data, PINNED_BASE)
        self.assertEqual(at_head["content_id"], "sha256:" + body("P-29.base", 24)["before the base moved"])
        elsewhere = copy.deepcopy(data)
        elsewhere["head"]["sha"] = "c" * 40
        with self.assertRaises(github.Unanswered):
            pull.diff(github.Replay([as_compare(exchanges("P-29.base")[2], elsewhere)]), data, PINNED_BASE)
        with self.assertRaises(github.Unanswered):           # the pull request's own diff is never read
            pull.diff(replay("P-29.base", 2), data, PINNED_BASE)
        # A head no longer there answers 404, and a base head that cannot be read is refused: no snapshot.
        gone = as_compare(exchanges("P-29.base")[2], data)
        gone["response"] = dict(gone["response"], status=404, body={"message": "Not Found"})
        with self.assertRaises(github.Unanswered):
            pull.diff(github.Replay([gone]), data, PINNED_BASE)
        with self.assertRaises(github.Unanswered):
            pull.diff(compared("P-29.base", 2, data, "main"), data, "main")
        # A fork's head is compared in the base repo, which holds both commits, never in the fork (Muse on PR 284).
        fork = copy.deepcopy(data)
        fork["head"]["repo"] = dict(fork["head"]["repo"], full_name="someone/fork", id=1)
        self.assertEqual(pull.diff(compared("P-29.base", 2, fork), fork, PINNED_BASE)["content_id"], at_head["content_id"])

    def test_the_content_is_the_hash_of_the_diff_as_github_served_it(self):
        # trials/P-29.base.json: the hash taken as each diff arrived is the one the port computes.
        hashes = body("P-29.base", 24)
        for at, answer, moment in ((1, 2, "before the base moved"), (12, 13, "after the plain push"),
                                   (21, 22, "after the force push")):
            got = pull.diff(compared("P-29.base", answer, body("P-29.base", at)), body("P-29.base", at), PINNED_BASE)
            self.assertEqual(got["content_id"], "sha256:" + hashes[moment], moment)
            self.assertIs(got["complete"], True, moment)
            self.assertEqual(got["diff"]["truncated"], False)
        data = body("P-29.base", 1)
        self.assertEqual(pull.diff(compared("P-29.base", 2, data), data, PINNED_BASE)["diff"],
                         {"files": 1, "lines": 3, "truncated": False, "characters": 258})

    def test_the_diff_is_counted_as_the_harness_counts_the_task_it_carries(self):  # issue 327
        # The Kernel's bound and the Harness's are one: the port counts the bytes the content id is the digest of as
        # the Task carries them, numbered (decision 0137) and escaped, so a quote, a backslash and each newline are two.
        data = body("P-29.base", 1)
        data.update(changed_files=1, additions=1, deletions=0)
        sent = 'diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -0,0 +1 @@\n+"caf\u00e9" \\ \u2603\t\n'.encode()
        answer = github._answer(200, {"Content-Type": github.DIFF}, sent)
        exchange = dict(exchanges("P-29.base")[2], response=dict(exchanges("P-29.base")[2]["response"],
                                                                 body=answer["body"]))
        got = pull.diff(github.Replay([as_compare(exchange, data)]), data, PINNED_BASE)
        carried, _ = task.diff_of(sent, {"item": {"type": "pull_request"}, "last_pusher": "x"},
                                  {"content_id": got["content_id"]}, {"max_diff_characters": 60000})
        self.assertEqual(got["diff"]["characters"], task.carried(carried["body"]))
        # Neither side counts the diff as git wrote it: the head's line is numbered on both.
        self.assertIn('\n1|+"caf', carried["body"])
        self.assertEqual(got["diff"]["characters"], task.carried(sent.decode()) + len("1|"))
        # An added line's own text is never a header to the count: one that would read as a header past a line break git
        # does not end a row at, and with a number Python refuses, is counted as the line it is.
        forged = ('diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -0,0 +1 @@\n+x = 1  # @@ -1 +' + "9" * 5000 + ' @@\n').encode()
        answer = github._answer(200, {"Content-Type": github.DIFF}, forged)
        exchange = dict(exchanges("P-29.base")[2], response=dict(exchanges("P-29.base")[2]["response"],
                                                                 body=answer["body"]))
        got = pull.diff(github.Replay([as_compare(exchange, data)]), data, PINNED_BASE)
        self.assertEqual(got["diff"]["characters"], task.carried(forged.decode()) + len("1|"))

    def test_the_content_is_hashed_over_the_bytes_github_sent(self):
        # A diff that is not UTF-8 keeps its bytes: its content id is theirs, so two diffs one byte apart are two.
        data = body("P-29.base", 1)
        data.update(changed_files=1, additions=1, deletions=0)
        ids = []
        for byte in (b"\xe9", b"\xe8"):
            sent = b"diff --git a/f b/f\n--- a/f\n+++ b/f\n@@ -0,0 +1 @@\n+caf" + byte + b"\n"
            answer = github._answer(200, {"Content-Type": github.DIFF}, sent)
            exchange = dict(exchanges("P-29.base")[2], response=dict(exchanges("P-29.base")[2]["response"],
                                                                     body=answer["body"]))
            got = pull.diff(github.Replay([as_compare(exchange, data)]), data, PINNED_BASE)
            self.assertEqual(got["content_id"], "sha256:" + hashlib.sha256(sent).hexdigest())
            self.assertIs(got["complete"], True)
            # No Task carries it, so its length is not given and the Kernel holds it (issue 327, the review's read).
            self.assertNotIn("characters", got["diff"])
            with self.assertRaises(task.Refused):
                task.diff_of(sent, {"item": {"type": "pull_request"}, "last_pusher": "x"},
                             {"content_id": got["content_id"]}, {"max_diff_characters": 60000})
            ids.append(got["content_id"])
        self.assertNotEqual(*ids)

    def test_a_diff_that_disagrees_with_the_counts_is_a_short_read(self):
        # Decision 0002: the diff is held to the same pull request's counts; a difference is a short read.
        data = body("P-29.base", 1)
        data["additions"] += 1
        self.assertIs(pull.diff(compared("P-29.base", 2, data), data, PINNED_BASE)["complete"], False)
        data = body("P-29.base", 1)
        data["changed_files"] += 1
        self.assertIs(pull.diff(compared("P-29.base", 2, data), data, PINNED_BASE)["complete"], False)

    def test_index_ids_of_any_length_are_one_content(self):
        # 2026-11-19: GitHub sent pull request 903's compare with each index line's blob ids 8 characters long at one
        # read and 9 at the next, and every Run that read it twice ended content_moved. Each id is cut to git's least,
        # 7, so the content id, its count, the bytes a Run is given and a review's content are one whatever the read gave.
        def sent(world: str, gate: str, empty: str, gone: str) -> str:
            # The first file's name holds `diff --git `, and the second's `@@ `: neither begins a file or a hunk but at
            # the start of a line.
            return ("diff --git a/sim/diff --git w.py b/sim/diff --git w.py\nindex %s\n--- a/sim/diff --git w.py\n"
                    "+++ b/sim/diff --git w.py\n"
                    "@@ -15,2 +15,3 @@\n from controller import configuration\n+from kernel.gate import closed\n"
                    " from kernel import terms as t\ndiff --git a/kernel/gate@@ -1 +1 @@ x.py b/kernel/gate@@ -1 +1 @@ x.py\nindex %s\n"
                    "--- a/kernel/gate@@ -1 +1 @@ x.py\n+++ b/kernel/gate@@ -1 +1 @@ x.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
                    "diff --git a/kernel/__init__.py b/kernel/__init__.py\nnew file mode 100755\nindex %s\n"
                    "diff --git a/old/__init__.py b/old/__init__.py\ndeleted file mode 100644\nindex %s\n"
                    % (world, gate, empty, gone))
        eight = sent("0e91505d..9f114f5d 100644", "77da7d97..7227c4f0 100755", "00000000..e69de29b", "e69de29b..00000000")
        nine = sent("0e91505d0..9f114f5d8 100644", "77da7d97f..7227c4f06 100755", "000000000..e69de29bb",
                    "e69de29bb..000000000")
        # Ids of 7 beside longer ones, of 64, and of 40, as a full index gives them: an empty file's ids are none and
        # the empty blob's.
        whole = sent("0e91505..9f114f5d8a7c 100644", "77da7d97f" + "0" * 55 + "..7227c4f06" + "1" * 31 + " 100755",
                     "0" * 40 + "..e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
                     "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391.." + "0" * 40)
        seven = sent("0e91505..9f114f5 100644", "77da7d9..7227c4f 100755", "0000000..e69de29", "e69de29..0000000")
        self.assertEqual([pull.canonical(text) for text in (eight, nine, whole, seven)], [seven] * 4)
        # An index line without a mode is cut as well, and an empty file's in a repo of SHA-256; an id already shorter
        # than 7 is left as it is.
        self.assertEqual(pull.canonical(sent("0e91505d0..9f114f5", "1..2", "0" * 64 + ".." + pull.EMPTY[1],
                                             pull.EMPTY[1] + ".." + "0" * 64)),
                         sent("0e91505..9f114f5", "1..2", "0000000..473a0f4", "473a0f4..0000000"))
        self.assertEqual(pull.EMPTY, (hashlib.sha1(b"blob 0\x00").hexdigest(),
                                      hashlib.sha256(b"blob 0\x00").hexdigest()))
        data = body("P-29.base", 1)
        data.update(changed_files=4, additions=2, deletions=1)
        commit = data["head"]["sha"]
        seen = set()
        for text in (eight, nine, whole):
            answer = github._answer(200, {"Content-Type": github.DIFF}, text.encode())
            exchange = dict(exchanges("P-29.base")[2], response=dict(exchanges("P-29.base")[2]["response"],
                                                                     body=answer["body"]))
            got = pull.diff(github.Replay([as_compare(exchange, data)]), data, PINNED_BASE)
            self.assertIs(got["complete"], True)
            self.assertEqual(got["diff"]["characters"], task.carried(task.numbered(seven)))
            given = pull.change(github.Replay([as_compare(exchange, data)]), data, PINNED_BASE)
            review = copy.deepcopy(exchange)
            review["request"]["call"] = "GET /repos/%s/compare/%s...%s" % (canary(), BASE_HEAD, commit)
            seen.add((got["content_id"], "sha256:" + hashlib.sha256(given).hexdigest(), given,
                      timeline._content(github.Replay([review]), canary(), BASE_HEAD, commit)))
        content = "sha256:" + hashlib.sha256(seven.encode()).hexdigest()
        self.assertEqual(seen, {(content, content, seven.encode(), content)})

    def test_only_a_files_own_index_line_is_cut(self):
        kept = "".join((
            # Before the first file's header, nothing is a file's index line.
            "index 0e91505d0..9f114f5d8\n",
            # A line of a hunk, and one after it, are no header's, so one that reads as an index line is kept; so is a
            # file's name that ends as one.
            "diff --git a/index 0e91505d0..9f114f5d8 b/index 0e91505d0..9f114f5d8\nindex 0e91505..9f114f5 100644\n"
            "--- a/index 0e91505d0..9f114f5d8\n+++ b/index 0e91505d0..9f114f5d8\n@@ -1,2 +1,2 @@\n"
            " index 0e91505d0..9f114f5d8 100644\n-index 77da7d97f..7227c4f06\n+index 77da7d97f..7227c4f06 100644\n"
            "index 0e91505d0..9f114f5d8 100644\n",
            # A file no hunk tells, a binary one among them, keeps its index line, though another file has hunks: it is
            # all that tells its content, git never gives two blobs one abbreviation, and two blobs made to share their
            # first 7 characters must stay two contents. Only an empty file's part is cut, and only when it says nothing
            # more, names no blob, all zeros, and a blob whose id begins as the empty blob's does.
            "diff --git a/logo.png b/logo.png\nindex 11aab6ce..11aab6c4 100644\nBinary files a/logo.png and b/logo.png "
            "differ\n",
            "diff --git a/w.bin b/w.bin\nnew file mode 100644\nindex 00000000..e69de29b\n"
            "Binary files /dev/null and b/w.bin differ\n",
            "diff --git a/x.bin b/x.bin\nnew file mode 100644\nindex 00000000..e69de29c\n",
            "diff --git a/y.bin b/y.bin\nnew file mode 100644\nindex 11aab6ce..e69de29b\n",
            "diff --git a/z.bin b/z.bin\nnew file mode 100644\nindex 00000000..000000000\n",
            "diff --git a/u.bin b/u.bin\nnew file mode 100644\nindex 00000001..e69de29b\n",
            "diff --git a/v.bin b/v.bin\nnew file mode 100644\nindex 000000000..e69de29b0\n",
            # A line that begins `@@ ` but is no hunk's header tells nothing of a binary file.
            "diff --git a/t.bin b/t.bin\nindex 11aab6ce..11aab6c4 100644\nBinary files a/t.bin and b/t.bin differ\n"
            "@@ incomplete\n",
            # A line that says more than an index line, and an id longer than any git gives, are not index lines.
            "diff --git a/a b/a\nindex 0e91505d0..9f114f5d8 100644 and more\nindex %s..9f114f5d8\n@@ -1 +1 @@\n-a\n+b\n"
            % ("0" * 65),
            "diff --git a/b b/b\nindex 0e91505d0..%s 100644\n@@ -1 +1 @@\n-a\n+b\n" % ("9" * 65),
        ))
        self.assertEqual(pull.canonical(kept), kept)
        # In one diff a binary file is kept and a file of text cut, each by its own hunks.
        text = "diff --git a/f.py b/f.py\nindex %s\n--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
        binary = ("diff --git a/logo.png b/logo.png\nindex 11aab6ce..11aab6c4 100644\n"
                  "Binary files a/logo.png and b/logo.png differ\n")
        self.assertEqual(pull.canonical(binary + text % "0e91505d0..9f114f5d8 100644"),
                         binary + text % "0e91505..9f114f5 100644")

    def test_a_binary_files_change_is_bound_to_its_full_blob_id(self):  # issue 1016
        # A binary file's change has no hunks, so its index line is all that tells it. GitHub abbreviates its ids to 8
        # characters at one read and 9 at the next; cut to 7, a blob ground to share an approved one's first 7 would
        # pass for it. So its head's id is written whole, from the compare's row for its own path, and its base's, of
        # the base branch's history, cut to 7: one content at every read, and no other blob's.
        head = "9f114f5d8" + "a" * 31
        ground = "9f114f5d8" + "b" * 31
        other = "77da7d97f" + "c" * 31

        def binary(ids: str, mode: str = " 100644", name: str = "img.png") -> str:
            return ("diff --git a/%s b/%s\nindex %s%s\nBinary files a/%s and b/%s differ\n"
                    % (name, name, ids, mode, name, name))

        def at(*shas, name: str = "img.png", before: str = None) -> tuple:
            return tuple((before or name, name, sha) for sha in shas)
        bound = binary("0e91505..%s" % head)
        for ids in ("0e91505d..9f114f5d", "0e91505d0..9f114f5d8", "0e91505..9f114f5", "0e91505d0" + "1" * 31 + ".." + head):
            self.assertEqual(pull.canonical(binary(ids), at(other, head)), bound, ids)
        # A blob ground to share the approved one's prefix is another content.
        self.assertNotEqual(pull.canonical(binary("0e91505d..9f114f5d"), at(ground)), bound)
        # GitHub's whole abbreviation is matched, not its first 7: a blob it contradicts at its eighth digit is none.
        near = "9f114f5e" + "d" * 32
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d"), at(head, near)), bound)
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d"), at(near)), binary("0e91505d..9f114f5d"))
        # Only the row whose paths are the part's own header, word for word, binds it: a blob another path's row names,
        # though the abbreviation begins it, is none (Astra's read), nor one of a path the header only ends with, as a
        # space is not quoted (the security read).
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d"), at(head, name="other.png")), binary("0e91505d..9f114f5d"))
        crafted = binary("0e91505d..9f114f5d", name="foo b/img.png")
        self.assertEqual(pull.canonical(crafted, at(head)), crafted)
        self.assertEqual(pull.canonical(crafted, at(head, name="foo b/img.png")), binary("0e91505..%s" % head, name="foo b/img.png"))
        moved = ("diff --git a/old.png b/new.png\nsimilarity index 50%%\nrename from old.png\nrename to new.png\n"
                 "index %s 100644\nBinary files a/old.png and b/new.png differ\n")
        self.assertEqual(pull.canonical(moved % "0e91505d..9f114f5d", at(head, name="new.png", before="old.png") + at(ground, name="new.png")
                                        + at(ground, name="old.png", before="old.png")),
                         moved % ("0e91505..%s" % head))
        # Without a mode, of another mode, of SHA-256, last in the diff with no newline after, and added.
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d", ""), at(head)), binary("0e91505..%s" % head, ""))
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d", " 100755"), at(head)), binary("0e91505..%s" % head, " 100755"))
        wide = "9f114f5d8" + "e" * 55
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d"), at(wide)), binary("0e91505..%s" % wide))
        self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d")[:-1], at(head)), bound[:-1])
        added = "diff --git a/n.png b/n.png\nnew file mode 100644\nindex %s\nBinary files /dev/null and b/n.png differ\n"
        self.assertEqual(pull.canonical(added % "00000000..9f114f5d", at(head, name="n.png")), added % ("0000000..%s" % head))
        # A deleted file's head is no blob, so both its ids are cut, files or none.
        gone = "diff --git a/g.png b/g.png\ndeleted file mode 100644\nindex %s\nBinary files a/g.png and /dev/null differ\n"
        for ids in ("0e91505d..00000000", "0e91505d0..000000000"):
            self.assertEqual(pull.canonical(gone % ids), gone % "0e91505..0000000", ids)
        # The security read: a blob ground to as many leading zeros as GitHub abbreviates is all zeros too, so only a
        # part that says it was deleted, by its mode line and by /dev/null, is read as a deletion; any other is bound to
        # its own full id, and two such blobs are two contents.
        zeros, more = "0" * 9 + "a" * 31, "0" * 9 + "b" * 31
        for ids in ("0e91505d..00000000", "0e91505d0..000000000"):
            self.assertEqual(pull.canonical(binary(ids), at(zeros)), binary("0e91505..%s" % zeros), ids)
            self.assertNotEqual(pull.canonical(binary(ids), at(zeros)), pull.canonical(binary(ids), at(more)), ids)
            self.assertEqual(pull.canonical(binary(ids)), binary(ids), ids)
            for half in (gone.replace("deleted file mode 100644\n", ""), gone.replace(" and /dev/null", " and b/g.png")):
                self.assertEqual(pull.canonical(half % ids), half % ids, half)
        # Where the files name no blob the head's id begins, or more than one, or none at all, the line is kept as
        # GitHub sent it: a content that may move, never one taken for another.
        for given in ((), at(other), at(head, ground[:8] + "9" + ground[9:]), at("9f114f5d" + "e" * 32, head[:9] + "f" * 31)):
            self.assertEqual(pull.canonical(binary("0e91505d..9f114f5d"), given), binary("0e91505d..9f114f5d"), given)
        # A part that ends otherwise, says more after its binary line, or carries an id longer than git gives, is kept.
        for kept in (binary("0e91505d..9f114f5d").replace(" differ\n", " differ\nmore\n"),
                     binary("0e91505d..9f114f5d").replace("Binary files", "Binary Files"),
                     binary("0e91505d..9f114f5d").replace("100644", "100644 and more"),
                     binary("0e91505d.." + "9" * 65)):
            self.assertEqual(pull.canonical(kept, at(head, "9" * 64)), kept, kept)
        # Through the port: the content id, the bytes a Run is given and a review's content are one at either read,
        # whichever file the binary one is; the compare's files are asked of the same pinned compare as the diff, and
        # only for a diff that holds a binary file; a row whose sha is no blob id, of the wrong length or shape, a
        # newline after it among them, is none.
        data = body("P-29.base", 1)
        data.update(changed_files=2, additions=1, deletions=1)
        commit = data["head"]["sha"]
        text = "diff --git a/f.py b/f.py\nindex %s\n--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
        files = {"files": [{"filename": "f.py", "sha": "x" * 40}, {"filename": "img.png", "sha": head},
                           {"filename": "img.png", "sha": other.upper()}, {"filename": "img.png", "sha": head[:9] + "Z" * 31},
                           {"filename": "img.png", "sha": head[:39]}, {"filename": "img.png", "sha": head + "0"},
                           {"filename": "img.png", "sha": head[:9] + "f" * 31 + "\n"}, {"filename": 7, "sha": ground},
                           {"sha": ground}, {"filename": "img.png"}]}

        class Sent:
            def __init__(self, diff: str, compared):
                self.answers, self.asked = {github.DIFF: diff, github.JSON: compared}, []

            def send(self, req):
                self.asked.append((req["method"], req["path"], req["accept"]))
                found = self.answers[req["accept"]]
                if found is github.Unanswered:
                    raise github.Unanswered("no answer")
                return found if isinstance(found, dict) and "status" in found else {"status": 200, "headers": {}, "body": found}
        seen = set()
        pinned = "/repos/%s/compare/%s...%s" % (data["base"]["repo"]["full_name"], PINNED_BASE, commit)
        reviewed = "/repos/%s/compare/%s...%s" % (canary(), BASE_HEAD, commit)
        for ids, short in (("0e91505d..9f114f5d", "1aab6ce4..2bbc7df5"), ("0e91505d0..9f114f5d8", "1aab6ce4a..2bbc7df5b")):
            for sent in (binary(ids) + text % short, text % short + binary(ids)):
                read, given_, review_ = Sent(sent, files), Sent(sent, files), Sent(sent, files)
                got = pull.diff(read, data, PINNED_BASE)
                given = pull.change(given_, data, PINNED_BASE)
                review = timeline._content(review_, canary(), BASE_HEAD, commit)
                first = sent.startswith("diff --git a/img.png")
                seen.add((first, got["content_id"], "sha256:" + hashlib.sha256(given).hexdigest(), review))
                for asked, path in ((read, pinned), (given_, pinned), (review_, reviewed)):
                    self.assertEqual(asked.asked, [("GET", path, github.DIFF), ("GET", path, github.JSON)])
        tail = text % "1aab6ce..2bbc7df"
        self.assertEqual(seen, {(True,) + ("sha256:" + hashlib.sha256((bound + tail).encode()).hexdigest(),) * 3,
                                (False,) + ("sha256:" + hashlib.sha256((tail + bound).encode()).hexdigest(),) * 3})
        asked = Sent(text % "1aab6ce4..2bbc7df5", files)
        pull.diff(asked, data, PINNED_BASE)
        self.assertEqual(asked.asked, [("GET", pinned, github.DIFF)])
        # A compare whose files cannot be read gives none: the binary file's line is GitHub's, at each read its own.
        for unread in ({"status": 500, "headers": {}, "body": files}, {"files": "x"}, ["x"], {"files": [None, {"sha": 1}]},
                       github.Unanswered):
            got = {pull.diff(Sent(binary(ids) + text % "1aab6ce4..2bbc7df5", unread), data, PINNED_BASE)["content_id"]
                   for ids in ("0e91505d..9f114f5d", "0e91505d0..9f114f5d8")}
            self.assertEqual(len(got), 2, unread)
        # A row of no blob, all zeros, names none: a ground binary whose own row is not listed is kept, never bound to
        # zeros (the security read).
        # A renamed file's row binds it by the path it had and the path it has.
        renamed = {"files": [{"filename": "new.png", "previous_filename": "old.png", "status": "renamed", "sha": head}]}
        got = {pull.diff(Sent(moved % ids + text % "1aab6ce4..2bbc7df5", renamed), data, PINNED_BASE)["content_id"]
               for ids in ("0e91505d..9f114f5d", "0e91505d0..9f114f5d8")}
        self.assertEqual(len(got), 1)
        # A row of SHA-256's whole id binds as SHA-1's does.
        got = {pull.diff(Sent(binary(ids) + text % "1aab6ce4..2bbc7df5", {"files": [{"filename": "img.png", "sha": wide}]}),
                         data, PINNED_BASE)["content_id"] for ids in ("0e91505d..9f114f5d", "0e91505d0..9f114f5d8")}
        self.assertEqual(len(got), 1)
        nulls = {"files": [{"filename": "img.png", "sha": "0" * 40}]}
        got = {pull.diff(Sent(binary(ids) + text % "1aab6ce4..2bbc7df5", nulls), data, PINNED_BASE)["content_id"]
               for ids in ("0e91505d..00000000", "0e91505d0..000000000")}
        self.assertEqual(len(got), 2)

    def test_a_diff_github_will_not_serve_is_truncated_and_new_content_at_every_push(self):
        # trials/P-29.truncated.json: 3,001 files, a 406 too_large. Read whole, so the Kernel holds it as too large;
        # its content is the head commit's, so a push is never read as unchanged.
        data = body("P-29.truncated", 2)
        got = pull.diff(compared("P-29.truncated", 4, data), data, PINNED_BASE)
        # Its length is not read, so the Kernel holds it twice over.
        self.assertEqual((got["diff"], got["complete"]), ({"files": 3001, "lines": 3001, "truncated": True}, True))
        moved = copy.deepcopy(data)
        moved["head"]["sha"] = "0" * 40
        self.assertNotEqual(pull.diff(compared("P-29.truncated", 4, moved), moved, PINNED_BASE)["content_id"], got["content_id"])
        # A 406 for anything but too_large, and a head that cannot be read, are refused.
        other = copy.deepcopy(exchanges("P-29.truncated")[4])
        other["response"]["body"]["errors"][0]["code"] = "not_acceptable"
        with self.assertRaises(github.Unanswered):
            pull.diff(github.Replay([as_compare(other, data)]), data, PINNED_BASE)
        no_head = copy.deepcopy(data)
        no_head["head"]["sha"] = ""
        with self.assertRaises(github.Unanswered):
            pull.diff(compared("P-29.truncated", 4, no_head), no_head, PINNED_BASE)

    def test_a_line_of_content_that_looks_like_a_header_is_counted_as_the_line_it_is(self):
        text = ("diff --git a/q.sql b/q.sql\nindex 1..2 100644\n--- a/q.sql\n+++ b/q.sql\n@@ -1,2 +1,2 @@\n"
                " select 1;\n--- old comment\n+++ new comment\n\\ No newline at end of file\n")
        self.assertEqual(pull._counts(text), (1, 1, 1))
        self.assertIsNone(pull._counts(text.replace("@@ -1,2 +1,2 @@", "@@ -1,3 +1,2 @@")))
        self.assertIsNone(pull._counts(text.replace(" select 1;", "?select 1;")))
        # A diff that ends inside a hunk, its header promising more lines than came, is short.
        self.assertIsNone(pull._counts(text.rstrip("\n").replace("@@ -1,2 +1,2 @@", "@@ -1,2 +1,3 @@")))

    def test_an_answer_that_is_not_a_diff_is_refused(self):
        broken = copy.deepcopy(exchanges("P-29.base")[2])
        broken["response"]["status"] = 500
        with self.assertRaises(github.Unanswered):
            pull.diff(github.Replay([as_compare(broken, body("P-29.base", 1))]), body("P-29.base", 1), PINNED_BASE)


def files_rows(count: int) -> list:
    """`count` rows of a list of files, shaped as P-29.truncated's page 30 gives them."""
    row = exchanges("P-29.truncated")[10]["response"]["body"][0]
    return [dict(row, filename="p29-many-files/f%04d.txt" % (i + 1)) for i in range(count)]


def compare_files(rows: list, data: dict) -> dict:
    """A compare at the head of `data` that lists `rows` as its files."""
    found = as_compare(exchanges("P-29.truncated")[13], data)
    found["response"] = dict(found["response"], body={"files": rows})
    return found


class ChangedPaths(unittest.TestCase):
    def test_every_file_is_read_and_the_list_is_whole_when_it_holds_the_count(self):
        got = pull.changed_paths(compared("P-29.truncated", 13, body("P-29.truncated", 12)), body("P-29.truncated", 12), PINNED_BASE)
        self.assertEqual(got, {"changed_paths": [{"path": "p29-many-lines-2.txt", "previous": None},
                                                 {"path": "p29-many-lines.txt", "previous": None}],
                               "complete": True})

    def test_a_list_github_stops_short_of_the_count_is_never_the_whole(self):
        # trials/P-29.truncated.json: 3,001 files. A compare lists at most 300, so a change of more is read short by
        # its count alone: nothing is asked (an empty replay answers nothing), so no answer can refuse the snapshot
        # (issue 284's ruling). 301 rows, which GitHub would not send, are never read whole either.
        data = body("P-29.truncated", 2)
        for count in (3001, 301):
            data["changed_files"] = count
            got = pull.changed_paths(github.Replay([]), data, PINNED_BASE)
            self.assertEqual(got, {"changed_paths": [], "complete": False}, count)

    def test_a_list_of_up_to_three_hundred_files_is_whole(self):
        data = body("P-29.truncated", 2)
        for count in (200, 300):
            data["changed_files"] = count
            got = pull.changed_paths(github.Replay([compare_files(files_rows(count), data)]), data, PINNED_BASE)
            self.assertEqual((len(got["changed_paths"]), got["complete"]), (count, True), count)

    def test_a_file_list_read_at_another_commit_is_not_asked_for(self):  # issue 284
        data = body("P-29.truncated", 12)
        elsewhere = copy.deepcopy(data)
        elsewhere["head"]["sha"] = "c" * 40
        with self.assertRaises(github.Unanswered):
            pull.changed_paths(github.Replay([as_compare(exchanges("P-29.truncated")[13], elsewhere)]), data, PINNED_BASE)
        with self.assertRaises(github.Unanswered):           # the pull request's own list is never read
            pull.changed_paths(replay("P-29.truncated", 13), data, PINNED_BASE)
        # A compare whose files are not a list, or are not there at all, is refused, never read as none (Muse on PR 284).
        for answered in ({"files": "none"}, {}):
            broken = as_compare(exchanges("P-29.truncated")[13], data)
            broken["response"] = dict(broken["response"], body=answered)
            with self.assertRaises(github.Unanswered):
                pull.changed_paths(github.Replay([broken]), data, PINNED_BASE)

    def test_a_rename_or_a_copy_gives_both_names_and_one_without_its_old_name_is_short(self):
        data = body("P-29.truncated", 12)
        rows = body("P-29.truncated", 13)
        rows[0].update(status="renamed", previous_filename="old/name.txt")
        rows[1].update(status="copied", previous_filename="p29-many-lines-2.txt")
        answer = dict(exchanges("P-29.truncated")[13], response=dict(exchanges("P-29.truncated")[13]["response"],
                                                                     body=rows))
        got = pull.changed_paths(github.Replay([as_compare(answer, data)]), data, PINNED_BASE)
        self.assertEqual([p["previous"] for p in got["changed_paths"]], ["old/name.txt", "p29-many-lines-2.txt"])
        self.assertIs(got["complete"], True)
        del rows[0]["previous_filename"]
        self.assertIs(pull.changed_paths(github.Replay([as_compare(answer, data)]), data, PINNED_BASE)["complete"], False)

    def test_a_list_with_a_name_twice_or_none_is_short(self):
        data = body("P-29.truncated", 12)
        for change in ({"filename": "p29-many-lines.txt"}, {"filename": ""}, {"filename": None}, {"status": "moved"},
                       {"status": None}, {"previous_filename": "was.txt"}):
            rows = body("P-29.truncated", 13)
            rows[0].update(change)
            answer = dict(exchanges("P-29.truncated")[13], response=dict(exchanges("P-29.truncated")[13]["response"],
                                                                         body=rows))
            self.assertIs(pull.changed_paths(github.Replay([as_compare(answer, data)]), data, PINNED_BASE)["complete"], False, change)

    def test_a_renamed_file_is_read_with_its_old_name_from_a_fixture(self):
        # trials/P-43.json records a rename, a copy GitHub lists as added and an edit, and the compare the port reads them
        # by, read after the trial (issue 138): the port gives the rename both names, and the list is whole.
        got = pull.changed_paths(github.Replay([exchanges("P-43")[29]]), body("P-43", 8),
                                 "54ccf0807156a4352d19390205cc30efa1373b39")
        self.assertEqual(got, {"changed_paths": [{"path": "p3/README.md", "previous": None},
                                                 {"path": "p43/README-copied.md", "previous": None},
                                                 {"path": "trial-notes/p-43-renamed.md", "previous": "trial-notes/p-1.md"}],
                               "complete": True})
        # The pull request's own list of files, which the port does not read, names the same three the same way.
        listed = [(r["filename"], r.get("previous_filename")) for r in body("P-43", 10)]
        self.assertEqual(listed, [(p["path"], p["previous"]) for p in got["changed_paths"]])


WORKFLOW = "p17-p22-run-records.yml"     # the trial's workflow, standing in for a Role's in these tests
DISPATCHER = (MAINTAINER, "User")        # who dispatched the trial's runs, standing in for the Controller's App


class Recording:
    """A transport that remembers each request it is handed, and answers from a replay."""

    def __init__(self, replay):
        self.replay, self.sent = replay, []

    def send(self, req):
        self.sent.append(req)
        return self.replay.send(req)


def asked(found: dict, page: int = 1) -> dict:
    """A fixture's list of runs, asked as the port asks it: the default branch's dispatches, a page at a time."""
    words = found["request"]["call"].split()
    path, _, query = words[1].rstrip(",").partition("?")
    per = query.split("per_page=")[1].split("&")[0]
    call = "%s?branch=main&event=workflow_dispatch&per_page=%s%s" % (path, per, "" if page == 1 else "&page=%d" % page)
    return dict(found, request=dict(found["request"], call=" ".join([words[0], call] + words[2:])))


def listing(name: str, at: int, page: int = 1, **change) -> dict:
    """One list of runs from a fixture, asked as the port asks it, with its rows changed as named: `rows` maps a field
    to a new value on each row."""
    found = copy.deepcopy(exchanges(name)[at])
    body_ = found["response"]["body"]
    for key, value in change.get("rows", {}).items():
        for row in body_["workflow_runs"]:
            row[key] = value
    if "total" in change:
        body_["total_count"] = change["total"]
    if "headers" in change:
        found["response"]["headers"].update(change["headers"])
    return asked(found, page)


def canary() -> str:
    return json.loads((ROOT / "trials" / "P-17.json").read_text())["repo"]


def http_date(sent: str) -> str:
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    _, day, month, year, clock, _ = sent.split()
    return "%s-%02d-%02dT%sZ" % (year, months.index(month) + 1, int(day), clock)


def shared_errors(run: dict) -> list:
    """Where a run record breaks run-record/1."""
    from controller import shared
    from tools.jsonschema_lite import validate
    return validate(run, shared.SCHEMAS["run-record"], schemas=shared.SCHEMAS)


NAME = "sf combsmith/software-factory#264 review-change pr-review sha256:5d0c r_01JA6Z"


def outcome_of(run: str, fault, reason="engine_failed") -> dict:
    """An `outcome/1` as a Run's final step writes it, of the shape examples/outcome.json gives."""
    found = json.loads((ROOT / "examples" / "outcome.json").read_text())
    return dict(found, run=run, outcome=fault, reason=reason)


def outcome_zip(record, member: str = artifacts.MEMBER, more: tuple = ()) -> bytes:
    """A zip as GitHub serves an artifact: the one file, or the files named."""
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(member, record if isinstance(record, (bytes, str)) else json.dumps(record))
        for name in more:
            archive.writestr(name, "{}")
    return held.getvalue()


def held(err: BaseException) -> str:
    """Every text an error holds, and every error it is chained to: its message and each attribute's value."""
    found = []
    while err is not None:
        found += [str(err)] + [repr(v) for v in vars(err).values()]
        err = err.__cause__ or err.__context__
    return " ".join(found)


STORE = "https://productionresultssa7.blob.core.windows.net/actions-results/0a1b/outcome.zip?sig=redacted"


def stored(repo: str, github_id: int, zipped, ident: int = 9, store: str = STORE, **listed) -> list:
    """A run's artifacts listed, its outcome's download redirected, and the storage's answer, in the shapes trial P-68
    recorded them (`trials/P-68.json`, held to it by the test below that reads the trial): of the list, the fields the
    port reads; of the redirect, its `location`, whose query here stands for the signature the trial did not keep; of the storage, its
    type and the zip. `zipped` None lists none."""
    artifact = {"id": ident, "name": artifacts.NAME, "expired": False}
    if zipped is not None:
        artifact.update(size_in_bytes=len(zipped), digest="sha256:" + hashlib.sha256(zipped).hexdigest())
    artifact.update(listed)
    listing_ = [artifact] if zipped is not None else []
    found = [{"request": {"via": "rest", "call": "GET /repos/%s/actions/runs/%d/artifacts?name=outcome&per_page=100"
                          % (repo, github_id), "headers": {}},
              "response": {"status": 200, "headers": {"date": "Wed, 21 Oct 2026 02:18:34 GMT"},
                           "body": {"total_count": len(listing_), "artifacts": listing_}}}]
    if zipped is not None:
        found.append({"request": {"via": "rest", "call": "GET /repos/%s/actions/artifacts/%d/zip" % (repo, ident),
                                  "headers": {}},
                      "response": {"status": 302, "headers": {"location": store}, "body": None}})
        found.append({"request": {"via": "storage", "call": "GET %s" % store, "headers": {}},
                      "response": {"status": 200, "headers": {"content-type": "application/zip"},
                                   "body": zipped.decode("utf-8", errors="surrogateescape")}})
    return found


def jobs_read(name: str, at: int, github_id: int, **change) -> dict:
    """A fixture's read of a run's jobs, asked of the run GitHub numbers `github_id`, each job changed as named."""
    found = copy.deepcopy(exchanges(name)[at])
    words = found["request"]["call"].split()
    found["request"]["call"] = " ".join([words[0], "/repos/%s/actions/runs/%d/jobs?per_page=100" % (canary(), github_id)]
                                        + words[2:])
    for job in found["response"]["body"]["jobs"]:
        job.update(change)
    return found


_P17_ROW = exchanges("P-17")[3]["response"]["body"]["workflow_runs"][0]


def nth_run(n: int, second=None, **change) -> dict:
    """The `n`th newest counted run of a long list, made from P-17's row: created `second` seconds, `n` unless named,
    before midnight of 2026-12-08, so that the oldest of any slice is the one listed last."""
    row = dict(_P17_ROW)
    when = (datetime.datetime(2026, 12, 8) - datetime.timedelta(seconds=n if second is None else second)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    row.update(id=10 ** 6 + n, name=NAME.replace("r_01JA6Z", "r_%07dA" % n), created_at=when, run_started_at=when)
    row.update(change)
    return row


def slice_of(rows: list, count: int, bound=None) -> list:
    """One slice of a workflow's list as GitHub answers it, 100 runs a page, counting `count`: the list unfiltered, or
    the runs created at or before `bound`."""
    template = listing("P-17", 3)
    pages = []
    for page in range(1, max(1, -(-len(rows) // records.PAGE)) + 1):
        found = asked(copy.deepcopy(template), page)
        found["request"]["call"] = found["request"]["call"].replace(
            "per_page=10", "per_page=100" + ("" if bound is None else "&created=%3C%3D" + bound))
        found["response"]["body"].update(total_count=count,
                                         workflow_runs=rows[(page - 1) * records.PAGE:page * records.PAGE])
        pages.append(found)
    return pages


def older_than(floor: str, count, row=None) -> dict:
    """The one-row read of the runs created before `floor`, as the port asks it for their count, with the newest of them,
    a second before `floor` unless named (issue 1742)."""
    second = (datetime.datetime(2026, 12, 8) - datetime.datetime.strptime(floor, "%Y-%m-%dT%H:%M:%SZ")).total_seconds()
    found = slice_of([] if count == 0 and row is None else [row or nth_run(0, second=int(second) + 1)], count)[0]
    found["request"]["call"] = found["request"]["call"].replace("per_page=100", "per_page=1&created=%3C" + floor)
    return found


class Records(unittest.TestCase):
    def read(self, *found, **kw):
        slept = []
        # `most` is passed only when a test names it, so that a read without it takes the port's own default (issue 1579).
        bound = {k: kw[k] for k in ("most", "floor") if k in kw}
        got = records.runs(github.Replay(list(found)), canary(), "main", [WORKFLOW], kw.get("dispatcher", DISPATCHER),
                           per_page=kw.get("per_page", 10), sleep=slept.append, kept=kw.get("kept"),
                           began=kw.get("began"), engines=kw.get("engines"), advised=kw.get("advised"), day=kw.get("day"),
                           **bound)
        return got, slept

    def test_a_run_listed_under_its_workflows_name_is_unidentified_after_one_more_read(self):
        # trials/P-17.json: just after the dispatch the run is listed under its workflow's name, and at the read after
        # it under the trial's own, neither a run-name: it is reported by its GitHub id, never dropped, and the port
        # waited once (decision 0036).
        got, slept = self.read(listing("P-17", 9, total=1), listing("P-17", 10, total=1), per_page=1)
        self.assertEqual(exchanges("P-17")[9]["response"]["body"]["workflow_runs"][0]["name"], "p17-p22-run-records")
        created = exchanges("P-17")[10]["response"]["body"]["workflow_runs"][0]["created_at"]
        self.assertEqual((got["runs"], got["unidentified"], got["complete"], slept),
                         ([], [{"run": "39086879694", "created_at": created,
                                "status": "in_progress" if exchanges("P-17")[10]["response"]["body"]["workflow_runs"][0]["status"] == "in_progress" else "queued"}], True, [5]))
        # A run not yet started is listed as queued, whichever word GitHub uses for it (issue 270).
        got, _ = self.read(listing("P-17", 9, total=1), listing("P-17", 10, total=1, rows={"status": "pending"}),
                           per_page=1)
        self.assertEqual([u["status"] for u in got["unidentified"]], ["queued"])
        # A record whose creation cannot be read is a row that cannot be read: the list is not whole (issue 270).
        got, _ = self.read(listing("P-17", 9, total=1), listing("P-17", 10, total=1, rows={"created_at": "soon"}),
                           per_page=1)
        self.assertEqual((got["unidentified"], got["complete"]), ([], False))

    def test_a_run_named_by_the_second_read_is_a_record(self):
        second = listing("P-17", 10, total=1, rows={"name": NAME})
        got, slept = self.read(listing("P-17", 9, total=1), second, per_page=1)
        self.assertEqual((got["unidentified"], slept), ([], [5]))
        self.assertEqual(got["runs"], [{"run": "r_01JA6Z", "item": {"repo": "combsmith/software-factory",
                                        "type": "pull_request", "number": 264}, "intent": "review-change",
                                        "role": "pr-review", "content_id": "sha256:5d0c", "status": "queued",
                                        "conclusion": None, "outcome": None,
                                        "started_at": second["response"]["body"]["workflow_runs"][0]["run_started_at"],
                                        "dispatched_at": second["response"]["body"]["workflow_runs"][0]["created_at"]}])
        # Its GitHub run is named beside it, which no run record holds, for its applied/1 to be read by (issue 338);
        # a run not yet named is named nowhere there.
        self.assertEqual(got["github_ids"], {"r_01JA6Z": [second["response"]["body"]["workflow_runs"][0]["id"]]})
        self.assertEqual(self.read(listing("P-17", 9, total=1), listing("P-17", 10, total=1), per_page=1)[0]["github_ids"],
                         {})
        # A re-run says whether the pass job's own token, the dispatcher, re-ran it, and null where its re-runner or
        # its attempt cannot be read; a first attempt says nothing, and a time of the dispatch GitHub does not give is
        # left out (decision 0063).
        row = second["response"]["body"]["workflow_runs"][0]
        for change, want in (({"run_attempt": 2, "triggering_actor": dict(row["actor"])}, {"rerun_by_dispatcher": True}),
                             ({"run_attempt": 2, "triggering_actor": {"id": row["actor"]["id"] + 1, "type": "User"}},
                              {"rerun_by_dispatcher": False}),
                             ({"run_attempt": 2, "triggering_actor": dict(row["actor"], type="Organization")},
                              {"rerun_by_dispatcher": None}),
                             ({"run_attempt": 2, "triggering_actor": None}, {"rerun_by_dispatcher": None}),
                             ({"run_attempt": 1, "triggering_actor": dict(row["actor"])}, {}),
                             ({"run_attempt": True}, {"rerun_by_dispatcher": None}),
                             ({"run_attempt": "2"}, {"rerun_by_dispatcher": None})):
            again = listing("P-17", 10, total=1, rows=dict({"name": NAME}, **change))
            got, _ = self.read(listing("P-17", 9, total=1), again, per_page=1)
            self.assertEqual({k: v for k, v in got["runs"][0].items() if k == "rerun_by_dispatcher"}, want, change)
        for created in ("yesterday", None):
            again = listing("P-17", 10, total=1, rows={"name": NAME, "created_at": created})
            got, _ = self.read(listing("P-17", 9, total=1), again, per_page=1)
            self.assertNotIn("dispatched_at", got["runs"][0], created)

    def test_only_a_dispatch_of_a_role_workflow_from_the_default_branch_in_this_repo_counts(self):
        # Decision 0003 and I-34: another workflow, event, branch, ref, repo or dispatcher, a fork's pull request and a
        # person's dispatch among them, is never a Run, and never unidentified: no second read waits on it.
        for change in ({"path": ".github/workflows/other.yml"}, {"event": "schedule"}, {"event": "pull_request"},
                       {"head_branch": "trial/x"}, {"path": ".github/workflows/%s@refs/tags/main" % WORKFLOW},
                       {"repository": {"full_name": "someone/fork"}}, {"head_repository": {"full_name": "someone/fork"}},
                       {"actor": {"id": MAINTAINER, "type": "Bot"}}, {"actor": {"id": 1, "type": "User"}}, {"actor": None}):
            got, slept = self.read(listing("P-17", 3, rows=change))
            self.assertEqual((got["runs"], got["unidentified"], slept), ([], [], []), change)
        got, _ = self.read(listing("P-17", 3, rows={"name": NAME, "path": ".github/workflows/%s@refs/heads/main" % WORKFLOW}))
        self.assertEqual(len(got["runs"]), 1)

    def test_every_read_asks_for_the_default_branchs_dispatches_uncached_and_keeps_its_date_and_age(self):
        found = listing("P-17", 3, rows={"name": NAME}, headers={"age": "30"})
        transport = Recording(github.Replay([found]))
        got = records.runs(transport, canary(), "main", [WORKFLOW], DISPATCHER, per_page=10, sleep=lambda s: None)
        self.assertEqual([r["headers"] for r in transport.sent], [{"Cache-Control": "no-cache"}])
        self.assertIn("?branch=main&event=workflow_dispatch&per_page=10", transport.sent[0]["path"])
        self.assertEqual(got["reads"], [{"read": "runs", "date": http_date(found["response"]["headers"]["date"]),
                                         "age": 30}])
        for headers in ({"age": "-1"}, {"age": "x"}, {"age": "3_0"}, {"age": " 30"}, {"date": "yesterday"},
                        {"date": "Sun, 18 Oct 2026 25:29:12 GMT"}, {"date": "Sun, 18 Okt 2026 01:29:12 GMT"}):
            with self.assertRaises(github.Unanswered, msg=headers):
                self.read(listing("P-17", 3, rows={"name": NAME}, headers=headers))

    def test_a_list_read_short_is_not_whole(self):
        # L-53: a count beyond what GitHub serves, pages that end short of the count, or a list that is not one.
        got, _ = self.read(listing("P-17", 3, rows={"name": NAME}, total=1001))
        self.assertIs(got["complete"], False)
        got, _ = self.read(listing("P-17", 3, rows={"name": NAME}, total=2))
        self.assertIs(got["complete"], False)
        # A list read short stays not whole when the jobs of the Runs it did give are read whole (decision 0193).
        gid = exchanges("P-17")[3]["response"]["body"]["workflow_runs"][0]["id"]
        got, _ = self.read(listing("P-17", 3, rows={"name": NAME, "status": "in_progress"}, total=2),
                           jobs_read("P-64", 18, gid), began={})
        self.assertEqual((got["runs"][0]["began_at"], got["complete"]), ("2026-11-10T19:44:48Z", False))
        broken = listing("P-17", 3)
        broken["response"]["body"]["workflow_runs"] = None
        self.assertIs(self.read(broken)[0]["complete"], False)

    def test_a_list_whose_count_moved_or_that_repeats_a_run_across_pages_is_not_whole(self):
        one = listing("P-17", 10, total=2, rows={"name": NAME})
        two = listing("P-17", 10, page=2, total=2, rows={"name": NAME.replace("#264", "#265"), "id": 1})
        got, _ = self.read(one, two, per_page=1)
        self.assertEqual((len(got["runs"]), got["complete"]), (2, True))
        moved = listing("P-17", 10, page=2, total=3, rows={"name": NAME.replace("#264", "#265"), "id": 1})
        self.assertIs(self.read(one, moved, per_page=1)[0]["complete"], False)
        again = listing("P-17", 10, page=2, total=2, rows={"name": NAME})
        self.assertIs(self.read(one, again, per_page=1)[0]["complete"], False)

    def test_a_list_of_no_more_than_github_serves_is_read_as_today(self):
        # Issue 1737: at the count GitHub serves, no slice is asked by its creation.
        rows = [nth_run(n) for n in range(records.SERVED)]
        got, _ = self.read(*slice_of(rows, records.SERVED), per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (records.SERVED, True, 10))

    def test_a_list_one_past_what_github_serves_is_read_on_at_or_before_its_oldest_second(self):
        # Issue 1737: the 1,001st was created in the same second as the 1,000th, so the bound is inclusive and the
        # 1,000th, given again, is dropped by its id.
        rows = [nth_run(n) for n in range(records.SERVED)] + [nth_run(records.SERVED, second=records.SERVED - 1)]
        oldest = rows[records.SERVED - 1]["created_at"]
        got, _ = self.read(*slice_of(rows[:records.SERVED], records.SERVED + 1),
                           *slice_of(rows[records.SERVED - 1:], 2, bound=oldest), per_page=100)
        self.assertEqual(([r["run"] for r in got["runs"]], got["complete"]),
                         ([records.named(r["name"])["run"] for r in rows], True))

    def test_a_list_is_walked_on_from_each_slices_own_oldest_newest_first_and_each_page_stamped(self):
        rows = [nth_run(n) for n in range(2001)]
        first, second = rows[999]["created_at"], rows[1998]["created_at"]
        got, _ = self.read(*slice_of(rows[:1000], 2001), *slice_of(rows[999:1999], 1002, bound=first),
                           *slice_of(rows[1998:], 3, bound=second), per_page=100)
        self.assertEqual(([r["run"] for r in got["runs"]], got["complete"]),
                         ([records.named(r["name"])["run"] for r in rows], True))
        self.assertEqual([r["read"] for r in got["reads"]], ["runs"] * 21)

    def test_a_full_slice_that_does_not_move_below_its_bound_ends_the_read_not_whole(self):
        # GitHub ignoring the filter gives the same rows again; so would a thousand runs created in one second.
        rows = [nth_run(n) for n in range(records.SERVED)]
        got, _ = self.read(*slice_of(rows, 1500), *slice_of(rows, 1500, bound=rows[-1]["created_at"]), per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"]), (records.SERVED, False))

    def test_slices_whole_each_alone_but_short_of_the_first_count_are_not_whole(self):
        rows = [nth_run(n) for n in range(1002)]
        got, _ = self.read(*slice_of(rows[:1000], 1003), *slice_of(rows[999:], 3, bound=rows[999]["created_at"]),
                           per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"]), (1002, False))

    def test_a_later_slice_whose_count_moved_between_its_pages_is_not_whole(self):
        rows = [nth_run(n) for n in range(1150)]
        later = slice_of(rows[999:], 151, bound=rows[999]["created_at"])
        later[1]["response"]["body"]["total_count"] = 152
        got, _ = self.read(*slice_of(rows[:1000], 1150), *later, per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"]), (1150, False))

    def test_a_later_slice_that_gives_a_run_twice_is_not_whole(self):
        # The ids still number the first count, so only the slice's own repeat tells a run is missing.
        rows = [nth_run(n) for n in range(1001)]
        got, _ = self.read(*slice_of(rows[:1000], 1001), *slice_of([rows[1000]] * 2, 2, bound=rows[999]["created_at"]),
                           per_page=100)
        self.assertIs(got["complete"], False)

    def test_a_later_slice_short_of_its_own_count_is_not_whole(self):
        rows = [nth_run(n) for n in range(1003)]
        got, _ = self.read(*slice_of(rows[:1000], 1003), *slice_of(rows[999:], 5, bound=rows[999]["created_at"]),
                           per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"]), (1003, False))

    def test_a_later_slice_giving_more_runs_than_it_counts_is_not_whole(self):
        # A rule already on main, untested until now (issue 1742). The ids still number the first count, so only the slice's own count tells it gave a run it does not hold.
        rows = [nth_run(n) for n in range(1002)]
        got, _ = self.read(*slice_of(rows[:1000], 1002), *slice_of(rows[999:], 2, bound=rows[999]["created_at"]),
                           per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"]), (1002, False))

    def test_a_defective_first_slice_ends_the_read_not_whole(self):
        # A rule already on main, untested until now (issue 1742): the clean slice after it is never asked.
        rows = [nth_run(n) for n in range(1001)]
        first = slice_of(rows[:1000], 1001)
        first[1]["response"]["body"]["total_count"] = 1002
        got, _ = self.read(*first, *slice_of(rows[999:], 2, bound=rows[999]["created_at"]), per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (1000, False, 10))

    def test_a_run_whose_id_is_not_a_whole_number_leaves_the_list_not_whole(self):
        # Each odd id stands in for the row's own, so no case is caught as a repeat; in the first slice or a later one.
        for at, odd in [(at, odd) for at in (5, 1000)
                        for odd in (lambda i: [], lambda i: {}, str, lambda i: True, float, lambda i: None)]:
            rows = [nth_run(n) for n in range(1001)]
            rows[at]["id"] = odd(rows[at]["id"])
            got, _ = self.read(*slice_of(rows[:1000], 1001), *slice_of(rows[999:], 2, bound=rows[999]["created_at"]),
                               per_page=100)
            self.assertIs(got["complete"], False, (at, rows[at]["id"]))

    def test_a_full_slice_whose_oldest_creation_is_no_time_sends_no_bound_and_is_not_whole(self):
        for odd in ("2026-12-07 23:43:21", None, "2026-12-07T23:43:21.5Z"):
            rows = [nth_run(n) for n in range(records.SERVED)]
            rows[-1]["created_at"] = odd
            got, _ = self.read(*slice_of(rows, records.SERVED + 1), per_page=100)
            self.assertIs(got["complete"], False, odd)

    def test_the_tenth_slice_is_read_and_no_eleventh(self):
        rows = [nth_run(n) for n in range(10000)]
        pages = slice_of(rows[:1000], 10000)
        for k in range(1, records.SLICES):
            pages += slice_of(rows[999 * k:999 * k + 1000], 10000 - 999 * k, bound=rows[999 * k]["created_at"])
        got, _ = self.read(*pages, per_page=100)
        self.assertEqual((len(got["runs"]), got["complete"], records.SLICES), (1000 + 999 * 9, False, 10))

    def test_a_later_slice_unanswered_is_unanswered(self):
        rows = [nth_run(n) for n in range(1001)]
        later = slice_of(rows[999:], 2, bound=rows[999]["created_at"])
        later[0]["response"].update(status=502, body=None)
        with self.assertRaises(github.Unanswered):
            self.read(*slice_of(rows[:1000], 1001), *later, per_page=100)

    def test_a_failed_run_and_a_run_in_progress_in_a_later_slice_are_read_as_in_the_first(self):
        failed = nth_run(1000, name=NAME.replace("#264", "#265").replace("r_01JA6Z", "r_0001000A"), status="completed",
                         conclusion="failure", updated_at="2026-12-07T23:50:00Z")
        running = nth_run(1001, status="in_progress")
        rows = [nth_run(n) for n in range(1000)] + [failed, running]
        got = records.runs(github.Replay(
            slice_of(rows[:1000], 1002) + slice_of(rows[999:], 3, bound=rows[999]["created_at"])
            + stored(canary(), failed["id"], outcome_zip(outcome_of("r_0001000A", "environment")))
            + [jobs_read("P-64", 18, running["id"])]), canary(), "main", [WORKFLOW], DISPATCHER, began={},
            of=[{"repo": "combsmith/software-factory", "type": "pull_request", "number": 264}])
        last = {r["run"]: r for r in got["runs"]}
        self.assertEqual((last["r_0001000A"]["outcome"], last["r_0001001A"]["began_at"], got["complete"]),
                         ("environment", "2026-11-10T19:44:48Z", True))
        self.assertEqual((got["github_ids"]["r_0001000A"], got["github_ids"]["r_0001001A"]),
                         ([failed["id"]], [running["id"]]))

    def test_a_floor_below_the_list_reads_it_as_without_one_and_asks_no_count_below_it(self):  # issue 1742
        rows = [nth_run(n) for n in range(1001)]
        below = nth_run(5000)["created_at"]
        got, _ = self.read(*slice_of(rows[:1000], 1001), *slice_of(rows[999:], 2, bound=rows[999]["created_at"]),
                           older_than(below, 0), per_page=100, floor=below)
        self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (1001, True, 11))

    def test_a_run_made_in_the_floors_second_is_kept_and_one_a_second_before_is_dropped(self):  # issue 1742
        rows = [nth_run(n) for n in range(5)]
        floor = rows[2]["created_at"]
        got, _ = self.read(*slice_of(rows, 5), older_than(floor, 2), per_page=100, floor=floor)
        self.assertEqual(([r["run"] for r in got["runs"]], got["complete"], len(got["reads"])),
                         ([records.named(r["name"])["run"] for r in rows[:3]], True, 2))

    def test_an_opening_run_made_before_its_pull_request_is_read_and_binds_it(self):  # issue 1792
        # Its issue is not among the open ones listed, so the floor comes from the pull request, made 29 days after the
        # Run (a re-run keeps its creation) and 20 days before now.
        kernel = json.loads((ROOT / "config" / "defaults.json").read_text())
        kernel["issues"]["intents"]["open-pull-request"] = {"role": "dev-lead", "app": "combsmith-sf-dev-lead"}
        now, pull, other = "2026-12-08T00:00:00Z", "2026-11-18T00:00:00Z", "2026-11-19T00:00:00Z"
        row = nth_run(1, second=49 * 24 * 60 * 60, status="completed", conclusion="success",
                      name="sf %s#36 open-pull-request dev-lead sha256:5d0c r_0000001A" % canary())
        got, _ = self.read(*slice_of([row], 1), per_page=100, floor=records.floor([pull, other], now))
        self.assertEqual(([r["run"] for r in got["runs"]], got["complete"]), (["r_0000001A"], True))
        record = dict(lens_applied("r_0000001A"), findings=[], effects=[
            {"id": "e1", "type": "open_pull_request", "state": "applied", "key": "26", "reason": None}])
        found = applied.opened(github.Replay(applied_stored(canary(), row["id"], record)), canary(), got,
                               facts.opener_role(kernel))
        self.assertEqual(found, {"named": {26: [("r_0000001A", 36)]}, "unreadable": set(), "whole": True})

    def test_the_walk_ends_at_the_page_that_crosses_the_floor_in_the_first_slice_or_a_later_one(self):  # issue 1742
        rows = [nth_run(n) for n in range(300)]
        floor = rows[150]["created_at"]
        got, _ = self.read(*slice_of(rows, 300)[:2], older_than(floor, 149), per_page=100, floor=floor)
        self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (151, True, 3))
        rows = [nth_run(n) for n in range(1500)]
        floor = rows[1100]["created_at"]
        later = slice_of(rows[999:], 501, bound=rows[999]["created_at"])[:2]
        got, _ = self.read(*slice_of(rows[:1000], 1500), *later, older_than(floor, 399), per_page=100, floor=floor)
        self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (1101, True, 13))

    def test_runs_kept_above_the_floor_and_counted_below_it_off_the_first_count_are_not_whole(self):  # issue 1742
        rows = [nth_run(n) for n in range(5)]
        floor = rows[2]["created_at"]
        for older in (1, 3):
            got, _ = self.read(*slice_of(rows, 5), older_than(floor, older), per_page=100, floor=floor)
            self.assertEqual((len(got["runs"]), got["complete"]), (3, False), older)

    def test_a_count_below_the_floor_unanswered_or_no_whole_number_is_not_whole(self):  # issue 1742
        rows = [nth_run(n) for n in range(4)]
        floor = rows[2]["created_at"]
        refused = older_than(floor, 1)
        refused["response"].update(status=502, body=None)
        missing = older_than(floor, 1)
        del missing["response"]["body"]["total_count"]
        for found in [refused, missing] + [older_than(floor, odd) for odd in ("1", None, True, 1.0)]:
            got, _ = self.read(*slice_of(rows, 4), found, per_page=100, floor=floor)
            self.assertEqual((len(got["runs"]), got["complete"]), (3, False), found["response"])
        got, _ = self.read(*slice_of(rows, 4), per_page=100, floor=floor)
        self.assertIs(got["complete"], False)

    def test_a_crossing_slice_not_whole_or_repeating_a_run_is_not_whole_whatever_the_count_below(self):  # issue 1742
        rows = [nth_run(n) for n in range(300)]
        floor = rows[150]["created_at"]
        pages = slice_of(rows, 300)[:2]
        pages[1]["response"]["body"]["total_count"] = 301
        got, _ = self.read(*pages, older_than(floor, 149), per_page=100, floor=floor)
        self.assertIs(got["complete"], False)
        rows = [nth_run(n) for n in range(5)]
        rows[1]["id"] = rows[0]["id"]
        floor = rows[2]["created_at"]
        got, _ = self.read(*slice_of(rows, 5), older_than(floor, 3), per_page=100, floor=floor)
        self.assertIs(got["complete"], False)

    def test_a_crossing_slice_giving_more_runs_than_it_counts_or_one_run_twice_is_not_whole(self):  # issue 1742
        rows = [nth_run(0), nth_run(1)]
        got, _ = self.read(*slice_of(rows, 1), older_than(rows[0]["created_at"], 0), per_page=100,
                           floor=rows[0]["created_at"])
        self.assertIs(got["complete"], False)
        rows[1]["id"] = rows[0]["id"]
        got, _ = self.read(*slice_of(rows, 2), older_than(rows[0]["created_at"], 1), per_page=100,
                           floor=rows[0]["created_at"])
        self.assertIs(got["complete"], False)

    def test_a_count_below_the_floor_without_a_run_before_it_is_not_whole(self):  # issue 1742
        rows = [nth_run(n) for n in range(4)]
        floor = rows[2]["created_at"]
        for found in (older_than(floor, 1, row=rows[2]), slice_of([], 1)[0]):
            found["request"]["call"] = older_than(floor, 1)["request"]["call"]
            got, _ = self.read(*slice_of(rows, 4), found, per_page=100, floor=floor)
            self.assertIs(got["complete"], False, found["response"]["body"])

    def test_an_unnamed_run_below_the_floor_is_dropped_and_one_in_its_second_is_unidentified(self):  # issue 1793
        rows = [nth_run(n) for n in range(5)]
        floor = rows[2]["created_at"]
        rows[3]["name"] = "p17-p22-run-records"
        got, slept = self.read(*slice_of(rows, 5), older_than(floor, 2), per_page=100, floor=floor)
        self.assertEqual((got["unidentified"], got["complete"], slept), ([], True, []))
        rows[2]["name"] = "p17-p22-run-records"
        read = slice_of(rows, 5) + [older_than(floor, 2)]
        got, slept = self.read(*read, *copy.deepcopy(read), per_page=100, floor=floor)
        self.assertEqual(([u["run"] for u in got["unidentified"]], got["complete"], slept),
                         ([str(rows[2]["id"])], True, [records.WAIT]))

    def test_a_page_ending_in_the_floors_second_reads_on_to_the_next(self):  # issue 1742
        rows = [nth_run(n) for n in range(300)]
        rows[100]["created_at"] = floor = rows[99]["created_at"]
        got, _ = self.read(*slice_of(rows, 300)[:2], older_than(floor, 199), per_page=100, floor=floor)
        self.assertEqual((len(got["runs"]), got["complete"]), (101, True))

    def test_a_row_whose_creation_is_no_time_at_a_floor_is_not_whole(self):  # issue 1742
        for odd in (None, "2026-12-07", 7):
            rows = [nth_run(n) for n in range(5)]
            rows[3]["created_at"] = odd
            floor = rows[2]["created_at"]
            got, _ = self.read(*slice_of(rows, 5), older_than(floor, 2), per_page=100, floor=floor)
            self.assertIs(got["complete"], False, odd)

    def test_a_floor_that_is_no_time_reads_the_whole_list(self):  # issue 1742
        rows = [nth_run(n) for n in range(5)]
        for odd in ("2026-12-07", 7, "", rows[2]["created_at"] + " "):
            got, _ = self.read(*slice_of(rows, 5), per_page=100, floor=odd)
            self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (5, True, 1), odd)

    def test_ten_slices_above_the_floor_are_not_whole(self):  # issue 1742
        rows = [nth_run(n) for n in range(10000)]
        pages = slice_of(rows[:1000], 10000)
        for k in range(1, records.SLICES):
            pages += slice_of(rows[999 * k:999 * k + 1000], 10000 - 999 * k, bound=rows[999 * k]["created_at"])
        floor = nth_run(20000)["created_at"]
        got, _ = self.read(*pages, older_than(floor, 0), per_page=100, floor=floor)
        self.assertEqual((len(got["runs"]), got["complete"], len(got["reads"])), (1000 + 999 * 9, False, 100))

    def test_a_run_github_started_no_job_of_says_so_and_no_other_does(self):
        # Decision 0116: `startup_failure` and a first attempt `skipped` read `cancelled`, as a person's cancel does, so
        # the flag is what tells them apart for the automatic pause.
        done = {"name": NAME, "status": "completed"}
        ident = listing("P-17", 3, rows=dict(done, conclusion="cancelled"))["response"]["body"]["workflow_runs"][0]["id"]
        for change, word in (({"conclusion": "startup_failure"}, "startup_failure"),
                             ({"conclusion": "skipped", "run_attempt": 1}, "skipped"),
                             ({"conclusion": "startup_failure", "run_attempt": 2}, "startup_failure"),
                             ({"conclusion": "skipped", "run_attempt": 2}, None),
                             ({"conclusion": "skipped", "run_attempt": None}, None),
                             ({"conclusion": "cancelled", "run_attempt": 1}, None),
                             ({"conclusion": "failure", "run_attempt": 1}, None),
                             ({"conclusion": "timed_out", "run_attempt": 1}, None)):
            got, _ = self.read(listing("P-17", 3, rows=dict(done, **change)), stored(canary(), ident, None)[0])
            self.assertEqual(got["runs"][0].get("never_ran"), word, change)
        running = listing("P-17", 3, rows={"name": NAME, "status": "in_progress", "conclusion": None})
        got, _ = self.read(running)
        self.assertNotIn("never_ran", got["runs"][0])

    def test_a_first_attempt_an_if_skipped_is_no_attempt_and_a_later_one_is_an_attempt(self):
        # Decision 0111. The shim's `if:` runs a first attempt alone and the list shows the latest, so a row `skipped` on
        # a later attempt, or one whose attempt cannot be read, may be a Run that ran and died: it is an attempt, and a
        # person's re-run erases none. Only a first attempt ran no Role.
        done = {"name": NAME, "status": "completed", "conclusion": "skipped"}
        ident = listing("P-17", 3, rows=done)["response"]["body"]["workflow_runs"][0]["id"]
        for attempt, read, counted in ((1, "cancelled", 0), (2, "failure", 1), (3, "failure", 1), (True, "failure", 1),
                                       ("1", "failure", 1), (None, "failure", 1), (0, "failure", 1)):
            row = listing("P-17", 3, rows=dict(done, run_attempt=attempt))
            got, _ = self.read(row, stored(canary(), ident, None)[0])
            one = got["runs"][0]
            self.assertEqual((one["conclusion"], one["outcome"], got["complete"]), (read, None, True), attempt)
            self.assertEqual(len(brakes._attempts(got["runs"], one["intent"])), counted, attempt)
        # An outcome a later attempt's row still lists is read as any failed Run's.
        row = listing("P-17", 3, rows=dict(done, run_attempt=2))
        got, _ = self.read(row, *stored(canary(), ident, outcome_zip(outcome_of("r_01JA6Z", "environment"))))
        self.assertEqual((got["runs"][0]["conclusion"], got["runs"][0]["outcome"]), ("failure", "environment"))
        # A bound counts each, whichever it reads: the Run ceiling, or for a first attempt that ran no Role, the bound
        # apart of the Runs that spent no model (decision 0202).
        got, _ = self.read(listing("P-17", 3, rows=dict(done, run_attempt=1)), stored(canary(), ident, None)[0])
        self.assertEqual(len(brakes._outside(got["runs"])), len(got["runs"]))
        got, _ = self.read(listing("P-17", 3, rows=dict(done, run_attempt=2)), stored(canary(), ident, None)[0])
        self.assertEqual(len(brakes._spent(got["runs"])), len(got["runs"]))

    def test_the_outcome_is_read_for_a_run_that_did_not_succeed_and_for_no_other(self):
        # Decisions 0039 and 0049: a failed Run's outcome is read from its artifact; a Run that succeeded has none
        # read, and one whose outcome cannot be read leaves the list not whole, never read as no attempt.
        done = {"name": NAME, "status": "completed"}
        row = listing("P-17", 3, rows=dict(done, conclusion="success"))
        github_id = row["response"]["body"]["workflow_runs"][0]["id"]
        got, _ = self.read(row)
        self.assertEqual((got["runs"][0]["conclusion"], got["runs"][0]["outcome"], got["complete"]), ("success", None, True))
        for conclusion, read in (("startup_failure", "cancelled"), ("skipped", "cancelled"), ("timed_out", "timed_out"),
                                 ("cancelled", "cancelled")):
            failed = listing("P-17", 3, rows=dict(done, conclusion=conclusion))
            got, _ = self.read(failed, *stored(canary(), github_id, outcome_zip(outcome_of("r_01JA6Z", "item"))))
            self.assertEqual((got["runs"][0]["conclusion"], got["runs"][0]["outcome"], got["complete"]),
                             (read, "item", True), conclusion)
            got, _ = self.read(failed, stored(canary(), github_id, None)[0])
            self.assertEqual((got["runs"][0]["outcome"], got["complete"]), (None, True), conclusion)
            got, _ = self.read(failed, stored(canary(), github_id, outcome_zip(outcome_of("r_01JA6Z", "item")),
                                              expired=True)[0])
            self.assertEqual((got["runs"][0]["outcome"], got["complete"]), (None, True), conclusion)
            got, _ = self.read(failed, *stored(canary(), github_id, outcome_zip(outcome_of("r_01JA6Z", "item")),
                                               expired=None))
            self.assertEqual((got["runs"][0]["outcome"], got["complete"]), (None, False), conclusion)

    def test_a_finished_review_runs_advisory_cost_is_read_once_for_the_day_and_never_guessed(self):  # decision 0224
        # One file for each finished review Run of the pass's day, read once and kept by Run and attempt; one unread now
        # is asked for again, and the list stays whole.
        rows = listing("P-17", 3, rows={"status": "completed", "conclusion": "success"})
        template = rows["response"]["body"]["workflow_runs"][0]
        names = [NAME.replace("r_01JA6Z", "r_%06dZ" % n) for n in range(4)]
        rows["response"]["body"].update(total_count=4, workflow_runs=[
            dict(template, id=700 + n, name=names[n], run_started_at="2026-10-21T0%d:00:00Z" % n,
                 updated_at="2026-10-21T0%d:30:00Z" % n) for n in range(4)])

        def cost(n: int, zipped) -> list:
            found = stored(canary(), 700 + n, zipped, name=artifacts.ADVICE_COST)
            found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=advice-cost")
            return found
        good = {"schema": "advice-cost/1", "run": "r_000000Z", "attempt": 1, "release": "factory/v0.3.1", "asks": 2, "cost_usd": 1.42}
        costs = [cost(0, outcome_zip(good, member=artifacts.ADVICE_COST_MEMBER)), cost(1, None),
                 cost(2, outcome_zip(dict(good, run="r_000002Z", cost_usd=-1), member=artifacts.ADVICE_COST_MEMBER)),
                 cost(3, outcome_zip(dict(good, run="r_000003Z", asks=1, cost_usd=None), member=artifacts.ADVICE_COST_MEMBER))]

        def said(got) -> list:
            return [{k: r[k] for k in records.ADVISED if k in r} for r in got["runs"]]

        def stamped(got) -> int:
            return len([r for r in got["reads"] if r["read"] == "advice_cost"])
        first, _ = self.read(rows, *costs[0], *costs[1], *costs[2], *costs[3], day="2026-10-21")
        self.assertEqual(said(first), [{"advisory_asks": 2, "advisory_cost_usd": 1.42}, {"advisory_cost_usd": None},
                                       {"advisory_cost_usd": None}, {"advisory_asks": 1, "advisory_cost_usd": None}])
        self.assertEqual((stamped(first), first["complete"]), (4, True))
        # Each stamp is the answer's own date and age, as a list's is.
        self.assertEqual({tuple(sorted(r)) for r in first["reads"] if r["read"] == "advice_cost"}, {("age", "date", "read")})
        for run in first["runs"]:
            self.assertEqual(shared_errors(run), [], run)
        # The pass after: a cost read is kept; no file, or one that is no cost, is asked for once more, since GitHub may
        # list an artifact late, and is kept as none after two passes.
        kept = records.advised([{"runs": first["runs"]}])
        self.assertEqual(sorted(key[0] for key in kept), ["r_000000Z", "r_000003Z"])
        second, _ = self.read(rows, *costs[1], *costs[2], day="2026-10-21", advised=kept)
        self.assertEqual((said(second), stamped(second)), (said(first), 2))
        kept = records.advised([{"runs": first["runs"]}, {"runs": second["runs"]}])
        self.assertEqual(sorted(key[0] for key in kept), ["r_000000Z", "r_000001Z", "r_000002Z", "r_000003Z"])
        third, _ = self.read(rows, day="2026-10-21", advised=kept)
        self.assertEqual((said(third), stamped(third)), (said(first), 0))
        # One GitHub does not answer for is left off the record, and asked for again by every pass until it answers.
        down, _ = self.read(rows, *costs[1][:0], *cost(2, outcome_zip(good, member=artifacts.ADVICE_COST_MEMBER))[:2],
                            day="2026-10-21", advised={k: v for k, v in kept.items() if k[0] != "r_000002Z"})
        self.assertEqual(said(down)[2], {})
        # One that left none and then has one is read as it is, and its cost kept.
        late = cost(1, outcome_zip(dict(good, run="r_000001Z", asks=1, cost_usd=0.4), member=artifacts.ADVICE_COST_MEMBER))
        found, _ = self.read(rows, *late, *costs[2], day="2026-10-21", advised=records.advised([{"runs": first["runs"]}]))
        self.assertEqual(said(found)[2], {"advisory_cost_usd": None})
        self.assertEqual(said(found)[1], {"advisory_asks": 1, "advisory_cost_usd": 0.4})
        # A Run that never ran asked no reader: nothing is read for it, and it counts nothing.
        never = copy.deepcopy(rows)
        never["response"]["body"].update(total_count=1, workflow_runs=[dict(template, id=700, name=names[0],
                                                                           run_started_at="2026-10-21T00:00:00Z",
                                                                           conclusion="startup_failure")])
        got, _ = self.read(never, stored(canary(), 700, None)[0], day="2026-10-21")      # its outcome is asked for, as ever
        self.assertEqual((said(got), stamped(got), "never_ran" in got["runs"][0]), ([{"advisory_asks": 0}], 0, True))
        # A second attempt that never ran says nothing of the first, which may have asked: its own cost is read, and
        # its record names its attempt, so that the first counts the worst case (the Solution Architect, 2026-11-27).
        never["response"]["body"]["workflow_runs"][0]["run_attempt"] = 2
        second_ = cost(0, outcome_zip(dict(good, attempt=2), member=artifacts.ADVICE_COST_MEMBER))
        again, _ = self.read(never, stored(canary(), 700, None)[0], *second_, day="2026-10-21")
        self.assertEqual((said(again), "never_ran" in again["runs"][0]), ([{"advisory_asks": 2, "advisory_cost_usd": 1.42}], True))
        self.assertEqual(again["runs"][0][records.ATTEMPT], 2)
        # The first attempt's file, which a re-run may list, is no cost of the second's.
        got, _ = self.read(never, stored(canary(), 700, None)[0], *costs[0], day="2026-10-21")
        self.assertEqual((said(got), got["runs"][0][records.ATTEMPT]), ([{"advisory_cost_usd": None}], 2))
        # An attempt that is no integer from 1 to 100 is not known: nothing is read, and the record names it null.
        for attempt in (True, 0, 101, "2"):
            never["response"]["body"]["workflow_runs"][0]["run_attempt"] = attempt
            got, _ = self.read(never, stored(canary(), 700, None)[0], *costs[0], day="2026-10-21")     # there, not asked for
            self.assertEqual((said(got), got["runs"][0][records.ATTEMPT], stamped(got)), ([{}], None, 0), attempt)
            self.assertEqual(shared_errors(got["runs"][0]), [], attempt)
        # The last attempt a Run may have is read as any other.
        never["response"]["body"]["workflow_runs"][0]["run_attempt"] = 100
        last = cost(0, outcome_zip(dict(good, attempt=100), member=artifacts.ADVICE_COST_MEMBER))
        got, _ = self.read(never, stored(canary(), 700, None)[0], *last, day="2026-10-21")
        self.assertEqual((said(got), got["runs"][0][records.ATTEMPT]), ([{"advisory_asks": 2, "advisory_cost_usd": 1.42}], 100))
        # A first attempt's record names none, and a re-run's in flight names its own, as does one queued, and one read
        # with no day.
        self.assertNotIn(records.ATTEMPT, first["runs"][0])
        flying_ = copy.deepcopy(rows)
        flying_["response"]["body"].update(total_count=1, workflow_runs=[dict(template, id=700, name=names[0], run_attempt=3,
                                                                              run_started_at="2026-10-19T00:00:00Z",
                                                                              status="in_progress", conclusion=None)])
        got, _ = self.read(flying_, day="2026-10-21")
        self.assertEqual((got["runs"][0][records.ATTEMPT], stamped(got)), (3, 0))
        self.assertEqual(self.read(flying_)[0]["runs"][0][records.ATTEMPT], 3)
        flying_["response"]["body"]["workflow_runs"][0].update(status="queued")
        self.assertEqual(self.read(flying_, day="2026-10-21")[0]["runs"][0][records.ATTEMPT], 3)
        # A finished Run counts on every day it touched: one across midnight is read on the day it ended, and on the day
        # it started; one that ended the day before is not (the Solution Architect, 2026-11-27).
        across = copy.deepcopy(rows)
        across["response"]["body"].update(total_count=1, workflow_runs=[dict(template, id=700, name=names[0],
                                                                             run_started_at="2026-10-20T23:00:00Z",
                                                                             updated_at="2026-10-21T00:30:00Z")])
        for day, asked in (("2026-10-21", 1), ("2026-10-20", 1), ("2026-10-22", 0), ("2026-10-19", 0)):
            got, _ = self.read(across, *(costs[0] if asked else []), day=day)
            self.assertEqual(stamped(got), asked, day)
        # And on each day between: one that ran from the day before to the day after is read today.
        across["response"]["body"]["workflow_runs"][0]["updated_at"] = "2026-10-22T00:30:00Z"
        got, _ = self.read(across, *costs[0], day="2026-10-21")
        self.assertEqual(stamped(got), 1)
        # One whose end GitHub gives none of may have ended on any day since it started, as the ceiling counts it.
        across["response"]["body"]["workflow_runs"][0]["updated_at"] = "2026-10-20T22:00:00Z"
        for day, asked in (("2026-10-25", 1), ("2026-10-19", 0)):
            got, _ = self.read(across, *(costs[0] if asked else []), day=day)
            self.assertEqual(("ended_at" in got["runs"][0], stamped(got)), (False, asked), day)
        # With no day, as from a caller that sums nothing, and on another day, nothing is read.
        for day in (None, "2026-10-22", "2026-10-20"):
            none, _ = self.read(rows, *costs[0], *costs[3], day=day)       # there to be read, and not asked for
            self.assertEqual((said(none), stamped(none)), ([{}, {}, {}, {}], 0), day)
        # Only a finished Run is asked, and only a review: one still running has no cost to read, and counts the worst case.
        for change in ({"status": "in_progress", "conclusion": None}, {"name": NAME.replace("review-change", "fix-findings")}):
            other = copy.deepcopy(rows)
            other["response"]["body"].update(total_count=1, workflow_runs=[dict(template, id=700, **dict(
                {"name": names[0], "run_started_at": "2026-10-21T00:00:00Z"}, **change))])
            got, _ = self.read(other, *costs[0], day="2026-10-21")
            self.assertEqual((said(got), stamped(got)), ([{}], 0), change)
        # Another Intent's re-run names no attempt: the attempt is a review's, for the ceiling alone.
        other["response"]["body"]["workflow_runs"][0]["run_attempt"] = 2
        self.assertNotIn(records.ATTEMPT, self.read(other, day="2026-10-21")[0]["runs"][0])
        # A cost GitHub does not answer for ends nothing: the record holds none, and the list is as whole as it was.
        unanswered = cost(0, outcome_zip(good, member=artifacts.ADVICE_COST_MEMBER))[:2]
        one = copy.deepcopy(rows)
        one["response"]["body"].update(total_count=1, workflow_runs=one["response"]["body"]["workflow_runs"][:1])
        got, _ = self.read(one, *unanswered, day="2026-10-21")
        self.assertEqual((said(got), got["complete"]), ([{}], True))
        # And the last asked for in that read, so that no pass waits out fifty timeouts.
        stopped, _ = self.read(rows, *unanswered, *costs[1], *costs[3], day="2026-10-21")
        self.assertEqual((said(stopped), stamped(stopped), stopped["complete"]), ([{}, {}, {}, {}], 1, True))
        # What was kept of the Runs after it is still theirs: the asking ends, the list does not.
        after = {("r_000001Z", "2026-10-21T01:00:00Z", 1): {"advisory_cost_usd": None},
                 ("r_000003Z", "2026-10-21T03:00:00Z", 1): {"advisory_asks": 1, "advisory_cost_usd": 0.4}}
        stopped, _ = self.read(rows, *unanswered, day="2026-10-21", advised=after)
        self.assertEqual(said(stopped), [{}, {"advisory_cost_usd": None}, {}, {"advisory_asks": 1, "advisory_cost_usd": 0.4}])
        # A key the record lists twice, or a record that lists no runs, keeps nothing.
        twice = {"runs": first["runs"][:1] * 2}
        self.assertEqual((records.advised([twice]), records.advised([{"runs": None}]), records.advised([]), records.advised(None)),
                         ({}, {}, {}, {}))
        # The last two records are read: the later's word wins, the earlier's stands alone, a third says nothing.
        bare = [{k: v for k, v in r.items() if k not in records.ADVISED} for r in first["runs"]]
        both = records.advised([{"runs": first["runs"]}, {"runs": first["runs"][:1]}])
        self.assertEqual(sorted(key[0] for key in both), ["r_000000Z", "r_000003Z"])
        self.assertEqual(sorted(key[0] for key in records.advised([{"runs": first["runs"]}, {"runs": bare[:1]}])), ["r_000003Z"])
        self.assertEqual(sorted(key[0] for key in records.advised([{"runs": bare}, {"runs": first["runs"]}])), ["r_000000Z", "r_000003Z"])
        self.assertEqual(records.advised([{"runs": first["runs"]}, {"runs": bare}]), {})
        self.assertEqual(records.advised([{"runs": first["runs"]}, {"runs": []}, {"runs": []}]), {})
        # Two misses in a row are of the same attempt: one Run's miss and then another's keep neither, nor do two
        # attempts' of one Run.
        miss = [{"run": run_, "started_at": "2026-10-20T12:00:00Z", "advisory_cost_usd": None} for run_ in ("r_00000AZ", "r_00000BZ")]
        self.assertEqual(records.advised([{"runs": miss[:1]}, {"runs": miss[1:]}]), {})
        self.assertEqual(records.advised([{"runs": miss[:1]}, {"runs": [dict(miss[0], advisory_attempt=2)]}]), {})
        self.assertEqual(list(records.advised([{"runs": miss[1:]}, {"runs": miss[1:]}])), [("r_00000BZ", "2026-10-20T12:00:00Z", 1)])
        # A key holds the attempt the row names, a first where it names none, and a row whose attempt cannot be read
        # keeps nothing.
        rerun = [dict(first["runs"][0], advisory_attempt=4)]
        self.assertEqual(list(records.advised([{"runs": rerun}])), [("r_000000Z", "2026-10-21T00:00:00Z", 4)])
        for attempt in (None, 1.0, True, 101, 0):
            self.assertEqual(records.advised([{"runs": [dict(rerun[0], advisory_attempt=attempt)]}]), {}, attempt)
        changed = [dict(first["runs"][0], advisory_cost_usd=9)]
        self.assertEqual(records.advised([{"runs": first["runs"]}, {"runs": changed}])[("r_000000Z", "2026-10-21T00:00:00Z", 1)],
                         {"advisory_asks": 2, "advisory_cost_usd": 9})
        # A cost kept of one Run is never another's that started when it did: the listed Run's own file is read.
        other_run = {("r_00000XZ", "2026-10-21T00:00:00Z", 1): {"advisory_asks": 1, "advisory_cost_usd": 0.01}}
        got, _ = self.read(one, *costs[0], day="2026-10-21", advised=other_run)
        self.assertEqual((said(got), stamped(got)), ([{"advisory_asks": 2, "advisory_cost_usd": 1.42}], 1))
        # A file that is another Run's is none of this one's, though it is a cost.
        got, _ = self.read(one, *cost(0, outcome_zip(dict(good, run="r_000009Z"), member=artifacts.ADVICE_COST_MEMBER)), day="2026-10-21")
        self.assertEqual(said(got), [{"advisory_cost_usd": None}])
        # A key a later record lists twice keeps nothing, though an earlier record kept it.
        self.assertEqual(records.advised([{"runs": first["runs"][:1]}, {"runs": first["runs"][:1] * 2}]), {})
        # One read asks for the costs of so many Runs and no more: the rest are left off, and asked for the pass after.
        with mock.patch.object(records, "COSTS", 2):
            capped, _ = self.read(rows, *costs[0], *costs[1], *costs[2], *costs[3], day="2026-10-21")
        self.assertEqual((said(capped), stamped(capped), capped["complete"]),
                         ([{"advisory_asks": 2, "advisory_cost_usd": 1.42}, {"advisory_cost_usd": None}, {}, {}], 2, True))
        self.assertEqual(records.COSTS, 50)
        # A Run kept and listed after the cap is reached still has what was kept: the cap ends the asking, not the list.
        behind = {("r_000003Z", "2026-10-21T03:00:00Z", 1): {"advisory_asks": 1, "advisory_cost_usd": 0.4}}
        with mock.patch.object(records, "COSTS", 1):
            got, _ = self.read(rows, *costs[0], day="2026-10-21", advised=behind)
        self.assertEqual((said(got), stamped(got)),
                         ([{"advisory_asks": 2, "advisory_cost_usd": 1.42}, {}, {}, {"advisory_asks": 1, "advisory_cost_usd": 0.4}], 1))
        # A Run listed twice by one key takes nothing kept: each row is asked for, none counted twice.
        doubled = copy.deepcopy(rows)
        row = doubled["response"]["body"]["workflow_runs"][0]
        doubled["response"]["body"].update(total_count=2, workflow_runs=[row, dict(row, id=701)])
        kept_ = {("r_000000Z", "2026-10-21T00:00:00Z", 1): {"advisory_asks": 2, "advisory_cost_usd": 1.42}}
        got, _ = self.read(doubled, *costs[0], *cost(1, None), day="2026-10-21", advised=kept_)
        self.assertEqual(stamped(got), 2)
        with mock.patch.object(records, "COSTS", 1):
            later, _ = self.read(rows, *costs[1], day="2026-10-21", advised=records.advised([{"runs": capped["runs"]}]))
        self.assertEqual(stamped(later), 1)        # what is kept is not counted against the cap
        # A cost kept is its attempt's alone: the Run's next attempt is asked for its own.
        one["response"]["body"]["workflow_runs"][0]["run_started_at"] = "2026-10-21T01:00:00Z"
        got, _ = self.read(one, *cost(0, outcome_zip(dict(good, cost_usd=4), member=artifacts.ADVICE_COST_MEMBER)),
                           day="2026-10-21", advised=kept_)
        self.assertEqual((said(got), stamped(got)), ([{"advisory_asks": 2, "advisory_cost_usd": 4}], 1))
        # And so is one GitHub numbers another attempt, though it started when the kept one did.
        one["response"]["body"]["workflow_runs"][0].update(run_started_at="2026-10-21T00:00:00Z", run_attempt=2)
        got, _ = self.read(one, *cost(0, outcome_zip(dict(good, attempt=2, cost_usd=5), member=artifacts.ADVICE_COST_MEMBER)),
                           day="2026-10-21", advised=kept_)
        self.assertEqual((said(got), stamped(got)), ([{"advisory_asks": 2, "advisory_cost_usd": 5}], 1))

    def test_an_outcome_is_read_once_and_kept_by_its_run_and_attempt(self):
        # #285's ruling: an outcome is written once by its attempt's final step, so one a pass record read is kept by
        # its Run id and when its attempt started, and not read again; one that is not there is kept as none once two
        # passes in a row read none, each reading its list whole. N failed Runs cost N reads, then only those with
        # none, then none (L-52).
        done = {"status": "completed", "conclusion": "failure"}
        rows = listing("P-17", 3, rows=done)
        template = rows["response"]["body"]["workflow_runs"][0]
        names = [NAME.replace("r_01JA6Z", "r_%06dZ" % n) for n in range(3)]
        rows["response"]["body"].update(total_count=3, workflow_runs=[
            dict(template, id=700 + n, name=names[n], run_started_at="2026-10-21T0%d:00:00Z" % n) for n in range(3)])
        faulted = [outcome_zip(outcome_of("r_%06dZ" % n, "item")) for n in range(2)]

        def outcomes(n):
            return stored(canary(), 700 + n, faulted[n]) if n < 2 else [stored(canary(), 702, None)[0]]

        def stamped(got):
            return len([r for r in got["reads"] if r["read"] == "outcome"])

        def record(got):
            # What the pass record keeps of a read: its runs, and a count of active Runs only when it was whole.
            return {"runs": got["runs"], "context": {"active_runs": 0 if got["complete"] else None}}
        first, _ = self.read(rows, *outcomes(0), *outcomes(1), *outcomes(2))
        self.assertEqual(([r["outcome"] for r in first["runs"]], stamped(first)), (["item", "item", None], 3))
        # The pass after: the two faults kept, the one with none read again.
        second, _ = self.read(rows, *outcomes(2), kept=records.known([record(first)]))
        self.assertEqual(([r["outcome"] for r in second["runs"]], stamped(second), second["complete"]),
                         (["item", "item", None], 1, True))
        # And the pass after that, two in a row having read none: nothing read.
        both = [record(first), record(second)]
        third, _ = self.read(rows, kept=records.known(both))
        self.assertEqual(([r["outcome"] for r in third["runs"]], stamped(third)), (["item", "item", None], 0))
        self.assertEqual(records.known([{"runs": []}] + both), records.known(both))
        # A re-run is another attempt, started at another time: read afresh.
        rerun = copy.deepcopy(rows)
        rerun["response"]["body"]["workflow_runs"][0]["run_started_at"] = "2026-10-21T09:00:00Z"
        fresh, _ = self.read(rerun, *outcomes(0), kept=records.known(both))
        self.assertEqual(stamped(fresh), 1)
        # A row that names no start of its attempt, or a key listed twice, is read afresh whatever is kept, and so is
        # one listed twice once as a fault and once as a Run still running.
        untimed = copy.deepcopy(rows)
        untimed["response"]["body"]["workflow_runs"][0]["run_started_at"] = None
        untimed["response"]["body"]["workflow_runs"][0]["created_at"] = "2026-10-21T00:00:00Z"
        got, _ = self.read(untimed, *outcomes(0), kept=records.known(both))
        self.assertEqual(stamped(got), 1)
        twice = copy.deepcopy(rows)
        twice["response"]["body"]["workflow_runs"][1] = dict(twice["response"]["body"]["workflow_runs"][0], id=799)
        got, _ = self.read(twice, *outcomes(0), *stored(canary(), 799, faulted[0]), kept=records.known(both))
        self.assertEqual(stamped(got), 2)
        running = copy.deepcopy(twice)
        running["response"]["body"]["workflow_runs"][1].update(status="in_progress", conclusion=None)
        got, _ = self.read(running, *outcomes(0), kept=records.known(both))
        self.assertEqual(stamped(got), 1)
        # An outcome list that cannot be read is stamped all the same, and leaves the list not whole: none read short
        # is never kept, however many passes read it so.
        short = copy.deepcopy(outcomes(2))
        short[0]["response"]["body"]["total_count"] = 2
        lost, _ = self.read(rows, *short, kept=records.known(both[:1]))
        self.assertEqual((lost["runs"][2]["outcome"], lost["complete"], stamped(lost)), (None, False, 1))
        again, _ = self.read(rows, *short, kept=records.known([record(lost)]))
        self.assertNotIn(("r_000002Z", "2026-10-21T02:00:00Z"), records.known([record(lost), record(again)]))
        self.assertNotIn(("r_000002Z", "2026-10-21T02:00:00Z"), records.known([record(lost), record(second)]))
        self.assertEqual(records.known([record(second), record(lost)]), records.known([record(lost)]))
        # A fault is kept from one record; none from one record alone, or after a fault, is not.
        self.assertIn(("r_000000Z", "2026-10-21T00:00:00Z"), records.known([record(lost)]))
        # Every fault outcome/1 names is kept, a person's among them (issue 838), and no other.
        faults = json.loads((ROOT / "schemas" / "outcome.schema.json").read_text())["properties"]["outcome"]["enum"]
        self.assertEqual(records.CONCLUDED, set(faults) - {None})
        run_record = json.loads((ROOT / "schemas" / "run-record.schema.json").read_text())
        self.assertEqual(run_record["properties"]["outcome"]["enum"], faults)
        for fault in sorted(set(faults) - {None}):
            told = dict(record(first), runs=[dict(first["runs"][0], outcome=fault)])
            self.assertEqual(records.known([told]), {("r_000000Z", "2026-10-21T00:00:00Z"): fault}, fault)
        faulted_then_none = dict(record(second), runs=[dict(second["runs"][2], outcome="item")])
        self.assertEqual(records.known([faulted_then_none, record(second)]), {
            ("r_000000Z", "2026-10-21T00:00:00Z"): "item", ("r_000001Z", "2026-10-21T01:00:00Z"): "item"})
        # Kept by neither: a key a record holds twice; a Run that succeeded or is not done; a fault no outcome names,
        # or one that is not a name; one that names no Run or no start; and a record that is no pass record's runs.
        doubled = record(first)
        doubled["runs"] = first["runs"] + [dict(first["runs"][0], status="in_progress", conclusion=None, outcome=None)]
        self.assertNotIn(("r_000000Z", "2026-10-21T00:00:00Z"), records.known([doubled]))
        for change in ({"conclusion": "success"}, {"status": "in_progress"}, {"outcome": "late"}, {"outcome": []},
                       {"run": None}, {"started_at": None}):
            self.assertEqual(records.known([dict(record(first), runs=[dict(first["runs"][0], **change)])]), {}, change)
        self.assertEqual((records.known(None), records.known(record(first)), records.known([{"runs": None}]),
                          records.known([{"runs": ["x"]}])), ({}, {}, {}, {}))

    def test_at_most_a_hundred_failed_runs_outcomes_are_read_newest_first(self):  # issue 1492
        # A pass with no record before it reads no failed Run's outcome past OUTCOMES, the newest first: one older is
        # not read, marked or whole. A none read whole, or kept, is marked, and kept from two records that mark it.
        done = {"status": "completed", "conclusion": "failure"}
        rows = listing("P-17", 3, rows=done)
        template = rows["response"]["body"]["workflow_runs"][0]
        rows["response"]["body"].update(total_count=3, workflow_runs=[
            dict(template, id=700 + n, name=NAME.replace("r_01JA6Z", "r_%06dZ" % n),
                 run_started_at="2026-10-21T0%d:00:00Z" % n) for n in range(3)])
        keys = [("r_%06dZ" % n, "2026-10-21T0%d:00:00Z" % n) for n in range(3)]

        def none(*ns):
            return [stored(canary(), 700 + n, None)[0] for n in ns]

        def said(got):
            return [(r["outcome"], r.get(records.READ)) for r in got["runs"]], got["complete"]

        def record(got):
            return {"runs": got["runs"], "context": {"active_runs": 0 if got["complete"] else None}}
        self.assertEqual(records.OUTCOMES, 100)
        every, _ = self.read(rows, *none(0, 1, 2), most=3)
        self.assertEqual(said(every), ([(None, True)] * 3, True))
        # The Harness asks with no bound and reads every one, since its Runs keep nothing to work a cap off. A default is
        # fixed when the function is defined, out of the patch's reach, so the assertion holds it (issue 1579).
        code = records.runs.__code__
        self.assertEqual((code.co_varnames[code.co_argcount - 1], records.runs.__defaults__[-1]), ("most", None))
        with mock.patch.object(records, "OUTCOMES", 2):
            unbounded, _ = self.read(rows, *none(0, 1, 2))
        self.assertEqual(said(unbounded), ([(None, True)] * 3, True))
        capped, _ = self.read(rows, *none(1, 2), most=2)
        # What was kept is not asked and does not count, and a none kept is marked.
        kept, _ = self.read(rows, *none(0, 1), kept={keys[2]: None}, most=2)
        # Three passes work the list off: the newest twice, until two records mark them, then the oldest.
        again, _ = self.read(rows, *none(1, 2), kept=records.known([record(capped)]), most=2)
        third, _ = self.read(rows, *none(0), kept=records.known([record(capped), record(again)]), most=2)
        # Two that start at once: the higher GitHub id is read, however they are listed.
        tied = copy.deepcopy(rows)
        tied["response"]["body"]["workflow_runs"][1]["run_started_at"] = "2026-10-21T02:00:00Z"
        first, _ = self.read(tied, *none(2), most=1)
        self.assertEqual(said(first), ([(None, None), (None, None), (None, True)], False))
        tied["response"]["body"]["workflow_runs"][1:] = tied["response"]["body"]["workflow_runs"][:0:-1]
        first, _ = self.read(tied, *none(2), most=1)
        self.assertEqual(said(first), ([(None, None), (None, True), (None, None)], False))
        # A Run that can never be kept, its start unnamed, is asked after one that can, however new.
        untimed = copy.deepcopy(rows)
        untimed["response"]["body"]["workflow_runs"][2].update(run_started_at=None, created_at="2026-10-21T09:00:00Z")
        later, _ = self.read(untimed, *none(1), most=1)
        self.assertEqual(said(later), ([(None, None), (None, True), (None, None)], False))
        # A none whose list of artifacts was read short is not marked.
        short = none(2)
        short[0]["response"]["body"]["total_count"] = 2
        lost, _ = self.read(rows, *none(1), *short, most=2)
        self.assertEqual(said(lost), ([(None, None), (None, True), (None, None)], False))
        self.assertEqual(said(capped), ([(None, None), (None, True), (None, True)], False))
        self.assertEqual(len([r for r in capped["reads"] if r["read"] == "outcome"]), 2)
        self.assertEqual(said(kept), ([(None, True)] * 3, True))
        self.assertEqual((said(again)[1], said(third)), (False, ([(None, True)] * 3, True)))
        # Two records not whole keep a none both mark, and no other; a record before the mark is read as before.
        self.assertEqual(records.known([record(capped), record(capped)]), {keys[1]: None, keys[2]: None})
        unmarked = dict(record(capped), runs=[dict(r) for r in capped["runs"]])
        del unmarked["runs"][2][records.READ]
        self.assertEqual(records.known([record(capped), unmarked]), {keys[1]: None})
        self.assertEqual(records.known([unmarked, record(capped)]), {keys[1]: None})
        self.assertEqual(records.known([dict(unmarked, context={"active_runs": 0})] * 2),
                         {key: None for key in keys})
        # A run record says outcome_read true or nothing.
        self.assertEqual(shared_errors(capped["runs"][2]), [])
        self.assertNotEqual(shared_errors(dict(capped["runs"][2], outcome_read=False)), [])

    def test_a_pass_after_a_failed_list_read_reads_no_fault_again(self):  # issue 1628
        # A failed list read leaves a record with no runs; the pass after takes the faults from the record before it.
        done = {"status": "completed", "conclusion": "failure"}
        rows = listing("P-17", 3, rows=done)
        template = rows["response"]["body"]["workflow_runs"][0]
        rows["response"]["body"].update(total_count=3, workflow_runs=[
            dict(template, id=700 + n, name=NAME.replace("r_01JA6Z", "r_%06dZ" % n),
                 run_started_at="2026-10-21T0%d:00:00Z" % n) for n in range(3)])
        keys = [("r_%06dZ" % n, "2026-10-21T0%d:00:00Z" % n) for n in range(3)]
        faults = [answer for n in range(3) for answer in stored(canary(), 700 + n, outcome_zip(
            dict(outcome_of(keys[n][0], "environment", "run_failed"), engine_started=True)))]
        first, _ = self.read(rows, *faults)
        before = {"runs": first["runs"], "context": {"active_runs": 0}}
        failed = {"runs": [], "context": {"active_runs": None}}
        earlier = [before, failed]
        got, _ = self.read(rows, kept=records.known(earlier), engines=records.engines(earlier), most=1)
        self.assertEqual(([(r["outcome"], r.get("engine_started")) for r in got["runs"]], got["complete"],
                          [r for r in got["reads"] if r["read"] == "outcome"]),
                         ([("environment", True)] * 3, True, []))
        # The later record's word stands for a Run it lists, and a none or a key listed twice is never taken from before.
        none = {name: v for name, v in first["runs"][0].items() if name != "engine_started"}
        none["outcome"] = None
        self.assertNotIn(keys[0], records.known([before, {"runs": [none], "context": {"active_runs": 0}}]))
        self.assertNotIn(keys[0], records.engines([before, {"runs": [none]}]))
        self.assertNotIn(keys[0], records.known([{"runs": [none], "context": {"active_runs": 0}}, failed]))
        self.assertNotIn(keys[0], records.known([dict(before, runs=[first["runs"][0]] * 2), failed]))
        listing_one = {"runs": [first["runs"][1]], "context": {"active_runs": 0}}
        self.assertEqual(records.known([before, listing_one]), {key: "environment" for key in keys})
        for later in ([first["runs"][0]] * 2, [dict(first["runs"][0], status="in_progress", conclusion=None)]):
            self.assertNotIn(keys[0], records.known([before, {"runs": later, "context": {"active_runs": 0}}]))
        # A last record that cannot be read lets nothing through from before.
        self.assertEqual((records.known([before, {"runs": None}]), records.engines([before, {"runs": None}])), ({}, {}))
        # The Engine's word and GitHub's reset come from the record before last, never an older one.
        reset = dict(first["runs"][0], github_reset=1800000000)
        self.assertEqual(records.engines([{"runs": [dict(reset, engine_started=False)]}, {"runs": [reset]}, failed])[keys[0]],
                         {"engine_started": True, "github_reset": 1800000000})

    def test_whether_the_engine_started_is_read_with_the_outcome_and_kept_by_its_run_and_attempt(self):  # issue 757
        # A failed Run's outcome says whether its Engine step started; the run record carries it as the outcome said it,
        # and leaves it out where the outcome said nothing.
        done = {"name": NAME, "status": "completed", "conclusion": "failure"}
        rows = listing("P-17", 3, rows=done)
        github_id = rows["response"]["body"]["workflow_runs"][0]["id"]
        key = ("r_01JA6Z", rows["response"]["body"]["workflow_runs"][0]["run_started_at"])
        for said in (False, True):
            zipped = outcome_zip(dict(outcome_of("r_01JA6Z", "environment", "run_failed"), engine_started=said))
            got, _ = self.read(rows, *stored(canary(), github_id, zipped))
            self.assertEqual((got["runs"][0]["outcome"], got["runs"][0]["engine_started"], got["complete"]),
                             ("environment", said, True), said)
            self.assertEqual(records.engines([{"runs": got["runs"]}]), {key: {"engine_started": said}})
        got, _ = self.read(rows, *stored(canary(), github_id, outcome_zip(outcome_of("r_01JA6Z", "environment"))))
        self.assertNotIn("engine_started", got["runs"][0])
        self.assertEqual(records.engines([{"runs": got["runs"]}]), {})
        # An outcome kept from the records before is not read again, and what they said of the Engine is kept with it.
        kept = {key: "environment"}
        for engines, want in (({key: {"engine_started": False}}, False), ({key: {"engine_started": True}}, True)):
            got, _ = self.read(rows, kept=kept, engines=engines)
            self.assertEqual((got["runs"][0]["outcome"], got["runs"][0]["engine_started"]), ("environment", want))
        got, _ = self.read(rows, kept=kept, engines={})
        self.assertNotIn("engine_started", got["runs"][0])
        # What was said of another Run, or of another attempt of this one, says nothing of this one.
        for other in (("r_01JA70", key[1]), (key[0], "2026-10-11T12:06:00Z")):
            got, _ = self.read(rows, kept=kept, engines={other: {"engine_started": False}})
            self.assertNotIn("engine_started", got["runs"][0], other)
        got, _ = self.read(rows, kept=kept)
        self.assertNotIn("engine_started", got["runs"][0])
        # A Run that succeeded, or is not done, has no outcome read, and nothing of the Engine.
        for change in ({"name": NAME, "status": "completed", "conclusion": "success"},
                       {"name": NAME, "status": "in_progress", "conclusion": None}):
            got, _ = self.read(listing("P-17", 3, rows=change), engines={key: {"engine_started": False}})
            self.assertNotIn("engine_started", got["runs"][0], change)
        # What the last record before said, and the earlier's only for a Run the last does not list (issue 1628): a true
        # or a false alone, and nothing for a Run it lists twice.
        run = {"run": key[0], "started_at": key[1], "status": "completed", "conclusion": "failure",
               "outcome": "environment"}
        other = dict(run, run="r_01JA70")
        later = {"runs": [dict(run, engine_started=True)]}
        self.assertEqual(records.engines([{"runs": [dict(run, engine_started=False)]}, later]), {key: {"engine_started": True}})
        self.assertEqual(records.engines([{"runs": [dict(run, engine_started=False)]}, {"runs": [other]}]),
                         {key: {"engine_started": False}})
        self.assertEqual(records.engines([later, {"runs": [run]}]), {})
        for said in (None, "false", 0, 1):
            self.assertEqual(records.engines([{"runs": [dict(run, engine_started=said)]}]), {}, said)
        self.assertEqual(records.engines([{"runs": [dict(run, engine_started=False)] * 2}]), {})
        for change in ({"run": None}, {"started_at": None}):
            self.assertEqual(records.engines([{"runs": [dict(run, engine_started=False, **change)]}]), {}, change)
        self.assertEqual((records.engines(None), records.engines({"runs": [run]}), records.engines([{"runs": None}]),
                          records.engines([{"runs": ["x"]}]), records.engines([])), ({}, {}, {}, {}, {}))

    def test_githubs_reset_is_read_with_the_outcome_and_kept_and_a_completed_run_says_when_it_ended(self):  # issue 838
        done = {"name": NAME, "status": "completed", "conclusion": "failure", "updated_at": "2026-10-18T01:39:00Z"}
        rows = listing("P-17", 3, rows=done)
        github_id = rows["response"]["body"]["workflow_runs"][0]["id"]
        key = ("r_01JA6Z", rows["response"]["body"]["workflow_runs"][0]["run_started_at"])
        zipped = outcome_zip(dict(outcome_of("r_01JA6Z", "github_capacity", "push_rate_limited"), github_reset=1760187600))
        got, _ = self.read(rows, *stored(canary(), github_id, zipped))
        r = got["runs"][0]
        self.assertEqual((r["outcome"], r["github_reset"], r["ended_at"], got["complete"]),
                         ("github_capacity", 1760187600, "2026-10-18T01:39:00Z", True))
        self.assertEqual(records.engines([{"runs": got["runs"]}]), {key: {"github_reset": 1760187600}})
        self.assertEqual(records.known([{"runs": got["runs"], "context": {"active_runs": 0}}]), {key: "github_capacity"})
        got, _ = self.read(rows, kept={key: "github_capacity"}, engines={key: {"github_reset": 1760187600}})
        self.assertEqual((got["runs"][0]["outcome"], got["runs"][0]["github_reset"]), ("github_capacity", 1760187600))
        for said in ("1760187600", True, 1.5, None):
            self.assertEqual(records.engines([{"runs": [dict(got["runs"][0], github_reset=said)]}]), {}, said)
        # A reset in words is no outcome/1; a Run in progress, or a time GitHub gives that cannot be read, ends nowhere.
        zipped = outcome_zip(dict(outcome_of("r_01JA6Z", "github_capacity"), github_reset="1760187600"))
        self.assertEqual(self.read(rows, *stored(canary(), github_id, zipped))[0]["complete"], False)
        for change in ({"status": "in_progress", "conclusion": None}, {"updated_at": "2026-10-18T01:39"},
                       {"updated_at": "2026-02-30T12:09:00Z"}, {"updated_at": "2026-10-18T01:29:06Z"}):
            got, _ = self.read(listing("P-17", 3, rows=dict(done, **change)), kept={key: "github_capacity"})
            self.assertNotIn("ended_at", got["runs"][0], change)
        # A Run that succeeded ends too, and one that ended in the second it started.
        for change in ({"conclusion": "success"}, {"updated_at": key[1]}):
            got, _ = self.read(listing("P-17", 3, rows=dict(done, **change)), kept={key: "github_capacity"})
            self.assertEqual(got["runs"][0]["ended_at"], change.get("updated_at", done["updated_at"]), change)
        # Both said together are read and kept together; a reset beside any other fault is not kept.
        both = dict(outcome_of("r_01JA6Z", "github_capacity"), engine_started=False, github_reset=1760187600)
        got, _ = self.read(rows, *stored(canary(), github_id, outcome_zip(both)))
        said = {"engine_started": False, "github_reset": 1760187600}
        self.assertEqual({k: got["runs"][0][k] for k in said}, said)
        self.assertEqual(records.engines([{"runs": got["runs"]}]), {key: said})
        again, _ = self.read(rows, kept={key: "github_capacity"}, engines=records.engines([{"runs": got["runs"]}]))
        self.assertEqual({k: again["runs"][0][k] for k in said}, said)
        other = dict(outcome_of("r_01JA6Z", "environment"), github_reset=1760187600)
        got, _ = self.read(rows, *stored(canary(), github_id, outcome_zip(other)))
        self.assertEqual((got["runs"][0]["outcome"], "github_reset" in got["runs"][0]), ("environment", False))

    def began(self, status, *jobs, **kw):
        """`(the one record, whether the list was whole)` of a Run GitHub lists with `status`, its jobs read as given."""
        row = listing("P-17", 3, rows=dict({"name": NAME, "status": status, "run_attempt": 1,
                                             "conclusion": "success" if status == "completed" else None},
                                            **kw.get("rows", {})))
        got, _ = self.read(row, *jobs, began=kw.get("began", {}))
        return got["runs"][0], got["complete"]

    def test_a_run_began_when_a_job_of_it_did(self):
        # trials/P-64.json: a job that waited 53 s in its lane gave its creation as its `started_at` while `pending`,
        # and 19:44:48Z once in progress and completed. trials/P-44.json: one cancelled while it waited ends completed
        # with no runner. So only a job in progress, or completed with a runner, says when its Run began (0193).
        gid = exchanges("P-17")[3]["response"]["body"]["workflow_runs"][0]["id"]
        waiting, running, ran = (exchanges("P-64")[at]["response"]["body"]["jobs"][0] for at in (9, 18, 33))
        gone = exchanges("P-44")[23]["response"]["body"]["jobs"][0]
        self.assertEqual([(j["status"], j["started_at"] == j["created_at"], bool(j["runner_name"]))
                          for j in (waiting, running, ran, gone)],
                         [("pending", True, False), ("in_progress", False, True), ("completed", False, True),
                          ("completed", True, False)])
        self.assertEqual((running["started_at"], ran["started_at"]), ("2026-11-10T19:44:48Z",) * 2)
        # Pending, nothing yet; in progress or completed with a runner, the job's start; completed with none, null.
        # `started_at` stays the run's own.
        record, whole = self.began("in_progress", jobs_read("P-64", 9, gid))
        self.assertEqual(("began_at" in record, whole), (False, True))
        for status, at in (("in_progress", 18), ("completed", 33)):
            record, whole = self.began(status, jobs_read("P-64", at, gid))
            self.assertEqual((record["began_at"], record["started_at"], whole),
                             ("2026-11-10T19:44:48Z", "2026-10-18T01:29:07Z", True), status)
        record, whole = self.began("completed", jobs_read("P-44", 23, gid))
        self.assertEqual((record["began_at"], whole), (None, True))
        self.assertEqual(shared.errors(record, "run-record"), [])     # null is a run record's to hold
        # A runner's name alone tells a completed job that ran, and a job in progress needs none.
        for name in ("", None):
            self.assertEqual(self.began("completed", jobs_read("P-64", 33, gid, runner_name=name)), (record, True), name)
        self.assertEqual(self.began("in_progress", jobs_read("P-64", 18, gid, runner_name=None))[0]["began_at"],
                         "2026-11-10T19:44:48Z")
        # A runner named on a job that still waits, which no trial has shown, is no start either.
        for status in ("pending", "queued"):
            record, whole = self.began("in_progress", jobs_read("P-64", 9, gid, status=status, runner_name="GitHub Actions 7"))
            self.assertEqual(("began_at" in record, whole), (False, True), status)
        # Of several jobs, the earliest that began; one that waits beside it says nothing.
        both = jobs_read("P-64", 33, gid)
        both["response"]["body"].update(total_count=3, jobs=[
            dict(ran, id=1, started_at="2026-11-10T19:45:00Z"), ran, dict(waiting, id=2, started_at="2026-11-10T19:40:00Z")])
        self.assertEqual(self.began("in_progress", both)[0]["began_at"], "2026-11-10T19:44:48Z")
        # A job listed twice may stand where another was left out, and one start that is no time is no read of any.
        both["response"]["body"]["jobs"][0]["id"] = ran["id"]
        self.assertEqual(self.began("in_progress", both)[1], False)
        both["response"]["body"]["jobs"][0].update(id=1, started_at="2026-02-30T19:45:00Z")
        record, whole = self.began("in_progress", both)
        self.assertEqual(("began_at" in record, whole), (False, False))
        # A Run not yet started, or a caller that asks for none, has no job read: the replay holds no answer to one.
        record, whole = self.began("queued")
        self.assertEqual(("began_at" in record, whole), (False, True))
        record, whole = self.began("completed", began=None)
        self.assertEqual(("began_at" in record, whole), (False, True))

    def test_jobs_that_cannot_be_read_say_no_start(self):
        gid = exchanges("P-17")[3]["response"]["body"]["workflow_runs"][0]["id"]
        sent = Recording(github.Replay([listing("P-17", 3, rows={"name": NAME, "status": "in_progress"}),
                                        jobs_read("P-64", 18, gid)]))
        records.runs(sent, canary(), "main", [WORKFLOW], DISPATCHER, per_page=10, began={})
        self.assertEqual((sent.sent[1]["path"], sent.sent[1]["headers"]),
                         ("/repos/%s/actions/runs/%d/jobs?per_page=100" % (canary(), gid), {"Cache-Control": "no-cache"}))

        def changed(at, **change):
            found = jobs_read("P-64", at, gid)
            found["response"].update({k: v for k, v in change.items() if k in ("status",)})
            found["response"]["body"].update({k: v for k, v in change.items() if k != "status"})
            return found
        # An answer that is no list of every job counted, a job of another attempt than the list gave or one that is
        # no job, a start that is no time, a job not yet completed of a run the list gave as completed, begun or
        # not, and a status GitHub gives no job.
        for status, found, rows in (
                ("in_progress", changed(18, status=404), {}), ("in_progress", changed(18, total_count=2), {}),
                ("in_progress", changed(18, total_count=True), {}), ("in_progress", changed(18, jobs=None), {}),
                ("in_progress", changed(18, jobs=["lane"], total_count=1), {}),
                ("in_progress", jobs_read("P-64", 18, gid, run_attempt=2), {}),
                ("in_progress", jobs_read("P-64", 18, gid, run_attempt=True), {}),
                ("in_progress", jobs_read("P-64", 18, gid, id=[]), {}), ("in_progress", jobs_read("P-64", 18, gid, id="7"), {}),
                ("in_progress", jobs_read("P-64", 18, gid, run_attempt=1.0), {}),
                ("in_progress", jobs_read("P-64", 18, gid), {"run_attempt": True}),
                ("in_progress", jobs_read("P-64", 18, gid), {"run_attempt": None}),
                ("in_progress", jobs_read("P-64", 18, gid, started_at="2026-11-10 19:44:48"), {}),
                ("in_progress", jobs_read("P-64", 18, gid, started_at="2026-02-30T19:44:48Z"), {}),
                ("in_progress", jobs_read("P-64", 18, gid, started_at="2026-11-10T19:44:8Z"), {}),
                ("completed", jobs_read("P-64", 33, gid, started_at=None), {}),
                ("completed", jobs_read("P-64", 9, gid), {}), ("completed", jobs_read("P-64", 18, gid), {}),
                ("in_progress", jobs_read("P-64", 18, gid, status=None), {}),
                ("in_progress", jobs_read("P-64", 18, gid, status=[]), {}),
                ("completed", jobs_read("P-64", 33, gid, runner_name=7), {}),
                ("in_progress", changed(18, total_count=0), {}),
                ("in_progress", jobs_read("P-64", 9, gid, status="odd"), {})):
            record, whole = self.began(status, found, rows=rows)
            self.assertEqual(("began_at" in record, whole), (False, False), (status, found["response"], rows))
        found = jobs_read("P-64", 18, gid)
        found["response"]["body"] = ["lane"]
        self.assertEqual(self.began("in_progress", found)[1], False)
        # A completed run with no job at all never began; one in progress has not yet.
        self.assertEqual(self.began("completed", changed(33, jobs=[], total_count=0)), (dict(
            self.began("completed", jobs_read("P-44", 23, gid))[0]), True))
        record, whole = self.began("in_progress", changed(18, jobs=[], total_count=0))
        self.assertEqual(("began_at" in record, whole), (False, True))

    def test_a_read_of_one_items_runs_asks_them_alone_and_all_of_them(self):
        # A Run reading its own item asks when that item's Runs began, and no other's: another item's say nothing,
        # and are no part of the read. It asks all of them, past the cap: it keeps nothing from one read to the
        # next, so a cap would never be worked off, and its item would never be read whole again (decision 0199).
        # The others are another number's Run, done, and another repo's of the same number, in progress.
        rows = listing("P-17", 3, rows={"status": "completed", "conclusion": "success", "run_attempt": 1})
        template = rows["response"]["body"]["workflow_runs"][0]
        names = [NAME.replace("r_01JA6Z", "r_%06dZ" % n) for n in range(5)]
        names[:2] = [names[0].replace("#264", "#265"), names[1].replace("software-factory#", "elsewhere#")]
        item = {"repo": "combsmith/software-factory", "type": "pull_request", "number": 264}
        for status, at in (("in_progress", 18), ("completed", 33)):     # the item's Runs, running or done, are all asked
            rows["response"]["body"].update(total_count=5, workflow_runs=[
                dict(template, id=700 + n, name=names[n], run_started_at="2026-10-21T0%d:00:00Z" % n) for n in range(5)])
            rows["response"]["body"]["workflow_runs"][1].update(status="in_progress", conclusion=None)
            for row in rows["response"]["body"]["workflow_runs"][2:]:
                row.update(status=status, conclusion=None if status == "in_progress" else "success")
            jobs = [jobs_read("P-64", 33, 700), jobs_read("P-64", 18, 701)] + [jobs_read("P-64", at, 700 + n) for n in (2, 3, 4)]
            with mock.patch.object(records, "JOBS", 2):
                sent = Recording(github.Replay([rows] + jobs[2:]))
                got = records.runs(sent, canary(), "main", [WORKFLOW], DISPATCHER, per_page=10, began={}, on=item)
                self.assertEqual(([r.get("began_at", "none") for r in got["runs"]], got["complete"],
                                  [r["path"].split("/")[-2] for r in sent.sent[1:]]),
                                 (["none"] * 2 + ["2026-11-10T19:44:48Z"] * 3, True, ["702", "703", "704"]), status)
                # One of the item's Runs whose jobs cannot be read, past the cap, has no beginning, and the read is
                # not whole: the Run defers, as the pass does.
                unread = dict(jobs[4], response=dict(jobs[4]["response"], status=404))
                got = records.runs(github.Replay([rows, jobs[2], jobs[3], unread]), canary(), "main", [WORKFLOW], DISPATCHER,
                                   per_page=10, began={}, on=item)
                self.assertEqual(([r.get("began_at", "none") for r in got["runs"]], got["complete"]),
                                 (["none"] * 2 + ["2026-11-10T19:44:48Z"] * 2 + ["none"], False), status)
                # Asked of every item, the same list stops at the cap and is not whole.
                got, _ = self.read(rows, jobs[0], jobs[1], began={})
                self.assertEqual(got["complete"], False, status)
    def test_the_asking_is_bounded_to_the_items_given(self):
        # The pass asks when a Run began only of the open pull requests' Runs: what the list holds of items long
        # closed is history, and asking it would spend the cap on nothing (decision 0196). Another item's Run is not
        # asked, says what was kept of it and no more, and leaves the list whole. The cap holds among those given.
        rows = listing("P-17", 3, rows={"status": "in_progress", "conclusion": None, "run_attempt": 1})
        template = rows["response"]["body"]["workflow_runs"][0]
        names = [NAME.replace("r_01JA6Z", "r_%06dZ" % n) for n in range(5)]
        names[0], names[2] = names[0].replace("#264", "#265"), names[2].replace("#264", "#265")
        names[4] = names[4].replace("software-factory#", "elsewhere#")
        rows["response"]["body"].update(total_count=5, workflow_runs=[
            dict(template, id=700 + n, name=names[n], run_started_at="2026-10-21T0%d:00:00Z" % n) for n in range(5)])
        jobs = [jobs_read("P-64", 18, 700 + n) for n in range(5)]
        item = lambda number: {"repo": "combsmith/software-factory", "type": "pull_request", "number": number}

        def read(began, of, *answers):
            sent = Recording(github.Replay([rows] + list(answers)))
            got = records.runs(sent, canary(), "main", [WORKFLOW], DISPATCHER, per_page=10, began=began, of=of)
            return ([r.get("began_at", "none") for r in got["runs"]], got["complete"],
                    [r["path"].split("/")[-2] for r in sent.sent[1:]])
        began, kept = "2026-11-10T19:44:48Z", {("r_000002Z", "2026-10-21T02:00:00Z"): "2026-10-21T02:00:07Z"}
        with mock.patch.object(records, "JOBS", 2):
            # The two Runs of the item given are asked, and the list is whole; the others say nothing, but one what
            # the records before kept of it.
            self.assertEqual(read(kept, [item(264)], jobs[1], jobs[3]),
                             (["none", began, "2026-10-21T02:00:07Z", began, "none"], True, ["701", "703"]))
            # The cap holds among the items given: the third of their Runs is not asked, and the list is not whole.
            self.assertEqual(read({}, [item(264), item(265)], jobs[0], jobs[1]),
                             ([began, began, "none", "none", "none"], False, ["700", "701"]))
            # One of them whose jobs cannot be read leaves the list not whole.
            unread = dict(jobs[3], response=dict(jobs[3]["response"], status=404))
            self.assertEqual(read({}, [item(264)], jobs[1], unread)[:2], (["none", began, "none", "none", "none"], False))
            # No item given asks no job, of a list that is whole; none said asks every Run, to the cap.
            self.assertEqual(read({}, []), (["none"] * 5, True, []))
            # An issue of the same repo and number is another item: none of the pull request's Runs is asked.
            self.assertEqual(read({}, [dict(item(264), type="issue")]), (["none"] * 5, True, []))
            self.assertEqual(read({}, None, jobs[0], jobs[1]), ([began, began, "none", "none", "none"], False, ["700", "701"]))

    def test_when_a_run_began_is_asked_once_and_kept(self):
        # A job's start stands once given (P-64), and a completed run's jobs change no more: what a pass record
        # holds is not asked again. A Run that has not begun is.
        rows = listing("P-17", 3, rows={"status": "completed", "conclusion": "success", "run_attempt": 1})
        template = rows["response"]["body"]["workflow_runs"][0]
        names = [NAME.replace("r_01JA6Z", "r_%06dZ" % n) for n in range(4)]
        rows["response"]["body"].update(total_count=4, workflow_runs=[
            dict(template, id=700 + n, name=names[n], run_started_at="2026-10-21T0%d:00:00Z" % n) for n in range(4)])
        rows["response"]["body"]["workflow_runs"][2].update(status="in_progress", conclusion=None)
        rows["response"]["body"]["workflow_runs"][3].update(status="in_progress", conclusion=None)
        jobs = [jobs_read("P-64", 33, 700), jobs_read("P-44", 23, 701), jobs_read("P-64", 18, 702),
                jobs_read("P-64", 9, 703)]
        began = ["2026-11-10T19:44:48Z", None, "2026-11-10T19:44:48Z"]

        def record(got):
            # What a caller keeps of a read: when each Run began, by its Run id and when its attempt started.
            return {(r["run"], r["started_at"]): r["began_at"] for r in got["runs"] if "began_at" in r}

        def read(*found, **kw):
            """What a read gave, and the runs whose jobs it asked for, by GitHub's id, in order."""
            sent = Recording(github.Replay(list(found)))
            got = records.runs(sent, canary(), "main", [WORKFLOW], DISPATCHER, per_page=10, **kw)
            return got, [int(r["path"].split("/")[-2]) for r in sent.sent if "/jobs?" in r["path"]]
        first, asked = read(rows, *jobs, began={})
        self.assertEqual(([r.get("began_at", "none") for r in first["runs"]], first["complete"], asked),
                         (began + ["none"], True, [700, 701, 702, 703]))
        kept = record(first)
        self.assertEqual(kept, {("r_%06dZ" % n, "2026-10-21T0%d:00:00Z" % n): began[n] for n in range(3)})
        second, asked = read(rows, jobs[3], began=kept)
        self.assertEqual((second["runs"], asked), (first["runs"], [703]))
        # Null kept for a completed Run is not said of one the list gives as running still: its jobs are asked.
        stale = copy.deepcopy(rows)
        stale["response"]["body"]["workflow_runs"][1].update(status="in_progress", conclusion=None)
        got, asked = read(stale, jobs_read("P-64", 9, 701), jobs[3], began=kept)
        self.assertEqual(("began_at" in got["runs"][1], asked), (False, [701, 703]))
        # What is kept is said of no Run the list gives as not yet started, which has no job asked either.
        early = copy.deepcopy(rows)
        early["response"]["body"]["workflow_runs"][0].update(status="queued", conclusion=None)
        got, asked = read(early, jobs[3], began=kept)
        self.assertEqual(("began_at" in got["runs"][0], asked), (False, [703]))
        # A re-run starts again, at another time, and a row that names no start of its attempt, or a key listed twice,
        # is asked whatever is kept.
        rerun = copy.deepcopy(rows)
        rerun["response"]["body"]["workflow_runs"][0]["run_started_at"] = "2026-10-21T09:00:00Z"
        self.assertEqual(read(rerun, jobs[0], jobs[3], began=kept)[1], [700, 703])
        untimed = copy.deepcopy(rows)
        untimed["response"]["body"]["workflow_runs"][0].update(run_started_at=None, created_at="2026-10-21T00:00:00Z")
        self.assertEqual(read(untimed, jobs[0], jobs[3], began=kept)[1], [700, 703])
        twice = copy.deepcopy(rows)
        twice["response"]["body"]["workflow_runs"][1] = dict(twice["response"]["body"]["workflow_runs"][0], id=799)
        self.assertEqual(read(twice, jobs[0], jobs_read("P-64", 33, 799), jobs[3], began=kept)[1], [700, 799, 703])
        # A list read a second time, for a run not yet named, is asked by the second read's rows, whose records
        # are the ones returned: a Run in progress only by then is asked, and says when it began.
        early, late = copy.deepcopy(rows), copy.deepcopy(rows)
        for found in (early, late):
            found["response"]["body"]["workflow_runs"].append(dict(template, id=704, name="not yet named", status="queued",
                                                                   conclusion=None))
            found["response"]["body"]["total_count"] = 5
        early["response"]["body"]["workflow_runs"][2].update(status="queued")
        got, asked = read(early, late, *jobs, began={}, sleep=lambda s: None)
        self.assertEqual(([r.get("began_at", "none") for r in got["runs"]], asked),
                         (began + ["none"], [700, 701, 702, 703]))
        # A re-run of some jobs lists the others with the starts an earlier attempt gave them (seen on this repo's
        # runs, in no trial): the earliest, before the attempt's own start, is what the record says.
        carried = jobs_read("P-64", 33, 700)
        carried["response"]["body"].update(total_count=2, jobs=[
            dict(exchanges("P-64")[33]["response"]["body"]["jobs"][0], id=1, started_at="2026-10-20T23:50:00Z"),
            dict(exchanges("P-64")[33]["response"]["body"]["jobs"][0], started_at="2026-10-21T00:00:05Z")])
        got, _ = read(rows, carried, *jobs[1:], began={})
        self.assertEqual((got["runs"][0]["began_at"], got["runs"][0]["started_at"]),
                         ("2026-10-20T23:50:00Z", "2026-10-21T00:00:00Z"))
        # No more than the cap are asked in one read: the rest say nothing, and the list is not whole until a later
        # read, with what this one kept, has asked them.
        with mock.patch.object(records, "JOBS", 2):
            capped, asked = read(rows, jobs[0], jobs[1], began={})
            self.assertEqual(([r.get("began_at", "none") for r in capped["runs"]], capped["complete"], asked),
                             (began[:2] + ["none", "none"], False, [700, 701]))
            rest, asked = read(rows, jobs[2], jobs[3], began=record(capped))
            self.assertEqual((rest["runs"], rest["complete"], asked), (first["runs"], True, [702, 703]))
        # One Run's jobs that cannot be read leave the list not whole, whatever the Runs after it give.
        got, asked = read(rows, dict(jobs[0], response=dict(jobs[0]["response"], status=404)), *jobs[1:], began={})
        self.assertEqual(([r.get("began_at", "none") for r in got["runs"]], got["complete"]), (["none"] + began[1:] + ["none"], False))
        self.assertEqual(records.JOBS, 50)
        # What is kept is still said of a Run listed after one the cap left unasked.
        with mock.patch.object(records, "JOBS", 1):
            got, asked = read(rows, jobs[0], began={k: v for k, v in kept.items() if k[0] == "r_000002Z"})
            self.assertEqual(([r.get("began_at", "none") for r in got["runs"]], got["complete"], asked),
                             ([began[0], "none", began[2], "none"], False, [700]))

    def test_what_a_pass_record_holds_of_a_beginning_is_kept(self):
        # A job's start stands once given (P-64), and a completed run's jobs change no more: `begun` reads what the
        # pass records before hold, by Run id and when the attempt started, for the port not to ask again (0193).
        one = json.loads((ROOT / "examples" / "run-record.json").read_text())
        key, began = (one["run"], one["started_at"]), one["began_at"]
        running = dict(one, run="r_000002Z", status="in_progress", conclusion=None)
        self.assertEqual(records.begun([{"runs": [one, dict(one, run="r_000001Z", began_at=None), running]}]),
                         {key: began, ("r_000001Z", one["started_at"]): None, ("r_000002Z", one["started_at"]): began})
        # The last two records are read; the earlier's word stands only for a Run the later does not list: one the
        # later lists with another beginning, with none, or twice, takes the later's word, or is asked afresh.
        older, newer = {"runs": [dict(one, began_at="2026-11-10T00:00:00Z")]}, {"runs": [one]}
        bare = {k: v for k, v in one.items() if k != "began_at"}
        self.assertEqual((records.begun([older, newer])[key], records.begun([newer, older])[key],
                          records.begun([older, newer, {"runs": []}])), (began, "2026-11-10T00:00:00Z", {key: began}))
        self.assertEqual(records.begun([older, {"runs": []}, {"runs": []}]), {})
        self.assertEqual(records.begun([older, {"runs": [dict(one, run="r_000009Z")]}]),
                         {key: "2026-11-10T00:00:00Z", ("r_000009Z", one["started_at"]): began})
        self.assertEqual((records.begun([older, {"runs": []}]), records.begun([older, {"runs": [bare]}]),
                          records.begun([older, {"runs": [one, one]}]), records.begun([{"runs": [one, bare]}])),
                         ({key: "2026-11-10T00:00:00Z"}, {}, {}, {}))
        # Null is kept for a completed Run alone, and nothing from a key a record lists twice, a beginning that is no
        # time, a record that names no Run or no start, or what is no pass record's runs.
        for change in ({"began_at": None, "status": "in_progress"}, {"began_at": None, "status": "queued"},
                       {"began_at": "soon"}, {"began_at": 7},
                       {"began_at": "2026-02-30T00:00:00Z"}, {"began_at": "2026-2-3T1:2:3Z"}, {"run": None},
                       {"started_at": None}):
            self.assertEqual(records.begun([{"runs": [dict(one, **change)]}]), {}, change)
        self.assertEqual((records.begun([{"runs": [bare]}]), records.begun([{"runs": [one, dict(one, began_at=None)]}])),
                         ({}, {}))
        self.assertEqual((records.begun(None), records.begun({"runs": [one]}), records.begun([{"runs": None}]),
                          records.begun([{"runs": ["x"]}]), records.begun(["x"])), ({}, {}, {}, {}, {}))

    def test_a_status_or_a_conclusion_github_would_not_give_a_run_makes_the_list_short(self):
        self.assertEqual(self.read(listing("P-17", 3, rows={"name": NAME, "status": "waiting"}))[0]["runs"][0]["status"],
                         "queued")
        done = {"name": NAME, "status": "completed"}
        for change in (dict(done, conclusion="neutral"), dict(done, conclusion=None), {"name": NAME, "status": "odd"},
                       {"name": NAME, "conclusion": "success"}, {"name": NAME, "run_started_at": "soon",
                                                                 "created_at": None}, {"id": True}):
            got, _ = self.read(listing("P-17", 3, rows=change))
            self.assertEqual((got["runs"], got["complete"]), ([], False), change)

    def test_a_run_name_is_read_whole_or_not_at_all(self):
        # run-name/1: the example is read into its parts, an issue's Intent runs on an issue, and no counter-example
        # of the schema is a run-name; nor is an Intent no Lifecycle runs, a path of dots, or a number past nine digits.
        example = json.loads((ROOT / "examples" / "run-name.json").read_text())
        self.assertEqual(records.named(example.replace("fix-review-findings", "fix-findings"))["item"],
                         {"repo": "combsmith/markets", "type": "pull_request", "number": 521})
        self.assertEqual(records.named(NAME.replace("review-change", "judge-readiness"))["item"]["type"], "issue")
        for path in sorted((ROOT / "examples" / "invalid").glob("run-name.*.json")):
            self.assertIsNone(records.named(json.loads(path.read_text())), path.name)
        for name in (None, NAME + " ", NAME + "\n", NAME.replace("sf ", "sf  "), NAME.replace("#264", "#0"),
                     NAME.replace("#264", "#1234567890"), NAME.replace("review-change", "triage-issue"),
                     NAME.replace("combsmith/software-factory", "combsmith/.."), example):
            self.assertIsNone(records.named(name), name)

    def test_every_listing_the_trials_recorded_is_read(self):
        # trials/P-17.json and trials/P-22.json: every list of runs they hold, asked as the port asks it, is read with
        # each row recognized; the trial's runs are the Maintainer's dispatches of a Role-shaped workflow, so each is
        # counted, unnamed under the trial's names, and so unidentified once the second read still shows it.
        for name in ("P-17", "P-22"):
            for at, found in enumerate(exchanges(name)):
                if "/runs?" not in found["request"].get("call", "") or found["response"]["status"] != 200:
                    continue
                listed = found["response"]["body"]
                per = int(found["request"]["call"].split("per_page=")[1].split()[0].rstrip(","))
                if listed["total_count"] > per:
                    continue
                got, slept = self.read(asked(found), asked(found), per_page=per)
                ids = [{"run": str(r["id"]), "created_at": r["created_at"],
                        "status": "queued" if r["status"] in records.NOT_STARTED else r["status"]}
                       for r in listed["workflow_runs"]]
                self.assertEqual((got["runs"], got["unidentified"], got["complete"]), ([], ids, True), (name, at))

    def test_an_artifact_download_a_trial_recorded_is_read_as_the_port_reads_it(self):
        # The Maintainer's ruling on #192: the download's one redirect goes to GitHub's artifact storage. Trial P-68
        # recorded one (issue 917): the address its redirect gave, kept without the query that signs it, is on the
        # host the transport allows, under the path it allows.
        found = [(name.stem, at) for name in sorted((ROOT / "trials").glob("P-*.json"))
                 for at, e in enumerate(json.loads(name.read_text()).get("exchanges", []))
                 if (e.get("request") or {}).get("via") == "storage"]
        self.assertTrue(found)
        for name, at in found:
            # The storage is asked right after the redirect, for exactly the address it gave, with no query kept, which
            # would sign it, no header and no body: a fixture's storage exchange is of GitHub's artifact storage alone.
            self.assertGreater(at, 0, name)
            moved = exchanges(name)[at - 1]["response"]["headers"]["location"]
            self.assertEqual(github.storage(moved), moved)
            asked = exchanges(name)[at]["request"]
            self.assertEqual((asked["call"].split(" (")[0], asked["headers"], asked["body"], "?" in moved),
                             ("GET " + moved, {}, None, False), (name, at))
        self.assertIn(("P-68", 1), found)

    def test_the_port_reads_the_artifact_a_trial_recorded_and_the_helper_is_in_its_shapes(self):  # issue 917
        # trials/P-68.json: a canary run uploaded an artifact of one file under a Run's outcome's name, and one of two.
        # Its list, its download's redirect and the storage's answer are read by the port whole, with no change.
        found, run = exchanges("P-68"), 44425338714
        moved, served, listed, missing, two, deleted, gone = found      # in the order they were asked
        self.assertEqual(artifacts.outcome(github.Replay([listed, moved, served]), canary(), run, "r_P68TRIAL"), ("item", True))
        # What the list says of the zip is what the storage served: its length, and its sha256 as `sha256:` and 64 hex.
        artifact, = listed["response"]["body"]["artifacts"]
        zipped = base64.b64decode(served["response"]["body"]["base64"])
        self.assertEqual((artifact["size_in_bytes"], artifact["digest"]), (len(zipped), "sha256:" + hashlib.sha256(zipped).hexdigest()))
        self.assertTrue(artifacts.DIGEST.fullmatch(artifact["digest"]))
        self.assertEqual((artifact["name"], artifact["expired"]), (artifacts.NAME, False))
        # The zip of a one-file artifact holds that file under its own name and nothing else, deflated.
        with zipfile.ZipFile(io.BytesIO(zipped)) as archive:
            self.assertEqual([(i.filename, i.compress_type) for i in archive.infolist()], [(artifacts.MEMBER, zipfile.ZIP_DEFLATED)])
        # Another Run's name is not this outcome's; a digest that is not the bytes' is not read whole.
        self.assertEqual(artifacts.outcome(github.Replay([listed, moved, served]), canary(), run, "r_other"), (None, False))
        wrong = copy.deepcopy(listed)
        wrong["response"]["body"]["artifacts"][0]["digest"] = "sha256:" + "0" * 64
        self.assertEqual(artifacts.outcome(github.Replay([wrong, moved, served]), canary(), run, "r_P68TRIAL"), (None, False))
        # A name the run uploaded nothing under, and the outcome's once its artifact was deleted, list none: no artifact
        # marked expired, and a count of 0. The port reads each whole, with no outcome, and asks no download.
        for none in (missing, deleted):
            self.assertEqual(none["response"]["body"], {"total_count": 0, "artifacts": []})
        self.assertEqual(artifacts.outcome(github.Replay([deleted]), canary(), run, "r_P68TRIAL"), (None, True))
        self.assertEqual((gone["response"]["status"], [a["name"] for a in two["response"]["body"]["artifacts"]]), (404, ["two"]))
        # The helper every other test of the port rests on gives nothing the trial did not record: each field of its
        # list is one of the recorded list's, with a value of the same type; its redirect is a 302 naming a `location`
        # on the storage; and the storage answers 200 with a zip, by its type.
        helped = stored(canary(), run, zipped, ident=artifact["id"])
        self.assertEqual([e["response"]["status"] for e in helped], [e["response"]["status"] for e in (listed, moved, served)])
        self.assertEqual(helped[0]["request"]["call"], listed["request"]["call"].split(" (")[0])
        mine, = helped[0]["response"]["body"]["artifacts"]
        self.assertEqual(mine, {key: artifact[key] for key in mine})
        self.assertEqual((sorted(helped[0]["response"]["body"]), helped[0]["response"]["body"]["total_count"]),
                         (sorted(listed["response"]["body"]), listed["response"]["body"]["total_count"]))
        self.assertEqual(stored(canary(), run, None)[0]["response"]["body"], deleted["response"]["body"])
        self.assertEqual(helped[1]["request"]["call"], moved["request"]["call"].split(" (")[0])
        for redirect in (helped[1], moved):
            self.assertEqual(github.storage(redirect["response"]["headers"]["location"].split("?")[0]),
                             redirect["response"]["headers"]["location"].split("?")[0])
        self.assertEqual((helped[2]["request"]["via"], helped[2]["response"]["headers"]["content-type"]),
                         (served["request"]["via"], served["response"]["headers"]["content-type"]))
        self.assertEqual(github.raw(helped[2]["response"]["body"]), zipped)


class Artifacts(unittest.TestCase):
    def test_a_runs_applied_record_is_read_whole_or_not_at_all(self):  # decision 0061
        # What a Run recorded of its writes, read as its outcome is: whole for one that uploaded none, and never matched
        # to a write when it cannot be read, is not applied/1 or names another Run.
        def as_applied(found):
            found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=applied")
            for a in found[0]["response"]["body"]["artifacts"]:
                a["name"] = artifacts.APPLIED
            return found
        done = json.loads((ROOT / "examples" / "applied.approval.json").read_text())
        repo, github_id = canary(), 39100000001

        def read(record, member="applied.json"):
            zipped = outcome_zip(record, member) if record is not None else None
            return artifacts.applied(github.Replay(as_applied(stored(repo, github_id, zipped))), repo, github_id,
                                     done["run"])
        self.assertEqual(read(done), (done, True))
        self.assertEqual(read(None), (None, True))
        for record, member in ((dict(done, run="r_01JA7R"), "applied.json"), (dict(done, effects="none"), "applied.json"),
                               (done, "outcome.json"), ([done], "applied.json")):
            self.assertEqual(read(record, member), (None, False), (member, record if isinstance(record, list) else
                                                                    record.get("run")))
        # A record as large as applied/1 may be is read; one larger is not read at all.
        text = json.dumps(done)
        self.assertEqual(read(text + " " * (artifacts.APPLIED_MOST - len(text))), (done, True))
        self.assertEqual(read(text + " " * (artifacts.APPLIED_MOST - len(text) + 1)), (None, False))
        # The archive is held to an outcome's bound and never downloaded under a pass record's: one listed larger is
        # not downloaded at all (issue 329). The listing alone is answered; a download would find no answer.
        listed = as_applied(stored(repo, github_id, outcome_zip(done, "applied.json"),
                                   size_in_bytes=artifacts.ZIPPED + 1))[:1]
        self.assertEqual(artifacts.applied(github.Replay(listed), repo, github_id, done["run"]), (None, False))

    RUN = "r_01JA6Z"

    def read(self, zipped, **listed):
        return artifacts.outcome(github.Replay(stored("o/r", 7, zipped, **listed)), "o/r", 7, self.RUN)

    def test_a_runs_outcome_is_read_from_its_one_file_and_held_to_outcome_1(self):
        for fault in ("item", "capacity", "environment", "superseded", "person"):
            self.assertEqual(self.read(outcome_zip(outcome_of(self.RUN, fault))), (fault, True), fault)
        # Whether its Engine step started is handed to `started`, where it says; an outcome that says it otherwise is no
        # outcome/1 (issue 757).
        for said in (True, False):
            told = []
            zipped = outcome_zip(dict(outcome_of(self.RUN, "environment"), engine_started=said))
            self.assertEqual(artifacts.outcome(github.Replay(stored("o/r", 7, zipped)), "o/r", 7, self.RUN, started=told),
                             ("environment", True))
            self.assertEqual(told, [said])
        told = []
        self.assertEqual(artifacts.outcome(github.Replay(stored("o/r", 7, outcome_zip(outcome_of(self.RUN, "item")))),
                                           "o/r", 7, self.RUN, started=told), ("item", True))
        self.assertEqual(told, [])
        # When GitHub's limit resets is handed to `reset`, where it says, as a whole number (issue 838).
        for said, want in ((1760187600, [1760187600]), (None, [])):
            told = []
            body = dict(outcome_of(self.RUN, "github_capacity"), **({} if said is None else {"github_reset": said}))
            self.assertEqual(artifacts.outcome(github.Replay(stored("o/r", 7, outcome_zip(body))), "o/r", 7, self.RUN,
                                               reset=told), ("github_capacity", True))
            self.assertEqual(told, want, said)
            # A caller that does not ask is told nothing, and the outcome is read all the same.
            self.assertEqual(self.read(outcome_zip(body)), ("github_capacity", True), said)
        self.assertEqual(self.read(outcome_zip(dict(outcome_of(self.RUN, "item"), engine_started="no"))), (None, False))
        # A caller that does not ask is told nothing, and the outcome is read all the same.
        self.assertEqual(self.read(outcome_zip(dict(outcome_of(self.RUN, "environment"), engine_started=False))),
                         ("environment", True))
        # A listing that gives no digest is read by its size alone.
        zipped = outcome_zip(outcome_of(self.RUN, "item"))
        self.assertEqual(self.read(zipped, digest=None), ("item", True))
        # A Run that left no outcome, as a killed one does, is read whole with none, and so is one past its retention,
        # which is never downloaded.
        self.assertEqual(artifacts.outcome(github.Replay(stored("o/r", 7, None)), "o/r", 7, self.RUN), (None, True))
        expired = stored("o/r", 7, zipped, expired=True)[:1]
        self.assertEqual(artifacts.outcome(github.Replay(expired), "o/r", 7, self.RUN), (None, True))

    def test_a_review_runs_advisory_cost_is_read_as_an_outcome_is_and_never_guessed(self):  # decision 0224
        # The same requests and the same bounds as an outcome's, with another name and another file inside: the list,
        # the download's redirect, the storage's answer. Only the artifact's name and its file differ from the shapes
        # trial P-68 recorded for an outcome; no trial has recorded a second name, or what a re-run lists, yet.
        # The file is held to codes alone, as advice/1 is, by the examples check.
        from tools import check_examples
        self.assertIn("advice-cost", check_examples.CODES_ONLY)
        good = {"schema": "advice-cost/1", "run": self.RUN, "attempt": 1, "release": "factory/v0.3.1", "asks": 2, "cost_usd": 1.42}

        def kept(zipped, **listed) -> list:
            found = stored("o/r", 7, zipped, **dict({"name": artifacts.ADVICE_COST}, **listed))
            found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=advice-cost")
            return found

        def read(record, member: str = "advice-cost.json", attempt: int = 1, **listed) -> tuple:     # the file's name as the step writes it
            zipped = record if isinstance(record, bytes) or record is None else outcome_zip(record, member=member)
            return artifacts.advice_cost(github.Replay(kept(zipped, **listed)), "o/r", 7, self.RUN, attempt)
        self.assertEqual(read(good), ({"asks": 2, "cost_usd": 1.42}, True))
        # A re-run keeps its run's id, so a file is its attempt's alone: another attempt's, as a re-run may list, is
        # none for this one, which then counts the worst case (the Solution Architect, 2026-11-27).
        self.assertEqual(read(dict(good, attempt=3), attempt=3), ({"asks": 2, "cost_usd": 1.42}, True))
        for written, asked in ((1, 2), (2, 1), (100, 1)):
            self.assertEqual(read(dict(good, attempt=written), attempt=asked), (None, False), (written, asked))
        self.assertEqual(read(dict(good, attempt=100), attempt=100), ({"asks": 2, "cost_usd": 1.42}, True))
        for attempt in (0, 101, True, "1", 1.0, None):
            self.assertEqual(read(dict(good, attempt=attempt)), (None, False), attempt)
        # An attempt asked for that is no whole number matches none, though Python holds True and 1.0 equal to 1.
        for attempt in (True, 1.0, "1", None):
            self.assertEqual(read(good, attempt=attempt), (None, False), attempt)
        self.assertEqual(read({k: v for k, v in good.items() if k != "attempt"}), (None, False))
        self.assertEqual(read(dict(good, attempt=0), attempt=0), (None, False))
        self.assertEqual(read(dict(good, attempt=101), attempt=101), (None, False))
        self.assertEqual(read(dict(good, asks=1, cost_usd=None)), ({"asks": 1, "cost_usd": None}, True))
        self.assertEqual(read(dict(good, asks=0, cost_usd=0)), ({"asks": 0, "cost_usd": 0}, True))
        # A file nested past what the decoder parses is no cost, and never an error that ends the pass.
        with mock.patch.object(artifacts.json, "loads", side_effect=RecursionError("too deep")):
            self.assertEqual(read(good), (None, False))
        # A Run that left none, or whose artifact is past its retention, has none: read whole, and still no cost.
        self.assertEqual(read(None), (None, True))
        self.assertEqual(read(good, expired=True), (None, True))
        # What cannot be read whole, breaks advice-cost/1, or is another Run's is no cost, and never a part of one.
        twice = json.dumps(good)[:-1] + ', "asks": 0, "cost_usd": 0}'
        # Each key given twice on its own, and each figure just past its bound, at which it is still one.
        self.assertEqual(read(dict(good, asks=100, cost_usd=100000)), ({"asks": 100, "cost_usd": 100000}, True))
        for record in (dict(good, run="r_OTHER1"), dict(good, cost_usd=-1), dict(good, cost_usd="1.42"), dict(good, asks=-1),
                       twice, json.dumps(good)[:-1] + ', "asks": 0}', json.dumps(good)[:-1] + ', "cost_usd": 0}',
                       dict(good, asks=101), dict(good, cost_usd=100000.01), json.dumps(good).replace("1.42", "NaN"),
                       dict(good, asks=1.5), dict(good, findings=0), dict(good, schema="advice-cost/2"),
                       {k: v for k, v in good.items() if k != "asks"}, {k: v for k, v in good.items() if k != "cost_usd"},
                       {k: v for k, v in good.items() if k != "release"}, {k: v for k, v in good.items() if k != "run"},
                       json.dumps(dict(good, attempt=2))[:-1] + ', "attempt": 1}', json.dumps(good)[:-1] + ', "run": "%s"}' % self.RUN,
                       "[]", "not json", b"PK\x03\x04 not a zip", outcome_zip(" " * (artifacts.HELD + 1), member=artifacts.ADVICE_COST_MEMBER),
                       outcome_zip(good, member="advice.astra.json"), outcome_zip(good, member=artifacts.MEMBER),
                       outcome_zip(good, member=artifacts.ADVICE_COST_MEMBER, more=("advice.astra.json",))):
            self.assertEqual(read(record), (None, False), str(record)[:60])
        for listed in ({"digest": "sha256:" + "0" * 64}, {"name": artifacts.NAME}, {"name": "advice-astra"}):
            self.assertEqual(read(good, **listed), (None, False), listed)
        # The bounds are an outcome's own, and held: a file that is a cost and is over them is none, and a zip listed
        # over them is not downloaded at all, which the replay would refuse as a request it does not hold.
        text = json.dumps(good)
        self.assertEqual(read(text + " " * (artifacts.HELD - len(text))), ({"asks": 2, "cost_usd": 1.42}, True))
        self.assertEqual(read(text + " " * (artifacts.HELD + 1 - len(text))), (None, False))
        over = kept(outcome_zip(good, member=artifacts.ADVICE_COST_MEMBER), size_in_bytes=artifacts.ZIPPED + 1)[:1]
        self.assertEqual(artifacts.advice_cost(github.Replay(over), "o/r", 7, self.RUN, 1), (None, False))
        # What the list answered is handed to the caller, which stamps the read; a list not answered is raised, as an
        # outcome's is, for the caller to catch.
        answered = []
        artifacts.advice_cost(github.Replay(kept(outcome_zip(good, member=artifacts.ADVICE_COST_MEMBER))), "o/r", 7, self.RUN, 1,
                              answered.append)
        self.assertEqual([a["status"] for a in answered], [200])
        with self.assertRaises(github.Unanswered):
            artifacts.advice_cost(github.Replay([]), "o/r", 7, self.RUN, 1)

    def test_an_outcome_that_cannot_be_read_whole_is_not_whole(self):
        good = outcome_of(self.RUN, "item")
        zipped = outcome_zip(good)
        for listed in ({"expired": None}, {"expired": "false"}, {"size_in_bytes": 0}, {"size_in_bytes": True}, {"size_in_bytes": len(zipped) + 1},
                       {"digest": "sha256:" + "0" * 64}, {"digest": "md5:x"}, {"id": True}, {"id": 0}):
            transport = github.Replay(stored("o/r", 7, zipped, **listed))
            self.assertEqual(artifacts.outcome(transport, "o/r", 7, self.RUN), (None, False), listed)
        for record in (outcome_zip(good, member="result.json"), outcome_zip(good, more=("other.json",)),
                       outcome_zip(" " * (artifacts.HELD + 1)), outcome_zip(b"\xff\xfe"), outcome_zip("[]"),
                       outcome_zip(dict(good, run="r_OTHER1")), outcome_zip(dict(good, outcome=None)),
                       outcome_zip(dict(good, reason="A sentence.")), b"PK\x03\x04 not a zip"):
            self.assertEqual(self.read(record), (None, False), record[:40])
        # A body nested past what the decoder parses raises RecursionError, never only a decoding error: it is no
        # outcome, and the pass goes on. How deep that is differs from one Python to the next, so the decoder is made to
        # raise it (the second-family read of #352).
        with mock.patch.object(artifacts.json, "loads", side_effect=RecursionError("too deep")):
            self.assertEqual(self.read(zipped), (None, False))
        # A zip over the bound is not read, though it holds an outcome that could be.
        wide = io.BytesIO()
        with zipfile.ZipFile(wide, "w") as archive:
            archive.writestr(artifacts.MEMBER, json.dumps(good))
            archive.comment = b" " * 65535
        self.assertGreater(len(wide.getvalue()), artifacts.ZIPPED)
        self.assertEqual(self.read(wide.getvalue()), (None, False))
        # A list that is not what its count says, or holds an artifact of another name, is not whole.
        miscounted = stored("o/r", 7, zipped)
        miscounted[0]["response"]["body"]["total_count"] = 2
        self.assertEqual(artifacts.outcome(github.Replay(miscounted), "o/r", 7, self.RUN), (None, False))
        for body in ({"total_count": 1, "artifacts": [{"name": "result"}]},
                     {"total_count": None, "artifacts": []}, {"artifacts": None, "total_count": 0}):
            listing_ = stored("o/r", 7, None)
            listing_[0]["response"]["body"] = body
            self.assertEqual(artifacts.outcome(github.Replay(listing_), "o/r", 7, self.RUN), (None, False), body)
        # Two artifacts of the name, each one that could be read, are not read as one.
        twice = stored("o/r", 7, zipped)
        listed = twice[0]["response"]["body"]
        listed.update(total_count=2, artifacts=listed["artifacts"] * 2)
        self.assertEqual(artifacts.outcome(github.Replay(twice), "o/r", 7, self.RUN), (None, False))
        # An answer that is no answer is refused: the list's, the download's and the storage's.
        for at, status in ((0, 404), (2, 403)):
            found = stored("o/r", 7, zipped)
            found[at]["response"]["status"] = status
            with self.assertRaises(github.Unanswered, msg=at):
                artifacts.outcome(github.Replay(found), "o/r", 7, self.RUN)

    def test_an_outcome_is_held_in_the_bounds_before_it_is_read_out(self):
        # A file the zip says is over the bound is never read.
        wide = io.BytesIO()
        with zipfile.ZipFile(wide, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(artifacts.MEMBER, "{" + " " * (10 * artifacts.HELD) + "}")
        self.assertIsNone(artifacts._member(wide.getvalue()))
        self.assertEqual(artifacts._member(outcome_zip("{}")), b"{}")
        # ... and never opened, so no byte of it is decompressed.
        opened = []
        real = zipfile.ZipFile.open
        try:
            zipfile.ZipFile.open = lambda *a, **k: opened.append(a) or real(*a, **k)
            self.assertIsNone(artifacts._member(wide.getvalue()))
        finally:
            zipfile.ZipFile.open = real
        self.assertEqual(opened, [])
        # An encrypted file, which Python will not open without its password, is not read.
        locked = bytearray(outcome_zip("{}"))
        for header, flag in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            at = bytes(locked).index(header) + flag
            locked[at] |= 0x1
        self.assertIsNone(artifacts._member(bytes(locked)))
        # Only a file stored or deflated is read: bzip2 and LZMA decompress a whole chunk past any bound Python sets.
        for method in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA, zipfile.ZIP_STORED):
            packed = io.BytesIO()
            with zipfile.ZipFile(packed, "w", method) as archive:
                archive.writestr(artifacts.MEMBER, "{}")
            self.assertEqual(artifacts._member(packed.getvalue()), b"{}" if method == zipfile.ZIP_STORED else None, method)


APPROVER = "donpetry-bot"        # the machine user, as config/defaults.json names the approver
# The actors P-41 met, as the timeline port reads them.
P41_REVIEWER = {"kind": "app", "name": "combsmith-sf-pr-review[bot]", "can_write": False}
P41_CONTROLLER = {"kind": "app", "name": "combsmith-sf-controller[bot]", "can_write": False}
P41_WRITER = {"kind": "human", "name": "don-petry", "can_write": True}
MACHINE = (281750570, "User")     # its account, as trials/P-7.json records it


class Router:
    """A transport that answers a permission or a compare from a table it is given, and anything else from a replay.
    A compare not in the table is the replay's, as the snapshot's own compares of the diff and the files are (issue
    284), and one the replay does not hold either answers 404. The permission's trial is #222's."""

    # The account each login's permission answer names, as trials/P-53.json records the answer: its id and type.
    USERS = {"don-petry": (36422719, "User"), "donpetry-bot": (281750570, "User"),
             "combsmith-sf-trial-author[bot]": (344141469, "Bot"), "coderabbitai[bot]": (136622811, "Bot")}

    def __init__(self, replay, permissions=None, compares=None, users=None):
        self.replay, self.permissions, self.compares, self.asked = replay, dict(permissions or {}), dict(compares or {}), []
        self.users = dict(self.USERS, **(users or {}))

    def send(self, req):
        path = req["path"]
        if "/collaborators/" in path:
            login = urllib.parse.unquote(path.split("/collaborators/")[1].split("/")[0])
            self.asked.append(login)
            level = self.permissions.get(login, "none")
            if level == "missing":
                return {"status": 404, "headers": {}, "body": {"message": "Not Found"}}
            body = {"permission": level}
            if login in self.users:
                ident, kind = self.users[login]
                body["user"] = {"login": login, "id": ident, "type": kind}
            return {"status": 200, "headers": {}, "body": body}
        if "/compare/" in path:
            commit = path.split("...")[1]
            if commit in self.compares:
                return {"status": 200, "headers": {}, "body": self.compares[commit]}
            # The snapshot's own compares, of the diff and the files at the head, are the replay's (issue 284).
            try:
                return self.replay.send(req)
            except github.Unanswered:
                return {"status": 404, "headers": {}, "body": {"message": "Not Found"}}
        return self.replay.send(req)


def p7_pull() -> dict:
    """Pull request 34 of trials/P-7.json, as the facts port's first read would give it."""
    found = exchanges("P-7")
    return next(copy.deepcopy(e["response"]["body"]) for e in found
                if e["request"].get("call", "").startswith("GET /repos/") and "/pulls/34" in e["request"]["call"]
                and isinstance(e["response"]["body"], dict) and e["response"]["body"].get("number") == 34)


BASE_HEAD = "a" * 40


def reviews_read(at: int) -> github.Replay:
    """P-7's read of pull request 34's reviews, asked as the port asks it, a full page at a time."""
    found = copy.deepcopy(exchanges("P-7")[at])
    words = found["request"]["call"].split()
    found["request"]["call"] = " ".join([words[0], words[1] + "?per_page=100"] + words[2:])
    return github.Replay([found])


class Timeline(unittest.TestCase):
    def accounts(self, transport, lenses=None, factory=()):
        return timeline.Accounts(transport, canary(), MACHINE, lenses or {}, factory)

    def test_an_actor_is_told_by_its_account_type_and_the_configuration(self):
        # Decision 0005, L-57: the approver is the machine user and no other; a Bot is a Lens only as the caller names
        # its App, read as the Lens's name; any other Bot is an App; any other User is a person, whose write access is
        # the collaborator permission's, admin, maintain or write and never triage, read once a login.
        router = Router(github.Replay([]), {"don-petry": "admin", "writer": "write", "triager": "triage",
                                            APPROVER: "write"})
        accounts = self.accounts(router, {(7, "Bot"): "pr-review"})
        # The machine user is its account, by id: its approval stands only while it can write, so that is read too.
        self.assertEqual(accounts.actor({"login": APPROVER, "id": MACHINE[0], "type": "User"}),
                         {"kind": "machine_user", "name": APPROVER, "can_write": True})
        self.assertEqual(accounts.actor({"login": APPROVER, "id": 1, "type": "User"})["kind"], "human")
        # The machine user without write access is read so: its approval then stands for nothing.
        lost = Router(github.Replay([]), {APPROVER: "read"})
        self.assertIs(self.accounts(lost).actor({"login": APPROVER, "id": MACHINE[0], "type": "User"})["can_write"], False)
        self.assertEqual(accounts.actor({"login": "combsmith-sf-pr-review[bot]", "id": 7, "type": "Bot"}),
                         {"kind": "lens", "name": "pr-review", "can_write": False})
        self.assertEqual(accounts.actor({"login": "coderabbitai[bot]", "id": 8, "type": "Bot"})["kind"], "app")
        for login, write in (("don-petry", True), ("writer", True), ("triager", False), ("stranger", False)):
            self.assertEqual(accounts.actor({"login": login, "id": 9, "type": "User"}),
                             {"kind": "human", "name": login, "can_write": write}, login)
        accounts.actor({"login": "don-petry", "id": 9, "type": "User"})
        self.assertEqual(router.asked.count("don-petry"), 1)
        for broken in (None, {"login": "x[bot]", "id": 1, "type": "User"}, {"login": "x", "id": "1", "type": "User"},
                       {"login": "x", "id": 1, "type": "Organization"}, {"login": "", "id": 1, "type": "User"},
                       {"login": "..", "id": 1, "type": "User"}, {"login": "a/b", "id": 1, "type": "User"}):
            with self.assertRaises(github.Unanswered, msg=broken):
                accounts.actor(broken)
        # A permission GitHub does not give, and a login the endpoint cannot find, are refused, never read as none.
        for level in ("owner", "missing"):
            odd = Router(github.Replay([]), {"x": level})
            with self.assertRaises(github.Unanswered, msg=level):
                self.accounts(odd).actor({"login": "x", "id": 1, "type": "User"})
        from kernel import derive
        # Issue 368, L-02: an event an App made with a person's token is the App's. GitHub names a User as the actor of
        # what an App did with that User's token, and the App in the event's performed_via_github_app. No fixture yet
        # holds such a label event or dismissal: events in the timeline's shape. The writer's own removal of a Hold
        # ends it; the same removal made through an App is the App's, which ends no Hold, hands-off or admission
        # (kernel/derive.py's standing_labels), and dismisses no request for changes.
        at, later = "2026-10-19T18:00:00Z", "2026-10-19T19:00:00Z"
        writer = {"login": "don-petry", "id": 9, "type": "User"}
        app = {"id": 77, "slug": "some-app"}
        placed = {"event": "labeled", "label": {"name": "factory:hold"}, "created_at": at, "actor": writer,
                  "performed_via_github_app": None}
        removed = dict(placed, event="unlabeled", created_at=later)
        router = Router(github.Replay([]), {"don-petry": "admin"})
        person = {"kind": "human", "name": "don-petry", "can_write": True}
        self.assertEqual([e["by"] for e in timeline.label_events([placed, removed], self.accounts(router))],
                         [person, person])
        got = timeline.label_events([placed, dict(removed, performed_via_github_app=app)], self.accounts(router))
        self.assertEqual([e["by"] for e in got], [person, {"kind": "app", "name": "don-petry", "can_write": False}])
        self.assertEqual(derive.standing_labels({"label_events": got}), {"factory:hold": got[0]})
        # A label an App placed with a person's token is the App's too, so an admission it places admits nothing.
        admitted = dict(placed, label={"name": "factory:admit"}, performed_via_github_app=app)
        self.assertEqual([e["by"] for e in timeline.label_events([admitted], self.accounts(router))],
                         [{"kind": "app", "name": "don-petry", "can_write": False}])
        # An App's own Bot, the machine user, and a Lens are read as they always are, whatever names the App.
        bot = {"login": "coderabbitai[bot]", "id": 8, "type": "Bot"}
        machine = {"login": APPROVER, "id": MACHINE[0], "type": "User"}
        lens = {"login": "combsmith-sf-pr-review[bot]", "id": 7, "type": "Bot"}
        mixed = Router(github.Replay([]), {APPROVER: "write"})
        others = [dict(removed, actor=who, performed_via_github_app=app) for who in (bot, machine, lens)]
        self.assertEqual([e["by"]["kind"] for e in timeline.label_events(others, self.accounts(mixed, {(7, "Bot"): "x"}))],
                         ["app", "machine_user", "lens"])
        # An App's act is never asked the write access of the person whose token it used: no permission read is made.
        silent = Router(github.Replay([]), {})
        nobody = dict(removed, actor={"login": "nobody", "id": 11, "type": "User"}, performed_via_github_app=app)
        self.assertEqual([e["by"] for e in timeline.label_events([nobody], self.accounts(silent))],
                         [{"kind": "app", "name": "nobody", "can_write": False}])
        self.assertEqual(silent.asked, [])
        # What names the App is read strictly: null or absent is no App; anything but an App with its id cannot be read,
        # never a person's act for want of an App.
        for odd in ({}, "", 0, False, [], "some-app", {"id": True}, {"id": 0}, {"slug": "some-app"}):
            with self.assertRaises(github.Unanswered, msg=odd):
                timeline.label_events([placed, dict(removed, performed_via_github_app=odd)], self.accounts(router))
        self.assertEqual([e["by"] for e in timeline.label_events(
            [placed, {k: v for k, v in removed.items() if k != "performed_via_github_app"}], self.accounts(router))],
            [person, person])
        # A dismissal is read the same way, as P-7's timeline holds one: the Maintainer dismissed an approval himself.
        # Made through an App, the dismissal of a request for changes is the App's, so the request stands; that of an
        # approval is still read as the person's, so the approval ends: each reading lets nothing through.
        events, _ = timeline.events(replay("P-7", 16), p7_pull())
        compares = {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d", "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"}
        via = [dict(e, performed_via_github_app=app) if e.get("event") == "review_dismissed"
               and e["actor"]["login"] == "don-petry" else e for e in events]
        asked = [dict(e, dismissed_review=dict(e["dismissed_review"], state="changes_requested"))
                 if e.get("event") == "review_dismissed" and e["actor"]["login"] == "don-petry" else e for e in via]
        maintainer = {"kind": "human", "name": "don-petry", "can_write": True}
        for timeline_read, by, before in ((events, maintainer, "approved"), (via, maintainer, "approved"),
                                          (asked, {"kind": "app", "name": "don-petry", "can_write": False},
                                           "changes_requested")):
            router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, compares)
            got, _, _ = timeline.reviews(router, p7_pull(), timeline_read, self.accounts(router), BASE_HEAD)
            self.assertEqual((got[0]["dismissed_by"], got[0]["dismissed_from"]), (by, before))

    def test_a_reopening_is_read_from_the_timeline(self):  # issue 378, trials/P-7.reopened.json
        # Canary pull request 61, closed and then approved by the machine user, was reopened with no push: the timeline
        # names the reopening, by a User at its time, and the approval given while it was closed reads APPROVED again.
        found = exchanges("P-7.reopened")
        events = found[0]["response"]["body"]
        self.assertEqual(timeline.reopened_at(events), "2026-10-28T03:11:05Z")
        approval = [r for r in found[1]["response"]["body"] if r["user"]["login"] == APPROVER][-1]
        self.assertEqual(approval["state"], "APPROVED")
        self.assertLess(approval["submitted_at"], timeline.reopened_at(events))
        # The latest reopening is the one read; none is None; one whose time cannot be read refuses the read.
        reopening = [e for e in events if e["event"] == "reopened"][0]
        later = dict(reopening, created_at="2026-10-29T00:00:00Z")
        self.assertEqual(timeline.reopened_at([reopening, later]), "2026-10-29T00:00:00Z")
        self.assertEqual(timeline.reopened_at([later, reopening]), "2026-10-29T00:00:00Z")
        self.assertIsNone(timeline.reopened_at([e for e in events if e["event"] != "reopened"]))
        with self.assertRaises(github.Unanswered):
            timeline.reopened_at([dict(reopening, created_at="yesterday")])

    def test_reviews_are_read_with_their_commit_content_and_who_dismissed_them(self):
        # trials/P-7.json: the reviewer App's and the machine user's approvals were dismissed, by the Maintainer and by
        # the trial-author App, and the machine user approved again at the new head. The timeline says who dismissed
        # each and what it was before; the content of each review's commit is its diff against the merge base.
        events, whole = timeline.events(replay("P-7", 16), p7_pull())
        self.assertIs(whole, True)
        compares = {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "diff --git a/x b/x\n",
                    "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "diff --git a/y b/y\n"}
        router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, compares)
        kept = {}
        got, whole, _ = timeline.reviews(router, p7_pull(), events, self.accounts(router), BASE_HEAD, kept)
        self.assertIs(whole, True)
        # The list is kept as GitHub gave it, for reconciliation (decision 0061).
        self.assertEqual(([r.get("node_id") for r in kept["reviews"][0]], kept["reviews"][1]),
                         ([r.get("node_id") for r in body("P-7", 22)], True))
        self.assertEqual(len(kept["reviews"][0]), len(got))
        content = {c: "sha256:" + hashlib.sha256(b.encode()).hexdigest() for c, b in compares.items()}
        self.assertEqual([(r["by"]["kind"], r["by"]["name"], r["state"], r["content_id"]) for r in got],
                         [("app", "coderabbitai[bot]", "dismissed", content["f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb"]),
                          ("machine_user", APPROVER, "dismissed", content["f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb"]),
                          ("machine_user", APPROVER, "approved", content["355cb4d9626f8f434dff093d76eb4535a6e7e93e"])])
        self.assertEqual([(r["dismissed_by"] and r["dismissed_by"]["name"], r["dismissed_from"]) for r in got],
                         [("don-petry", "approved"), ("combsmith-sf-trial-author[bot]", "approved"), (None, None)])
        self.assertEqual(got[0]["dismissed_by"], {"kind": "human", "name": "don-petry", "can_write": True})
        # No text of GitHub's is in the facts: the dismissal's message stays on GitHub.
        message = next(e["dismissed_review"]["dismissal_message"] for e in events if e.get("event") == "review_dismissed"
                       and e["dismissed_review"].get("dismissal_message"))
        self.assertNotIn(message, json.dumps(got))
        self.assertNotIn(message[:20], json.dumps(got))

    def test_a_dismissed_review_the_timeline_does_not_explain_is_refused(self):
        router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d",
                                                                    "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"})
        with self.assertRaises(github.Unanswered):
            timeline.reviews(router, p7_pull(), [], self.accounts(router), BASE_HEAD)
        # Beside a timeline not read whole, cut at its bound, the dismissal may be past its end: the reviews are not
        # whole, never refused, so the snapshot still says the cut and the pull request calls a person (issue 1009).
        router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d",
                                                                    "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"})
        got, whole, cut = timeline.reviews(router, p7_pull(), [], self.accounts(router), BASE_HEAD, timeline_whole=False)
        self.assertEqual(([r["state"] for r in got], whole, cut), (["approved"], False, False))
        # It is left out before its commit is asked, so a commit that cannot be read never refuses the read (Muse).
        unreadable = reviews_read(22)
        for listed in unreadable._left[0][1]["body"]:
            if listed["state"] == "DISMISSED":
                listed["commit_id"] = "not-a-commit"
        router = Router(unreadable, {"don-petry": "admin", APPROVER: "write"}, {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d",
                                                                 "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"})
        got, whole, cut = timeline.reviews(router, p7_pull(), [], self.accounts(router), BASE_HEAD, timeline_whole=False)
        self.assertEqual(([r["state"] for r in got], whole, cut), (["approved"], False, False))
        # One the timeline read does explain stays, with who dismissed it, though the timeline was cut (Astra).
        events, _ = timeline.events(replay("P-7", 16), p7_pull())
        router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d",
                                                                    "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"})
        got, whole, _ = timeline.reviews(router, p7_pull(), events, self.accounts(router), BASE_HEAD, timeline_whole=False)
        self.assertEqual(([r["state"] for r in got], whole), (["dismissed", "dismissed", "approved"], True))
        # With one dismissal past the cut and one read, the one read stays, with who dismissed it, and the reviews are
        # not whole (Carbon).
        first = [i for i, e in enumerate(events) if e.get("event") == "review_dismissed"][0]
        router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d",
                                                                    "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"})
        got, whole, cut = timeline.reviews(router, p7_pull(), events[:first] + events[first + 1:], self.accounts(router),
                                           BASE_HEAD, timeline_whole=False)
        self.assertEqual(([r["state"] for r in got], whole, cut), (["dismissed", "approved"], False, False))
        self.assertEqual(got[0]["dismissed_by"]["name"], "combsmith-sf-trial-author[bot]")

    def test_a_reviews_commit_too_large_to_diff_or_gone_is_its_own_id(self):
        commit = "f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb"
        own = "sha256:" + hashlib.sha256(commit.encode()).hexdigest()
        self.assertEqual(timeline._content(Router(github.Replay([])), canary(), BASE_HEAD, commit), own)
        too_large = copy.deepcopy(exchanges("P-29.truncated")[4])
        too_large["request"]["call"] = "GET /repos/%s/compare/%s...%s" % (canary(), BASE_HEAD, commit)
        self.assertEqual(timeline._content(github.Replay([too_large]), canary(), BASE_HEAD, commit), own)
        other = copy.deepcopy(too_large)
        other["response"]["body"]["errors"][0]["code"] = "not_acceptable"
        with self.assertRaises(github.Unanswered):
            timeline._content(github.Replay([other]), canary(), BASE_HEAD, commit)

    def test_a_reviews_content_is_the_compare_of_its_commit_against_the_bases_head(self):
        # trials/P-29.base.json: the first head compared against the moved main is the pull request's own content.
        found = exchanges("P-29.base")
        base, head = found[17]["request"]["call"].split()[1].split("/compare/")[1].split("...")
        got = timeline._content(replay("P-29.base", 17), json.loads((ROOT / "trials" / "P-29.base.json").read_text())["repo"],
                                base, head)
        self.assertEqual(got, "sha256:" + body("P-29.base", 24)["compare, moved main...first head"])

    def test_who_last_acted_with_write_access_and_the_factorys_acts_since(self):
        # trials/P-7.json's timeline: the Maintainer, a person with write access, dismissed the App's approval; the
        # machine user's approval after that is an act; a mention or a subscription is nobody's act.
        # The machine user approved twice; the first approval was dismissed after it, and is still an act.
        events, _ = timeline.events(replay("P-7", 16), p7_pull())
        router = Router(github.Replay([]), {"don-petry": "admin", APPROVER: "write"})
        got = timeline.since_writer(events, self.accounts(router))
        dismissed = next(e["created_at"] for e in events if e.get("event") == "review_dismissed"
                         and e["actor"]["login"] == "don-petry")
        self.assertEqual(got, {"last_writer_action_at": dismissed, "acts_since_writer": 1})
        nobody = Router(github.Replay([]), {APPROVER: "write"})
        self.assertEqual(timeline.since_writer(events, self.accounts(nobody)),
                         {"last_writer_action_at": None, "acts_since_writer": 2})
        # The App's push dismissed the machine user's approval as stale, the timeline naming the App (issue 265). Were
        # that App a Factory identity, its dismissal would still be no act: only an approval, a label or a queue entry
        # is one. The Maintainer's push-dismissal is his own action, as his push is in the fake.
        app = next(e["actor"] for e in events if e.get("event") == "review_dismissed" and e["actor"]["type"] == "Bot")
        factory = Router(github.Replay([]), {APPROVER: "write"})
        self.assertEqual(timeline.since_writer(events, self.accounts(factory, factory={(app["id"], "Bot")})),
                         {"last_writer_action_at": None, "acts_since_writer": 2})
        # A mention or a subscription names whom an act touched: nobody's action, and nobody's access is asked for it.
        mentions = [e for e in events if e.get("event") in ("mentioned", "subscribed")]
        quiet = Router(github.Replay([]))
        self.assertEqual(timeline.since_writer(mentions, self.accounts(quiet)),
                         {"last_writer_action_at": None, "acts_since_writer": 0})
        self.assertEqual(quiet.asked, [])
        # An act before the writer's last action is not counted; one after is.
        labeled = {"event": "labeled", "label": {"name": "factory:admit"},
                   "actor": {"login": "combsmith-sf-controller[bot]", "id": 5, "type": "Bot"}}
        before, after = dict(labeled, created_at="2026-10-19T17:00:00Z"), dict(labeled, created_at="2026-10-19T20:00:00Z")
        tie = dict(labeled, created_at=dismissed)
        dequeued = {"event": "removed_from_merge_queue", "created_at": "2026-10-19T20:01:00Z",
                    "actor": {"login": "combsmith-sf-controller[bot]", "id": 5, "type": "Bot"}}
        factory = self.accounts(router, factory={(5, "Bot")})
        self.assertEqual(timeline.since_writer([before] + events + [tie, after, dequeued], factory)["acts_since_writer"], 4)

    def test_label_events_are_read_with_who_made_them_and_when(self):
        # No fixture yet holds a label on a pull request's timeline (P-41, issue 250): an event in the timeline's shape.
        at = "2026-10-19T18:00:00Z"
        events = [{"event": "labeled", "label": {"name": "factory:hold"}, "created_at": at,
                   "actor": {"login": "don-petry", "id": 9, "type": "User"}},
                  {"event": "unlabeled", "label": {"name": "factory:hold"}, "created_at": at,
                   "actor": {"login": "combsmith-sf-controller[bot]", "id": 5, "type": "Bot"}},
                  {"event": "commented", "created_at": at, "actor": {"login": "don-petry", "id": 9, "type": "User"}}]
        router = Router(github.Replay([]), {"don-petry": "write"})
        got = timeline.label_events(events, self.accounts(router))
        self.assertEqual(got, [{"label": "factory:hold", "action": "labeled", "at": at,
                                "by": {"kind": "human", "name": "don-petry", "can_write": True}},
                               {"label": "factory:hold", "action": "unlabeled", "at": at,
                                "by": {"kind": "app", "name": "combsmith-sf-controller[bot]", "can_write": False}}])
        for broken in ({"label": None}, {"label": {"name": ""}}, {"created_at": "soon"}, {"actor": None}):
            event = dict(events[0], **broken)
            with self.assertRaises(github.Unanswered, msg=broken):
                timeline.label_events([event], self.accounts(router))

    def test_a_timeline_is_read_page_by_page_to_a_page_short_of_a_full_one(self):
        # A page is followed only as the link header names a next one, never by its length (section 3.3).
        first = copy.deepcopy(exchanges("P-7")[16])
        first["response"]["body"] = [{"event": "subscribed"}] * 3
        first["response"]["headers"]["link"] = '<https://api.github.com/x?page=2>; rel="next", <https://api.github.com/x?page=2>; rel="last"' 
        second = copy.deepcopy(exchanges("P-7")[16])
        words = second["request"]["call"].split()
        second["request"]["call"] = " ".join([words[0], words[1] + "&page=2"] + words[2:])
        second["response"]["body"] = [{"event": "mentioned"}]
        got, whole = timeline.events(github.Replay([first, second]), p7_pull())
        self.assertEqual((len(got), whole), (4, True))
        # A full page with no next named is the last one.
        full = copy.deepcopy(exchanges("P-7")[16])
        full["response"]["body"] = [{"event": "subscribed"}] * timeline.PAGE
        self.assertEqual(len(timeline.events(github.Replay([full]), p7_pull())[0]), timeline.PAGE)

    def test_a_review_github_would_not_give_is_refused_and_a_pending_one_is_not_read(self):
        compares = {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "d", "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "e"}
        events, _ = timeline.events(replay("P-7", 16), p7_pull())
        perms = {"don-petry": "admin", APPROVER: "write"}

        def with_reviews(change, timeline_change=None):
            read = reviews_read(22)
            listed = read._left[0][1]["body"]
            change(listed)
            router = Router(read, perms, compares)
            told = copy.deepcopy(events)
            if timeline_change:
                timeline_change(told)
            return timeline.reviews(router, p7_pull(), told, self.accounts(router), BASE_HEAD)

        got, _, _ = with_reviews(lambda listed: listed.append(dict(listed[-1], state="PENDING", id=1)))
        self.assertEqual(len(got), 3)
        with self.assertRaises(github.Unanswered):
            with_reviews(lambda listed: listed[-1].update(state="WEIRD"))
        with self.assertRaises(github.Unanswered):
            with_reviews(lambda listed: None, lambda told: [e["dismissed_review"].update(state="odd") for e in told
                                                            if e.get("event") == "review_dismissed"])
        with self.assertRaises(github.Unanswered):
            with_reviews(lambda listed: listed[-1].update(commit_id="short"))
        with self.assertRaises(github.Unanswered):
            with_reviews(lambda listed: listed.append("not a review"))
        with self.assertRaises(github.Unanswered):
            timeline._content(Router(github.Replay([]), compares=compares), canary(), "x", "f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb")

    def test_only_the_factorys_identities_make_acts(self):
        # An App's approval is no act of the Factory's, and nor is a label a person without write access placed.
        at = "2026-10-19T20:00:00Z"
        events = [{"event": "reviewed", "state": "approved", "submitted_at": at,
                   "user": {"login": "coderabbitai[bot]", "id": 8, "type": "Bot"}},
                  {"event": "labeled", "label": {"name": "x"}, "created_at": at,
                   "actor": {"login": "stranger", "id": 3, "type": "User"}},
                  {"event": "added_to_merge_queue", "created_at": at,
                   "actor": {"login": "combsmith-sf-controller[bot]", "id": 5, "type": "Bot"}},
                  {"event": "reviewed", "state": "approved", "submitted_at": at,
                   "user": {"login": "combsmith-sf-controller[bot]", "id": 5, "type": "Bot"}}]
        router = Router(github.Replay([]), {})
        self.assertEqual(timeline.since_writer(events, self.accounts(router, factory={(5, "Bot")})),
                         {"last_writer_action_at": None, "acts_since_writer": 1})
        # An App that is not the Factory's labelling or queueing is no act of the Factory's.
        self.assertEqual(timeline.since_writer(events, self.accounts(router))["acts_since_writer"], 0)
        # An action an App took with a person's token is not that person's.
        via = {"event": "commented", "created_at": at, "performed_via_github_app": {"id": 1},
               "actor": {"login": "don-petry", "id": 9, "type": "User"}}
        writer = Router(github.Replay([]), {"don-petry": "admin"})
        self.assertIsNone(timeline.since_writer([via], self.accounts(writer))["last_writer_action_at"])

    def test_what_each_credential_is_shown_of_a_permission_is_recorded(self):
        # L-57: what each credential is shown is recorded by a trial. trials/P-27.json reads the permission as the
        # Maintainer; trials/P-47.json as the reader App, the credential the port reads it with, narrowed to
        # metadata: read and to contents: read. Each answers the same: the owner admin, the machine user and a
        # collaborator write, and an outsider read. GitHub's permission folds maintain into write, as role_name says,
        # so write access is read the same whichever the role.
        shown, reads = {}, []
        for path in sorted((ROOT / "trials").glob("P-*.json")):
            narrowed = None
            for e in json.loads(path.read_text())["exchanges"]:
                call = e["request"].get("call", "")
                if call.endswith("/access_tokens") and isinstance(e["request"].get("body"), dict):
                    # Each read is made with the token the mint before it narrowed, until it is revoked.
                    narrowed = "%s: read" % next(iter(e["request"]["body"]["permissions"]))
                if "/collaborators/" in call and "/permission" in call and (e["request"].get("as") or {}).get("kind") == "app":
                    reads.append(e)
                    login = call.split("/collaborators/")[1].split("/")[0]
                    shown.setdefault(login, {})[narrowed] = (e["response"]["status"], e["response"]["body"]["permission"],
                                                             e["response"]["body"]["role_name"])
        self.assertTrue(reads)
        self.assertEqual({login: set(by.values()) for login, by in shown.items()},
                         {"don-petry": {(200, "admin", "admin")}, "donpetry-bot": {(200, "write", "maintain")},
                          "Joaolfelicio": {(200, "write", "write")}, "octocat": {(200, "read", "read")}})
        self.assertTrue(all(set(by) == {"metadata: read", "contents: read"} for by in shown.values()))
        # The port reads `permission`, which folds maintain into write: the machine user, whose role_name is maintain,
        # has write access, as the ruling on issue 222 has it.
        self.assertEqual(next(iter(shown["donpetry-bot"].values()))[1:], ("write", "maintain"))
        self.assertIn("write", timeline.WRITE)
        # Each read's least grant is the one GitHub's x-accepted-github-permissions names, and config/apps.json names it
        # so: the canary is public, so a token without the grant read the activity all the same (issue 231).
        needs = json.loads((ROOT / "config" / "apps.json").read_text())["needs"]
        p47 = exchanges("P-47")
        for fragment, need in (("/permission", "read:facts.actor.can_write"), ("/activity?", "read:facts.last_pusher")):
            accepted = {e["response"]["headers"].get("x-accepted-github-permissions") for e in p47
                        if fragment in e["request"]["call"]}
            self.assertEqual(accepted, {"%s=%s" % (needs[need]["permission"], needs[need]["level"])}, need)
        for login, (_, permission, _) in ((l, next(iter(by.values()))) for l, by in shown.items()):
            self.assertEqual(permission in timeline.WRITE, login != "octocat", login)

    def test_a_permission_is_read_as_github_answers_it(self):
        # trials/P-27.json: the permission endpoint, asked of a collaborator with read, answers read: no write access.
        found = next(e for e in exchanges("P-27") if "/permission" in e["request"].get("call", ""))
        login = found["request"]["call"].split("/collaborators/")[1].split("/")[0]
        accounts = timeline.Accounts(github.Replay([found]), canary(), MACHINE, {})
        who = found["response"]["body"]["user"]
        self.assertEqual(accounts.actor({"login": login, "id": who["id"], "type": who["type"]}),
                         {"kind": "human", "name": login, "can_write": False})

    def test_a_permission_is_asked_once_however_many_threads_ask_it(self):  # decision 1138
        # A login two threads ask together, by a reader and its copy, is asked once and both read the one answer: the
        # first ask is held until the second has found it under way.
        found = next(e for e in exchanges("P-27") if "/permission" in e["request"].get("call", ""))
        login = found["request"]["call"].split("/collaborators/")[1].split("/")[0]
        who = found["response"]["body"]["user"]
        raw = {"login": login, "id": who["id"], "type": who["type"]}
        human = {"kind": "human", "name": login, "can_write": False}
        sent, both = [], concurrent.futures.Future()

        class Watched(dict):
            def setdefault(self, key, value):
                held = super().setdefault(key, value)
                if held is not value and not both.done():
                    both.set_result(None)
                return held

        class Held:
            def __init__(self, name):
                self.name = name

            def send(self, req):
                sent.append((self.name, req["path"]))
                both.result(timeout=10)
                return copy.deepcopy(found["response"])
        accounts = timeline.Accounts(Held("first"), canary(), MACHINE, {})
        accounts.asked = Watched()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            asked = [pool.submit(view.actor, raw) for view in (accounts, accounts.through(Held("second")))]
            got = [a.result() for a in asked]
        self.assertEqual((len(sent), got), (1, [human] * 2))
        # A copy asking by another transport shares the answers, and asks by its own.
        accounts = timeline.Accounts(Held("first"), canary(), MACHINE, {})
        view, sent[:] = accounts.through(Held("second")), []
        self.assertEqual((view.actor(raw), accounts.actor(raw), view.actor(raw)), (human,) * 3)
        self.assertEqual([name for name, _ in sent], ["second"])
        self.assertIs(view.answers, accounts.answers)

    def test_a_timeline_or_a_list_of_reviews_that_is_not_a_list_is_not_whole(self):
        broken = copy.deepcopy(exchanges("P-7")[16])
        broken["response"]["body"] = {"message": "x"}
        self.assertEqual(timeline.events(github.Replay([broken]), p7_pull()), ([], False))
        reviews = reviews_read(22)
        reviews._left[0][1]["body"] = {"message": "x"}
        router = Router(reviews)
        self.assertEqual(timeline.reviews(router, p7_pull(), [], self.accounts(router), BASE_HEAD), ([], False, False))
        # An item of the timeline that is not an object is refused, never skipped.
        with self.assertRaises(github.Unanswered):
            timeline.label_events(["labeled"], self.accounts(router))
        with self.assertRaises(github.Unanswered):
            timeline.since_writer([None], self.accounts(router))


def p32_pull() -> dict:
    """Pull request 216 of trials/P-32.json, as its GraphQL read records it."""
    return copy.deepcopy(exchanges("P-32")[1]["response"]["body"]["data"]["repository"]["pullRequests"]["nodes"][0])


def checks_answer(node: dict, after=None) -> dict:
    """An exchange of the port's own checks query, answered with P-32's pull request as GitHub gave it."""
    repo = "combsmith/software-factory"
    owner, name = repo.split("/")
    asked = {"query": checks.QUERY, "variables": {"owner": owner, "name": name, "number": node["number"], "after": after}}
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
            "response": {"status": 200, "headers": {}, "body": {"data": {"repository": {"pullRequest": node}}}}}


def as_pull(node: dict) -> dict:
    return {"number": node["number"], "head": {"sha": node["headRefOid"]},
            "base": {"repo": {"full_name": "combsmith/software-factory"}}}


class Checks(unittest.TestCase):
    def test_every_check_run_on_the_head_is_read_with_its_name_app_and_workflow(self):
        # trials/P-32.json: pull request 216's 18 checks, as GitHub's rollup gave them; a check no workflow file names,
        # CodeQL's default set-up, has none, and the port passes that on.
        node = p32_pull()
        nodes = node["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
        # P-32 asked for no job's details, which a read now holds a file to (decision 0104), so each job's are given here.
        for i, n in enumerate(nodes, 1):
            run = (n.get("checkSuite") or {}).get("workflowRun")
            if run:
                run["databaseId"], n["databaseId"] = 1000 + i, i
                n["detailsUrl"] = "https://github.com/combsmith/software-factory/actions/runs/%d/job/%d" % (1000 + i, i)
        got = checks.read(github.Replay([checks_answer(node)]), as_pull(node))
        self.assertEqual(len(got["checks"]), len([n for n in nodes if n["__typename"] == "CheckRun"]))
        # P-32 asked no suite its conclusion, so none is given; each run's id is, as given above.
        self.assertEqual(got["checks"][0], {"name": "Analyze (actions)", "app_id": 15368, "workflow": None,
                                            "conclusion": "success", "completed_at": "2026-10-20T00:51:22Z", "run_id": 1001})
        verify = [c for c in got["checks"] if c["name"] == "checks" and c["workflow"] == ".github/workflows/verify.yml"]
        self.assertEqual([{k: v for k, v in c.items() if k != "run_id"} for c in verify],
                         [{"name": "checks", "app_id": 15368, "workflow": ".github/workflows/verify.yml",
                           "conclusion": "success", "completed_at": "2026-10-20T01:01:25Z"}])
        self.assertTrue(all(type(c["run_id"]) is int for c in verify))
        self.assertEqual((got["complete"], got["queue"]), (True, True))

    def test_a_check_still_running_gives_its_status_and_no_time(self):
        node = {"__typename": "CheckRun", "name": "verify", "conclusion": None, "status": "IN_PROGRESS",
                "completedAt": None, "checkSuite": {"app": {"databaseId": 15368}, "workflowRun": None}}
        self.assertEqual(checks.check(node)["conclusion"], "in_progress")
        for broken in ({"name": ""}, {"checkSuite": {"workflowRun": None}}, {"checkSuite": None},
                       {"checkSuite": {"app": "verify"}}, {"checkSuite": {"app": {"databaseId": 0}}},
                       {"checkSuite": {"app": {}}}, {"checkSuite": {"app": {"databaseId": None}}}, {"status": "in progress"},
                       {"conclusion": "SUCCESS"}, {"completedAt": "2026-10-20T00:51:22Z"},
                       {"checkSuite": {"app": {"databaseId": 1}, "workflowRun": {"file": {"path": ""}}}},
                       {"checkSuite": {"app": {"databaseId": 1}, "workflowRun": "verify"}},
                       {"checkSuite": {"app": {"databaseId": 1}, "workflowRun": {"file": "verify.yml"}}}):
            with self.assertRaises(github.Unanswered, msg=broken):
                checks.check(dict(node, **broken))

    def test_each_check_is_given_its_runs_id_and_its_suites_conclusion(self):  # issue 681, trials/P-65.json
        # trials/P-65.json: the rollup asked as QUERY asks gives each check run its suite's conclusion and its workflow
        # run's id. The port writes both, the conclusion null while the suite has not concluded, and the id null for a
        # check no workflow ran: a cancelled run's failed judging check is told from a later run's on the same head.
        self.assertIn("checkSuite { conclusion app { databaseId } workflowRun { databaseId file { path } } }", checks.QUERY)
        trial = exchanges("P-65")[1]["response"]["body"]["data"]["repository"]["pullRequest"]
        nodes = trial["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
        got = [checks.check(n) for n in nodes]
        mine = [c for c in got if c["run_id"] == 43034844965 and c["name"] == "p65 / verify"]
        self.assertEqual([{k: c[k] for k in ("app_id", "workflow", "conclusion", "suite_conclusion")} for c in mine],
                         [{"app_id": 15368, "workflow": ".github/workflows/p65-cancel.yml", "conclusion": "failure",
                           "suite_conclusion": "cancelled"}])
        verdicts = {(c["name"], c["run_id"]): (c["conclusion"], c["suite_conclusion"]) for c in got}
        self.assertEqual(verdicts[("p65 / verify", 43035866555)], ("failure", "cancelled"))
        self.assertEqual(verdicts[("p65 / verify", 43035042206)], ("success", "success"))
        self.assertEqual(verdicts[("p65 / work", 43034844965)], ("cancelled", "cancelled"))
        self.assertTrue(all("run_id" in c and "suite_conclusion" in c for c in got))
        running = {"__typename": "CheckRun", "name": "verify", "conclusion": None, "status": "IN_PROGRESS", "completedAt": None,
                   "checkSuite": {"conclusion": None, "app": {"databaseId": 15368}, "workflowRun": {"databaseId": 7, "file": None}}}
        self.assertEqual((checks.check(running)["run_id"], checks.check(running)["suite_conclusion"]), (7, None))
        first = dict(running, checkSuite=dict(running["checkSuite"], workflowRun={"databaseId": 1, "file": None}))
        self.assertEqual(checks.check(first)["run_id"], 1)
        apps = dict(running, checkSuite={"conclusion": "SUCCESS", "app": {"databaseId": 57789}, "workflowRun": None})
        self.assertEqual((checks.check(apps)["run_id"], checks.check(apps)["suite_conclusion"]), (None, "success"))
        # An answer that leaves one out, as a trial's recorded before QUERY asked it, leaves the field out; one given in
        # any form but its own is refused, never read as none.
        self.assertNotIn("suite_conclusion", checks.check(dict(running, checkSuite={"app": {"databaseId": 15368}, "workflowRun": None})))
        self.assertNotIn("run_id", checks.check(dict(running, checkSuite={"conclusion": None, "app": {"databaseId": 15368},
                                                                          "workflowRun": {"file": None}})))
        self.assertNotIn("run_id", checks.check(dict(running, checkSuite={"conclusion": None, "app": {"databaseId": 15368}})))
        # facts/1 holds them so: an id of 1 at least, a conclusion lower-cased, each counter-example refused.
        from tools import check_examples
        self.assertEqual([p for p in check_examples.run() if p.startswith(("facts.", "invalid/facts."))], [])
        from tools.jsonschema_lite import validate
        schemas = {f.name[: -len(".schema.json")]: json.loads(f.read_text()) for f in (ROOT / "schemas").glob("*.schema.json")}
        example = json.loads((ROOT / "examples" / "facts.json").read_text())
        for value, ok in ((("run_id", 1), True), (("run_id", None), True), (("run_id", 1.5), False), (("run_id", "1"), False),
                          (("suite_conclusion", None), True), (("suite_conclusion", "cancelled"), True), (("suite_conclusion", 1), False)):
            given = copy.deepcopy(example)
            given["checks"][0][value[0]] = value[1]
            self.assertEqual(validate(given, schemas["facts"], schemas=schemas) == [], ok, value)
        for suite in ({"conclusion": "cancelled now"}, {"conclusion": "CANCELLED NOW"}, {"conclusion": 1}, {"conclusion": ""},
                      {"workflowRun": {"databaseId": 0, "file": None}}, {"workflowRun": {"databaseId": "7", "file": None}},
                      {"workflowRun": {"databaseId": True, "file": None}}, {"workflowRun": {"databaseId": None, "file": None}}):
            with self.assertRaises(github.Unanswered, msg=suite):
                checks.check(dict(running, checkSuite=dict(running["checkSuite"], **suite)))

    def test_a_check_whose_app_github_does_not_show_reads_as_no_app(self):  # decision 0181, pull request 688
        # Another App's token is not shown a private App, such as the Controller's on its own check: GitHub gives that
        # check's suite's App null, or refuses it, FORBIDDEN, at that place alone. Either reads as app_id null; any
        # other error, or the same at any other place, refuses the read, as before.
        node = p32_pull()
        nodes = node["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
        at = next(i for i, n in enumerate(nodes) if n["__typename"] == "CheckRun")
        self.assertEqual(at, 0)     # so a false check-run index below is that place, read as Python reads false
        nodes[at]["checkSuite"]["app"] = None
        place = ["repository", "pullRequest", "commits", "nodes", 0, "commit", "statusCheckRollup", "contexts", "nodes",
                 at, "checkSuite", "app"]

        def answered(errors=None):
            exchange = checks_answer(copy.deepcopy(node))
            if errors is not None:
                exchange["response"]["body"]["errors"] = errors
            return exchange
        refused = {"type": "FORBIDDEN", "path": place, "message": "Resource not accessible by integration"}
        for errors in (None, [refused]):
            got = checks.read(github.Replay([answered(errors)]), as_pull(node))
            self.assertIsNone(got["checks"][0]["app_id"], errors)     # the first check run in the rollup
            self.assertIs(got["complete"], True)
        for errors in ([dict(refused, type="NOT_FOUND")], [dict(refused, path=place[:-1] + ["workflowRun"])],
                       [dict(refused, path=place[:4] + [1] + place[5:])], [dict(refused, path=place[:4] + [False] + place[5:])],
                       [dict(refused, path=place[:4] + [0.0] + place[5:])], [dict(refused, path=place[:9] + [False] + place[10:])],
                       [refused, {"type": "INTERNAL"}],
                       [dict(refused, path=place[:9] + [len(nodes)] + place[10:])], "FORBIDDEN"):
            with self.assertRaises(github.Unanswered, msg=errors):
                checks.read(github.Replay([answered(errors)]), as_pull(node))
        # A refusal of an App the rollup gives anyway contradicts itself, and refuses the read; so does one at a place
        # before the page's first, or with no rollup at all.
        for broken in ([dict(refused, path=place[:9] + [-1] + place[10:])],):
            with self.assertRaises(github.Unanswered, msg=broken):
                checks.read(github.Replay([answered(broken)]), as_pull(node))
        nodes[-1].update({"__typename": "CheckRun", "checkSuite": {"app": None}})
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([answered([dict(refused, path=place[:9] + [-1] + place[10:])])]), as_pull(node))
        # A refusal at a place that holds no object, or a status context, not a check run, is refused too, never a crash.
        for standin in (None, {"__typename": "StatusContext", "id": "SC_1", "checkSuite": {"app": None}}):
            odd = copy.deepcopy(node)
            odd["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"][at] = standin
            exchange = checks_answer(odd)
            exchange["response"]["body"]["errors"] = [refused]
            with self.assertRaises(github.Unanswered, msg=standin):
                checks.read(github.Replay([exchange]), as_pull(odd))
        empty = copy.deepcopy(node)
        empty["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = None
        exchange = checks_answer(empty)
        exchange["response"]["body"]["errors"] = [refused]
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([exchange]), as_pull(empty))
        nodes[at]["checkSuite"]["app"] = {"databaseId": 15368}
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([answered([refused])]), as_pull(node))

    def test_a_rollup_of_another_commit_or_cut_short_is_not_read_whole(self):
        node = p32_pull()
        moved = as_pull(node)
        moved["head"]["sha"] = "0" * 40
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([checks_answer(node)]), moved)
        # The pull request names the head, but the rollup is another commit's.
        other = p32_pull()
        other["commits"]["nodes"][0]["commit"]["oid"] = "0" * 40
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([checks_answer(other)]), as_pull(p32_pull()))
        short = p32_pull()
        short["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["pageInfo"] = {"hasNextPage": None}
        self.assertIs(checks.read(github.Replay([checks_answer(short)]), as_pull(short))["complete"], False)
        # A next page is read by its cursor, and the list is whole when that page has none after it.
        first, second = p32_pull(), p32_pull()
        first["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["pageInfo"] = {"hasNextPage": True,
                                                                                            "endCursor": "c1"}
        for at, page in enumerate((first, second)):
            contexts = page["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]
            contexts["totalCount"] = 36
            for n, node in enumerate(contexts["nodes"]):
                node["id"] = "CR_%d_%d" % (at, n)
        got = checks.read(github.Replay([checks_answer(first), checks_answer(second, "c1")]), as_pull(first))
        runs = [n for n in second["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
                if n["__typename"] == "CheckRun"]
        self.assertEqual((len(got["checks"]), got["complete"]), (2 * len(runs), True))
        # Over two pages, a context read twice, or one with no id to tell it by, is a short read: a rollup that moved
        # between pages can repeat a passing check and leave out a failing one.
        for change in ("CR_0_0", None):
            again = copy.deepcopy(second)
            again["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"][0]["id"] = change
            got = checks.read(github.Replay([checks_answer(first), checks_answer(again, "c1")]), as_pull(first))
            self.assertIs(got["complete"], False, change)
        # A cursor that repeats, or a next page past the count, ends the read short rather than looping.
        looping = copy.deepcopy(first)
        looping["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["totalCount"] = 100
        got = checks.read(github.Replay([checks_answer(looping), checks_answer(looping, "c1")]), as_pull(first))
        self.assertIs(got["complete"], False)
        past = copy.deepcopy(first)
        past["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["totalCount"] = 18
        self.assertIs(checks.read(github.Replay([checks_answer(past)]), as_pull(past))["complete"], False)
        # The merge queue's entry is an object or null, and any other shape, or none at all, is refused.
        for entry in (False, "queued", 1, []):
            odd = p32_pull()
            odd["mergeQueueEntry"] = entry
            with self.assertRaises(github.Unanswered, msg=entry):
                checks.read(github.Replay([checks_answer(odd)]), as_pull(odd))
        missing = p32_pull()
        del missing["mergeQueueEntry"]
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([checks_answer(missing)]), as_pull(missing))
        # A pull request with no rollup has no checks, read whole; a status context names no App and is no check.
        bare = p32_pull()
        bare["commits"]["nodes"][0]["commit"]["statusCheckRollup"] = None
        self.assertEqual(checks.read(github.Replay([checks_answer(bare)]), as_pull(bare))["checks"], [])
        with self.assertRaises(github.Unanswered):
            odd = p32_pull()
            odd["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"].append({"__typename": "Odd"})
            checks.read(github.Replay([checks_answer(odd)]), as_pull(odd))

    def test_a_rollup_whose_count_is_not_what_was_read_is_not_whole(self):
        # GitHub counts the rollup's contexts: a last page that says no next one, but leaves counted contexts unread,
        # or a count that changed between pages, is a short read.
        for count in (19, None, True):
            node = p32_pull()
            node["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["totalCount"] = count
            self.assertIs(checks.read(github.Replay([checks_answer(node)]), as_pull(node))["complete"], False, count)
        first, second = p32_pull(), p32_pull()
        first["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"].update(
            totalCount=36, pageInfo={"hasNextPage": True, "endCursor": "c1"})
        second["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["totalCount"] = 37
        for at, page in enumerate((first, second)):
            for n, node in enumerate(page["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]):
                node["id"] = "CR_%d_%d" % (at, n)
        got = checks.read(github.Replay([checks_answer(first), checks_answer(second, "c1")]), as_pull(first))
        self.assertIs(got["complete"], False)

    def test_a_rollup_read_while_the_head_moved_is_refused(self):
        # The rollup is of the head the port asked about, but the pull request names another head by then.
        node = p32_pull()
        asked = as_pull(node)
        node["headRefOid"] = "0" * 40
        with self.assertRaises(github.Unanswered):
            checks.read(github.Replay([checks_answer(node)]), asked)


def p26_files() -> dict:
    """Pull request 26's one file, in the shape P-29.truncated's list of files gives."""
    found = copy.deepcopy(exchanges("P-29.truncated")[13])
    found["request"]["call"] = "GET /repos/%s/pulls/26/files?per_page=100" % canary()
    found["response"]["body"] = [dict(found["response"]["body"][0], filename="p28-p29/content.txt", status="added")]
    return found


def p26_reviews() -> dict:
    found = copy.deepcopy(exchanges("P-7")[22])
    found["request"]["call"] = "GET /repos/%s/pulls/26/reviews?per_page=100" % canary()
    found["response"]["body"] = []
    return found


def p26_checks(head: str) -> dict:
    node = p32_pull()
    node.update(number=26, headRefOid=head, mergeQueueEntry=None)
    node["commits"]["nodes"][0]["commit"]["oid"] = head
    found = checks_answer(node)
    owner, name = canary().split("/")
    found["request"]["body"]["variables"].update(owner=owner, name=name)
    return found


PERSON = ("don-petry", MAINTAINER, "User")        # the Maintainer, as the fixtures record him
LENS = ("coderabbitai", 136622811, "Bot")          # a Lens's App, as GraphQL names a Bot: its login has no [bot]
APP = ("github-actions", 41898282, "Bot")          # an App no Lens is


def closing_answer(repo: str, number: int, issues: list, total=None, elsewhere: str = None, labelled=()) -> dict:
    """An exchange of the port's closing-references query: `totalCount` and each issue's number, in the shape P-33 and
    P-46 recorded, with each issue's repo and labels, which no trial has recorded yet. `labelled` are the issues GitHub
    lists the factory:contract label on."""
    owner, name = repo.split("/")
    asked = {"query": acceptance.QUERY, "variables": {"owner": owner, "name": name, "number": number}}
    nodes = [{"number": n, "repository": {"nameWithOwner": elsewhere or repo},
              "labels": {"totalCount": 1 if n in labelled else 0,
                         "nodes": [{"name": "factory:contract"}] if n in labelled else []}} for n in issues]
    refs = {"totalCount": len(nodes) if total is None else total, "nodes": nodes}
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
            "response": {"status": 200, "headers": {},
                         "body": {"data": {"repository": {"pullRequest": {"closingIssuesReferences": refs}}}}}}


def issue_timeline(repo: str, number: int, events, more: bool = False) -> dict:
    """An issue's REST timeline, asked as `adapters/timeline.py` asks a pull request's, in trials/P-28.json's shape."""
    found = copy.deepcopy(exchanges("P-28")[4])
    found["request"]["call"] = "GET /repos/%s/issues/%d/timeline?per_page=100" % (repo, number)
    found["response"]["body"] = events
    found["response"]["headers"] = dict(found["response"]["headers"], link='<https://x>; rel="next"' if more else "")
    return found


def issue_answer(repo: str, number: int, labelled: bool = False, pull: bool = False, status: int = 200) -> dict:
    """An issue's REST read, `GET /repos/{repo}/issues/{n}`, its number and labels, asked as the port asks the issue a
    pull request is bound to; `pull`, an issue that is a pull request, as GitHub lists one among its issues."""
    found = copy.deepcopy(exchanges("P-28")[4])
    found["request"]["call"] = "GET /repos/%s/issues/%d" % (repo, number)
    body = {"number": number, "labels": [{"name": "factory:contract"}] if labelled else [{"name": "bug"}]}
    if pull:
        body["pull_request"] = {"url": "https://api.github.com/repos/%s/pulls/%d" % (repo, number)}
    found["response"].update(status=status, body=body, headers=dict(found["response"]["headers"], link=""))
    return found


def label_event(action: str, actor=PERSON, label: str = "factory:contract", at: str = "2026-10-21T16:00:00Z",
                via=None) -> dict:
    login, account, kind = actor
    return {"event": action, "label": {"name": label}, "actor": {"login": login, "id": account, "type": kind},
            "created_at": at, "performed_via_github_app": via}


class Texts(unittest.TestCase):
    PULL = {"number": 26, "base": {"ref": "main", "repo": {"full_name": "o/r", "default_branch": "main"}}}
    OPENED = dict(PULL, user={"login": "combsmith-sf-dev-lead[bot]", "id": 12, "type": "Bot"},
                  head={"ref": "factory-work/issue-36-1", "repo": {"full_name": "o/r"}})
    MADE = {"named": {26: []}, "unreadable": set(), "whole": True}

    def issue(self, number, body="What it asks.", user=None, **over):
        found = issue_answer("o/r", number, **over)
        if body is not ...:
            found["response"]["body"]["body"] = body
        found["response"]["body"]["user"] = user or {"login": "don-petry", "id": PERSON[1], "type": "User"}
        return found

    def bare(self, number):
        found = self.issue(number)
        del found["response"]["body"]["user"]
        return found

    def read(self, *found, pull=None, opener=None, opened=None):
        router = Router(github.Replay(list(found)), {"don-petry": "admin", "reader": "read"})
        return texts.issues(router, pull or self.PULL, timeline.Accounts(router, "o/r", MACHINE, {}), opener, opened)

    def test_a_task_is_given_the_body_of_each_issue_the_change_serves(self):  # decision 0110
        said = self.read(closing_answer("o/r", 26, [36, 7]), self.issue(7, "First."), self.issue(36, "Second."))
        self.assertEqual([(t["id"], t["body"]) for t in said], [("issue:7", "First."), ("issue:36", "Second.")])
        # Who wrote it is read from the issue, as the facts name an actor, so that its class is never the text's own.
        self.assertEqual((said[0]["by"]["kind"], said[0]["by"]["name"], said[0]["by"]["can_write"]), ("human", "don-petry", True))
        self.assertEqual([t for t in said if set(t) != {"id", "by", "body"}], [])
        other = self.read(closing_answer("o/r", 26, [7]), self.issue(7, user={"login": "reader", "id": 9, "type": "User"}))
        self.assertEqual((other[0]["by"]["name"], other[0]["by"]["can_write"]), ("reader", False))
        # An issue with no body has no text, and a change that serves none has none.
        self.assertEqual(self.read(closing_answer("o/r", 26, [7]), self.issue(7, None)), [])
        self.assertEqual(self.read(closing_answer("o/r", 26, [7]), self.issue(7, "")), [])
        self.assertEqual(self.read(closing_answer("o/r", 26, [])), [])
        # A pull request the opener's App opened serves the issue its branch binds it to, whatever it closes.
        bound = self.read(closing_answer("o/r", 26, []), self.issue(36), pull=self.OPENED, opener=(12, "Bot"), opened=self.MADE)
        self.assertEqual([t["id"] for t in bound], ["issue:36"])

    def test_what_cannot_be_read_whole_builds_no_task(self):  # decision 0110
        other_base = {"number": 26, "base": {"ref": "dev", "repo": {"full_name": "o/r", "default_branch": "main"}}}
        for why, found, given in (
                ("a closing list read short", [closing_answer("o/r", 26, [7], total=11)], {}),
                ("another repo's issue", [closing_answer("o/r", 26, [7], elsewhere="o/other")], {}),
                ("a base with no closing reference", [], {"pull": other_base}),
                ("a branch that binds nothing readable", [], {"pull": self.OPENED, "opener": (12, "Bot"), "opened": None}),
                ("closing another than the bound one", [closing_answer("o/r", 26, [7])],
                 {"pull": self.OPENED, "opener": (12, "Bot"), "opened": self.MADE}),
                ("an issue that fails", [closing_answer("o/r", 26, [7]), self.issue(7, status=404)], {}),
                ("a pull request listed as an issue", [closing_answer("o/r", 26, [7]), self.issue(7, pull=True)], {}),
                ("a body of no text", [closing_answer("o/r", 26, [7]), self.issue(7, 3)], {}),
                ("an answer of no object", [closing_answer("o/r", 26, [7]), dict(self.issue(7), response={"status": 200, "headers": {}, "body": []})], {}),
                ("an issue no one opened", [closing_answer("o/r", 26, [7]), self.bare(7)], {})):
            with self.subTest(why), self.assertRaises(github.Unanswered):
                self.read(*found, **given)
        answered = self.issue(7)
        answered["response"]["body"]["number"] = 8
        with self.assertRaises(github.Unanswered):
            self.read(closing_answer("o/r", 26, [7]), answered)


def thread_text(ident: str, body="It reads the head before the push.", opened=None, number: int = 26, repo: str = "o/r",
                **change) -> dict:
    """An exchange of the texts port's read of one review thread by its id: its pull request and its first comment. No
    trial has recorded a thread's first comment with its body yet; the shape is the threads query's (P-43) with it."""
    login, account, kind = opened or LENS
    node = {"__typename": "PullRequestReviewThread", "id": ident,
            "pullRequest": {"number": number, "repository": {"nameWithOwner": repo}},
            "comments": {"nodes": [{"body": body, "replyTo": None, "lastEditedAt": None,
                                    "author": {"__typename": kind, "login": login, "databaseId": account}}]}}
    node.update(change)
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {},
                        "body": {"query": texts.THREAD, "variables": {"id": ident}}},
            "response": {"status": 200, "headers": {}, "body": {"data": {"node": node}}}}


class FindingTexts(unittest.TestCase):
    PULL = {"number": 26, "base": {"ref": "main", "repo": {"full_name": "o/r", "default_branch": "main"}}}

    def read(self, threads, *found, lens="pr-review", pull=None, permissions=None):
        self.router = router = Router(github.Replay(list(found)), permissions or {"don-petry": "admin"})
        accounts = timeline.Accounts(router, "o/r", MACHINE, {LENS[1:]: "pr-review", (5, "Bot"): "qa-lead"})
        self.sent = sent = []

        class Kept:
            def send(self, req):
                sent.append(req["path"])
                return router.send(req)
        said = texts.findings(Kept(), pull or self.PULL, accounts, lens, threads)
        self.assertEqual(router.replay._left, [])
        return said

    def test_a_lenss_own_words_on_each_thread_asked_for_are_read_as_a_text(self):  # issue 856
        # A later review rules on what its Lens said before only if it is shown it. The first comment of each thread
        # asked for is read by the thread's id, in the order given, as a text of that Lens's: data a Task carries
        # under its writer's trust, never a fact and never a code.
        said = self.read(["PRRT_9", "PRRT_7"], thread_text("PRRT_9", "The file is not in the head."),
                         thread_text("PRRT_7", "A second\nFinding."))
        lens = {"kind": "lens", "name": "pr-review", "can_write": False}
        self.assertEqual(said, [{"id": "thread:PRRT_9", "by": lens, "body": "The file is not in the head."},
                                {"id": "thread:PRRT_7", "by": lens, "body": "A second\nFinding."}])
        self.assertTrue(all(task.readable_text(t) for t in said))
        # No thread asked for is no text, and nothing is asked of GitHub.
        self.assertEqual(self.read([]), [])
        # What it asks GitHub, word for word: the thread by its id, its pull request, and of its first comment the text,
        # what it replies to, whether it was edited and who made it. No trial has recorded this read.
        self.assertEqual(" ".join(texts.THREAD.split()), (
            "query TextsThread($id: ID!) { node(id: $id) { __typename ... on PullRequestReviewThread { id "
            "pullRequest { number repository { nameWithOwner } } comments(first: 1) { nodes { body replyTo { id } "
            "lastEditedAt author { __typename login ... on User { databaseId } ... on Bot { databaseId } } } } } } }"))

    def test_a_threads_text_that_is_not_its_lenss_own_on_this_pull_request_builds_no_task(self):  # issue 856
        # What cannot be read whole, or is not what was asked for, raises, so that no Task lists a Finding it does not
        # show: another pull request's thread or another repo's, a node that is no thread or another one, a first
        # comment that replies to another or that someone else wrote, another Lens's, and a body that is no text.
        gone = dict(thread_text("PRRT_7"), response={"status": 200, "headers": {}, "body": {"data": {"node": None}}})
        refused = dict(thread_text("PRRT_7"), response={"status": 200, "headers": {}, "body": {
            "data": {"node": thread_text("PRRT_7")["response"]["body"]["data"]["node"]}, "errors": [{"message": "x"}]}})
        failed = dict(thread_text("PRRT_7"), response=dict(thread_text("PRRT_7")["response"], status=502))

        def answering(body) -> dict:
            return dict(thread_text("PRRT_7"), response={"status": 200, "headers": {}, "body": body})

        def first(**change) -> dict:
            """The thread, its first comment changed; a field given as `...` is one GitHub's answer does not hold."""
            found = thread_text("PRRT_7")
            comment = found["response"]["body"]["data"]["node"]["comments"]["nodes"][0]
            comment.update(change)
            for name in [n for n, value in change.items() if value is ...]:
                del comment[name]
            return found
        for why, found in (("a thread that is gone", gone), ("an answer with errors", refused), ("a read that failed", failed),
                           ("a body that is no object", answering([])), ("data that is none", answering({"data": "unavailable"})),
                           ("a node that is no object", answering({"data": {"node": "PRRT_7"}})),
                           ("a number that is no whole number", thread_text("PRRT_7", number=26.0)),
                           ("a repository that is no object", thread_text("PRRT_7", pullRequest={"number": 26, "repository": "o/r"})),
                           ("a comment that is no object", thread_text("PRRT_7", comments={"nodes": [None]})),
                           ("a reply", first(replyTo={"id": "PRRC_1"})),
                           ("a reply to a legacy id", first(replyTo={"id": "MDE3OlB1bGxSZXF1ZXN0UmV2aWV3Q29tbWVudDE="})), ("a reply GitHub does not say it is not", first(replyTo=...)),
                           ("a reply to no comment", first(replyTo="PRRC_1")), ("a reply to nought", first(replyTo=0)),
                           # A reply or an edit GitHub gives in no form of its own is a read that failed (issue 974).
                           ("a reply to a comment of no id", first(replyTo={})), ("a reply to a null id", first(replyTo={"id": None})),
                           ("a reply to an empty id", first(replyTo={"id": ""})), ("a reply to a list", first(replyTo=[])),
                           ("a reply to an id that is a number", first(replyTo={"id": 17})),
                           ("a reply to an id of blanks", first(replyTo={"id": " "})),
                           ("a reply that hides an edit of no form", first(replyTo={"id": "PRRC_1"}, lastEditedAt=False)),
                           ("a reply that hides an author that cannot be read", first(replyTo={"id": "PRRC_1"}, author=None)),
                           ("an edit that hides a reply of no form", first(replyTo={}, lastEditedAt="2026-11-14T08:00:00Z")),
                           ("a reply to an id with more after it", first(replyTo={"id": "PRRC_1!"})),
                           ("an edit that hides a login GitHub never gives", first(lastEditedAt="2026-11-14T08:00:00Z", author={
                               "__typename": "User", "login": "pr-review[bot]", "databaseId": 4242})),
                           ("an edited comment", first(lastEditedAt="2026-11-14T08:00:00Z")),
                           ("an edit GitHub does not say never was", first(lastEditedAt=...)),
                           ("an edit at no time", first(lastEditedAt=0)), ("an edit that is a flag", first(lastEditedAt=False)),
                           ("an edit at an empty time", first(lastEditedAt="")), ("an edit at no time GitHub gives", first(lastEditedAt="never")),
                           ("an edit that is a list", first(lastEditedAt=[])),
                           ("an edit time with more after it", first(lastEditedAt="2026-11-14T08:00:00Zjunk")),
                           ("an edit on no day of the calendar", first(lastEditedAt="2026-02-30T08:00:00Z")),
                           ("an edit at no hour", first(lastEditedAt="2026-11-14T99:00:00Z")),
                           ("an edit time not written out whole", first(lastEditedAt="2026-1-5T8:0:0Z")),
                           # An author GitHub gives as none, a deleted account's, is refused as the facts' read of the
                           # same thread refuses it, before any text is asked for: a read that failed, as it was.
                           ("an author that is none", first(author=None)), ("no author", first(author=...)),
                           ("another pull request's", thread_text("PRRT_7", number=27)),
                           ("another repo's", thread_text("PRRT_7", repo="o/other")),
                           ("a node that is no thread", thread_text("PRRT_7", __typename="PullRequestReviewComment")),
                           ("another thread", thread_text("PRRT_7", id="PRRT_8")),
                           ("no pull request", thread_text("PRRT_7", pullRequest=None)),
                           ("no comment", thread_text("PRRT_7", comments={"nodes": []})),
                           ("comments that are no list", thread_text("PRRT_7", comments=None)),
                           ("comment nodes that are no list", thread_text("PRRT_7", comments={"nodes": 3})),
                           ("a number that is a flag", thread_text("PRRT_7", number=True)),
                           ("a person's", thread_text("PRRT_7", opened=PERSON)),
                           ("another App's", thread_text("PRRT_7", opened=APP)),
                           # The Lens's name is no proof: a person, or an App no configuration holds, may show it.
                           ("a person's under the Lens's name", thread_text("PRRT_7", opened=("pr-review", 4242, "User"))),
                           ("an App's under the Lens's name", thread_text("PRRT_7", opened=("pr-review", 4343, "Bot"))),
                           ("a person's under the Lens App's number", thread_text("PRRT_7", opened=("don-petry", LENS[1], "User"))),
                           ("another Lens's", thread_text("PRRT_7", opened=("qa-lead", 5, "Bot"))),
                           ("a body that is none", thread_text("PRRT_7", None)),
                           ("a body of nothing", thread_text("PRRT_7", "")),
                           ("a body that is no text", thread_text("PRRT_7", 3))):
            with self.subTest(why), self.assertRaises(github.Unanswered) as raised:
                self.read(["PRRT_7"], found)
            # What GitHub says, and is not the Lens's own unedited first comment, is the thread's own state, told
            # apart from a read that failed: anyone who can write can make it, and it must not pass for the Factory's.
            own_state = why in ("a reply", "a reply to a legacy id", "an edited comment", "a person's", "another App's", "another Lens's",
                                "a person's under the Lens's name", "an App's under the Lens's name",
                                "a person's under the Lens App's number")
            self.assertIs(type(raised.exception), texts.NotOwn if own_state else github.Unanswered, why)
            # Whose words they are is told by the account alone: no one's write access is asked for it (issue 974).
            self.assertEqual(self.router.asked, [], why)
        # A pull request numbered 1 is not the one a number given as a flag names.
        with self.assertRaises(github.Unanswered):
            self.read(["PRRT_7"], thread_text("PRRT_7", number=True), pull=dict(self.PULL, number=1))
        # Words are read as a Lens's only where a Lens is named: with none, nothing is asked of GitHub.
        for lens in (None, "", 7):
            with self.subTest(lens=lens):
                with self.assertRaises(github.Unanswered) as raised:
                    self.read(["PRRT_7"], lens=lens)
                self.assertIs(type(raised.exception), github.Unanswered)
                self.assertEqual(self.sent, [])
        # A User's login GitHub never gives is a read that was wrong, as the facts' reader takes it.
        with self.assertRaises(github.Unanswered) as raised:
            self.read(["PRRT_7"], thread_text("PRRT_7", opened=("pr-review[bot]", 4242, "User")))
        self.assertIs(type(raised.exception), github.Unanswered)
        # A person's comment is refused as the thread's own state though their write access could not be read.
        with self.assertRaises(texts.NotOwn):
            self.read(["PRRT_7"], thread_text("PRRT_7", opened=PERSON), permissions={"don-petry": "missing"})
        self.assertEqual(self.router.asked, [])
        self.assertTrue(issubclass(texts.NotOwn, github.Unanswered))
        # The Lens asked for is the one whose words they must be: its own thread is another's to any other Lens.
        with self.assertRaises(github.Unanswered):
            self.read(["PRRT_7"], thread_text("PRRT_7"), lens="qa-lead")
        # A list that names a thread twice, an id that is none GitHub gives, or more than the port reads: nothing is asked.
        for threads in (["PRRT_7", "PRRT_7"], ["PRRT 7"], ["a/b"], [""], [7], "PR_7", ("PRRT_7",), None, ["a" * 101],
                        ["PRRT_%d" % i for i in range(texts.THREADS + 1)]):
            with self.subTest(threads=threads):
                with self.assertRaises(github.Unanswered):
                    self.read(threads)
                self.assertEqual(self.sent, [])
        self.assertEqual(len(self.read(["a" * 100], thread_text("a" * 100))), 1)
        # As many as it reads are read.
        most = ["PRRT_%d" % i for i in range(texts.THREADS)]
        self.assertEqual(len(self.read(most, *[thread_text(i) for i in most])), texts.THREADS)
        self.assertEqual(self.sent, ["/graphql"] * texts.THREADS)


class Acceptance(unittest.TestCase):
    PULL = {"number": 26, "base": {"ref": "main", "repo": {"full_name": "o/r", "default_branch": "main"}}}
    OPENER = (12, "Bot")      # a fixture App of the Role that opens pull requests; no Role does in slice 1
    OPENED = dict(PULL, user={"login": "combsmith-sf-dev-lead[bot]", "id": 12, "type": "Bot"},
                  head={"ref": "factory-work/issue-36-1", "repo": {"full_name": "o/r"}})

    def read(self, *found, pull=None, opener=None, opened=None, cut=False, named=False):
        """`acceptance.read`'s answer, or with `cut` `acceptance.bounded`'s, which says the cut too; with `named`, all of
        `acceptance.bounded`'s, which says whether another issue is named as well."""
        router = Router(github.Replay(list(found)), {"don-petry": "admin", "reader": "read"})
        got = (acceptance.bounded if cut or named else acceptance.read)(
            router, pull or self.PULL, timeline.Accounts(router, "o/r", MACHINE, {}), opener,
            opened if opened is not None else NOT_OPENED)
        return got if named or not cut else got[:3]

    def opened(self, *found, ref="factory-work/issue-36-1", user=None, repo="o/r", opener=OPENER, made=None, cut=False,
               named=False):
        """What the pull request the opener's App opened on branch `ref` reads as, its opening Runs' records `made`."""
        pull = dict(self.OPENED, head={"ref": ref, "repo": {"full_name": repo}})
        if user is not None:
            pull["user"] = user
        return self.read(*found, pull=pull, opener=opener, opened=made, cut=cut, named=named)

    def test_the_role_that_opens_pull_requests_is_the_configurations(self):  # issue 342
        # The opening Runs are read for the Role the configuration names for open-pull-request: none in slice 1.
        kernel = json.loads((ROOT / "config" / "defaults.json").read_text())
        self.assertIsNone(facts.opener_role(kernel))
        named = dict(kernel, issues=dict(kernel["issues"], intents=dict(kernel["issues"]["intents"], **{
            "open-pull-request": {"role": "dev-lead", "app": "combsmith-sf-dev-lead"}})))
        self.assertEqual(facts.opener_role(named), "dev-lead")

    def test_a_pull_request_the_factory_opens_is_bound_by_its_opening_run_as_well(self):  # issue 342
        # The opening Run's own applied/1 names the pull request it opened. Where one names it, the Run's issue and the
        # branch's must agree; where none names it, the branch alone binds it, since the writer lands in slice 2.
        made = lambda named=(), unreadable=(), whole=True: {"named": {26: list(named)}, "unreadable": set(unreadable),
                                                           "whole": whole}
        reads = (closing_answer("o/r", 26, []), issue_answer("o/r", 36), issue_timeline("o/r", 36, []))
        for given in (made(), made([("r_01JA7Q", 36)]), dict(made(), named={27: [("r_01JA7Q", 37)]})):
            self.assertEqual(self.opened(*reads, made=given), (None, True), given)
        # The other side, each not read whole: a Run of another issue names it, or two Runs do; an opening Run that
        # cannot be read or has not finished, of the branch's issue or any other, since it may be the one that opened
        # this pull request on another issue's branch; a list of them not read whole.
        for given in (made([("r_01JA7Q", 37)]), made([("r_01JA7Q", 36), ("r_01JA7R", 36)]), made(unreadable=[36]),
                      made(unreadable=[7]), made([("r_01JA7Q", 36)], unreadable=[7]), made(whole=False)):
            self.assertEqual(self.opened(made=given), (None, False), given)
        # With no record handed in at all, the opener's pull request is never bound: a caller cannot leave it out.
        self.assertIs(acceptance.bound(dict(self.OPENED, head={"ref": "factory-work/issue-36-1",
                                                               "repo": {"full_name": "o/r"}}), self.OPENER), False)
        # A person's pull request is read by its closing references, whatever the opening Runs recorded.
        self.assertEqual(self.read(closing_answer("o/r", 26, []), opened=made([("r_01JA7Q", 37)])), (None, True))

    def test_the_facts_name_the_issue_the_factory_opened_a_pull_request_for(self):  # issue 823
        # The opener's own pull request, on the Factory's branch in the repo itself: the issue its branch names, where
        # its opening Run names it for that issue, and where none names it yet (the writer lands in slice 2).
        made = lambda named=(), **over: dict({"named": {26: list(named)}, "unreadable": set(), "whole": True}, **over)
        for given in (made([("r_01JA7Q", 36)]), made(), NOT_OPENED):
            self.assertEqual(acceptance.opened_for(self.OPENED, self.OPENER, given), 36, given)
        # The number is the branch's own, whichever issue it names and however many were opened for it.
        other = dict(self.OPENED, head={"ref": "factory-work/issue-1207-3", "repo": {"full_name": "o/r"}})
        self.assertEqual(acceptance.opened_for(other, self.OPENER, made([("r_01JA7Q", 1207)])), 1207)
        # No issue: another account's pull request, a person's on a branch of the Factory's shape among them; and
        # anyone's while no Role opens pull requests.
        person = dict(self.OPENED, user={"login": "don-petry", "id": 1, "type": "User"})
        for pull_, opener in ((person, self.OPENER), (dict(self.OPENED, user={"id": 13, "type": "Bot"}), self.OPENER),
                              (self.OPENED, None), (person, None)):
            self.assertIsNone(acceptance.opened_for(pull_, opener, made([("r_01JA7Q", 36)])), (pull_["user"], opener))
        # Nor where it cannot be told, which `read` gives as not whole: None, and never the False `bound` says it by,
        # which is no number. A branch of another shape or another repo; a Run of another issue that names it, or two;
        # an opening Run not read; the opener's account not known; no record handed in.
        elsewhere = dict(self.OPENED, head={"ref": "factory-work/issue-36-1", "repo": {"full_name": "o/fork"}})
        untold = ((dict(self.OPENED, head=dict(self.OPENED["head"], ref="fix/a-thing")), self.OPENER, made()),
                  (elsewhere, self.OPENER, made()), (self.OPENED, self.OPENER, made([("r_01JA7Q", 37)])),
                  (self.OPENED, self.OPENER, made([("r_01JA7Q", 36), ("r_01JA7R", 36)])),
                  (self.OPENED, self.OPENER, made(unreadable={7})), (self.OPENED, self.OPENER, made(whole=False)),
                  (self.OPENED, acceptance.UNTOLD, made()), (self.OPENED, self.OPENER, None))
        for pull_, opener, given in untold:
            self.assertIs(acceptance.bound(pull_, opener, given), False, given)
            self.assertIsNone(acceptance.opened_for(pull_, opener, given), given)

    def test_the_bound_issues_lookup_is_read_under_the_controllers_grant(self):
        # P-54: the token narrowed to issues: read reads the lookup, GitHub names that permission as what it accepts, and
        # labelled() reads the answer. The canary is public, so the metadata: read token is answered too; a private repo
        # stays open until a private Consumer repo exists (slice 3).
        found = exchanges("P-54")
        minted, read = found[0], found[1]
        self.assertEqual(minted["request"]["body"]["permissions"], {"issues": "read"})
        self.assertEqual(read["response"]["status"], 200)
        self.assertEqual(read["response"]["headers"]["x-accepted-github-permissions"], "issues=read")
        self.assertEqual(found[3]["request"]["body"]["permissions"], {"metadata": "read"})
        repo = read["request"]["call"].split("/repos/")[1].split("/issues/")[0]
        for at in (1, 4):
            self.assertIs(acceptance.labelled(replay("P-54", at), repo, 42), False)
        self.assertEqual([n["name"] for n in read["response"]["body"]["labels"]], ["question"])

    def test_a_pull_request_the_factory_opens_is_bound_to_the_issue_its_branch_names(self):  # issue 295
        asks = [label_event("labeled")]
        # Its closing references may leave the bound issue out: the ask is read from the issue its branch names.
        self.assertEqual(self.opened(closing_answer("o/r", 26, []), issue_answer("o/r", 36),
                                     issue_timeline("o/r", 36, [])), (None, True))
        self.assertEqual(self.opened(closing_answer("o/r", 26, []), issue_answer("o/r", 36, labelled=True),
                                     issue_timeline("o/r", 36, asks)), (None, False))
        # Or name it, and nothing is read twice.
        self.assertEqual(self.opened(closing_answer("o/r", 26, [36]), issue_timeline("o/r", 36, [])), (None, True))
        self.assertEqual(self.opened(closing_answer("o/r", 26, [36], labelled=[36]), issue_timeline("o/r", 36, asks)),
                         (None, False))
        # Removing "Closes" removes no ask: the issue its branch names still asks.
        self.assertEqual(self.opened(closing_answer("o/r", 26, []), issue_answer("o/r", 36, labelled=True),
                                     issue_timeline("o/r", 36, asks)), (None, False))
        # The bound issue's labels and timeline must agree, as a closing issue's must.
        self.assertEqual(self.opened(closing_answer("o/r", 26, []), issue_answer("o/r", 36, labelled=True),
                                     issue_timeline("o/r", 36, [])), (None, False))
        # A bound issue that is a pull request, or that cannot be read, is refused, its timeline never read.
        for answer in (issue_answer("o/r", 36, pull=True), issue_answer("o/r", 36, status=404)):
            with self.assertRaises(github.Unanswered):
                self.opened(closing_answer("o/r", 26, []), answer, issue_timeline("o/r", 36, []))
        odd = issue_answer("o/r", 36)
        odd["response"]["body"]["labels"] = [{"name": None}]
        other = issue_answer("o/r", 36)
        other["response"]["body"]["number"] = 37
        for answer in (odd, other):
            with self.assertRaises(github.Unanswered):
                self.opened(closing_answer("o/r", 26, []), answer, issue_timeline("o/r", 36, []))

    def test_closing_references_that_name_another_issue_than_the_bound_one_are_not_whole(self):  # issue 295
        for issues in ([37], [36, 37], [37, 36]):
            self.assertEqual(self.opened(closing_answer("o/r", 26, issues)), (None, False), issues)
        # Nor are closing references read short.
        self.assertEqual(self.opened(closing_answer("o/r", 26, [36], total=11)), (None, False))
        self.assertEqual(self.opened(closing_answer("o/r", 26, [36], elsewhere="o/other")), (None, False))

    def test_closing_references_that_name_another_issue_than_the_bound_one_say_so(self):  # issue 1185
        # Another number, another repo, or a count above one, past the page read too: GitHub lists an issue once, so a
        # bound pull request's closing references name another issue, and the facts say so, for a person to be called.
        named = (([37], None, None), ([36, 37], None, None), ([37, 36], None, None), ([36], None, "o/other"),
                 ([36], 2, None), ([36] * 10, 11, None), ([], 2, None), ([37], 0, None), ([36, 37], 1, None))
        for issues, total, elsewhere in named:
            got = self.opened(closing_answer("o/r", 26, issues, total=total, elsewhere=elsewhere), named=True)
            self.assertEqual(got, (None, False, False, True), (issues, total, elsewhere))
        # The other side: the bound issue alone, or none; a count GitHub has not caught up with, one beside no issue;
        # a person's pull request, which keeps the closing references' reading, whatever they name.
        for issues, total, reads, whole in (([36], None, (issue_timeline("o/r", 36, []),), True),
                                            ([], None, (issue_answer("o/r", 36), issue_timeline("o/r", 36, [])), True),
                                            ([], 1, (), False), ([36], 0, (), False)):
            got = self.opened(closing_answer("o/r", 26, issues, total=total), *reads, named=True)
            self.assertEqual(got, (None, whole, False, False), (issues, total))
        self.assertEqual(self.read(closing_answer("o/r", 26, [36], total=11), named=True), (None, False, False, False))
        # GitHub's answer in another shape names no issue it can tell.
        for refs in (None, [], {"totalCount": "2", "nodes": []}, {"totalCount": 1, "nodes": [None]},
                     {"totalCount": 1, "nodes": [{"number": "37", "repository": {"nameWithOwner": "o/r"}}]},
                     {"totalCount": 1, "nodes": [{"number": 37, "repository": None}]},
                     {"totalCount": 1, "nodes": [{"number": 36, "repository": {"nameWithOwner": ""}}]},
                     {"totalCount": 1, "nodes": [{"number": 0, "repository": {"nameWithOwner": "o/r"}}]},
                     {"totalCount": 1, "nodes": [{"number": True, "repository": {"nameWithOwner": "o/r"}}]},
                     {"totalCount": 1, "nodes": 1}, {"totalCount": True, "nodes": None}):
            self.assertIs(acceptance.another(refs, "o/r", 36), False, refs)
        # One it cannot read does not hide the next (Carbon); an opener's pull request bound to nothing names none.
        other = {"number": 37, "repository": {"nameWithOwner": "o/r"}}
        self.assertIs(acceptance.another({"totalCount": 1, "nodes": [None, other]}, "o/r", 36), True)
        self.assertEqual(self.opened(ref="factory/issue-36-1", named=True), (None, False, False, False))

    def test_a_branch_of_another_shape_binds_nothing_and_the_openers_pull_request_is_not_whole(self):  # issue 295
        for ref in ("factory-work/issue-036-1", "factory-work/issue-36-01", "factory-work/issue-0-1",
                    "factory-work/issue-36-0", "factory-work/issue-36", "factory-work/issue-36-1-2",
                    "factory-work/issue-36-1/x", "factory-work/issue-36-1\n", " factory-work/issue-36-1",
                    "factory/issue-36-1", "factory-work/issue-\u0663-1", "", None, 36):
            self.assertEqual(self.opened(ref=ref), (None, False), ref)
        # Nor does a branch of the Factory's shape in another repo.
        self.assertEqual(self.opened(repo="o/fork"), (None, False))
        self.assertEqual(self.read(pull=dict(self.OPENED, head={"ref": "factory-work/issue-36-1"}),
                                   opener=self.OPENER), (None, False))
        # The count is any whole number from 1.
        self.assertEqual(self.opened(closing_answer("o/r", 26, [36]), issue_timeline("o/r", 36, []),
                                     ref="factory-work/issue-36-12"), (None, True))

    def test_a_pull_request_no_opener_opened_keeps_its_closing_references(self):  # issue 295, decision 0047
        # A person's, on a branch of the Factory's shape or not, and every one in slice 1, where no Role opens one: the
        # issues it closes say what it serves, and the branch says nothing.
        person = {"login": "don-petry", "id": MAINTAINER, "type": "User"}
        for user, opener in ((person, self.OPENER), (None, None), ({"login": "x", "id": 12, "type": "User"},
                                                                   self.OPENER),
                             ({"login": "another-app[bot]", "id": 99, "type": "Bot"}, self.OPENER)):
            self.assertEqual(self.opened(closing_answer("o/r", 26, []), user=user, opener=opener), (None, True))
            self.assertEqual(self.opened(closing_answer("o/r", 26, [37]), issue_timeline("o/r", 37, []), user=user,
                                         opener=opener), (None, True))
            self.assertEqual(self.opened(closing_answer("o/r", 26, [37], labelled=[37]),
                                         issue_timeline("o/r", 37, [label_event("labeled")]), user=user,
                                         opener=opener), (None, False))
        # Where the Role that opens pull requests is named but its App cannot be told, one on a branch of that shape
        # could be the Factory's: not whole. Any other keeps its closing references.
        self.assertEqual(self.opened(user=person, opener=acceptance.UNTOLD), (None, False))
        self.assertEqual(self.opened(closing_answer("o/r", 26, []), ref="fix/x", user=person,
                                     opener=acceptance.UNTOLD), (None, True))

    def asked(self, events, listed=True):
        """What one closing issue with these label events, and the label GitHub lists or not, reads as."""
        return self.read(closing_answer("o/r", 26, [36], labelled=[36] if listed else []),
                         issue_timeline("o/r", 36, events))

    def test_an_issue_asks_for_a_contract_only_by_a_persons_label(self):
        # The Maintainer's rule of 2026-10-21 (decision 0047): a pull request that closes no issue, or one whose issue
        # carries no factory:contract a person placed, asks for none, and acceptance is null and read whole.
        self.assertEqual(self.read(closing_answer("o/r", 26, [])), (None, True))
        self.assertEqual(self.asked([], listed=False), (None, True))
        self.assertEqual(self.asked([label_event("labeled", label="bug")], listed=False), (None, True))
        # A person's label asks: the contract is then read, which adapters/contract.py, not built, holds; not whole.
        self.assertEqual(self.asked([label_event("labeled")]), (None, False))
        # Only a person ends what a person placed (L-17): removed by an App or the machine user, it still asks.
        later = "2026-10-21T16:01:00Z"
        self.assertEqual(self.asked([label_event("labeled"), label_event("unlabeled", at=later)], listed=False),
                         (None, True))
        for actor in (APP, (APPROVER,) + MACHINE):
            self.assertEqual(self.asked([label_event("labeled"), label_event("unlabeled", actor, at=later)],
                                        listed=False), (None, False), actor)
        # Placed by an App, the machine user, a reader, or an App with a person's token, it asks for nothing.
        for event in (label_event("labeled", APP), label_event("labeled", (APPROVER,) + MACHINE),
                      label_event("labeled", ("reader", 8, "User")), label_event("labeled", via={"id": 77, "slug": "x"})):
            self.assertEqual(self.asked([event]), (None, True), event)
        # Placed again by an App over a person's, the person's placement stands; after a person removed it, an App's
        # placement asks for nothing.
        self.assertEqual(self.asked([label_event("labeled"), label_event("labeled", APP, at=later)]), (None, False))
        self.assertEqual(self.asked([label_event("labeled"), label_event("unlabeled", at=later),
                                     label_event("labeled", APP, at="2026-10-21T16:02:00Z")]), (None, True))
        # A person's placement and removal in the same second read as placed, the reading that asks.
        self.assertEqual(self.asked([label_event("labeled"), label_event("unlabeled")], listed=False), (None, False))
        # Of two closing issues, one that asks is enough.
        self.assertEqual(self.read(closing_answer("o/r", 26, [36, 37], labelled=[37]), issue_timeline("o/r", 36, []),
                                   issue_timeline("o/r", 37, [label_event("labeled")])), (None, False))

    def test_a_label_event_that_names_no_label_is_refused(self):
        # It could be the contract label's placement or removal: refused, as timeline.label_events refuses it.
        for label in (None, {}, {"name": ""}, {"name": 7}, "factory:contract"):
            event = dict(label_event("labeled"), label=label)
            with self.assertRaises(github.Unanswered, msg=label):
                self.asked([event], listed=False)

    def test_an_issue_whose_labels_and_timeline_disagree_or_are_short_is_not_whole(self):
        # GitHub lists the label, but no event placed it (renamed into the name, or placed out of sight); or the
        # timeline says it stands and GitHub lists none.
        self.assertEqual(self.asked([], listed=True), (None, False))
        self.assertEqual(self.asked([label_event("labeled", APP)], listed=False), (None, False))
        short = issue_timeline("o/r", 36, {"message": "not a list"})
        short["request"]["call"] = "GET /repos/o/r/issues/36/timeline?per_page=100&page=2"
        self.assertEqual(self.read(closing_answer("o/r", 26, [36]), issue_timeline("o/r", 36, [], more=True), short),
                         (None, False))

    def test_a_bound_issues_timeline_is_read_to_ten_pages_and_past_them_is_not_whole(self):  # issue 986, decision 0234
        # Anyone can comment on the issue a pull request closes, so its timeline is read as the issues port reads an
        # issue's: ten pages that end there are whole; a tenth that names an eleventh is not, and the eleventh, which
        # would end the list, is never asked.
        nxt = '<https://x>; rel="next"'

        def pages(count, last_more):
            later = [rest_answer("/repos/o/r/issues/36/timeline?per_page=100&page=%d" % n,
                                 [label_event("labeled", label="bug")], nxt if n < count or last_more else "")
                     for n in range(2, count + 1)]
            return [closing_answer("o/r", 26, [36]), issue_timeline("o/r", 36, [], more=True)] + later
        self.assertEqual(timeline.BOUND, 10)
        self.assertEqual(self.read(*pages(10, False)), (None, True))
        eleventh = rest_answer("/repos/o/r/issues/36/timeline?per_page=100&page=11", [])
        replay = github.Replay(pages(10, True) + [eleventh])
        router = Router(replay, {"don-petry": "admin"})
        self.assertEqual(acceptance.read(router, self.PULL, timeline.Accounts(router, "o/r", MACHINE, {}), None,
                                         NOT_OPENED), (None, False))
        self.assertEqual([asked[1] for asked, _ in replay._left], [eleventh["request"]["call"].split(" ", 1)[1]])
        # The cut is said, beside not whole; ten pages that end there are no cut.
        self.assertEqual(self.read(*pages(10, True), cut=True), (None, False, True))
        self.assertEqual(self.read(*pages(10, False), cut=True), (None, True, False))
        # The issue a Factory pull request's branch binds it to is read so too, with no closing reference to it.
        bound = [closing_answer("o/r", 26, []), issue_answer("o/r", 36)] + pages(10, True)[1:]
        self.assertEqual(self.opened(*bound, cut=True), (None, False, True))
        # A cut behind an issue that asks, or one read short, is still said: every issue is read (Astra, Muse).
        later = [closing_answer("o/r", 26, [35, 36], labelled=[35]), issue_timeline("o/r", 35, [label_event("labeled")])]
        self.assertEqual(self.read(*later + pages(10, True)[1:], cut=True), (None, False, True))
        short = issue_timeline("o/r", 35, {"message": "not a list"})
        self.assertEqual(self.read(closing_answer("o/r", 26, [35, 36]), short, *pages(10, True)[1:], cut=True),
                         (None, False, True))
        self.assertEqual(self.read(*later + pages(10, False)[1:], cut=True), (None, False, False))
        # So is a cut behind a closing list read short, here by a reference to another repo's issue (Muse).
        elsewhere = closing_answer("o/r", 26, [36, 37])
        elsewhere["response"]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"][1][
            "repository"]["nameWithOwner"] = "o/other"
        self.assertEqual(self.read(elsewhere, *pages(10, True)[1:], cut=True), (None, False, True))
        self.assertEqual(self.read(elsewhere, *pages(10, False)[1:], cut=True), (None, False, False))
        # A read short within the bound is no cut.
        self.assertEqual(self.read(closing_answer("o/r", 26, [35]), short, cut=True), (None, False, False))
        # And a cut before an issue read whole stays said.
        first = [closing_answer("o/r", 26, [36, 37])] + pages(10, True)[1:] + [issue_timeline("o/r", 37, [])]
        self.assertEqual(self.read(*first, cut=True), (None, False, True))

    def test_closing_references_are_whole_only_of_this_repo_and_every_one_counted(self):
        self.assertIn("closingIssuesReferences(first: 10)", acceptance.QUERY)
        self.assertEqual(self.read(closing_answer("o/r", 26, [36], total=11)), (None, False))
        self.assertEqual(self.read(closing_answer("o/r", 26, [36], elsewhere="o/other")), (None, False))
        self.assertEqual(self.read(closing_answer("o/r", 26, [36, 36]), issue_timeline("o/r", 36, [])), (None, False))
        many = closing_answer("o/r", 26, [36])
        many["response"]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"][0]["labels"] \
            = {"totalCount": 51, "nodes": []}
        self.assertEqual(self.read(many), (None, False))
        # A label count that is no count is not read whole, though True equals one.
        boolean = closing_answer("o/r", 26, [36], labelled=[36])
        boolean["response"]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"][0][
            "labels"]["totalCount"] = True
        self.assertEqual(self.read(boolean), (None, False))
        for broken in ({"number": 0}, {"number": True}, {"number": "36"}, "36"):
            found = closing_answer("o/r", 26, [36])
            found["response"]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"] = [broken]
            with self.assertRaises(github.Unanswered, msg=broken):
                self.read(found)
        for refs in (None, {"totalCount": None, "nodes": []}, {"totalCount": 0, "nodes": None},
                     {"totalCount": True, "nodes": closing_answer("o/r", 26, [36])["response"]["body"]["data"][
                         "repository"]["pullRequest"]["closingIssuesReferences"]["nodes"]}):
            found = closing_answer("o/r", 26, [])
            found["response"]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"] = refs
            self.assertEqual(self.read(found), (None, False), refs)
        # A shape GitHub does not give is refused, never let through as another error.
        for shape in ({"data": "x"}, {"data": {"repository": []}}, {"data": {"repository": {"pullRequest": "x"}}}):
            odd = closing_answer("o/r", 26, [])
            odd["response"]["body"] = shape
            with self.assertRaises(github.Unanswered, msg=shape):
                self.read(odd)
        stringly = closing_answer("o/r", 26, [36])
        stringly["response"]["body"]["data"]["repository"]["pullRequest"]["closingIssuesReferences"]["nodes"][0][
            "repository"] = "o/r"
        self.assertEqual(self.read(stringly), (None, False))
        whole_body = closing_answer("o/r", 26, [])["response"]["body"]
        for status, answer_body in ((502, None), (502, whole_body), (200, {"errors": [{"message": "x"}]})):
            failed = closing_answer("o/r", 26, [])
            failed["response"].update(status=status, body=answer_body)
            with self.assertRaises(github.Unanswered, msg=status):
                self.read(failed)

    def test_a_pull_request_to_another_base_than_the_default_is_not_read_whole_on_its_contract(self):
        # trials/P-33.json: a pull request to a base that is not the default branch carries no closing reference at
        # all, so whether its issue asks cannot be read.
        for base in ({"ref": "release", "repo": {"full_name": "o/r", "default_branch": "main"}},
                     {"ref": "main", "repo": {"full_name": "o/r"}}, {"repo": {"full_name": "o/r"}}):
            self.assertEqual(self.read(pull={"number": 26, "base": base}), (None, False), base)

    def test_every_intent_a_lifecycle_runs_is_ruled_on_whether_it_asks_for_a_contract(self):
        # Decision 0047: an issue asks by its item's Intent only for `fix` or `implement`, which no Lifecycle runs.
        # Every Intent a Lifecycle runs is named here, none of them one that asks: a new one fails here until it is
        # ruled whether it asks, and the port reads it if it does.
        from kernel import issue
        self.assertEqual(set(issue.INTENTS) | set(records.ON_PULL_REQUEST),
                         {"investigate-issue", "judge-readiness", "open-pull-request", "review-change", "fix-findings",
                          "adjudicate-findings", "issue-approval", "resolve-thread",
                          "enqueue-merge", "dequeue-merge"})


def thread_node(ident: str, opened=PERSON, at: str = "2026-10-21T16:18:57Z", resolved_by=None) -> dict:
    """A review thread as the port's query asks it. No trial has recorded a thread's author, time or resolver yet (P-43
    recorded only its path and state); the pending test below reads the first that does."""
    login, account, kind = opened
    node = {"id": ident, "isResolved": resolved_by is not None,
            "resolvedBy": None if resolved_by is None else {"login": resolved_by[0], "databaseId": resolved_by[1]},
            "comments": {"nodes": [{"createdAt": at, "author": {"__typename": kind, "login": login,
                                                                 "databaseId": account}}]}}
    return node


NOTHING = ({}, True)      # no Lens recorded a thread on the pull request (adapters/applied.recorded)
NOT_OPENED = {"named": {}, "unreadable": set(), "whole": True}    # no opening Run recorded a pull request (issue 342)


def threads_answer(repo: str, number: int, nodes: list, total=None, after=None, cursor=None) -> dict:
    """An exchange of the port's threads query, in the page shape P-43 recorded for review threads."""
    owner, name = repo.split("/")
    asked = {"query": threads.QUERY, "variables": {"owner": owner, "name": name, "number": number, "after": after}}
    page = {"hasNextPage": cursor is not None, "endCursor": cursor}
    listed = {"totalCount": len(nodes) if total is None else total, "pageInfo": page, "nodes": nodes}
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
            "response": {"status": 200, "headers": {},
                         "body": {"data": {"repository": {"pullRequest": {"reviewThreads": listed}}}}}}


class Threads(unittest.TestCase):
    PULL = {"number": 26, "base": {"repo": {"full_name": "o/r"}}}

    def read(self, *pages, permissions=None, kept=None):
        router = Router(github.Replay(list(pages)), permissions or {"don-petry": "admin", "outsider": "read"})
        accounts = timeline.Accounts(router, "o/r", MACHINE, {LENS[1:]: "coderabbit"})
        return threads.read(router, self.PULL, accounts, kept)

    def test_each_thread_is_read_with_who_opened_and_resolved_it_and_a_persons_is_human(self):
        kept = {}
        got, whole = self.read(threads_answer("o/r", 26, [
            thread_node("PRRT_1"), thread_node("PRRT_2", LENS, resolved_by=("don-petry", MAINTAINER)),
            thread_node("PRRT_3", APP), thread_node("PRRT_4", ("outsider", 7, "User")),
            thread_node("PRRT_5", (APPROVER,) + MACHINE)]), kept=kept)
        self.assertTrue(whole)
        # Each node is kept as GitHub gave it, for reconciliation (decision 0061).
        self.assertEqual(([n["id"] for n in kept["threads"][0]], kept["threads"][1]),
                         (["PRRT_1", "PRRT_2", "PRRT_3", "PRRT_4", "PRRT_5"], True))
        self.assertEqual(got[0], {"id": "PRRT_1", "resolved": False, "category": "human", "severity": None,
                                  "opened_by": {"kind": "human", "name": "don-petry", "can_write": True},
                                  "resolved_by": None, "opened_at": "2026-10-21T16:18:57Z", "ruling": None})
        # A Lens's thread has no category or severity as the port reads it: they are joined from its Finding record
        # (adapters/applied.py, decision 0038).
        self.assertEqual((got[1]["opened_by"], got[1]["category"], got[1]["severity"]),
                         ({"kind": "lens", "name": "coderabbit", "can_write": False}, None, None))
        self.assertEqual(got[1]["resolved_by"], {"kind": "human", "name": "don-petry", "can_write": True})
        self.assertEqual((got[2]["opened_by"]["kind"], got[2]["category"]), ("app", None))
        self.assertEqual((got[3]["opened_by"], got[3]["category"]),
                         ({"kind": "human", "name": "outsider", "can_write": False}, "human"))
        # The machine user is no person: its thread, as an App's, has no category.
        self.assertEqual((got[4]["opened_by"]["kind"], got[4]["category"]), ("machine_user", None))
        # A resolved thread GitHub names no resolver for, as when an App resolved it, is read with none: the Kernel
        # defers on that thread alone, never on the whole pull request.
        resolved, _ = self.read(threads_answer("o/r", 26, [dict(thread_node("PRRT_6", LENS), isResolved=True)]))
        self.assertEqual((resolved[0]["resolved"], resolved[0]["resolved_by"]), (True, None))

    def test_a_thread_that_cannot_be_read_is_refused(self):
        good = thread_node("PRRT_1")
        broken = [dict(good, id=""), dict(good, id=None), dict(good, isResolved=None), dict(good, comments={"nodes": []}),
                  dict(good, comments=None), dict(good, resolvedBy={"login": "don-petry", "databaseId": MAINTAINER}),
                  dict(good, isResolved=0),
                  dict(good, isResolved=1, resolvedBy={"login": "don-petry", "databaseId": MAINTAINER}),
                  thread_node("PRRT_1", at="yesterday"),
                  thread_node("PRRT_1", ("ghost", 1, "Mannequin")), thread_node("PRRT_1", ("don-petry", None, "User")),
                  thread_node("PRRT_1", ("x[bot]", 9, "User")), "PRRT_1", thread_node("PRRT_1")]
        broken[-1]["comments"]["nodes"][0]["author"] = None    # a deleted account, which GraphQL gives as null
        reply = thread_node("PRRT_1")
        reply["comments"]["nodes"][0]["replyTo"] = {"id": "PRRC_0"}
        broken.append(reply)
        for node in broken:
            with self.assertRaises(github.Unanswered, msg=node):
                self.read(threads_answer("o/r", 26, [node]))

    def test_threads_are_read_page_by_page_and_whole_only_when_every_one_was_read_once(self):
        one, two = [thread_node("PRRT_1")], [thread_node("PRRT_2")]
        first = threads_answer("o/r", 26, one, total=2, cursor="c1")
        got, whole = self.read(first, threads_answer("o/r", 26, two, total=2, after="c1"))
        self.assertEqual(([t["id"] for t in got], whole), (["PRRT_1", "PRRT_2"], True))
        for second in (threads_answer("o/r", 26, one, total=2, after="c1"),            # a thread read twice
                       threads_answer("o/r", 26, two, total=3, after="c1"),            # the count moved
                       threads_answer("o/r", 26, [], total=2, after="c1")):            # one counted never read
            self.assertIs(self.read(first, second)[1], False)
        # A cursor that repeats, or a next page past the count, ends the read short rather than looping.
        start = threads_answer("o/r", 26, one, total=5, cursor="c1")
        looping = threads_answer("o/r", 26, two, total=5, after="c1", cursor="c1")
        self.assertIs(self.read(start, looping)[1], False)
        self.assertIs(self.read(threads_answer("o/r", 26, one + two, total=2, cursor="c1"))[1], False)
        for change in ({"pageInfo": {"hasNextPage": None}}, {"nodes": None}, {"totalCount": None},
                       {"totalCount": True}, {"pageInfo": {"hasNextPage": True, "endCursor": ""}}):
            page = threads_answer("o/r", 26, one)
            page["response"]["body"]["data"]["repository"]["pullRequest"]["reviewThreads"].update(change)
            self.assertIs(self.read(page)[1], False, change)
        bare = threads_answer("o/r", 26, one)
        bare["response"]["body"]["data"]["repository"]["pullRequest"]["reviewThreads"] = None
        self.assertEqual(self.read(bare), ([], False))
        for status, answer_body in ((502, None), (200, {"errors": [{"message": "x"}]})):
            failed = threads_answer("o/r", 26, one)
            failed["response"].update(status=status, body=answer_body)
            with self.assertRaises(github.Unanswered):
                self.read(failed)

    def p49(self) -> tuple:
        """trials/P-49.json's read of canary pull request 55's threads, asked as the port asks, and a reader of it."""
        found = [e for e in exchanges("P-49")
                 if (e.get("request") or {}).get("body", {}) and "FactsThreads" in json.dumps(e["request"]["body"])]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["request"]["body"]["query"], threads.QUERY)
        router = Router(github.Replay([found[0]]), {"don-petry": "admin"})
        pull = {"number": 55, "base": {"repo": {"full_name": canary()}}}
        return found[0], lambda: threads.read(router, pull, timeline.Accounts(router, canary(), MACHINE, {}))

    def test_an_apps_resolution_is_read_as_the_apps_by_its_comment_author(self):  # issue 331, decision 0067
        # trials/P-49.json (issue 282): the trial-author App resolved one of its two threads. resolvedBy names the App's
        # bot by the id its comments carry, typed a User, which says nothing; the thread's own comment author, a Bot
        # of that id, says who. The read is whole, and the resolver is the App, as the thread's opener is.
        found, read = self.p49()
        resolved = found["response"]["body"]["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"][0]
        self.assertEqual((resolved["comments"]["nodes"][0]["author"]["__typename"],
                          resolved["resolvedBy"]["databaseId"]), ("Bot", 344141469))
        got, whole = read()
        self.assertTrue(whole)
        self.assertEqual((got[0]["resolved"], got[0]["resolved_by"]), (True, got[0]["opened_by"]))
        self.assertEqual(got[0]["resolved_by"]["kind"], "app")

    def resolved(self, by: tuple, opened=LENS, users=None, permissions=None, queue=None) -> dict:
        """One Lens thread resolved by `by`, `(login, id)` as resolvedBy gives it, read through the port."""
        router = Router(github.Replay([threads_answer("o/r", 26, [thread_node("PRRT_1", opened, resolved_by=by)])]),
                        permissions or {"don-petry": "admin"}, users=users)
        accounts = timeline.Accounts(router, "o/r", MACHINE, {LENS[1:]: "coderabbit"}, queue=queue)
        got, whole = threads.read(router, Threads.PULL, accounts)
        self.assertTrue(whole)
        return got[0], router

    def test_a_resolver_is_typed_by_its_account_never_by_resolved_bys_type(self):  # issue 331, decision 0067
        from kernel import derive, gate
        config = dict(json.loads((ROOT / "config" / "defaults.json").read_text()), approver=APPROVER)
        facts_ = {"threads": [], "class": "maintainer", "author": "don-petry"}
        # A person who resolved a Lens's thread, and opened none of it: the repo's permission read of the login
        # resolvedBy gives answers the account, a User of resolvedBy's id (trials/P-53.json). The thread is closed.
        th, _ = self.resolved(("don-petry", MAINTAINER))
        self.assertEqual(th["resolved_by"], {"kind": "human", "name": "don-petry", "can_write": True})
        self.assertTrue(gate.closed(th))
        self.assertFalse(derive.unreadable_thread(th, ["coderabbit"], facts_, config))
        # The Lens's own App resolving its own thread, by the id its comment carries: told as the Lens, and open, since
        # only a person, or the queue App on the Lens's accepted ruling, closes a Lens's thread (issue 389).
        th, router = self.resolved(("coderabbitai[bot]", LENS[1]))
        self.assertEqual((th["resolved_by"], router.asked, th["ruling"]), (th["opened_by"], [], None))
        self.assertFalse(gate.closed(th))
        # The queue App, told by the account the configuration holds for it: it closes the thread on the Lens's accepted
        # ruling alone, which `adapters/applied.held` joins. With no account held for it (until issue 381), it is an App.
        queue = ("combsmith-sf-queue[bot]", 5000009)
        th, _ = self.resolved(queue, users={queue[0]: (queue[1], "Bot")}, queue=(queue[1], "Bot"))
        self.assertEqual(th["resolved_by"], {"kind": "queue", "name": queue[0], "can_write": False})
        self.assertEqual([gate.closed(dict(th, ruling=r)) for r in (None, "rejected", "accepted")], [False, False, True])
        th, _ = self.resolved(queue, users={queue[0]: (queue[1], "Bot")})
        self.assertEqual(th["resolved_by"]["kind"], "app")
        self.assertFalse(gate.closed(dict(th, ruling="accepted")))
        # Another App, a Bot that is no Lens: neither a person nor the thread's Lens, so the thread stays open; it is
        # read whole, and so is not unreadable.
        th, _ = self.resolved(("github-actions[bot]", APP[1]), users={"github-actions[bot]": (APP[1], "Bot")})
        self.assertEqual(th["resolved_by"]["kind"], "app")
        self.assertFalse(gate.closed(th))
        # Its Finding's category and severity, joined from the Lens's record, are all an open Lens thread needs more.
        self.assertFalse(derive.unreadable_thread(dict(th, category="functional", severity="major"), ["coderabbit"],
                                                  facts_, config))
        # An id the permission read does not answer, a read that fails, an account of no type GitHub gives, or a
        # resolver of no id: the resolver is unread, never taken for a User, and the Kernel defers on the thread.
        for by, users, permissions in ((("don-petry", 999), None, None),
                                       (("don-petry", MAINTAINER), None, {"don-petry": "missing"}),
                                       (("don-petry", MAINTAINER), {"don-petry": (MAINTAINER, "Organization")}, None),
                                       (("someone", 77), None, None),
                                       (("don-petry", None), None, None), (("don-petry", True), None, None),
                                       ((None, 77), None, None),
                                       (("don-petry", MAINTAINER), None, {"don-petry": "owner"})):
            th, _ = self.resolved(by, users=users, permissions=permissions)
            self.assertEqual((th["resolved"], th["resolved_by"]), (True, None), by)
            self.assertTrue(derive.unreadable_thread(th, ["coderabbit"], facts_, config), by)
        # An id that is no account's, True among them, is never matched to an author of id 1, as True == 1 would.
        th, _ = self.resolved(("someone", True), opened=("someone", 1, "User"), permissions={"someone": "admin"})
        self.assertEqual(th["resolved_by"], None)

    def test_an_account_is_typed_by_the_permission_read_held_to_its_id(self):  # issue 331, decision 0067
        # The permission read answers the account, its id and type (trials/P-53.json): a type is taken only for the id
        # asked, never for a read that failed, another id, or a type GitHub does not give an account.
        router = Router(github.Replay([]), {"don-petry": "admin", "gone": "missing", "boolean": "admin", "float": "admin"},
                        users={"odd": (5, "Organization"), "boolean": (True, "User"), "float": (1.0, "Bot")})
        accounts = timeline.Accounts(router, "o/r", MACHINE, {})
        self.assertEqual([accounts.typed("don-petry", MAINTAINER), accounts.typed("combsmith-sf-trial-author[bot]", 344141469)],
                         ["User", "Bot"])
        for login, ident in (("gone", 1), ("don-petry", MAINTAINER + 1), ("odd", 5), (None, MAINTAINER),
                             ("don-petry", True), ("don-petry", 0),
                             # An answer of id True, or 1.0, is no account's, never the account of id 1, as True == 1
                             # and 1.0 == 1 would.
                             ("boolean", 1), ("float", 1)):
            self.assertIsNone(accounts.typed(login, ident), (login, ident))

    def test_the_queue_apps_account_is_the_one_the_configuration_holds(self):  # issue 389
        # The queue App is typed by the account controller/1 holds for it, and is the Factory's; with none held, until
        # issue 381 registers it, no account is the queue App's.
        from adapters import facts as facts_
        controller = json.loads((ROOT / "config" / "controller.json").read_text())
        queue = {"id": 5000009, "type": "Bot", "login": "combsmith-sf-queue[bot]"}
        held = dict(controller, accounts=dict(controller["accounts"], queue=queue))
        self.assertEqual((facts_.queue_of(controller), facts_.queue_of(held)), (None, (5000009, "Bot")))
        self.assertEqual(facts_.accounts_of(held)[3] - facts_.accounts_of(controller)[3], {(5000009, "Bot")})

    def test_a_resolver_is_read_once_a_login_whatever_it_resolved(self):  # issue 331: the cost
        nodes = [thread_node("PRRT_%d" % i, LENS, resolved_by=("don-petry", MAINTAINER)) for i in range(3)]
        router = Router(github.Replay([threads_answer("o/r", 26, nodes)]), {"don-petry": "admin"})
        got, whole = threads.read(router, Threads.PULL, timeline.Accounts(router, "o/r", MACHINE, {}))
        self.assertEqual((whole, [t["resolved_by"]["kind"] for t in got], router.asked), (True, ["human"] * 3, ["don-petry"]))
        # A read that failed, or never answered, is asked once too.
        class Silent(Router):
            def send(self, req):
                if "/collaborators/" in req["path"]:
                    self.asked.append(req["path"].split("/collaborators/")[1].split("/")[0])
                    raise github.Unanswered("no answer")
                return super().send(req)
        nodes = [thread_node("PRRT_%d" % i, LENS, resolved_by=("don-petry", MAINTAINER)) for i in range(3)]
        router = Silent(github.Replay([threads_answer("o/r", 26, nodes)]), {})
        got, whole = threads.read(router, Threads.PULL, timeline.Accounts(router, "o/r", MACHINE, {}))
        self.assertEqual((whole, [t["resolved_by"] for t in got], router.asked), (True, [None] * 3, ["don-petry"]))
        nodes = [thread_node("PRRT_%d" % i, LENS, resolved_by=("don-petry", MAINTAINER)) for i in range(3)]
        router = Router(github.Replay([threads_answer("o/r", 26, nodes)]), {"don-petry": "missing"})
        got, whole = threads.read(router, Threads.PULL, timeline.Accounts(router, "o/r", MACHINE, {}))
        self.assertEqual((whole, [t["resolved_by"] for t in got], router.asked), (True, [None] * 3, ["don-petry"]))


AUTHORITY = json.loads((ROOT / "config" / "authority.json").read_text())
TRIAL_LENS = ("combsmith-sf-trial-author", 344141469, "Bot")    # trials/P-49.json's App, standing in for pr-review


def finding_on(key: str, category: str = "functional", severity: str = "major", lens: str = "pr-review",
               surface: str = "thread") -> dict:
    """A `finding/1` a Lens's `apply` records, of the shape examples/applied.json gives, posted on thread `key`."""
    found = copy.deepcopy(json.loads((ROOT / "examples" / "applied.json").read_text())["findings"][0])
    found["source"]["lens"] = lens
    return dict(found, surface={"type": surface, "key": key}, category=category, severity=severity)


def lens_applied(run: str, *findings) -> dict:
    """A Lens Run's `applied/1`, holding the Findings given."""
    return dict(json.loads((ROOT / "examples" / "applied.json").read_text()), run=run, findings=list(findings))


def applied_stored(repo: str, github_id: int, record, **listed) -> list:
    """A Run's `applied` artifact listed, redirected and served, as `stored` gives an outcome; `record` None lists none."""
    found = stored(repo, github_id, outcome_zip(record, artifacts.APPLIED_MEMBER) if record is not None else None,
                   **listed)
    found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=applied")
    for a in found[0]["response"]["body"]["artifacts"]:
        a["name"] = artifacts.APPLIED
    return found


def lens_run(run: str, number: int = 26, role: str = "pr-review", status: str = "completed",
             repo: str = "o/r", conclusion: str = "success") -> dict:
    """A run record as the records port gives it, of a review on pull request `number`."""
    return {"run": run, "item": {"repo": repo, "type": "pull_request", "number": number}, "intent": "review-change",
            "role": role, "content_id": "sha256:5d0c", "status": status,
            "conclusion": conclusion if status == "completed" else None, "outcome": None,
            "started_at": "2026-10-21T16:00:00Z"}


def listed_runs(*runs, ids=None, complete=True) -> dict:
    """The records port's list of `runs`, each named by one GitHub run unless `ids` says otherwise."""
    return {"runs": list(runs), "unidentified": [], "complete": complete, "reads": [],
            "github_ids": ids if ids is not None else {r["run"]: [39100000000 + i] for i, r in enumerate(runs)}}


class Recorded(unittest.TestCase):
    """What a pull request's Lenses recorded, read from their Runs' `applied/1`, and the threads held to it (issue 338,
    decision 0069)."""
    RUN = "r_01JA6Z"

    def recorded(self, runs, *exchanges_, numbers=(26,)):
        """What the Lenses recorded, as the join reads it: each thread's Lens, category and severity, and whether whole.
        Its ruling is `test_a_lens_thread_takes_its_latest_ruling_from_its_own_record`'s."""
        return {n: ({k: {f: v for f, v in t.items() if f not in ("runs", "ruling")} for k, t in got[0].items()}, got[1])
                for n, got in self.full(runs, *exchanges_, numbers=numbers).items()}

    def full(self, runs, *exchanges_, numbers=(26,)):
        return applied.recorded(github.Replay(list(exchanges_)), "o/r", runs, list(numbers), {"pr-review"}, AUTHORITY)

    def test_a_lens_runs_applied_record_is_read_by_the_one_github_run_its_name_names(self):
        done = lens_applied(self.RUN, finding_on("PRRT_7"), finding_on("CR_1", surface="annotation"))
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN)), *applied_stored("o/r", 39100000000, done)),
                         {26: ({"PRRT_7": {"lens": "pr-review", "category": "functional", "severity": "major"}}, True)})
        # A Run that did not succeed may have uploaded none, and one past the artifact retention is read as none:
        # each records nothing, whole, the second the accepted miss decision 0069 names. A Run that succeeded uploaded
        # one whatever it wrote, so one it no longer lists was deleted: not whole.
        for conclusion in ("failure", "cancelled", "timed_out"):
            self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN, conclusion=conclusion)),
                                           *applied_stored("o/r", 39100000000, None)), {26: ({}, True)}, conclusion)
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN)), *applied_stored("o/r", 39100000000, None)),
                         {26: ({}, False)})
        # A failed Run's record is read as a successful one's: a write may have landed before a later one failed.
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN, conclusion="failure")),
                                       *applied_stored("o/r", 39100000000, done))[26][0]["PRRT_7"]["category"],
                         "functional")
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN)),
                                       *applied_stored("o/r", 39100000000, done, expired=True)[:1]), {26: ({}, True)})
        # A record past retention is told from one never uploaded: its Run is named expired, whole, and reviewed
        # nothing that can be held, so its Lens's review is asked for again (issue 346). One never uploaded is not.
        got = self.full(listed_runs(lens_run(self.RUN)), *applied_stored("o/r", 39100000000, done, expired=True)[:1])
        self.assertEqual(([r["run"] for r in got[26][2] if r.get("expired") is True], got[26][2][0]["reviewed"]),
                         ([self.RUN], False))
        self.assertEqual(artifacts.applied(github.Replay(applied_stored("o/r", 39100000000, done, expired=True)[:1]),
                                           "o/r", 39100000000, self.RUN), (artifacts.EXPIRED, True))
        got = self.full(listed_runs(lens_run(self.RUN, conclusion="failure")),
                        *applied_stored("o/r", 39100000000, None))
        self.assertEqual([r for r in got[26][2] if r.get("expired")], [])
        # A Run of no model Lens, one not completed, one on a pull request not open or of another repo, is not read:
        # the replay holds no answer, so a read would fail.
        issue = dict(lens_run(self.RUN), item={"repo": "o/r", "type": "issue", "number": 26})
        for run in (lens_run(self.RUN, role="dev-lead"), lens_run(self.RUN, status="in_progress"),
                    lens_run(self.RUN, number=27), lens_run(self.RUN, repo="o/other"), issue):
            self.assertEqual(self.recorded(listed_runs(run)), {26: ({}, True)}, run)

    def test_what_a_lens_recorded_that_cannot_be_read_is_not_whole(self):
        done = lens_applied(self.RUN, finding_on("PRRT_7"))
        short = {26: ({}, False)}
        # A list of runs read short, or not at all: a Lens Run it missed may have recorded a thread.
        for runs in (listed_runs(lens_run(self.RUN), complete=False), listed_runs(complete=False), None, {"runs": "x"},
                     dict(listed_runs(lens_run(self.RUN)), github_ids=None)):
            self.assertEqual(self.recorded(runs), short, runs)
        # A Run its name gives to two GitHub runs, or to none.
        for ids in ({self.RUN: [1, 2]}, {}, {self.RUN: []}):
            self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN), ids=ids)), short, ids)
        # The first of two is not read for the Run, though its record could be.
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN), ids={self.RUN: [39100000000, 39100000001]}),
                                       *applied_stored("o/r", 39100000000, done)), short)
        # An applied/1 that cannot be read, is another Run's, or holds another Lens's Finding.
        # A body nested as deep as the bound allows, past what any Python's decoder parses: it raises RecursionError,
        # never only a decoding error, so the pass would end on it were it not caught (the security pass on #338).
        deep = "[" * (artifacts.APPLIED_MOST - 1)
        with self.assertRaises(RecursionError):
            json.loads(deep)
        for record in ("not json", deep, lens_applied("r_01JA7R", finding_on("PRRT_7")),
                       lens_applied(self.RUN, finding_on("PRRT_7", lens="security-lead")),
                       lens_applied(self.RUN, finding_on("PRRT_7"), finding_on("CR_1", lens="qa-lead", surface="annotation"))):
            self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN)), *applied_stored("o/r", 39100000000, record)),
                             short, record if isinstance(record, str) else record["run"])
        # An artifact list that does not answer.
        failed = applied_stored("o/r", 39100000000, done)[:1]
        failed[0]["response"]["status"] = 502
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN)), *failed), short)
        # Each open pull request is said, whatever another's Runs hold.
        self.assertEqual(self.recorded(listed_runs(lens_run(self.RUN)), *applied_stored("o/r", 39100000000, "x"),
                                       numbers=(26, 27)), {26: ({}, False), 27: ({}, True)})

    def test_what_apply_records_of_a_pull_request_it_opened_is_what_the_reader_reads(self):  # issue 342
        # The writer, `harness/apply.py`'s `opened`, and the reader agree: the number read back names the pull request.
        from harness import apply
        run = dict(lens_run(self.RUN, number=36), item={"repo": "o/r", "type": "issue", "number": 36},
                   intent="open-pull-request", role="dev-lead", content_id=None)
        for number in (1, 26, 1000):
            done = apply.opened("e1", 36, "factory-work/issue-36-1", {"state": "applied", "number": number,
                                                                  "head": "factory-work/issue-36-1"})
            kept = dict(lens_applied(self.RUN), effects=[done])
            got = applied.opened(github.Replay(applied_stored("o/r", 39100000000, kept)), "o/r", listed_runs(run),
                                 "dev-lead")
            self.assertEqual(got, {"named": {number: [(self.RUN, 36)]}, "unreadable": set(), "whole": True})

    def test_what_an_opening_run_recorded_names_the_pull_request_it_opened(self):  # issue 342
        # An opening Run's own applied/1 names the pull request it opened, in a landed open_pull_request Effect keyed
        # by its number; the run-name's item is the issue it serves.
        def opening(run, number=36, **over):
            return dict({"run": run, "item": {"repo": "o/r", "type": "issue", "number": number},
                         "intent": "open-pull-request", "role": "dev-lead", "content_id": None, "status": "completed",
                         "conclusion": "success", "outcome": None, "started_at": "2026-10-21T16:00:00Z"}, **over)

        def record(run, *keys, state="applied"):
            return dict(lens_applied(run), findings=[], effects=[
                {"id": "e%d" % (i + 1), "type": "open_pull_request", "state": state, "key": key, "reason": None}
                for i, key in enumerate(keys)])

        def read(runs, *exchanges, role="dev-lead"):
            return applied.opened(github.Replay(list(exchanges)), "o/r", runs, role)
        one = applied_stored("o/r", 39100000000, record(self.RUN, "26"))
        self.assertEqual(read(listed_runs(opening(self.RUN)), *one),
                         {"named": {26: [(self.RUN, 36)]}, "unreadable": set(), "whole": True})
        # One that opened none, or whose open Effect did not land, names none.
        for done in (record(self.RUN), record(self.RUN, "26", state="failed")):
            self.assertEqual(read(listed_runs(opening(self.RUN)), *applied_stored("o/r", 39100000000, done)),
                             {"named": {}, "unreadable": set(), "whole": True})
        # Nor does one whose record is past retention, which is read as recording nothing and blocks no binding.
        self.assertEqual(read(listed_runs(opening(self.RUN)),
                              *applied_stored("o/r", 39100000000, record(self.RUN, "26"), expired=True)[:1]),
                         {"named": {}, "unreadable": set(), "whole": True})
        # The other side, its issue unreadable: two pull requests named, a number that is none, a record that cannot be
        # read or is another Run's, a successful Run that lists no record (deleted), a read never answered, a Run named
        # by two GitHub runs though one of them answers, or a Run not yet finished.
        stored = lambda done: applied_stored("o/r", 39100000000, done)
        alone = listed_runs(opening(self.RUN))
        twice = listed_runs(opening(self.RUN), ids={self.RUN: [39100000000, 39100000001]})
        for runs, exchanges in ((alone, stored(record(self.RUN, "26", "27"))), (alone, stored(record(self.RUN, "026"))),
                                (alone, stored(record(self.RUN, "x"))), (alone, stored(record("r_01JA7Z", "26"))),
                                (alone, stored(None)), (alone, []), (twice, stored(record(self.RUN, "26"))),
                                (listed_runs(opening(self.RUN, status="in_progress", conclusion=None)), [])):
            got = read(runs, *exchanges)
            self.assertEqual((got["named"], got["unreadable"], got["whole"]), ({}, {36}, True), runs)
        # A run list not read whole is not whole, nor is one that lists a Run before its name, which may be an opening
        # Run (decision 0036); with no Role that opens pull requests, nothing is read.
        self.assertIs(read(listed_runs(opening(self.RUN), complete=False))["whole"], False)
        unnamed = dict(listed_runs(opening(self.RUN)), unidentified=[{"run": "39100000009", "status": "completed",
                                                                     "created_at": "2026-10-21T16:00:00Z"}])
        self.assertIs(read(unnamed)["whole"], False)
        self.assertIs(read(dict(listed_runs(opening(self.RUN)), unidentified="x"))["whole"], False)
        self.assertEqual(read(listed_runs(opening(self.RUN)), role=None),
                         {"named": {}, "unreadable": set(), "whole": True})
        # A Run of another Role, another Intent, or on a pull request or in another repo, is not read: the replay holds
        # no answer, so a read would fail.
        for run in (opening(self.RUN, role="qa-lead"), opening(self.RUN, intent="review-change"),
                    opening(self.RUN, item={"repo": "o/r", "type": "pull_request", "number": 36}),
                    opening(self.RUN, item={"repo": "o/x", "type": "issue", "number": 36})):
            self.assertEqual(read(listed_runs(run)), {"named": {}, "unreadable": set(), "whole": True}, run)

    def joined(self, *findings) -> dict:
        """What one Lens Run recorded on pull request 26's thread PRRT_7."""
        got = self.recorded(listed_runs(lens_run(self.RUN)),
                            *applied_stored("o/r", 39100000000, lens_applied(self.RUN, *findings)))
        return got[26][0]["PRRT_7"]

    def test_a_lens_thread_takes_its_category_from_its_one_finding_the_lens_owns(self):  # decision 0038
        # Matched: the Finding the Lens posted on the thread gives its category and severity.
        self.assertEqual(self.joined(finding_on("PRRT_7", "security", "minor")),
                         {"lens": "pr-review", "category": "security", "severity": "minor"})
        # Two Findings on one thread, or a category the authority table gives the Lens no ownership of: neither.
        for findings in ((finding_on("PRRT_7"), finding_on("PRRT_7", "security")),
                         (finding_on("PRRT_7"), finding_on("PRRT_7")),
                         (finding_on("PRRT_7", "mechanical"),), (finding_on("PRRT_7", "human"),)):
            self.assertEqual(self.joined(*findings), {"lens": "pr-review", "category": None, "severity": None},
                             [f["category"] for f in findings])
        # Two Lenses' Runs recording one thread: the thread is neither's, and its opener can be only one of them.
        other = dict(lens_run("r_01JA7R"), role="qa-lead")
        got = applied.recorded(github.Replay(applied_stored("o/r", 39100000000, lens_applied(self.RUN,
                                                                                               finding_on("PRRT_7")))
                                             + applied_stored("o/r", 39100000001, lens_applied(
                                                 "r_01JA7R", finding_on("PRRT_7", lens="qa-lead")))),
                               "o/r", listed_runs(lens_run(self.RUN), other), [26], {"pr-review", "qa-lead"}, AUTHORITY)
        self.assertEqual(got[26][0]["PRRT_7"], {"lens": None, "category": None, "severity": None,
                                                "runs": [self.RUN, "r_01JA7R"], "ruling": None})

    def test_a_lens_thread_takes_its_latest_ruling_from_its_own_record(self):  # issue 389
        # The owner's decision on a thread's Finding, recorded in applied/1, is the Lens's ruling: its latest Run's that
        # ruled on the thread, by when the Run started. The queue App's resolution closes the thread on it alone.
        def ruled(run, *rulings, findings=(finding_on("PRRT_7"),)):
            return dict(lens_applied(run, *findings), rulings=[{"finding": "f_9c1e", "thread": key, "result": result}
                                                               for key, result in rulings])

        def ruling(*records, lens="pr-review", starts=("2026-10-21T16:00:00Z", "2026-10-21T17:00:00Z")):
            runs = [dict(lens_run(r["run"]), started_at=at, role=lens if i else "pr-review")
                    for i, (r, at) in enumerate(zip(records, starts))]
            exchanges = [x for i, r in enumerate(records) for x in applied_stored("o/r", 39100000000 + i, r)]
            got = applied.recorded(github.Replay(exchanges), "o/r", listed_runs(*runs), [26], {"pr-review", "qa-lead"},
                                   AUTHORITY)[26]
            self.assertTrue(got[1])
            return got[0]["PRRT_7"]["ruling"]
        later = "r_01JA9B"
        # A ruling Run records no Finding of its own: the thread's Finding is the review's.
        self.assertEqual(ruling(ruled(self.RUN, ("PRRT_7", "accepted"))), "accepted")
        self.assertEqual(ruling(ruled(self.RUN, ("PRRT_7", "rejected")),
                                ruled(later, ("PRRT_7", "accepted"), findings=())), "accepted")
        self.assertEqual(ruling(ruled(self.RUN, ("PRRT_7", "accepted")),
                                ruled(later, ("PRRT_7", "rejected"), findings=())), "rejected")
        # The other side: no ruling on the thread, two in its latest Run, a start that cannot be read, a ruling by
        # another Lens than the one that recorded it, or a category that Lens does not own, give none.
        self.assertIsNone(ruling(ruled(self.RUN, ("PRRT_8", "accepted"))))
        # A ruling on another Finding than the one the thread holds is none of the thread's.
        other = ruled(self.RUN, ("PRRT_7", "accepted"))
        other["rulings"][0]["finding"] = "f_0000"
        self.assertIsNone(ruling(other))
        # A record of a Release before rulings has none: it is read whole, and closes nothing.
        old = ruled(self.RUN)
        del old["rulings"]
        self.assertIsNone(ruling(old))
        self.assertIsNone(ruling(ruled(self.RUN, ("PRRT_7", "accepted"), ("PRRT_7", "accepted"))))
        self.assertIsNone(ruling(ruled(self.RUN, ("PRRT_7", "accepted")),
                                 ruled(later, ("PRRT_7", "accepted"), findings=()),
                                 starts=("2026-10-21T16:00:00Z", "yesterday")))
        self.assertEqual(ruling(ruled(self.RUN), ruled(later, ("PRRT_7", "accepted"), findings=()), lens="qa-lead"),
                         None)
        self.assertIsNone(ruling(ruled(self.RUN, ("PRRT_7", "accepted"),
                                       findings=(finding_on("PRRT_7", "mechanical"),))))
        # Nor does a security Finding's thread: `apply` takes no accepted decision on one, and were one recorded, the
        # queue App would close it on no ruling.
        self.assertIsNone(ruling(ruled(self.RUN, ("PRRT_7", "accepted"), findings=(finding_on("PRRT_7", "security"),))))
        # Held to the threads read: the ruling is joined to the thread its Lens opened, and to no other.
        recorded_ = ({"PRRT_7": {"lens": "pr-review", "category": "functional", "severity": "major", "runs": [self.RUN],
                                 "ruling": "accepted"}}, True, [])
        found, whole = self.held([thread_node("PRRT_7", LENS), thread_node("PRRT_8", LENS)], recorded_)
        self.assertEqual(([th["ruling"] for th in found], whole), (["accepted", None], True))
        found, _ = self.held([thread_node("PRRT_7", APP)], recorded_)
        self.assertEqual(found[0]["ruling"], None)

    def held(self, nodes: list, recorded_: tuple, lenses=None, content_id=None) -> tuple:
        router = Router(github.Replay([threads_answer("o/r", 26, nodes)]), {"don-petry": "admin", "pr-review": "read"})
        accounts = timeline.Accounts(router, "o/r", MACHINE, lenses or {LENS[1:]: "pr-review"})
        return applied.held(*threads.read(router, Threads.PULL, accounts), recorded_, content_id)

    LATER = "r_01JA9B"

    def two_runs(self, earlier, later, later_run=None, later_record="whole"):
        """What a Lens recorded on pull request 26 over two Runs: the first, on content "sha256:old", recorded the
        thread PRRT_7; the second, `later_run`, recorded the Findings `later`, or its record cannot be read."""
        first = dict(lens_run(self.RUN), content_id="sha256:old", started_at="2026-10-21T16:00:00Z")
        second = later_run or dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-10-21T17:00:00Z")
        record = lens_applied(second["run"], *later) if later_record == "whole" else later_record
        return self.full(listed_runs(first, second),
                         *applied_stored("o/r", 39100000000, lens_applied(self.RUN, *earlier)),
                         *applied_stored("o/r", 39100000001, record))[26]

    def test_a_later_review_by_the_same_lens_on_the_current_content_releases_a_thread_that_is_gone(self):  # issue 347
        # The thread PRRT_7, which the first Run recorded, is gone. A later Run of the same Lens, read whole, on the
        # current content, supersedes the first Run's record: the threads are whole, and the hold is released.
        recorded_ = self.two_runs([finding_on("PRRT_7")], [])
        self.assertTrue(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1])
        # Without it, or told no current content, the record still holds the pull request.
        self.assertFalse(self.held([thread_node("PRRT_1")], recorded_)[1])
        self.assertFalse(self.held([thread_node("PRRT_1")], recorded_[:2], content_id="sha256:new")[1])
        # No current content is none, though a later Run's record names no content in the same way.
        for none in (None, ""):
            later = dict(lens_run(self.LATER), content_id=none, started_at="2026-10-21T17:00:00Z")
            recorded_none = self.two_runs([finding_on("PRRT_7")], [], later_run=later)
            self.assertFalse(self.held([thread_node("PRRT_1")], recorded_none, content_id=none)[1], none)
        # A problem that still stands is raised again by the later review, on a thread of its own, held to its opener.
        recorded_ = self.two_runs([finding_on("PRRT_7")], [finding_on("PRRT_9")])
        self.assertTrue(self.held([thread_node("PRRT_9", LENS)], recorded_, content_id="sha256:new")[1])
        self.assertFalse(self.held([], recorded_, content_id="sha256:new")[1])

    def test_a_review_by_another_lens_supersedes_nothing(self):  # issue 347
        other = dict(lens_run(self.LATER), role="qa-lead", content_id="sha256:new", started_at="2026-10-21T17:00:00Z")
        first = dict(lens_run(self.RUN), content_id="sha256:old", started_at="2026-10-21T16:00:00Z")
        recorded_ = applied.recorded(github.Replay(
            applied_stored("o/r", 39100000000, lens_applied(self.RUN, finding_on("PRRT_7")))
            + applied_stored("o/r", 39100000001, lens_applied(self.LATER))), "o/r", listed_runs(first, other), [26],
            {"pr-review", "qa-lead"}, AUTHORITY)[26]
        self.assertFalse(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1])

    def test_a_review_on_other_content_or_before_supersedes_nothing(self):  # issue 347
        # Only the current content's head is known to be at or after an earlier Run's: a later Run on other content,
        # one on the current content that started first, or one whose start cannot be read, supersedes nothing.
        for later in (dict(lens_run(self.LATER), content_id="sha256:older", started_at="2026-10-21T17:00:00Z"),
                      dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-10-21T15:00:00Z"),
                      dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-10-21T16:00:00Z"),
                      dict(lens_run(self.LATER), content_id="sha256:new", started_at="yesterday"),
                      dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-99-99T99:99:99Z"),
                      # A time GitHub never writes, unpadded: read as text it would sort after the earlier start.
                      dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-10-21T9:00:00Z"),
                      dict(lens_run(self.LATER), content_id="sha256:new", started_at=None)):
            recorded_ = self.two_runs([finding_on("PRRT_7")], [], later_run=later)
            self.assertFalse(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1], later)
        # An earlier Run whose own start cannot be read is superseded by nothing either.
        recorded_ = self.full(listed_runs(dict(lens_run(self.RUN), content_id="sha256:old", started_at="later"),
                                          dict(lens_run(self.LATER), content_id="sha256:new",
                                               started_at="2026-10-21T17:00:00Z")),
                              *applied_stored("o/r", 39100000000, lens_applied(self.RUN, finding_on("PRRT_7"))),
                              *applied_stored("o/r", 39100000001, lens_applied(self.LATER)))[26]
        self.assertFalse(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1])

    def test_only_a_later_review_that_succeeded_supersedes(self):  # issue 347, the Claude review of #355
        # A later Run of the Lens on the current content that failed, was cancelled or timed out reviewed nothing, and one
        # that adjudicated re-read Findings without reviewing the change: neither releases a thread that is gone. A
        # Run that did not succeed may list no record at all, and is read as recording nothing, whole.
        for conclusion in ("failure", "cancelled", "timed_out"):
            later = dict(lens_run(self.LATER, conclusion=conclusion), content_id="sha256:new",
                         started_at="2026-10-21T17:00:00Z")
            for record in ("whole", None):
                recorded_ = self.two_runs([finding_on("PRRT_7")], [], later_run=later, later_record=record)
                self.assertFalse(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1],
                                 (conclusion, record))
        # A review that succeeded but whose record is past retention, read as none, cannot be read: it supersedes nothing.
        later = dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-10-21T17:00:00Z")
        first = dict(lens_run(self.RUN), content_id="sha256:old", started_at="2026-10-21T16:00:00Z")
        recorded_ = self.full(listed_runs(first, later),
                              *applied_stored("o/r", 39100000000, lens_applied(self.RUN, finding_on("PRRT_7"))),
                              *applied_stored("o/r", 39100000001, lens_applied(self.LATER), expired=True)[:1])[26]
        self.assertTrue(recorded_[1])
        self.assertFalse(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1])
        adjudicated = dict(lens_run(self.LATER), intent="adjudicate-findings", content_id="sha256:new",
                           started_at="2026-10-21T17:00:00Z")
        recorded_ = self.two_runs([finding_on("PRRT_7")], [], later_run=adjudicated)
        self.assertFalse(self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[1])

    def test_a_later_review_whose_record_is_read_short_releases_nothing(self):  # issue 347
        self.assertFalse(self.held([thread_node("PRRT_1")], self.two_runs([finding_on("PRRT_7")], [], later_record="x"),
                                   content_id="sha256:new")[1])

    def test_a_thread_both_reviews_record_is_still_held_to_its_opener(self):  # issue 347
        recorded_ = self.two_runs([finding_on("PRRT_7")], [finding_on("PRRT_7")])
        self.assertTrue(self.held([thread_node("PRRT_7", LENS)], recorded_, content_id="sha256:new")[1])
        for nodes in ([], [thread_node("PRRT_7")], [thread_node("PRRT_7", APP)]):
            self.assertFalse(self.held(nodes, recorded_, content_id="sha256:new")[1], nodes)

    def test_a_thread_a_later_review_of_its_lens_no_longer_records_is_said_dropped(self):  # issue 833
        # The thread PRRT_7, which the first Run recorded, is still there, opened by its Lens. A later review of that
        # Lens, read whole, on the current content, supersedes every Run that recorded it, by issue 347's rule: the
        # thread is said `dropped`, by its id and never a comment's text, its category and severity as they were.
        def said(recorded_, *nodes, content_id="sha256:new"):
            found, whole = self.held(list(nodes) or [thread_node("PRRT_7", LENS)], recorded_, content_id=content_id)
            return [(th["id"], th.get("dropped")) for th in found], whole
        recorded_ = self.two_runs([finding_on("PRRT_7")], [])
        found, whole = self.held([thread_node("PRRT_7", LENS)], recorded_, content_id="sha256:new")
        self.assertEqual((whole, found[0]["dropped"], found[0]["category"], found[0]["severity"]),
                         (True, True, "functional", "major"))
        # What the later review raised again is on a thread of its own, which it did not drop.
        again = self.two_runs([finding_on("PRRT_7")], [finding_on("PRRT_9")])
        self.assertEqual(said(again, thread_node("PRRT_7", LENS), thread_node("PRRT_9", LENS)),
                         ([("PRRT_7", True), ("PRRT_9", None)], True))
        # The other side. A thread the later review records too is not dropped, nor is one on other or no content.
        self.assertEqual(said(self.two_runs([finding_on("PRRT_7")], [finding_on("PRRT_7")])), ([("PRRT_7", None)], True))
        for content in (None, "", "sha256:old", "sha256:other"):
            self.assertEqual(said(recorded_, content_id=content), ([("PRRT_7", None)], True), content)
        # Nor where the later Run failed, adjudicated, started first or at no readable time, or is another Lens's;
        # one whose record is read short leaves the threads not whole, and one past retention drops nothing.
        new = dict(lens_run(self.LATER), content_id="sha256:new", started_at="2026-10-21T17:00:00Z")
        for later in (dict(lens_run(self.LATER, conclusion="failure"), content_id="sha256:new",
                           started_at="2026-10-21T17:00:00Z"),
                      dict(new, intent="adjudicate-findings"), dict(new, started_at="2026-10-21T15:00:00Z"),
                      dict(new, started_at="2026-10-21T16:00:00Z"), dict(new, started_at="yesterday")):
            self.assertEqual(said(self.two_runs([finding_on("PRRT_7")], [], later_run=later)), ([("PRRT_7", None)], True),
                             later)
        first = dict(lens_run(self.RUN), content_id="sha256:old", started_at="2026-10-21T16:00:00Z")
        other = applied.recorded(github.Replay(
            applied_stored("o/r", 39100000000, lens_applied(self.RUN, finding_on("PRRT_7")))
            + applied_stored("o/r", 39100000001, lens_applied(self.LATER))), "o/r",
            listed_runs(first, dict(new, role="qa-lead")), [26], {"pr-review", "qa-lead"}, AUTHORITY)[26]
        self.assertEqual(said(other), ([("PRRT_7", None)], True))
        self.assertEqual(said(self.two_runs([finding_on("PRRT_7")], [], later_record="x")), ([("PRRT_7", None)], False))
        expired = self.full(listed_runs(first, new),
                            *applied_stored("o/r", 39100000000, lens_applied(self.RUN, finding_on("PRRT_7"))),
                            *applied_stored("o/r", 39100000001, lens_applied(self.LATER), expired=True)[:1])[26]
        self.assertEqual(said(expired), ([("PRRT_7", None)], True))
        # Only the Lens's own thread is said dropped: one whose opener is now someone else, a person's beside it, and
        # one no Run recorded say nothing.
        self.assertEqual(said(recorded_, thread_node("PRRT_7", APP), thread_node("PRRT_1"), thread_node("PRRT_2", LENS)),
                         ([("PRRT_7", None), ("PRRT_1", None), ("PRRT_2", None)], True))
        # A thread that says nothing carries no word of it; `facts/1` takes the word as a yes or a no, and nothing else.
        self.assertNotIn("dropped", self.held([thread_node("PRRT_1")], recorded_, content_id="sha256:new")[0][0])
        from tools.jsonschema_lite import validate
        whole_facts = json.loads((ROOT / "examples" / "facts.json").read_text())
        for word, ok in ((True, True), (False, True), ("yes", False), (1, False), (None, False)):
            whole_facts["threads"][0]["dropped"] = word
            self.assertEqual(validate(whole_facts, facts.SCHEMA) == [], ok, word)

    def test_a_recorded_thread_is_its_lenss(self):
        from kernel import derive, gate
        config = dict(json.loads((ROOT / "config" / "defaults.json").read_text()), approver=APPROVER)
        recorded_ = ({"PRRT_7": {"lens": "pr-review", "category": "functional", "severity": "major"}}, True)
        # Matched: the Lens's thread is read with its Finding's category and severity, and gates on them.
        got, whole = self.held([thread_node("PRRT_7", LENS), thread_node("PRRT_1")], recorded_)
        self.assertTrue(whole)
        self.assertEqual([(t["id"], t["category"], t["severity"]) for t in got],
                         [("PRRT_7", "functional", "major"), ("PRRT_1", "human", None)])
        facts_ = {"threads": got, "class": "maintainer", "author": "don-petry"}
        self.assertEqual(derive.unreadable_threads(dict(facts_, complete={}), config), [])
        self.assertFalse(gate.closed(got[0]))
        # A recorded thread that is gone, or whose opener is now someone else, a person or another App, leaves the
        # threads not whole, and the Kernel defers.
        for nodes in ([thread_node("PRRT_1")], [thread_node("PRRT_7")], [thread_node("PRRT_7", APP)],
                      [thread_node("PRRT_7", ("other-lens", 5, "Bot"))]):
            got, whole = self.held(nodes, recorded_, {LENS[1:]: "pr-review", (5, "Bot"): "qa-lead"})
            self.assertFalse(whole, nodes)
            # Nor does its opener take the Lens's Finding: a person's thread stays human, another's has neither.
            self.assertEqual([t["category"] for t in got], ["human" if nodes[0]["comments"]["nodes"][0]["author"]
                                                            ["__typename"] == "User" else None], nodes)
        # A person whose login is the Lens's name is still a person: the thread is not whole, and stays human.
        got, whole = self.held([thread_node("PRRT_7", ("pr-review", 77, "User"))], recorded_)
        self.assertEqual((whole, got[0]["opened_by"]["kind"], got[0]["category"]), (False, "human", "human"))
        # A thread two Lenses recorded is no one's: whoever opened it, the threads are not whole.
        self.assertFalse(self.held([thread_node("PRRT_7", LENS)],
                                   ({"PRRT_7": {"lens": None, "category": None, "severity": None}}, True))[1])
        # What the Lenses recorded that could not be read leaves the threads not whole, whatever they are.
        self.assertFalse(self.held([thread_node("PRRT_7", LENS)], (recorded_[0], False))[1])
        self.assertFalse(self.held([], ({}, False))[1])
        # A person's thread, and a Lens's no Lens recorded, are read as the threads port reads them: the person's is
        # human, and the Lens's has neither, which defers a required Lens's open thread as it did before.
        got, whole = self.held([thread_node("PRRT_1"), thread_node("PRRT_8", LENS)], ({}, True))
        self.assertEqual((whole, [(t["category"], t["severity"]) for t in got]), (True, [("human", None), (None, None)]))
        self.assertEqual(derive.unreadable_threads(dict(facts_, threads=got), config), ["PRRT_8"])
        # A recorded Finding whose category could not be joined defers on its thread alone.
        got, whole = self.held([thread_node("PRRT_7", LENS)],
                               ({"PRRT_7": {"lens": "pr-review", "category": None, "severity": None}}, True))
        self.assertEqual((whole, derive.unreadable_threads(dict(facts_, threads=got), config)), (True, ["PRRT_7"]))

    def test_a_thread_the_required_reviewers_own_app_opened_is_its_lenss_by_the_configured_accounts(self):  # issue 828
        # The pass tells a Lens's App by the accounts controller/1 lists as the Lenses'. A model Lens the configuration
        # requires, whose Role's App has an account on record, is listed by that account. One left out reads as any App:
        # the thread its Run recorded is then not its Lens's, the threads are not whole, and every pass defers.
        from adapters import facts as facts_
        from kernel import derive
        controller = json.loads((ROOT / "config" / "controller.json").read_text())
        config = dict(json.loads((ROOT / "config" / "defaults.json").read_text()), approver=APPROVER)
        roles, lenses = controller["accounts"]["roles"], facts_.accounts_of(controller)[2]
        required = [name for name in config["required_lenses"]["model"] if roles.get(name)]
        self.assertEqual(required, ["pr-review"])
        # Each is listed once, by its Role's own account. Another Lens may be listed beside it (decision 0145).
        listed = [dict(a, type="Bot") for a in controller["accounts"]["lenses"]]
        for name in required:
            self.assertEqual([a for a in listed if a["lens"] == name or a["id"] == roles[name]["id"]],
                             [dict(roles[name], lens=name)])
            # As GraphQL names a Bot: its login has no [bot] (the thread of this issue, read on 2026-11-13).
            own = (roles[name]["login"][:-len("[bot]")], roles[name]["id"], "Bot")
            recorded_ = ({"PRRT_7": {"lens": name, "category": "requirements", "severity": "major"}}, True)
            got, whole = self.held([thread_node("PRRT_7", own)], recorded_, lenses)
            self.assertEqual((whole, got[0]["opened_by"], got[0]["category"], got[0]["severity"]),
                             (True, {"kind": "lens", "name": name, "can_write": False}, "requirements", "major"))
            facts = {"threads": got, "class": "maintainer", "author": "don-petry", "complete": {}}
            self.assertEqual(derive.unreadable_threads(facts, config), [])
            # An App the configuration does not list is no Lens, whatever it is named and whatever a Run recorded of
            # its thread: by another id under the Lens's own login, or where another account is listed for the Lens.
            for opener, listed in ((APP, lenses), ((own[0], own[1] + 1, "Bot"), lenses), (own, {LENS[1:]: name})):
                got, whole = self.held([thread_node("PRRT_7", opener)], recorded_, listed)
                self.assertEqual((whole, got[0]["opened_by"]["kind"], got[0]["category"]), (False, "app", None), opener)

    def p49(self, reply=None) -> tuple:
        """trials/P-49.json's threads, its App taken for the Lens that recorded both, the deleted comment's reply
        written by `reply` where given, read through the port and held to the record."""
        found = copy.deepcopy(Threads.p49(self)[0])
        nodes = found["response"]["body"]["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
        if reply is not None:
            login, ident, kind = reply
            nodes[1]["comments"]["nodes"][0]["author"] = {"__typename": kind, "login": login, "databaseId": ident}
        router = Router(github.Replay([found]), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, canary(), MACHINE, {TRIAL_LENS[1:]: "pr-review"})
        pull = {"number": 55, "base": {"repo": {"full_name": canary()}}}
        recorded_ = ({n["id"]: {"lens": "pr-review", "category": "functional", "severity": "major"} for n in nodes},
                     True)
        return applied.held(*threads.read(router, pull, accounts), recorded_)

    def test_a_deleted_lens_comment_whose_reply_is_a_persons_is_unreadable(self):  # trials/P-49.json
        # P-49's second thread lost its first comment after a reply: GitHub keeps the thread's id and reads the reply
        # as its first comment. Had a person replied, the thread would read as theirs: the Lens recorded it, so the
        # threads are not whole, and the Kernel defers rather than read the Lens's Finding as a person's thread.
        got, whole = self.p49(PERSON)
        self.assertEqual(got[1]["opened_by"]["kind"], "human")
        self.assertFalse(whole)

    def test_a_thread_a_trial_recorded_is_read_as_the_port_reads_it(self):
        # P-49 as recorded: the App resolved one thread, and replied on the other before deleting its first comment, so
        # the reply that is now first is the Lens's own. Both threads are still the Lens's: whole, and each still
        # gates on its Finding's category, though the deleted comment's text, and its time, are lost with it.
        got, whole = self.p49()
        self.assertTrue(whole)
        resolved, kept = got
        lens = {"kind": "lens", "name": "pr-review", "can_write": False}
        self.assertEqual((resolved["resolved"], resolved["resolved_by"], resolved["opened_by"]), (True, lens, lens))
        self.assertEqual((kept["resolved"], kept["opened_by"], kept["category"], kept["severity"]),
                         (False, lens, "functional", "major"))
        # The thread is read at its reply's time, after the review that opened it was submitted.
        opened = [e for e in json.loads((ROOT / "trials" / "P-49.json").read_text())["exchanges"]
                  if e["request"]["call"].endswith("/pulls/55/reviews")][1]["response"]["body"]["submitted_at"]
        self.assertGreater(kept["opened_at"], opened)


def p26_checks_nodes(exchange: dict) -> list:
    """The check runs a checks answer lists."""
    pr = exchange["response"]["body"]["data"]["repository"]["pullRequest"]
    contexts = pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
    return [n for n in contexts if n["__typename"] == "CheckRun"]


def edits_answer(repo: str, number: int, last, times: list, total=None, more: bool = False) -> dict:
    """An exchange of the port's edits query, in the shape trials/P-58.reader.json recorded: `lastEditedAt`, and each
    edit's `editedAt`, newest first, its `createdAt` the newest edit's, as GitHub gave the opening text's."""
    owner, name = repo.split("/")
    asked = {"query": edits.QUERY, "variables": {"owner": owner, "name": name, "number": number}}
    made = max(times) if times else None
    nodes = [{"editedAt": at, "createdAt": made, "deletedAt": None,
              "editor": {"__typename": "Bot", "login": "cubic-dev-ai", "databaseId": 191113872}} for at in times]
    listed = {"totalCount": len(nodes) if total is None else total,
              "pageInfo": {"hasNextPage": more, "endCursor": "Y3Vyc29y" if nodes else None}, "nodes": nodes}
    editor = nodes[0]["editor"] if nodes else None
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
            "response": {"status": 200, "headers": {},
                         "body": {"data": {"repository": {"pullRequest": {"lastEditedAt": last, "editor": editor,
                                                                          "userContentEdits": listed}}}}}}


class DescriptionEdits(unittest.TestCase):
    PULL = {"number": 26, "base": {"repo": {"full_name": "o/r"}}}

    def read(self, answer: dict):
        return edits.last_edited_at(github.Replay([answer]), self.PULL)

    def test_the_edits_a_trial_recorded_are_read_as_the_port_reads_them(self):  # trials/P-58.reader.json, issue 526
        # The reader App's own read, with a token narrowed to pull_requests: read: the query is the trial's word for
        # word, or the replay answers nothing. The last edit is the workflow's bot's, after a person's, cubic's and
        # CodeRabbit's: whoever edited, the time is the latest.
        canary96 = {"number": 96, "base": {"repo": {"full_name": canary()}}}
        for ex in (0, 2):
            found = exchanges("P-58.reader")[ex]
            self.assertEqual(found["request"]["body"]["query"], edits.QUERY)
            self.assertEqual(edits.last_edited_at(github.Replay([found]), canary96), "2026-11-03T19:24:25Z")

    def test_a_revision_deleted_from_the_history_is_read_as_the_trial_recorded_it(self):  # trials/P-58.deleted.json
        # Issue 549: a person deleted a middle revision from a description's history. GitHub still lists its node, with
        # its editedAt and a deletedAt, and moves neither lastEditedAt nor the count, so the port reads the same time
        # before the deletion and after it, and refuses neither. Two later edits stood above it, so this holds the shape
        # the port is answered, not the time: test_the_last_edit_is_told_by_its_edited_at_never_its_created_at holds
        # that a deleted node's time counts, on a shape no trial recorded: the Maintainer found the browser to offer no
        # deletion of the newest revision.
        canary101 = {"number": 101, "base": {"repo": {"full_name": canary()}}}
        before, after, later = exchanges("P-58.deleted")[2:]
        for found, time in ((before, "2026-11-10T20:48:14Z"), (after, "2026-11-10T20:48:14Z"), (later, "2026-11-10T23:13:57Z")):
            self.assertEqual(found["request"]["body"]["query"], edits.QUERY)
            self.assertEqual(edits.last_edited_at(github.Replay([found]), canary101), time)
        listed = [ex["response"]["body"]["data"]["repository"]["pullRequest"]["userContentEdits"]
                  for ex in (before, after, later)]
        self.assertEqual([[n["deletedAt"] for n in edited["nodes"]] for edited in listed],
                         [[None] * 5, [None, None, "2026-11-10T23:02:37Z", None, None],
                          [None, None, None, "2026-11-10T23:02:37Z", None, None]])
        times = [[n["editedAt"] for n in edited["nodes"]] for edited in listed]
        self.assertEqual((times[0], times[1]), (times[1], times[2][1:]))

    def test_the_last_edit_is_told_by_its_edited_at_never_its_created_at(self):  # trials/P-58.json
        # P-58: the opening text's entry was made with the first later edit, so its createdAt is that edit's, 23 seconds
        # after its editedAt. The time read is the later of lastEditedAt and every editedAt, never a createdAt.
        opening = edits_answer("o/r", 26, "2026-11-03T19:19:03Z", ["2026-11-03T19:19:03Z"])
        node = opening["response"]["body"]["data"]["repository"]["pullRequest"]["userContentEdits"]["nodes"][0]
        node["createdAt"] = "2026-11-03T19:19:26Z"
        self.assertEqual(self.read(opening), "2026-11-03T19:19:03Z")
        # Whichever of the two is later is the time, the reading that stops work.
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T19:25:00Z",
                                                ["2026-11-03T19:24:25Z", "2026-11-03T19:19:03Z"])), "2026-11-03T19:25:00Z")
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T19:19:26Z",
                                                ["2026-11-03T19:24:25Z", "2026-11-03T19:19:03Z"])), "2026-11-03T19:24:25Z")
        # In whatever order GitHub lists them.
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T19:19:26Z",
                                                ["2026-11-03T19:19:03Z", "2026-11-03T19:24:25Z"])), "2026-11-03T19:24:25Z")
        # An edit whose revision was deleted from the history still happened.
        deleted = edits_answer("o/r", 26, "2026-11-03T19:19:26Z", ["2026-11-03T19:24:25Z", "2026-11-03T19:19:03Z"])
        deleted["response"]["body"]["data"]["repository"]["pullRequest"]["userContentEdits"]["nodes"][0]["deletedAt"] = \
            "2026-11-03T19:30:00Z"
        self.assertEqual(self.read(deleted), "2026-11-03T19:24:25Z")
        # A description never edited has no edits and no lastEditedAt: no edit, which is null.
        self.assertIsNone(self.read(edits_answer("o/r", 26, None, [])))

    def test_edits_not_read_whole_are_told_by_last_edited_at(self):  # decision 0140
        # Past the first hundred, or a count past what was listed, the list is short; lastEditedAt moves on every edit of
        # the description, whoever made it, and on nothing else (P-58), so it is the time. Short with none, it is unread.
        listed = ["2026-11-03T19:24:25Z", "2026-11-03T19:19:03Z"]
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T20:00:00Z", listed, more=True)),
                         "2026-11-03T20:00:00Z")
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T20:00:00Z", listed, total=150)),
                         "2026-11-03T20:00:00Z")
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T20:00:00Z", [], total=150)),
                         "2026-11-03T20:00:00Z")
        # Or an edit listed, where one is later: the reading that stops work.
        self.assertEqual(self.read(edits_answer("o/r", 26, "2026-11-03T19:00:00Z", ["2026-11-03T20:30:00Z"], more=True)),
                         "2026-11-03T20:30:00Z")
        for short in (edits_answer("o/r", 26, None, listed, more=True), edits_answer("o/r", 26, None, listed, total=150),
                      edits_answer("o/r", 26, None, [], more=True)):
            with self.assertRaises(github.Unanswered):
                self.read(short)

    def test_edits_that_cannot_be_read_are_refused_never_read_as_no_edit(self):  # decision 0140
        def answer(change):
            found = edits_answer("o/r", 26, "2026-11-03T19:24:25Z", ["2026-11-03T19:24:25Z", "2026-11-03T19:19:03Z"])
            change(found["response"])
            return found
        pr = lambda r: r["body"]["data"]["repository"]["pullRequest"]
        listed = lambda r: pr(r)["userContentEdits"]
        for why, change in (
                ("refused", lambda r: r.update(status=403)),
                ("errors", lambda r: r["body"].update(errors=[{"type": "FORBIDDEN"}])),
                ("no pull request", lambda r: r["body"]["data"]["repository"].update(pullRequest=None)),
                ("no data", lambda r: r["body"].update(data=None)),
                ("data that is no object", lambda r: r["body"].update(data=["x"])),
                ("a repository that is no object", lambda r: r["body"]["data"].update(repository="x")),
                ("a count below the edits listed", lambda r: listed(r).update(totalCount=1)),
                ("a count below none", lambda r: listed(r).update(nodes=[], totalCount=-1)),
                ("no lastEditedAt", lambda r: pr(r).pop("lastEditedAt")),
                ("no lastEditedAt beside no edits",
                 lambda r: (pr(r).pop("lastEditedAt"), listed(r).update(nodes=[], totalCount=0))),
                ("lastEditedAt in words", lambda r: pr(r).update(lastEditedAt="yesterday")),
                ("lastEditedAt in words beside no edits",
                 lambda r: (pr(r).update(lastEditedAt="yesterday"), listed(r).update(nodes=[], totalCount=0))),
                ("no edits", lambda r: pr(r).update(userContentEdits=None)),
                ("no nodes", lambda r: listed(r).update(nodes=None)),
                ("no page", lambda r: listed(r).pop("pageInfo")),
                ("a count in words", lambda r: listed(r).update(totalCount="2")),
                ("a next page in words", lambda r: listed(r)["pageInfo"].update(hasNextPage="false")),
                ("an edit with no time", lambda r: listed(r)["nodes"][1].pop("editedAt")),
                ("an edit's time in words", lambda r: listed(r)["nodes"][0].update(editedAt="2026-11-03")),
                ("an edit on no day the calendar has", lambda r: listed(r)["nodes"][1].update(editedAt="2026-02-31T12:00:00Z")),
                ("an edit that is null", lambda r: listed(r)["nodes"].__setitem__(1, None)),
                ("no repository", lambda r: r["body"]["data"].update(repository=None)),
                ("a page that is null", lambda r: listed(r).update(pageInfo=None)),
                ("a next page of no edits beside a last edit",
                 lambda r: listed(r).update(nodes=[], totalCount=0, pageInfo={"hasNextPage": True, "endCursor": "c"})),
                ("edits with no lastEditedAt", lambda r: pr(r).update(lastEditedAt=None)),
                ("lastEditedAt with no edits", lambda r: listed(r).update(nodes=[], totalCount=0))):
            with self.assertRaises(github.Unanswered, msg=why):
                self.read(answer(change))


class Snapshot(unittest.TestCase):
    NOW = "2026-10-18T03:00:00Z"

    def sequence(self, reread: int) -> list:
        """Pull request 26's reads, in the order the snapshot asks them: trials/P-29.base.json for the pull request,
        its branch, its diff and its read again; trials/P-28.json for its activity and its timeline; the shapes of
        P-29.truncated, P-7 and P-32 for its files, reviews and checks, which no fixture holds for this one."""
        found = exchanges("P-29.base")
        head = found[1]["response"]["body"]["head"]["sha"]
        branch = found[9]["response"]["body"]["commit"]["sha"]
        data = found[1]["response"]["body"]
        return [found[1], found[9], exchanges("P-28")[3], as_compare(found[2], data, branch),
                as_compare(p26_files(), data, branch), exchanges("P-28")[4], p26_reviews(), p26_checks(head),
                closing_answer(canary(), 26, []), threads_answer(canary(), 26, []),
                edits_answer(canary(), 26, "2026-10-18T02:10:00Z", ["2026-10-18T02:10:00Z", "2026-10-18T02:00:05Z"]),
                found[reread]]

    def read(self, reread: int):
        router = Router(github.Replay(self.sequence(reread)), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, canary(), MACHINE, {})
        return facts.snapshot(router, canary(), 26, person(), accounts, True, lambda: self.NOW, recorded=NOTHING,
                opened=NOT_OPENED)

    def test_a_snapshot_tells_the_threads_its_content_so_a_later_review_supersedes(self):  # issue 347
        # A thread a Lens recorded is gone; a later review of that Lens is on the snapshot's own content. The snapshot
        # hands its content id to the threads, so the later review supersedes the record and the threads are whole.
        content = "sha256:" + body("P-29.base", 24)["before the base moved"]
        old = {"lens": "pr-review", "run": "r_01JA6Z", "content_id": "sha256:old", "started_at": "2026-10-21T16:00:00Z"}
        fresh = dict(old, run="r_01JA9B", content_id=content, started_at="2026-10-21T17:00:00Z", reviewed=True)
        gone = ({"PRRT_gone": {"lens": "pr-review", "category": "functional", "severity": "major", "runs": ["r_01JA6Z"]}},
                True, [old, fresh])
        router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, canary(), MACHINE, {})
        got, _ = facts.snapshot(router, canary(), 26, person(), accounts, True, lambda: self.NOW, recorded=gone,
                opened=NOT_OPENED)
        self.assertEqual((got["content_id"], got["complete"]["threads"]), (content, True))

    def test_a_snapshot_holds_every_part_of_the_facts_and_the_title_beside_them(self):
        got, title = self.read(1)
        self.assertEqual(title, body("P-29.base", 1)["title"])
        self.assertEqual((got["item"]["number"], got["class"], got["targets_protected"], got["diff"]["files"]),
                         (26, "maintainer", False, 1))
        self.assertEqual(got["content_id"], "sha256:" + body("P-29.base", 24)["before the base moved"])
        # The activity read is of a later push than the head the pull request was read at: no pusher, and the push's
        # time is the read's, so nothing reads as placed after a push it could not see.
        self.assertEqual((got["last_pusher"], got["last_push_at"]), (None, self.NOW))
        self.assertEqual(got["complete"], {"acceptance": True, "reviews": True, "threads": True, "checks": True,
                                           "diff": True, "changed_paths": True, "runs": True, "timeline": True})
        self.assertIsNone(got["acceptance"])
        # The fact is given in every snapshot, null where no Role opens pull requests: the schema does not require it,
        # and the port never leaves it out (issue 823).
        self.assertEqual(("opened_for" in got, got["opened_for"]), (True, None))
        self.assertEqual(got["description_edited_at"], "2026-10-18T02:10:00Z")
        self.assertNotIn(title, json.dumps(got))

    def test_a_snapshot_whose_description_edits_cannot_be_read_is_refused(self):  # decision 0140
        # The Kernel reads the field's absence as unread, and the snapshot never gives it absent: an answer it cannot
        # read refuses the whole, as any part does, and the pull request is read again at the next pass.
        seq = self.sequence(1)
        seq[10] = copy.deepcopy(seq[10])
        seq[10]["response"]["body"]["data"]["repository"]["pullRequest"]["lastEditedAt"] = None
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        with self.assertRaises(github.Unanswered):
            facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                           lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)

    def test_a_snapshot_names_the_part_github_did_not_answer(self):  # pull request 688, the dry run
        # A snapshot refused says which of its reads GitHub did not answer, by a name of its own and never by what GitHub
        # said, so the reader's step can print it; a read that answered nothing is the part it is.
        parts = ("pull", "base", "push", "diff", "paths", "timeline", "reviews", "checks", "acceptance", "threads",
                 "edits", "unchanged")
        for answered, part in enumerate(parts):
            router = Router(github.Replay(self.sequence(1)[:answered]), {"don-petry": "admin"})
            with self.assertRaises(github.Unanswered) as raised:
                facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                               lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
            self.assertEqual(getattr(raised.exception, "part", None), part, answered)
        # So is a part that asks GitHub nothing of its own, read from what the others answered.
        no = lambda *a, **k: (_ for _ in ()).throw(github.Unanswered("what GitHub said"))
        pushed = pull.last_push
        for target, name, standin, part in ((timeline, "since_writer", no, "writer"),
                                             (timeline, "label_events", no, "labels"),
                                             (pull, "last_push", lambda *a: (pushed(*a)[0] or "don-petry", None), "push"),
                                             (facts, "validate", lambda *a: ["a fact out of its schema"], "schema")):
            router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
            with unittest.mock.patch.object(target, name, standin), self.assertRaises(github.Unanswered) as raised:
                facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                               lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
            self.assertEqual(getattr(raised.exception, "part", None), part, name)
        # A fault of the snapshot's own code is named by its part as a read GitHub refused is, and one in putting the
        # facts together, after the last read, by a part of its own (decision 0187).
        odd = lambda *a, **k: (_ for _ in ()).throw(TypeError("an answer no adapter expected"))
        for target, name, part in ((timeline, "bounded", "timeline"), (timeline, "since_writer", "writer"),
                                   (timeline, "reopened_at", "assembly")):
            router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
            with unittest.mock.patch.object(target, name, odd), self.assertRaises(TypeError) as raised:
                facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                               lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
            self.assertEqual(getattr(raised.exception, "part", None), part, name)
        # A pull request that moved while it was read is still a Moved, which the pass reads again.
        router = Router(github.Replay(self.sequence(12)), {"don-petry": "admin"})
        with self.assertRaises(facts.Moved) as raised:
            facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                           lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertIsNone(getattr(raised.exception, "part", None))

    def test_a_snapshot_is_read_whole_through_the_approvers_transport(self):  # pull request 688, the fourth dry run
        # The approving act reads the item again through its token held to the item (`effects.Approving`): every read
        # the snapshot sends goes through it, the compare of two commits among them, whose path holds two dots together.
        item = {"repo": canary(), "type": "pull_request", "number": 26}
        seen = Recording(Router(github.Replay(self.sequence(1)), {"don-petry": "admin"}))
        held = effects.Approving(seen, item)
        got, _, head = facts.snapshot(held, canary(), 26, person(), timeline.Accounts(held, canary(), MACHINE, {}), True,
                                      lambda: self.NOW, with_head=True, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual(got, self.read(1)[0])
        compared = [r["path"] for r in seen.sent if "/compare/" in r["path"]]
        self.assertEqual(len(compared), 2, compared)
        self.assertTrue(all(p.endswith("..." + head) for p in compared), compared)

    def test_a_snapshot_hands_back_its_head(self):  # #193's ruling 10
        router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
        got, title, head = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}),
                                          True, lambda: self.NOW, with_head=True, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual(head, self.sequence(1)[0]["response"]["body"]["head"]["sha"])
        self.assertNotIn(head, json.dumps(got))

    def test_a_snapshot_keeps_its_reads_for_reconciliation_only_once_it_is_whole(self):  # decision 0061
        # Reconciliation reads what the snapshot read, as GitHub gave it, so no read is made twice; a snapshot refused
        # keeps nothing, and reconciliation of that pull request is short.
        router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
        kept = {}
        facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                       lambda: self.NOW, kept, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual(sorted(kept), ["check_runs", "cut", "events", "reviews", "threads"])
        # What was cut at its bound is kept too, for the seen port to read again from its end (issue 1009).
        self.assertEqual(kept.pop("cut"), {"events": False, "reviews": False})
        self.assertTrue(all(isinstance(v[0], list) and v[1] is True for v in kept.values()))
        self.assertEqual(kept["events"][0], exchanges("P-28")[4]["response"]["body"])
        self.assertEqual(len(kept["check_runs"][0]), len([n for n in p26_checks_nodes(self.sequence(1)[7])]))
        self.assertTrue(kept["check_runs"][0] and all(n["__typename"] == "CheckRun" for n in kept["check_runs"][0]))
        router = Router(github.Replay(self.sequence(12)), {"don-petry": "admin"})
        kept = {}
        with self.assertRaises(facts.Moved):
            facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                           lambda: self.NOW, kept, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual(kept, {})

    def test_a_snapshot_holds_when_the_pull_request_was_last_reopened(self):  # issue 378
        # The timeline the snapshot reads gives the reopening: none on P-28's, and P-7.reopened's shape once one is there.
        got, _ = self.read(1)
        self.assertIsNone(got["last_reopened_at"])
        seq = self.sequence(1)
        reopening = [e for e in exchanges("P-7.reopened")[0]["response"]["body"] if e["event"] == "reopened"][0]
        seq[5] = copy.deepcopy(seq[5])
        seq[5]["response"]["body"] = seq[5]["response"]["body"] + [reopening]
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual(got["last_reopened_at"], reopening["created_at"])

    def test_a_snapshot_names_each_lens_run_whose_record_is_past_retention(self):  # issue 346
        # What the Lenses recorded names each Run whose applied/1 is past retention; the snapshot holds them, by run id,
        # and none where none is, so the Kernel asks those Lenses' reviews again.
        got, _ = self.read(1)
        self.assertEqual(got["expired_reviews"], [])
        gone = [{"lens": "pr-review", "run": "r_01JA9B", "content_id": "sha256:5d0c",
                 "started_at": "2026-10-21T16:00:00Z", "reviewed": False, "expired": True},
                {"lens": "pr-review", "run": "r_01JA6Z", "content_id": "sha256:5d0c",
                 "started_at": "2026-10-21T15:00:00Z", "reviewed": True}]
        router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, opened=NOT_OPENED, recorded=({}, True, gone))
        self.assertEqual(got["expired_reviews"], ["r_01JA9B"])

    def test_a_snapshot_whose_closing_issue_asks_for_a_contract_is_not_read_whole_on_it(self):
        seq = self.sequence(1)
        at = len(seq) - 4
        seq[at:at + 1] = [closing_answer(canary(), 26, [36]), issue_timeline(canary(), 36, [label_event("labeled")])]
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["acceptance"], got["complete"]["acceptance"]), (None, False))
        self.assertIs(got["acceptance_bounded"], False)

    def test_a_snapshot_says_whether_its_acceptance_read_was_cut(self):  # issue 986, decision 0234
        # The port always gives the fact, so a port that dropped it is caught: false where nothing was cut, and true
        # where the closing issue's timeline was cut at its tenth page, beside acceptance not whole.
        seq = self.sequence(1)
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertIs(got["complete"]["acceptance"], True)
        self.assertIs(got["acceptance_bounded"], False)
        self.assertIs(got["timeline_bounded"], False)
        nxt = '<https://x>; rel="next"'
        at = len(seq) - 4
        seq[at:at + 1] = [closing_answer(canary(), 26, [36]), issue_timeline(canary(), 36, [], more=True)] + [
            rest_answer("/repos/%s/issues/36/timeline?per_page=100&page=%d" % (canary(), n), [], nxt) for n in range(2, 11)]
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["acceptance"], got["complete"]["acceptance"]), (None, False))
        self.assertIs(got["acceptance_bounded"], True)
        self.assertIs(got["timeline_bounded"], False)        # the closing issue's cut is not its own (Astra)

    def test_a_snapshot_says_whether_closing_references_name_another_issue(self):  # issue 1185
        # The port always gives the fact: false for a person's pull request, and true for the opener's own, bound to
        # issue 36 by its branch, whose closing references name issue 37, beside acceptance not whole.
        got, _ = self.read(1)
        self.assertIs(got["closes_another_issue"], False)
        seq = self.sequence(1)
        ref = seq[0]["response"]["body"]["head"]["ref"]
        for at in (0, len(seq) - 1):
            seq[at] = copy.deepcopy(seq[at])
            seq[at]["response"]["body"]["user"] = {"login": "combsmith-sf-dev-lead[bot]", "id": 12, "type": "Bot"}
            seq[at]["response"]["body"]["head"]["ref"] = "factory-work/issue-36-1"
        # The head branch's activity is asked by the branch's name.
        seq[2] = json.loads(json.dumps(seq[2]).replace("refs/heads/" + ref, "refs/heads/factory-work/issue-36-1"))
        seq[len(seq) - 4] = closing_answer(canary(), 26, [37])
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, opener=(12, "Bot"), recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["acceptance"], got["complete"]["acceptance"], got["closes_another_issue"]), (None, False, True))
        # A bound list GitHub has not caught up with is read short, and names no other issue (Astra).
        seq[len(seq) - 4] = closing_answer(canary(), 26, [], total=1)
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, opener=(12, "Bot"), recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["complete"]["acceptance"], got["closes_another_issue"]), (False, False))

    def test_a_snapshot_says_whether_its_own_timeline_was_cut(self):  # issue 1009, decision 0234
        # Anyone can comment on, or review, a pull request, so its timeline and its reviews are read to ten pages each. A
        # tenth that names an eleventh is not whole, the eleventh is never asked, and a cut timeline is said; a
        # timeline read whole says it was not cut. Each review is an event of the timeline too.
        nxt = '<https://x>; rel="next"'

        def paged(seq, at, path):
            first = copy.deepcopy(seq[at])
            first["response"]["headers"] = dict(first["response"]["headers"] or {}, link=nxt)
            eleventh = rest_answer("%s&page=11" % path, [])
            seq[at:at + 1] = [first] + [rest_answer("%s&page=%d" % (path, n), [], nxt) for n in range(2, 11)]
            return eleventh

        def snap(seq):
            router = Router(github.Replay(seq), {"don-petry": "admin"})
            got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}),
                                    True, lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
            return got
        got = snap(self.sequence(1))
        self.assertIs(got["complete"]["timeline"], True)
        self.assertIs(got["timeline_bounded"], False)
        seq = self.sequence(1)
        eleventh = paged(seq, 5, "/repos/%s/issues/26/timeline?per_page=100" % canary())
        seq.append(eleventh)
        replay, kept = github.Replay(seq), {}
        router = Router(replay, {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, kept, recorded=NOTHING, opened=NOT_OPENED)
        # The cut is kept for the seen port, which reads that timeline again from its end (issue 1009).
        self.assertEqual(kept["cut"], {"events": True, "reviews": False})
        self.assertIs(got["complete"]["timeline"], False)
        self.assertIs(got["timeline_bounded"], True)
        self.assertIs(kept["events"][1], False)               # reconciliation reads it short too (Astra)
        # Given what the snapshot kept, the seen port reads that timeline again from its end (the Lens on #1152).
        from adapters import seen
        from tests.test_reconcile import APPS, IDENTITIES, Pages
        path = "/repos/%s/issues/26/timeline?per_page=100" % canary()
        pages = Pages({path: [[]] * 3})
        seen.read(pages, {"repo": canary(), "type": "pull_request", "number": 26}, kept, IDENTITIES, APPS, self.NOW)
        self.assertIn(path + "&page=3", [p for _, p in pages.asked])
        self.assertIs(got["complete"]["reviews"], True)       # with no dismissal, the reviews stay whole (Carbon)
        self.assertEqual([asked[1] for asked, _ in replay._left], [eleventh["request"]["call"].split(" ", 1)[1]])
        # A review dismissed past the cut, whose dismissal the timeline read does not hold, leaves the reviews not
        # whole, never the snapshot refused: the cut is still said (Claude, security).
        seq = self.sequence(1)
        dismissed = next(r for r in body("P-7", 22) if r["state"] == "DISMISSED")
        seq[6] = copy.deepcopy(seq[6])
        seq[6]["response"]["body"] = [dismissed]
        paged(seq, 5, "/repos/%s/issues/26/timeline?per_page=100" % canary())
        router = Router(github.Replay(seq), {"don-petry": "admin"}, {dismissed["commit_id"]: "diff --git a/x b/x\n"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["complete"]["timeline"], got["complete"]["reviews"], got["reviews"]), (False, False, []))
        self.assertIs(got["timeline_bounded"], True)
        # The reviews past their ten pages leave the reviews not whole, and are said cut too, whatever the timeline
        # gave (Astra, security); ten pages that end there are whole.
        seq = self.sequence(1)
        paged(seq, 6, "/repos/%s/pulls/26/reviews?per_page=100" % canary())
        got = snap(seq)
        self.assertEqual((got["complete"]["reviews"], got["complete"]["timeline"]), (False, True))
        self.assertIs(got["timeline_bounded"], True)
        for at, path, part in ((5, "/repos/%s/issues/26/timeline?per_page=100", "timeline"),
                               (6, "/repos/%s/pulls/26/reviews?per_page=100", "reviews")):
            seq = self.sequence(1)
            paged(seq, at, path % canary())
            seq[at + 9]["response"]["headers"] = {"link": ""}
            got = snap(seq)
            self.assertIs(got["complete"][part], True, part)
            self.assertIs(got["timeline_bounded"], False, part)
        # Reviews cut beside a timeline read short within its bound are a cut all the same (Carbon).
        seq = self.sequence(1)
        seq[5] = copy.deepcopy(seq[5])
        seq[5]["response"]["body"] = {"message": "not a list"}
        paged(seq, 6, "/repos/%s/pulls/26/reviews?per_page=100" % canary())
        got = snap(seq)
        self.assertEqual((got["complete"]["timeline"], got["complete"]["reviews"], got["timeline_bounded"]),
                         (False, False, True))
        # Both cut is a cut (Astra).
        seq = self.sequence(1)
        paged(seq, 6, "/repos/%s/pulls/26/reviews?per_page=100" % canary())
        paged(seq, 5, "/repos/%s/issues/26/timeline?per_page=100" % canary())
        self.assertIs(snap(seq)["timeline_bounded"], True)
        # A reviews list cut is kept as cut for the seen port too (Astra).
        seq = self.sequence(1)
        paged(seq, 6, "/repos/%s/pulls/26/reviews?per_page=100" % canary())
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        kept = {}
        facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                       lambda: self.NOW, kept, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual(kept["cut"], {"events": False, "reviews": True})
        # A timeline read short within the bound and a review dismissed past what it read: the reviews are short too,
        # never the snapshot refused, and nothing is said cut (Astra).
        seq = self.sequence(1)
        seq[6] = copy.deepcopy(seq[6])
        seq[6]["response"]["body"] = [dismissed]
        paged(seq, 5, "/repos/%s/issues/26/timeline?per_page=100" % canary())
        seq[6]["response"]["body"] = {"message": "not a list"}
        del seq[7:15]
        router, kept = Router(github.Replay(seq), {"don-petry": "admin"}, {dismissed["commit_id"]: "diff --git a/x b/x\n"}), {}
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, kept, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["complete"]["timeline"], got["complete"]["reviews"], got["timeline_bounded"], got["reviews"]),
                         (False, False, False, []))     # its diff readable, it is the dismissal that leaves it out (Carbon)
        self.assertEqual(kept["cut"], {"events": False, "reviews": False})   # reviews short are not cut (Carbon)
        # A timeline read short within the bound, a page that is no list, is not cut: it defers as any read short.
        seq = self.sequence(1)
        paged(seq, 5, "/repos/%s/issues/26/timeline?per_page=100" % canary())
        seq[6]["response"]["body"] = {"message": "not a list"}
        del seq[7:15]
        router, kept = Router(github.Replay(seq), {"don-petry": "admin"}), {}
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, kept, recorded=NOTHING, opened=NOT_OPENED)
        self.assertIs(got["complete"]["timeline"], False)
        self.assertIs(got["timeline_bounded"], False)
        self.assertIs(got["complete"]["reviews"], True)       # with no dismissal, the reviews stay whole (Carbon)
        self.assertEqual(kept["cut"], {"events": False, "reviews": False})   # short is not cut, for the seen port (Carbon)
        # A review submitted on a later page, past a first page of a hundred, reaches the snapshot (Astra).
        approved = next(r for r in body("P-7", 22) if r["state"] == "APPROVED")
        seq = self.sequence(1)
        paged(seq, 6, "/repos/%s/pulls/26/reviews?per_page=100" % canary())
        seq[6]["response"]["body"] = [{"id": n, "state": "PENDING"} for n in range(100)]
        seq[7]["response"]["body"] = [approved]
        seq[15]["response"]["headers"] = {"link": ""}
        router = Router(github.Replay(seq), {"don-petry": "admin"}, {approved["commit_id"]: "diff --git a/x b/x\n"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual([(r["state"], r["commit"]) for r in got["reviews"]], [("approved", approved["commit_id"])])
        self.assertIs(got["complete"]["reviews"], True)
        # Reviews cut beside a timeline read short, not cut, with a dismissal it cannot explain: the row is left out,
        # and the reviews' cut is still said (Astra).
        seq = self.sequence(1)
        seq[5] = copy.deepcopy(seq[5])
        seq[5]["response"]["body"] = {"message": "not a list"}
        seq[6] = copy.deepcopy(seq[6])
        seq[6]["response"]["body"] = [dismissed]
        paged(seq, 6, "/repos/%s/pulls/26/reviews?per_page=100" % canary())
        got = snap(seq)
        self.assertEqual((got["complete"]["timeline"], got["complete"]["reviews"], got["timeline_bounded"], got["reviews"]),
                         (False, False, True, []))

    def test_a_snapshot_reads_the_ask_of_the_openers_pull_request_by_its_branch(self):  # issue 295
        # Told that the App that opens pull requests is this one's author, the snapshot reads its branch, which is no
        # branch of the Factory's: not whole on its contract, and the closing references are not read.
        author = body("P-29.base", 1)["user"]
        seq = [e for e in self.sequence(1) if "/graphql" not in e["request"]["call"] or "Closing" not in json.dumps(e)]
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, opener=(author["id"], author["type"]), recorded=NOTHING,
                                        opened=NOT_OPENED)
        self.assertEqual((got["acceptance"], got["complete"]["acceptance"]), (None, False))
        # What the opening Runs recorded is handed to the acceptance read as it was given (issue 342).
        made, handed = {"named": {26: [("r_01JA7Q", 36)]}, "unreadable": set(), "whole": True}, []
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        with mock.patch.object(facts.acceptance, "bounded",
                               lambda transport, pull_, accounts, opener=None, opened=None: handed.append(opened)
                               or (None, True, False, False)):
            facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                           lambda: self.NOW, opener=(author["id"], author["type"]), recorded=NOTHING, opened=made)
        self.assertIs(handed[0], made)
        # The issue it was opened for is the binding's, asked of the pull request as first read, with the opener and
        # what the opening Runs recorded; this one's branch is no branch of the Factory's, so it names none (issue 823).
        self.assertEqual(("opened_for" in got, got["opened_for"]), (True, None))
        router, asked = Router(github.Replay(seq), {"don-petry": "admin"}), []
        with mock.patch.object(facts.acceptance, "opened_for",
                               lambda pull_, opener, opened: asked.append((pull_["number"], opener, opened)) or 36):
            got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}),
                                    True, lambda: self.NOW, opener=(author["id"], author["type"]), recorded=NOTHING,
                                    opened=made)
        self.assertEqual((got["opened_for"], asked), (36, [(26, (author["id"], author["type"]), made)]))

    def test_the_bases_head_and_a_pushs_time_are_read_or_refused(self):
        self.assertEqual(pull.base(replay("P-29.base", 9), body("P-29.base", 1))["head"],
                         body("P-29.base", 9)["commit"]["sha"])
        headless = copy.deepcopy(exchanges("P-29.base")[9])
        headless["response"]["body"]["commit"] = None
        with self.assertRaises(github.Unanswered):
            pull.base(github.Replay([headless]), body("P-29.base", 1))
        pushed = pull.last_push(replay("P-28", 7), body("P-28", 10))
        self.assertEqual(pushed, ("don-petry", body("P-28", 7)[0]["timestamp"]))
        odd = copy.deepcopy(exchanges("P-28")[7])
        odd["response"]["body"][0]["timestamp"] = "yesterday"
        self.assertEqual(pull.last_push(github.Replay([odd]), body("P-28", 10)), ("don-petry", None))

    def test_a_snapshot_whose_head_moved_while_it_was_read_is_refused(self):
        # As Moved, which the approving act classes as a change under it, not a read that failed (issue 195).
        with self.assertRaises(facts.Moved):
            self.read(12)

    def test_a_snapshot_of_a_pull_request_that_changed_while_it_was_read_is_refused(self):
        # trials/P-29.base.json: the head did not move and the pull request's updated_at did, 50 s after its base had.
        # A move of the base does not itself move it (trials/P-40.at-once.json; decision 0214). Any change between the
        # first read and the last, a label added after the timeline was read among them, makes the parts of two pull
        # requests.
        self.assertEqual(body("P-29.base", 6)["head"]["sha"], body("P-29.base", 1)["head"]["sha"])
        self.assertNotEqual(body("P-29.base", 6)["updated_at"], body("P-29.base", 1)["updated_at"])
        with self.assertRaises(facts.Moved):
            self.read(6)

    def test_a_snapshot_whose_merge_state_changed_while_it_was_read_is_refused(self):  # decision 0214
        # trials/P-40.at-once.json: for a second after its base moved the pull request still read as merging, then as
        # not worked out, then as conflicting, and its head and its updated_at were the same at each. So the last read
        # is held to the merge state the first gave: one that no longer says it is of a pull request that moved.
        repo = json.loads((ROOT / "trials" / "P-40.at-once.json").read_text())["repo"]
        at = lambda i: dict(body("P-40.at-once", i), base=dict(body("P-40.at-once", i)["base"], repo={"full_name": repo}))

        class Answers:
            def __init__(self, answer):
                self.answer = answer

            def send(self, request):
                return {"status": 200, "headers": {}, "body": copy.deepcopy(self.answer)}
        before, stale, unknown, conflict = at(8), at(11), at(13), at(16)
        self.assertEqual([r["mergeable"] for r in (before, stale, unknown, conflict)], [True, True, None, False])
        self.assertEqual({(r["updated_at"], r["head"]["sha"]) for r in (before, stale, unknown, conflict)},
                         {(before["updated_at"], before["head"]["sha"])})
        # A last read that repeats the first is no move, and that is all this can see: a first read from before the
        # base moved and a last one from the stale second after it are one merge state.
        self.assertTrue(pull.unchanged(Answers(stale), before))
        self.assertTrue(pull.unchanged(Answers(conflict), conflict))
        for was, again in ((stale, unknown), (stale, conflict), (conflict, unknown), (conflict, stale),
                           (stale, dict(stale, mergeable=1)), (conflict, dict(conflict, mergeable=0))):
            self.assertFalse(pull.unchanged(Answers(again), was), (was["mergeable"], again["mergeable"]))
        # The time is read first: a last read with none is a read GitHub did not answer, whatever its merge state.
        with self.assertRaises(github.Unanswered) as raised:
            pull.unchanged(Answers(dict(conflict, updated_at=None)), stale)
        self.assertNotIsInstance(raised.exception, facts.Moved)
        # A first read that gave no merge state is kept, whatever the last gives: its facts say it is not worked out.
        for again in (unknown, stale, conflict):
            self.assertTrue(pull.unchanged(Answers(again), unknown), again["mergeable"])
        # A number is no merge state either, though Python counts 1 as true and 0 as false.
        for first in (dict(stale, mergeable=1), dict(conflict, mergeable=0)):
            for again in (unknown, stale, conflict):
                self.assertTrue(pull.unchanged(Answers(again), first), (first["mergeable"], again["mergeable"]))

    def test_a_pull_request_whose_updated_at_cannot_be_read_has_not_moved(self):  # issue 658
        # Either read without a time is a read GitHub did not answer, not a move: it earns no pass's grace.
        first = body("P-29.base", 1)

        class Answers:
            def __init__(self, answer):
                self.answer = answer

            def send(self, request):
                return {"status": 200, "headers": {}, "body": copy.deepcopy(self.answer)}
        for was, again in ((dict(first, updated_at=None), first), (first, dict(first, updated_at=None))):
            with self.assertRaises(github.Unanswered) as raised:
                pull.unchanged(Answers(again), was)
            self.assertNotIsInstance(raised.exception, facts.Moved)
        self.assertTrue(pull.unchanged(Answers(first), first))
        self.assertFalse(pull.unchanged(Answers(dict(first, updated_at="2026-10-11T13:00:00Z")), first))

    def test_a_push_that_names_its_pusher_and_no_time_is_refused(self):
        seq = self.sequence(1)
        entry = seq[2]["response"]["body"][0]
        entry["after"] = body("P-29.base", 1)["head"]["sha"]
        router = Router(github.Replay(copy.deepcopy(seq)), {"don-petry": "admin"})
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((got["last_pusher"], got["last_push_at"]), ("don-petry", entry["timestamp"]))
        entry["timestamp"] = "yesterday"
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        with self.assertRaises(github.Unanswered):
            facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                           lambda: self.NOW, recorded=NOTHING, opened=NOT_OPENED)

    def test_a_snapshot_holds_every_thread_read_and_says_whether_they_were_read_whole(self):
        seq = self.sequence(1)
        seq[9] = threads_answer(canary(), 26, [thread_node("PRRT_1", PERSON), thread_node("PRRT_2", LENS)])
        # The threads are held to what the Lenses recorded: a Lens thread takes its Finding's category, and what
        # could not be read leaves them not whole (adapters/applied.py, issue 338).
        found = ({"PRRT_2": {"lens": "coderabbit", "category": "functional", "severity": "minor"}}, True)
        for recorded_, want in ((found, (True, "functional")), ((found[0], False), (False, "functional"))):
            router = Router(github.Replay(copy.deepcopy(seq)), {"don-petry": "admin"})
            accounts = timeline.Accounts(router, canary(), MACHINE, {LENS[1:]: "coderabbit"})
            got, _ = facts.snapshot(router, canary(), 26, person(), accounts, True, lambda: self.NOW,
                    recorded=recorded_,
                    opened=NOT_OPENED)
            self.assertEqual((got["complete"]["threads"], got["threads"][1]["category"]), want)
        router = Router(github.Replay(copy.deepcopy(seq)), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, canary(), MACHINE, {LENS[1:]: "coderabbit"})
        got, _ = facts.snapshot(router, canary(), 26, person(), accounts, False, lambda: self.NOW, recorded=NOTHING,
                opened=NOT_OPENED)
        self.assertEqual([(t["id"], t["category"]) for t in got["threads"]], [("PRRT_1", "human"), ("PRRT_2", None)])
        self.assertEqual((got["complete"]["threads"], got["complete"]["runs"]), (True, False))
        seq[9]["response"]["body"]["data"]["repository"]["pullRequest"]["reviewThreads"]["totalCount"] = 3
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, canary(), MACHINE, {LENS[1:]: "coderabbit"})
        got, _ = facts.snapshot(router, canary(), 26, person(), accounts, True, lambda: self.NOW, recorded=NOTHING,
                opened=NOT_OPENED)
        self.assertIs(got["complete"]["threads"], False)

    def test_only_a_required_lenss_own_apps_open_thread_defers(self):
        # A thread is a Lens thread only when its author is that Lens's own App, by account id and type. An outside
        # reviewer's thread, CodeRabbit's or Codex's, is no required Lens's: with no category it does not defer.
        # Only a required model Lens's own App's open thread with neither defers, until harness/ uploads its record.
        from kernel import derive
        config = json.loads((ROOT / "config" / "defaults.json").read_text())
        role = ("combsmith-sf-pr-review", 99, "Bot")
        seq = self.sequence(1)
        seq[9] = threads_answer(canary(), 26, [thread_node("PRRT_1", LENS), thread_node("PRRT_2", role),
                                               thread_node("PRRT_3", APP), thread_node("PRRT_4", PERSON)])
        router = Router(github.Replay(seq), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, canary(), MACHINE, {LENS[1:]: "coderabbit", role[1:]: "pr-review"})
        got, _ = facts.snapshot(router, canary(), 26, person(), accounts, True, lambda: self.NOW, recorded=NOTHING,
                opened=NOT_OPENED)
        self.assertEqual(config["required_lenses"]["model"], ["pr-review"])
        self.assertEqual(derive.unreadable_threads(got, dict(config, approver=APPROVER)), ["PRRT_2"])

    def test_the_snapshots_time_is_taken_after_its_last_read(self):
        replay = github.Replay(self.sequence(1))
        router = Router(replay, {"don-petry": "admin"})
        left = []
        got, _ = facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                                lambda: left.append(len(replay._left)) or self.NOW, recorded=NOTHING, opened=NOT_OPENED)
        self.assertEqual((left, got["read_at"]), ([0], self.NOW))

    def test_a_snapshot_that_does_not_hold_to_the_schema_is_refused(self):
        # A part the reads give that facts/1 does not take, here a time out of its range, refuses the whole.
        router = Router(github.Replay(self.sequence(1)), {"don-petry": "admin"})
        with self.assertRaises(github.Unanswered):
            facts.snapshot(router, canary(), 26, person(), timeline.Accounts(router, canary(), MACHINE, {}), True,
                           lambda: "2026-10-18T24:00:00Z", recorded=NOTHING, opened=NOT_OPENED)


class ChecksAsked(unittest.TestCase):
    @pending
    def test_a_required_check_reports_on_every_head_and_a_rerun_replaces_only_its_own(self):
        # Decisions 0015 and 0018: a required check reports on every head and in the merge queue, and only a re-run of
        # the same job in the same check suite replaces an earlier run, so two suites' runs of one name both stand in
        # the rollup the port reads. GitHub's behaviour, which P-42 (issue 250) records, its last exchange saying what
        # was seen; until its fixture lands, this test is expected to fail.
        seen = body("P-42", -1)
        self.assertEqual((seen["reported on every head"], seen["reported in the merge queue"],
                          seen["both suites' runs of one name listed"], seen["a re-run replaced only its own"]),
                         (True, True, True, True))

    @pending
    def test_a_dynamic_workflows_path_is_read_as_github_gives_it(self):
        # Decision 0018: a check GitHub Actions ran from a dynamic workflow, CodeQL's default set-up among them, is given
        # with that path verbatim. The GraphQL rollup names no file for it (trials/P-32.json), so the read that gives
        # it, the check suite's workflow run by REST, is still to be built.
        node = p32_pull()
        got = checks.read(github.Replay([checks_answer(node)]), as_pull(node))
        codeql = next(c for c in got["checks"] if c["name"] == "Analyze (actions)")
        self.assertTrue(str(codeql["workflow"]).startswith("dynamic/"))


def home_file(name: str, data: bytes, path: str = None, **change) -> dict:
    """One case of a stand-in home, `o/home`, as GitHub's contents API answers for a file: its bytes base64 encoded and
    wrapped at 60 characters, as GitHub wraps them. The bytes are no case: nothing of the home is in this repo."""
    path = path or "pr-review/%s.json" % name
    encoded = base64.b64encode(data).decode()
    body = {"type": "file", "encoding": "base64", "size": len(data), "name": path.split("/")[-1], "path": path,
            "content": "\n".join(encoded[i:i + 60] for i in range(0, len(encoded), 60)) + "\n"}
    body.update(change)
    return {"request": {"via": "rest", "call": "GET /repos/o/home/contents/pr-review/%s.json" % name, "headers": {}},
            "response": {"status": 200, "headers": {"content-type": "application/json; charset=utf-8"}, "body": body}}


def home_set(*named) -> dict:
    return {"schema": "eval-set/1", "role": "pr-review", "intent": "review-change", "count": len(named),
            "cases": [{"id": n, "sha256": hashlib.sha256(d).hexdigest()} for n, d in named]}


class Heldout(unittest.TestCase):
    ONE, TWO = b"stand-in one\n" * 9, bytes(range(256))

    def test_a_held_out_case_is_its_hashed_bytes(self):
        # Issue 309: each case the manifest names is asked for by its Role and id, once, in its order, and handed back
        # as exactly the bytes the manifest hashed; GitHub's base64, wrapped, is decoded whole.
        manifest = home_set(("c-1", self.ONE), ("c-2", self.TWO))
        home = github.Replay([home_file("c-1", self.ONE), home_file("c-2", self.TWO)])
        self.assertEqual([heldout.case(home, "o", "home", manifest["role"], e) for e in manifest["cases"]],
                         [(self.ONE, None, None), (self.TWO, None, None)])

    def test_a_held_out_case_not_read_whole_says_why(self):
        entry = home_set(("c-1", self.ONE))["cases"][0]

        def read(found, owner="o", name="home", role="pr-review", which=entry):
            return heldout.case(github.Replay(found), owner, name, role, which)
        missing = home_file("c-1", self.ONE)
        missing["response"].update(status=404, body={"message": "Not Found"})
        refused = home_file("c-1", self.ONE)
        refused["response"]["status"] = 500
        large = home_file("c-1", b"", size=heldout.LARGEST + 1, content="", encoding="none")
        for found, code in (([missing], "not_found"), ([refused], "unanswered"), ([], "unanswered"),
                            ([home_file("c-1", self.TWO)], "hash_differs"), ([large], "too_large"),
                            ([home_file("c-1", self.ONE, type="dir")], "not_found"),
                            ([home_file("c-1", self.ONE, path="other/c-1.json")], "not_found"),
                            ([home_file("c-1", self.ONE, size=True)], "not_found"),
                            ([home_file("c-1", self.ONE, size=-1)], "not_found"),
                            ([home_file("c-1", self.ONE, encoding="none")], "unanswered"),
                            ([home_file("c-1", self.ONE, content="not base64!")], "unanswered"),
                            ([home_file("c-1", self.ONE, size=len(self.ONE) - 1)], "unanswered"),
                            ([home_file("c-1", self.ONE, content=None)], "unanswered")):
            status = 404 if found == [missing] else 500 if found == [refused] else None
            self.assertEqual(read(found), (None, code, status), code)
        refused["response"]["body"] = "not json"
        refused["response"]["status"] = 200
        self.assertEqual(read([refused]), (None, "unanswered", None))
        self.assertEqual(read([home_file("c-1", self.ONE, size=heldout.LARGEST)]), (None, "unanswered", None))
        # GitHub's base64 holds its alphabet and line breaks alone: anything else is no answer of GitHub's.
        loose = home_file("c-1", self.ONE)
        loose["response"]["body"]["content"] = "*" + loose["response"]["body"]["content"]
        self.assertEqual(read([loose]), (None, "unanswered", None))
        # A case or a Role that could name another file, and a home that could name another repo or climb out of one,
        # are refused before anything is asked: the stand-in would answer anything, and is asked nothing.
        asked = []

        class Anything:
            def send(self, req):
                asked.append(req["path"])
                return home_file("c-1", self.ONE)["response"]
        Anything.ONE = self.ONE
        for which, role in ((dict(entry, id="../c-1"), "pr-review"), (dict(entry, id="c-1.json"), "pr-review"),
                            (dict(entry, id="a/b"), "pr-review"), (dict(entry, id="c%2e1"), "pr-review"),
                            (dict(entry, sha256="x"), "pr-review"), ("c-1", "pr-review"), (entry, "pr-review/.."), (entry, "a/b"), (entry, "pr%2ereview"),
                            (entry, "Pr-Review"), (entry, None), (dict(entry, id=7), "pr-review")):
            self.assertEqual(heldout.case(Anything(), "o", "home", role, which), (None, "not_this_set", None), (which, role))
        for owner, name in (("o", ".."), ("o", "."), ("o/x", "home"), ("o", "home/contents"), ("-o", "home"),
                            ("o", "home?ref=x"), ("o", "home%2fx"), (None, "home"), ("o", ""), ("o", None)):
            self.assertEqual(heldout.case(Anything(), owner, name, "pr-review", entry), (None, "unanswered", None), (owner, name))
        self.assertEqual(asked, [])
        self.assertEqual(heldout.case(Anything(), "o", "home", "pr-review", entry), (self.ONE, None, None))
        self.assertEqual(asked, ["/repos/o/home/contents/pr-review/c-1.json"])

    def test_a_held_out_read_github_refused_hands_back_its_status(self):
        # Issue 1486: a read GitHub answered other than 200, a redirect too, hands back that status beside its code; one
        # with no status, or a 200 that is no case, hands back none.
        entry = home_set(("c-1", self.ONE))["cases"][0]

        def answered(status, body=None):
            found = home_file("c-1", self.ONE)
            found["response"].update(status=status, body={"message": "x"} if body is None else body)
            return heldout.case(github.Replay([found]), "o", "home", "pr-review", entry)
        for status, code in ((401, "unanswered"), (403, "unanswered"), (404, "not_found"), (500, "unanswered"),
                             (201, "unanswered"), (301, "unanswered"), (307, "unanswered")):
            self.assertEqual(answered(status), (None, code, status), status)
        self.assertEqual(answered(200, "not json"), (None, "unanswered", None))
        self.assertEqual(heldout.case(github.Replay([]), "o", "home", "pr-review", entry), (None, "unanswered", None))
        self.assertEqual(heldout.case(github.Replay([home_file("c-1", self.TWO)]), "o", "home", "pr-review", entry),
                         (None, "hash_differs", None))
        # Only a number of HTTP's is a status, and nothing else of the answer is handed back: not a redirect's address.

        class Answering:
            def __init__(self, answer):
                self.answer = answer

            def send(self, req):
                if isinstance(self.answer, Exception):
                    raise self.answer
                return self.answer
        moved = {"status": 302, "headers": {"location": "https://github.com/o/home-moved"}, "body": "o/home-moved"}
        for answer, said in ((moved, (None, "unanswered", 302)), (github.RedirectRefused(302), (None, "unanswered", 302)),
                             ({"status": "401", "headers": {}, "body": {}}, (None, "unanswered", None)),
                             ({"status": 600, "headers": {}, "body": {}}, (None, "unanswered", None)),
                             ({"status": 99, "headers": {}, "body": {}}, (None, "unanswered", None)),
                             ({"status": True, "headers": {}, "body": {}}, (None, "unanswered", None)),
                             (github.RedirectRefused(600), (None, "unanswered", None)),
                             ({"status": 404.0, "headers": {}, "body": {}}, (None, "unanswered", None)),
                             (github.Unanswered("o/home-moved"), (None, "unanswered", None))):
            self.assertEqual(heldout.case(Answering(answer), "o", "home", "pr-review", entry), said, answer)
        self.assertEqual([heldout.held(n) for n in (100, 599, 99, 600, "401", True, None)], [100, 599] + [None] * 5)
def per_hundred(found: dict) -> dict:
    """A fixture's exchange asked as the port asks a list: a full page of a hundred, GitHub's answer kept."""
    found = copy.deepcopy(found)
    words = found["request"]["call"].split()
    found["request"]["call"] = " ".join([words[0], words[1].replace("per_page=1", "per_page=100")] + words[2:])
    return found


def second_page(found: dict, body) -> dict:
    """The page the port asks next, after `found`, answered with `body`."""
    page = copy.deepcopy(found)
    words = page["request"]["call"].split()
    page["request"]["call"] = " ".join([words[0], words[1] + "&page=2"] + words[2:])
    page["response"]["body"] = body
    return page


# Each grounded rule of the fake that the port does not read here, by why: the Controller's, the workflows' or a
# person's, which no port reads (`controller`); the Kernel's, held by its own boundary tests, a race no port can read
# (`kernel`). Each rule a port reads has a fixture in that port's shape (issues 807, 1932).
NOT_READ = {
    # The records port reads what GitHub lists and cannot see a Run it does not list: the race is the Kernel's, held by
    # the unidentified window (decision 0036).
    "a_new_run_is_listed_late": "kernel",
    "a_tick_can_be_lost": "controller",
    "a_pass_starts_its_successor": "controller", "a_public_event_starts_a_pass": "controller",
    # The queue's writes, which the effects port does not make until the App that enqueues is granted contents: write.
    "an_app_enters_the_queue": "controller", "an_app_leaves_the_queue": "controller",
}
WHY = {"controller", "kernel"}
# Every response a trial shows GitHub refusing, by fixture and exchange, and whether a port asks it: a port's is read
# as no answer, never as one (FR-56); a refusal recorded later fails here until it is placed. The push port hands its
# three on as answers, which the push guard takes as none.
REFUSALS = {
    ("P-68", 6): None,                 # the download of an artifact deleted, 404: the port downloads only what a list names
    # A push by the git data API (P-71, issue 838): the branch made again where it stands, 422; and two moves without
    # force that are no fast-forward, 422.
    ("P-71", 12): "push", ("P-71.moved", 6): "push", ("P-71.moved", 8): "push",
    ("P-12", 16): None,                # an output past GitHub's limit, 422: no port writes the status until it is built
    # A file created where one is, twice, 422 each: the view port's, which reads them as a file already there. Content
    # that is not base64, 422: the port sends base64 alone (P-87, issue 1686).
    ("P-87", 2): "view", ("P-87", 3): "view", ("P-87", 6): None,
    ("P-41", 26): None,                # the controller's label on 64 at issues: write and pull_requests: read, 403
    ("P-41", 27): None,                # its removal, 403 too: no port writes a label until the label act is built
    # The queue App's enqueues refused for a pull request's state, and a dequeue of one not queued; no port makes them
    # until the queue App's acts are built (P-2.queue-app, issue 381).
    ("P-2.queue-app", 9): None, ("P-2.queue-app", 14): None, ("P-2.queue-app", 36): None, ("P-2.queue-app", 41): None,
    # The Maintainer's enqueues naming a head: one stale, and, before the ruleset's change, one for its review; no port
    # enqueues until the queue step is built (P-57, issue 381).
    ("P-57", 3): None, ("P-57", 4): None, ("P-57", 7): None,
    # A second create at an empty file's path, with empty content and with content, 422 each (P-101, issue 1686): the
    # view port's.
    ("P-101", 2): "view", ("P-101", 3): "view",
    # The Maintainer's enqueue of a head in conflict with its base, refused; no port enqueues (P-66, issue 812).
    ("P-66", 11): None,
    # The Maintainer's second enqueue, refused while its required check waited for a runner; no port enqueues (P-48).
    ("P-48", 22): None,
    # Three uploads GitHub would not process, under default setup; no port uploads, and the lint refuses the permission.
    ("P-36", 6): None, ("P-36", 7): None, ("P-36", 8): None,
    ("P-27", 15): "dispatch",          # a dispatch GitHub refused: the effects port reads it as a write that failed
    ("P-8", 1): "graphql",             # a GraphQL read over the resource limits, answered 200 with errors
    ("P-27", 21): None,                # an org membership read, which no port asks
    ("P-29.truncated", 4): "diff",     # the diff too large to serve: read as truncated, never as the whole
    ("P-29.truncated", 14): None,      # the patch form, which no port asks
    ("P-4", 2): None, ("P-4", 3): None, ("P-4", 9): None,   # a trial's own writes and reads of a file
    ("P-43", 3): None,                 # a review written by the trial, which no port writes yet
    ("P-44", 3): "runs",               # a list of runs GitHub did not find
    # A check run read by id at once after its create, 404, the write kept; Apply asks it only of one recovered (P-93).
    ("P-93", 7): "apply", ("P-93", 27): "apply",
    ("P-52", 2): None,                 # the org's own variable, refused the Controller's token: no port asks it (issue 362)
    # The queue's writes refused an App without contents: write, which no port makes until it is granted (P-2).
    ("P-2.least", 3): None, ("P-2.least", 8): None, ("P-2.least", 13): None, ("P-2.least", 19): None,
    ("P-2.least", 30): None,
    # A thread another opened, refused an App without contents: write, which no port resolves until one holds it (P-5).
    ("P-5", 9): None, ("P-5", 10): None, ("P-5", 11): None, ("P-5", 17): None, ("P-5", 18): None,
    ("P-25", 0): None,                 # the canary holds no CodeRabbit configuration file, which no port reads
    # A push to a queued pull request's branch, and a draft's enqueue and merge, refused; no port makes them (P-2).
    ("P-2.queue", 20): None, ("P-2.queue", 26): None, ("P-2.queue", 27): None,
    # The tree of a commit the canary does not hold, 422: the head port reads it as no tree, so no head (decision 0142).
    ("P-60.tree", 1): None,
    # Azure's answers to the advisory reader, a key it does not know, 401, and a burst's 429: no port asks Azure; the
    # advisory parser reads them (P-76, decision 0224).
    ("P-76", 0): None, ("P-76", 6): None,
    # The timeline and comments of an issue transferred out of the canary, 404 each; part 3 of issue 1095 reads them.
    ("P-84", 3): None, ("P-84", 4): None,
    ("P-89", 17): None,                # the trial branch read back after its deletion, 404: the trial's own check
    ("P-90", 14): None,                # the trial branch read back after its deletion, 404: the trial's own check
    ("P-91.lag", 1): "apply",          # a check run read back by id at once after its create, 404, the write kept
}
# Every 404 a trial shows for a thing that does not stand, asked as that answer, never as a refusal: the work branch a
# push reads before it is made, which the push guard reads as the branch admitted none of (P-71, issue 838).
ABSENCES = {("P-71", 4): "push", ("P-80", 6): "branches", ("P-80", 10): "branches"}


class Contract(unittest.TestCase):
    def test_trial_p93_shows_the_check_run_list_can_lag_a_create(self):  # issue 1748
        # Per round, each list Apply reads after the create: how many seconds after it, its count, and what it held.
        rounds = []
        for e in exchanges("P-93"):
            method, answer = e["request"]["call"].split()[0], e["response"]
            if method == "POST":
                self.assertEqual(answer["status"], 201)
                made, lists = answer["body"], []
                rounds.append(lists)
            elif "/commits/" in e["request"]["call"]:
                self.assertEqual(answer["status"], 200)
                if "before the create" in e["request"]["call"]:
                    self.assertEqual(answer["body"], {"total_count": 0, "check_runs": []})
                else:
                    self.assertTrue(e["request"]["call"].startswith(
                        "GET /repos/%s/commits/%s/check-runs?check_name=%s&filter=all&per_page=100 "
                        % (canary(), made["head_sha"], made["name"])))
                    held = [(r["id"], r["external_id"]) for r in answer["body"]["check_runs"]]
                    after = e["request"]["call"].split(" s after the create answered")[0].rsplit(", ", 1)[1]
                    lists.append((after, answer["body"]["total_count"],
                                  {(): "none", ((made["id"], made["external_id"]),): "the run"}.get(tuple(held), held)))
        once = [("0.0", 1, "the run")]
        self.assertEqual(rounds, [once] * 6 + [[("0.0", 0, "none"), ("3.0", 1, "the run")]] + [once])

    def p38_reviews(self) -> list:
        pull = {"number": 61, "base": {"repo": {"full_name": canary()}}}
        events, _ = timeline.events(replay("P-38", 6), pull)
        router = Router(replay("P-38", 10), {"don-petry": "admin", APPROVER: "write"},
                        {"c74cb7c417f8d5675f69d0eead8cd51a2ee6322b": "diff --git a/x b/x\n"})
        return timeline.reviews(router, pull, events, timeline.Accounts(router, canary(), MACHINE, {}), BASE_HEAD)[0]

    def persons_push_read(self) -> bool:
        read = self.p38_reviews()
        return (len(read) == 2 and {r["dismissed_from"] for r in read} == {"approved"}
                and {r["dismissed_by"]["name"] for r in read} == {"don-petry"}
                and {r["dismissed_by"]["kind"] for r in read} == {"human"})

    def job_under_a_lens_name_read(self) -> bool:
        read = [checks.check(n) for n in rollup("P-35", 7)]
        named = [c for c in read if c["name"] == "p2-queue-check"]
        return ({c["app_id"] for c in named} == {15368}
                and {c["workflow"] for c in named} == {".github/workflows/p2-queue.yml", ".github/workflows/p35-lens-name.yml"})

    @staticmethod
    def p58_last_edits() -> list:
        """P-58's last edit, read after each step in turn: opened, a minute on, the title edited, the description
        edited, the head pushed, a workflow's bot's edit, a minute on."""
        return [e["response"]["body"]["data"]["repository"]["pullRequest"]["lastEditedAt"] for e in exchanges("P-58")]

    @staticmethod
    def p58_deleted_reads() -> list:
        """What the port reads of P-58's deleted-revision leg, and the pull request it read, after each step in turn:
        opened, a person's two edits, CodeRabbit's, one revision deleted from the history, a person's edit more."""
        canary101 = {"number": 101, "base": {"repo": {"full_name": canary()}}}
        return [(edits.last_edited_at(github.Replay([e]), canary101), e["response"]["body"]["data"]["repository"]["pullRequest"])
                for e in exchanges("P-58.deleted")]

    def description_edit_read(self) -> bool:
        # A title's edit and a push move nothing; a person's and a bot's edit each move it; and the port reads the reader
        # App's answer, a day on, as the last of them. On another pull request the port's time moves with a person's
        # edits, a bot's and a person's again, each read as GitHub's lastEditedAt, and not when a revision is deleted.
        opened, later, titled, edited, pushed, bot, after = self.p58_last_edits()
        canary96 = {"number": 96, "base": {"repo": {"full_name": canary()}}}
        port = edits.last_edited_at(github.Replay([exchanges("P-58.reader")[0]]), canary96)
        first, person, app, deleted, again = self.p58_deleted_reads()
        return titled == later and edited > titled and pushed == edited and bot > pushed and after == bot == port \
            and first[0] < person[0] < app[0] == deleted[0] < again[0] \
            and all(time == pr["lastEditedAt"] for time, pr in (first, person, app, deleted, again)) \
            and [pr["editor"]["__typename"] for _, pr in (person, app, again)] == ["User", "Bot", "User"]

    def app_edit_read(self) -> bool:
        # cubic's edit, the App's, is the first: 23 seconds after the opening text, and before anything was asked of it.
        # Of the edits the reader App read, bots made three, each counted in the time the port gives.
        opened, later = self.p58_last_edits()[:2]
        first = exchanges("P-58")[1]["response"]["body"]["data"]["repository"]["pullRequest"]
        nodes = exchanges("P-58.reader")[0]["response"]["body"]["data"]["repository"]["pullRequest"]["userContentEdits"]["nodes"]
        bots = [n["editedAt"] for n in nodes if n["editor"]["__typename"] == "Bot"]
        canary96 = {"number": 96, "base": {"repo": {"full_name": canary()}}}
        port = edits.last_edited_at(github.Replay([exchanges("P-58.reader")[0]]), canary96)
        # On another pull request cubic's edit is again the first, nine seconds after the opening text, and the port
        # gives its time; CodeRabbit's, minutes on, is the time the port gives then.
        (early, opening), _, (summed, summary) = self.p58_deleted_reads()[:3]
        once = opening["userContentEdits"]["nodes"]
        return opened is None and first["editor"]["__typename"] == "Bot" and later is not None and len(bots) == 3 \
            and max(bots) == port \
            and [n["editor"]["__typename"] for n in once] == ["Bot", "User"] and early == once[0]["editedAt"] \
            and (once[0]["editedAt"], once[1]["editedAt"]) == ("2026-11-10T20:46:42Z", "2026-11-10T20:46:33Z") \
            and summary["editor"]["__typename"] == "Bot" and summed == summary["userContentEdits"]["nodes"][0]["editedAt"]

    def reads(self) -> dict:
        """Each grounded rule the port reads, from the fixture that grounds it, as the rule states it: the fixtures it
        replays, and whether the port's reading holds the rule."""
        before = pull.diff(compared("P-29.base", 2, body("P-29.base", 1)), body("P-29.base", 1), PINNED_BASE)["content_id"]
        after = pull.diff(compared("P-29.base", 13, body("P-29.base", 12)), body("P-29.base", 12), PINNED_BASE)["content_id"]
        # The content is the hash of the pull request's own diff alone: the same once the base moved and the head's
        # commits stood against a new base, another once a push changed a file (issue 855).
        moved = pull.diff(compared("P-29.base", 7, body("P-29.base", 6)), body("P-29.base", 6), PINNED_BASE)["content_id"]
        fork = [e for e in exchanges("P-27") if "/runs?" in e["request"].get("call", "") and e["response"]["status"] == 200]
        rows = [r for e in fork for r in e["response"]["body"].get("workflow_runs", [])
                if r["head_repository"]["full_name"] != r["repository"]["full_name"]]
        # A fork's run is a pull request's, and would not count even were it a dispatch of a Role's file.
        recorded, rows = rows, rows + [dict(r, event="workflow_dispatch") for r in rows]
        p43 = exchanges("P-43")
        queued = Records().read(listing("P-17", 3, rows={"name": NAME}))[0]
        gid = exchanges("P-17")[3]["response"]["body"]["workflow_runs"][0]["id"]
        # A list GitHub counts past the 1,000 runs it serves, as P-43 counted one: the port reads on past the 1,000th.
        counted = p43[26]["response"]["body"]["total_count"]
        long_ = [nth_run(n) for n in range(counted)]
        stopped = records.runs(github.Replay(slice_of(long_[:records.SERVED], counted) + slice_of(
            long_[records.SERVED - 1:], counted - records.SERVED + 1, bound=long_[records.SERVED - 1]["created_at"])),
            canary(), "main", [WORKFLOW], DISPATCHER)
        # A run GitHub lists as pending, waiting its turn in its lane, is a Run queued (P-44).
        pending = next(r for e in exchanges("P-44") if "/runs?" in e["request"].get("call", "")
                       and isinstance(e["response"]["body"], dict)
                       for r in e["response"]["body"].get("workflow_runs", []) if r.get("status") == "pending")
        path = ".github/workflows/%s" % WORKFLOW
        counted_row = dict(pending, path=path, event="workflow_dispatch", head_branch="main", name=NAME,
                           repository={"full_name": canary()}, head_repository={"full_name": canary()},
                           actor={"id": DISPATCHER[0], "type": DISPATCHER[1]})
        waiting = records._record(counted_row, canary(), "main", {path}, DISPATCHER)
        short_reviews = timeline._pages(github.Replay([per_hundred(p43[11]), second_page(per_hundred(p43[11]), {})]),
                                        p43[11]["request"]["call"].split()[1].replace("per_page=1", "per_page=100"))
        compares = {"f03b9ecd01f6b1b34631a42b3d73ed3bd8cdfebb": "diff --git a/x b/x\n",
                    "355cb4d9626f8f434dff093d76eb4535a6e7e93e": "diff --git a/y b/y\n"}
        router = Router(reviews_read(22), {"don-petry": "admin", APPROVER: "write"}, compares)
        events, _ = timeline.events(replay("P-7", 16), p7_pull())
        reviewed, _, _ = timeline.reviews(router, p7_pull(), events, timeline.Accounts(router, canary(), MACHINE, {}),
                                       BASE_HEAD)
        # P-41: pull request 64's request, push and two dismissals, and 66's labels, each read as the port asks.
        p41_pull = {"number": 64, "base": {"repo": {"full_name": canary()}}}
        p41_events, _ = timeline.events(replay("P-41", 50), p41_pull)
        p41_router = Router(replay("P-41", 51), {"don-petry": "admin", APPROVER: "write"},
                            {"99aa98a4b50b73eb09b7f31323df44988346611c": "diff --git a/x b/x\n",
                             "706cb893291b1dc51761d73e523bd96350a57b06": "diff --git a/y b/y\n"})
        p41_accounts = timeline.Accounts(p41_router, canary(), MACHINE, {})
        p41_reviews, _, _ = timeline.reviews(p41_router, p41_pull, p41_events, p41_accounts, BASE_HEAD)
        p41_head = body("P-41", 49)["head"]["sha"]
        p41_labels = timeline.label_events(timeline.events(replay("P-41", 54), dict(p41_pull, number=66))[0],
                                           timeline.Accounts(Router(github.Replay([])), canary(), MACHINE, {}))
        short_events = timeline.events(github.Replay([per_hundred(p43[13]), second_page(per_hundred(p43[13]), {})]),
                                       {"number": 48, "base": {"repo": {"full_name": canary()}}})
        files = pull.changed_paths(github.Replay([as_compare(p43[10], body("P-43", 8))]), body("P-43", 8), PINNED_BASE)
        # P-72: canary issue 130 edited, renamed, typed, closed and reopened by the Maintainer, read after the reopening
        # through read() as the port reads it (issue 831); P-34's GraphQL read, of issue 42, gave lastEditedAt the
        # body's edit alone, before its rename.
        p72, p72_rec = p72_read()[0], exchanges("P-72")
        # P-34.rest: issue 42's timeline by REST, as the port reads it, whose close follows its writer's reopening.
        p34 = issues.own(replay("P-34.rest", 1), canary(), 42)
        p34_events, p34_whole = timeline.events(replay("P-34.rest", 0), {"number": 42, "base": {"repo": {"full_name": canary()}}})
        p34_accounts = timeline.Accounts(Router(github.Replay([]), {"don-petry": "admin"}), canary(), MACHINE, {})
        p34_edited = body("P-34", 0)["data"]["repository"]["issue"]["lastEditedAt"]
        renamed = "2026-10-20T21:17:28Z"
        return {
            # A request made before the App's push stood until the pr-review App dismissed it: not the push.
            "a_request_for_changes_survives_a_push": ({"P-41"}, any(
                r["by"]["kind"] == "human" and r["commit"] != p41_head and r["dismissed_from"] == "changes_requested"
                and r["dismissed_by"] == P41_REVIEWER for r in p41_reviews)),
            "an_app_can_dismiss_a_review": ({"P-41"}, any(
                r["by"]["kind"] == "human" and r["state"] == "dismissed" and r["dismissed_from"] == "changes_requested"
                and r["dismissed_by"]["kind"] == "app" for r in p41_reviews)),
            "a_writer_can_dismiss_an_approval": ({"P-41"}, any(
                r["by"]["kind"] == "machine_user" and r["dismissed_from"] == "approved"
                and r["dismissed_by"] == P41_WRITER for r in p41_reviews)),
            "an_app_can_label": ({"P-41"}, len(p41_labels) == 8
                                 and {e["action"] for e in p41_labels} == {"labeled", "unlabeled"}
                                 and all(e["by"] == P41_CONTROLLER and e["label"] == "factory:hold"
                                         for e in p41_labels)),
            "a_persons_push_names_the_person_as_dismisser": ({"P-38"}, self.persons_push_read()),
            "actions_runs_a_job_under_any_name": ({"P-35"}, self.job_under_a_lens_name_read()),
            "a_job_creates_a_check_in_another_suite": ({"P-35"}, self.created_check_read()),
            "a_check_is_read_with_its_own_jobs_file": ({"P-35"}, self.own_jobs_file_read()),
            # The App's push dismissed the machine user's approval as stale, and the port reads the App as its dismisser.
            "an_approval_is_dismissed_by_a_push": ({"P-7"}, any(
                r["by"]["kind"] == "machine_user" and r["state"] == "dismissed" and r["dismissed_from"] == "approved"
                and r["dismissed_by"]["kind"] == "app" for r in reviewed)),
            "a_push_is_new_content": ({"P-29.base"}, before != after),
            "a_push_can_leave_the_diff_as_it_was": ({"P-29.base"}, before == moved != after),
            # The title's rename, not the body's earlier edit nor updatedAt.
            "an_issues_content_time_is_read_apart": ({"P-34", "P-72"}, p34_edited < renamed
                and p72["content_changed_at"] == "2026-11-20T16:25:38Z"
                > p72_rec[14]["response"]["body"]["data"]["repository"]["issue"]["lastEditedAt"]
                and p72["content_changed_at"] != p72_rec[12]["response"]["body"]["updated_at"]),
            # The Maintainer's reopening, read as a writer's, began the present life, which no close has ended yet.
            "a_reopening_names_its_actor": ({"P-72"}, p72["reopened_last_by"] == "writer"
                and [ev["actor"]["login"] for ev in p72_rec[13]["response"]["body"] if ev["event"] == "reopened"]
                == ["don-petry"]),
            # Each reopening began a life: P-72's has had no close yet; P-34's first close is the trial's last.
            "an_issues_close_and_reopening_say_when": ({"P-34.rest", "P-72"}, p72["complete"]["timeline"]
                and [p72[k] for k in ("life_started_at", "reopened_last_at", "closed_first_at")]
                == ["2026-11-20T16:26:01Z", "2026-11-20T16:26:01Z", None]
                and p34_whole and issues.life(p34["created_at"], p34_events, p34_accounts)
                == {"life_started_at": "2026-10-20T21:21:54Z", "reopened_last_by": "writer",
                    "reopened_last_at": "2026-10-20T21:21:54Z", "closed_first_at": "2026-10-20T21:31:23Z"}),
            "a_check_names_its_run_and_suite": ({"P-65"}, self.run_and_suite_read()),
            "any_app_posts_a_check_under_any_name": ({"P-42", "P-42.port"}, self.posted_under_a_name_read()),
            "a_push_restarts_the_checks": ({"P-42.push"}, self.pushed_pending_read()),
            "a_check_reports_on_its_own": ({"P-42.push"}, self.reported_on_its_own_read()),
            "a_check_is_read_by_name_from_every_app": ({"P-42.rollup", "P-42.port"}, self.every_apps_name_read()),
            "a_rerun_replaces_only_its_own_run": ({"P-42.rollup", "P-42.port"}, self.rerun_replaced_its_own_read()),
            "a_check_can_time_out_or_give_no_verdict": ({"P-42", "P-42.port"}, self.no_verdict_kept_read()),
            "the_queue_can_eject": ({"P-2.queue", "P-2.port"}, self.eject_read()),
            "the_queue_merges_on_its_required_checks": ({"P-2.no-pass", "P-2.queue-app", "P-2.port"}, self.queue_merged_read()),
            "a_closing_reference_is_read_from_any_pull_request": ({"P-33", "P-33.port"}, self.closing_read()),
            "who_changed_the_draft_flag_is_read": ({"P-33", "P-33.port"}, self.draft_flag_read()),
            "a_draft_change_is_timed": ({"P-33", "P-33.port", "P-33.linked"}, self.draft_changes_read()),
            "a_type_change_is_timed": ({"P-61", "P-72"}, self.type_changes_read()),
            "a_link_by_hand_is_timed": ({"P-61", "P-61.linked"}, self.links_by_hand_read()),
            "a_pull_requests_close_and_reopening_are_timed": ({"P-61", "P-61.linked"}, self.closes_and_reopenings_read()),
            "a_merge_closes_the_issue_it_names_and_an_edit_after_it_closes_nothing": (
                {"P-46", "P-67", "P-33.linked", "P-67.linked"}, self.merge_closes_read()),
            "a_label_event_names_its_actor": ({"P-32", "P-32.port"}, self.label_actor_read()),
            "an_upload_turns_codeqls_success_neutral": ({"P-36", "P-36.port"}, self.upload_neutral_read()),
            "a_lens_review_opens_a_thread": ({"P-5", "P-5.port"}, self.lens_thread_read()),
            "an_app_resolves_any_thread": ({"P-5", "P-5.port"}, self.app_resolved_any_read()),
            "an_actor_has_a_kind": ({"P-41", "P-41.threads", "P-41.port"}, self.actor_kind_read(p41_reviews, p41_labels)),
            "a_cancelled_run_stays_beside_a_later_run": ({"P-65"}, self.cancelled_beside_read()),
            "a_description_edit_moves_its_time": ({"P-58", "P-58.reader", "P-58.deleted"}, self.description_edit_read()),
            "an_app_edits_a_description": ({"P-58", "P-58.reader", "P-58.deleted"}, self.app_edit_read()),
            "the_pusher_is_the_last_pusher": ({"P-28", "P-28.app"},
                pull.last_pusher(replay("P-28", 7), body("P-28", 10)) == "don-petry"
                and pull.last_pusher(replay("P-28.app", 1), body("P-28.app", 0)) == "combsmith-sf-trial-author[bot]"),
            "a_short_diff_says_so": ({"P-29.truncated"},
                pull.diff(compared("P-29.truncated", 4, body("P-29.truncated", 2)), body("P-29.truncated", 2),
                          PINNED_BASE)["diff"]["truncated"]),
            "a_path_list_can_leave_out_a_file": ({"P-29.truncated"},
                pull.changed_paths(github.Replay([]), body("P-29.truncated", 2), PINNED_BASE)["complete"] is False),
            "a_forks_run_never_counts": ({"P-27"},
                bool(recorded) and all(r["event"] == "pull_request" for r in recorded)
                and all(records._record(r, r["repository"]["full_name"], r.get("head_branch"), {r.get("path")},
                                        (r["actor"]["id"], r["actor"]["type"])) == (None, None) for r in rows)),
            "a_new_run_is_listed_unnamed": ({"P-17"},
                Records().read(listing("P-17", 9, total=1), listing("P-17", 10, total=1),
                               per_page=1)[0]["unidentified"][0]["run"] == "39086879694"),
            "a_logins_permission_is_read_from_the_collaborator_endpoint": ({"P-47"}, all(
                timeline.Accounts(github.Replay([e]), canary(), MACHINE, {}).actor(
                    {"login": e["response"]["body"]["user"]["login"], "id": e["response"]["body"]["user"]["id"],
                     "type": "User"})["can_write"] == (e["response"]["body"]["permission"] in ("admin", "maintain", "write"))
                for e in exchanges("P-47") if "/permission" in e["request"]["call"])),
            # The bot's pull request is dependency only as the account named for it, by id and type, and it pushed the
            # head; the Kernel compares the last pusher with the author as the port reads both, by REST's one spelling.
            "a_dependency_bot_updates_a_workflow_pin": ({"P-45"},
                pull.own(body("P-45", 5), {"dependency": {(49699333, "Bot")}})[0]["class"] == "dependency"
                and pull.own(body("P-45", 5), {})[0]["class"] == "outside"
                and pull.last_pusher(replay("P-45", 7), body("P-45", 5)) == "dependabot[bot]"
                and pull.own(body("P-45", 5), {})[0]["author"] == pull.last_pusher(replay("P-45", 7), body("P-45", 5))),
            # Listed while queued, before its job starts: a record of status queued.
            "a_queued_run_is_listed": ({"P-17"}, [r["status"] for r in queued["runs"]] == ["queued"]),
            # A filtered list stops at the 1,000th run, however many it counts (P-43): the port reads on past it, whole.
            "a_run_list_stops_short": ({"P-43"},
                p43[27]["response"]["body"]["workflow_runs"] == [] and counted > records.SERVED
                and stopped["complete"] is True and len(stopped["runs"]) == counted),
            "a_run_waits_its_turn": ({"P-44"}, waiting is not None and waiting[0]["status"] == "queued"),
            # While its job waited, pending, the port gives no beginning; in progress and completed, the job's start,
            # 53 s after the run's own, which stayed its creation. P-44's job cancelled while it waited never began.
            "a_run_begins_with_its_job": ({"P-64", "P-44"},
                "began_at" not in Records().began("in_progress", jobs_read("P-64", 9, gid))[0]
                and Records().began("completed", jobs_read("P-44", 23, gid))[0]["began_at"] is None
                and [Records().began(status, jobs_read("P-64", at, gid))[0]["began_at"]
                     for status, at in (("in_progress", 18), ("completed", 33))] == ["2026-11-10T19:44:48Z"] * 2
                and {e["response"]["body"]["workflow_runs"][0]["run_started_at"] for e in exchanges("P-64")[7:32:3]}
                == {"2026-11-10T19:43:55Z"}),
            # A list whose page names a next one is read on, and one that then ends in no list is read short: the
            # timeline's and the reviews'.
            "a_short_list_says_so": ({"P-43"}, short_events[1] is False and len(short_events[0]) == 1
                                     and short_reviews[1] is False and len(short_reviews[0]) == 1),
            "a_pull_request_lists_the_paths_it_changes": ({"P-43"},
                files["complete"] is True and len(files["changed_paths"]) == body("P-43", 8)["changed_files"]
                and any(p["previous"] for p in files["changed_paths"])),
            "a_short_path_list_says_so": ({"P-43"},
                pull.changed_paths(github.Replay([as_compare(p43[9], body("P-43", 8))]), body("P-43", 8),
                                   PINNED_BASE)["complete"] is False),
            # The App pushed last, and the machine user's approval of that head still stands, read as its approval.
            "an_app_pushes_to_the_head": ({"P-7"},
                pull.last_pusher(replay("P-7", 11), body("P-7", 7)) == "combsmith-sf-trial-author[bot]"),
            # The App pushed the head last, read after the approval too, and the machine user's approval of that head
            # stands: approved, on that commit, dismissed by no one.
            # The repo's Pause is read with the Controller's token, and the org's from the repo's list of the org's
            # variables, since the org's own endpoint refuses it (issue 362).
            "the_pause_is_read_with_the_controllers_token": ({"P-52"},
                pause.read(replay("P-52", 3, 1), "combsmith", [canary()])
                == {"org": "false", "repos": {canary(): "false"}}),
            "the_machine_users_approval_counts": ({"P-7"},
                pull.last_pusher(replay("P-7", 24), body("P-7", 20)) == "combsmith-sf-trial-author[bot]"
                and [(r["state"], r["dismissed_by"] is None) for r in reviewed if r["by"]["kind"] == "machine_user"]
                == [("dismissed", False), ("approved", True)]
                and [r["commit"] for r in reviewed if r["by"]["kind"] == "machine_user"][-1]
                == body("P-7", 20)["head"]["sha"]),
        }

    def p65_read(self) -> list:
        """P-65: the head A's checks as the port reads them, after every run there had concluded."""
        trial = exchanges("P-65")[1]["response"]["body"]["data"]["repository"]["pullRequest"]
        return [checks.check(n) for n in trial["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]]

    def p42_port(self, number: int) -> tuple:
        """P-42.port: the checks of the head of a canary pull request P-42 or P-65 left, by the port's own read replayed
        from the fixture, and, apart from the port, each check run's node as the fixture holds it (issue 807)."""
        found = next(e for e in exchanges("P-42.port") if e["request"]["body"]["variables"]["number"] == number)
        pr = found["response"]["body"]["data"]["repository"]["pullRequest"]
        nodes = [n for n in pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
                 if n["__typename"] == "CheckRun"]
        pull = {"number": number, "base": {"repo": {"full_name": canary()}}, "head": {"sha": pr["headRefOid"]}}
        return checks.read(github.Replay([copy.deepcopy(found)]), pull), nodes

    @staticmethod
    def p42_rollup_ids(at: int, name: str) -> set:
        """P-42.rollup: the ids of the check runs of `name` its rollup read at exchange `at` held."""
        return {n["databaseId"] for n in rollup("P-42.rollup", at) if n.get("name") == name}

    def test_the_facts_port_keeps_the_latest_run_of_a_name_in_each_suite(self):  # issue 1443
        # P-42.rollup: the re-run of p42 / timed-out in pull request 92's pull_request suite replaced that suite's run,
        # and the push suite's stayed. The checks port keeps both that stand, each with its own workflow run, and never
        # the one replaced: that run is not the head's outcome. The seen port reads it, for a pull request that left.
        self.assertEqual(self.p42_rollup_ids(7, "p42 / timed-out"), {125717225206, 125709927768})
        # Each check the port gives is told by the node it read, its id, its workflow run and when it completed.
        read, nodes = self.p42_port(92)
        runs = sorted((n["databaseId"], c["run_id"], c["completed_at"]) for n, c in zip(nodes, read["checks"])
                      if c["name"] == "p42 / timed-out")
        self.assertEqual((runs, read["complete"]), ([(125709927768, 41572974588, "2026-11-03T03:45:56Z"),
                                                     (125717225206, 41572979188, "2026-11-03T04:00:14Z")], True))

    def posted_under_a_name_read(self) -> bool:
        """P-42: the pr-review App posted under the required check's name, p2-queue-check, beside an Actions job. P-42.port:
        a fortnight on, pull request 65's head still holds the name twice, from its own workflow's run and as a job of
        another workflow created it, with no file: it stayed."""
        posted = {r["app"]["id"] for r in exchanges("P-42")[29]["response"]["body"]["check_runs"] if r["name"] == "p2-queue-check"}
        read, _ = self.p42_port(65)
        return posted >= {5364144, 15368} and read["complete"] is True and {
            (c["app_id"], c["workflow"], c["run_id"]) for c in read["checks"] if c["name"] == "p2-queue-check"} == {
            (15368, ".github/workflows/p2-queue.yml", 40680238410), (15368, None, 40680231375)}

    def every_apps_name_read(self) -> bool:
        """P-42.port: every check run of each head is read with its exact name and its App's id, from every App, none
        merged, renamed or left out, against the fixture's own nodes: on 65, three Apps, and on 92, four. P-42.rollup: 92's
        rollup after the re-run held the same check runs, so it left out only what the re-run replaced."""
        apps = {}
        for number in (65, 92):
            read, nodes = self.p42_port(number)
            if read["complete"] is not True or [(c["name"], c["app_id"]) for c in read["checks"]] != [
                    (n["name"], n["checkSuite"]["app"]["databaseId"]) for n in nodes]:
                return False
            apps[number] = {c["app_id"] for c in read["checks"]}
        _, nodes = self.p42_port(92)
        after = {n["databaseId"] for n in rollup("P-42.rollup", 7) if n.get("__typename", "CheckRun") == "CheckRun"}
        return apps == {65: {15368, 57789, 347564}, 92: {15368, 57789, 347564, 12526}} and \
            {n["databaseId"] for n in nodes if n["checkSuite"]["app"]["databaseId"] == 15368} <= after

    def rerun_replaced_its_own_read(self) -> bool:
        """P-42.rollup: the re-run of p42 / timed-out in pull request 92's pull_request run, 41572979188, replaced that
        run's check run, 125709941739, by 125717225206, and the push run's, 125709927768, stayed. P-42.port: ten days on,
        the port reads 92's head so, both runs of p42-checks.yml on the one commit each with its own id."""
        before, after = self.p42_rollup_ids(2, "p42 / timed-out"), self.p42_rollup_ids(7, "p42 / timed-out")
        read, nodes = self.p42_port(92)
        timed_out = {(n["databaseId"], c["run_id"]) for n, c in zip(nodes, read["checks"]) if c["name"] == "p42 / timed-out"}
        return (before == {125709941739, 125709927768} and after == {125717225206, 125709927768} and read["complete"] is True
                and timed_out == {(125717225206, 41572979188), (125709927768, 41572974588)})

    def no_verdict_kept_read(self) -> bool:
        """P-42: the job held to its limit was stopped at it, GitHub's annotation saying so, and concluded cancelled.
        P-42.port: ten days on, pull request 92's head still reads that job cancelled, and its neutral and skipped checks
        still give no verdict."""
        said = json.dumps(exchanges("P-42")[42]["response"]["body"])
        read, _ = self.p42_port(92)
        kept = {(c["name"], c["conclusion"]) for c in read["checks"]
                if c["name"] in ("p42 / timed-out", "p42 / neutral", "p42 / skipped")}
        return "maximum execution time" in said and read["complete"] is True and kept == {
            ("p42 / timed-out", "cancelled"), ("p42 / neutral", "neutral"), ("p42 / skipped", "skipped")}

    def eject_read(self) -> bool:
        """P-2.queue: the queue ejected pull request 58 on its failed check, unmerged, its approval standing. P-2.port: the
        timeline port's own read of 58 is whole and holds that removal, by the merge queue's Bot, after the enqueue and with
        no merge; and its read of 58's reviews, whole, holds the machine user's approval, approved, dismissed by no one."""
        found = copy.deepcopy(exchanges("P-2.port"))
        canary58 = {"number": 58, "base": {"repo": {"full_name": canary()}}}
        events, whole = timeline.events(github.Replay([found[1]]), canary58)
        queue = [(e["event"], e["id"], timeline.Accounts.account(e["actor"])) for e in events
                 if e.get("event") in timeline.QUEUE | {"merged"}]
        replayed = github.Replay(found[2:5])
        reviews, listed, _ = timeline.reviews(replayed, canary58, events, timeline.Accounts(replayed, canary(), MACHINE, {}),
                                           found[0]["response"]["body"]["object"]["sha"])
        removed = [e["id"] for e in exchanges("P-2.queue")[14]["response"]["body"] if e["event"] == "removed_from_merge_queue"]
        out = next(e["created_at"] for e in events if e.get("event") == "removed_from_merge_queue")
        return whole and listed and [(event, account[0], account[2]) for event, _, account in queue] == [
            ("added_to_merge_queue", "don-petry", "User"), ("removed_from_merge_queue", "github-merge-queue[bot]", "Bot")] \
            and [queue[1][1]] == removed \
            and [(r["by"]["kind"], r["state"], r["dismissed_by"], r["submitted_at"] < out) for r in reviews] == [
                ("machine_user", "approved", None, True)]

    def queue_merged_read(self) -> bool:
        """P-2.no-pass: the Maintainer enqueued pull request 100 and the queue merged it on its required check alone.
        P-2.queue-app: the queue App enqueued 70 and the queue merged it. P-2.port: the timeline port's own read of each is
        whole and holds the enqueue, by that account, then the merge, at the time each trial read, with no act of a
        Factory identity's between: none of the machine user's, none of any App's but the merge queue's own, and no label
        or queue act. A person's act between stands on 70, the trial's own review while 70 was queued, which fails the
        sitting's condition as written but not the rule. And the facts port reads each head's required check,
        p2-queue-check, from its own App and workflow file, concluded success before the merge, whole."""
        found = copy.deepcopy(exchanges("P-2.port"))
        merged_at = {100: body("P-2.no-pass", 7)["data"]["repository"]["pullRequest"]["mergedAt"],
                     70: body("P-2.queue-app", 30)["data"]["repository"]["pullRequest"]["mergedAt"]}
        held = []
        for at, number, enqueuer in ((5, 100, ("don-petry", "User")), (7, 70, ("combsmith-sf-queue[bot]", "Bot"))):
            pull = {"number": number, "base": {"repo": {"full_name": canary()}}}
            events, whole = timeline.events(github.Replay([found[at]]), pull)
            kinds = [e.get("event") for e in events]
            enqueued, merged = kinds.index("added_to_merge_queue"), kinds.index("merged")
            by = timeline.Accounts.account(events[enqueued]["actor"])
            actors = [timeline.Accounts.account(e.get("actor") or e.get("user")) for e in events[enqueued + 1:merged]]
            between = [e for e, (login, ident, kind) in zip(events[enqueued + 1:merged], actors)
                       if e.get("event") in timeline.LABELS | timeline.QUEUE or (ident, kind) == MACHINE
                       or (kind == "Bot" and login != "github-merge-queue[bot]")]
            pr = found[at + 1]["response"]["body"]["data"]["repository"]["pullRequest"]
            nodes = [n for n in pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
                     if n.get("name") == "p2-queue-check"]
            read = checks.read(github.Replay([found[at + 1]]), dict(pull, head={"sha": pr["headRefOid"]}))
            required = [(c["conclusion"], c["app_id"], c["workflow"]) for c in read["checks"] if c["name"] == "p2-queue-check"]
            # The approval the ruleset requires stood before the enqueue: on 70 the machine user's, of the head; on 100,
            # under P-2.no-pass's ruleset, none was required.
            approved = [e for e in events[:enqueued] if e.get("event") == "reviewed" and e.get("state") == "approved"
                        and timeline.Accounts.account(e["user"])[1:] == MACHINE and e["commit_id"] == pr["headRefOid"]]
            held.append(whole and enqueued < merged and (by[0], by[2]) == enqueuer and not between
                        and (number == 100 or len(approved) == 1)
                        and events[merged]["created_at"] == merged_at[number] and read["complete"] is True
                        and required == [("success", 15368, ".github/workflows/p2-queue.yml")]
                        and len(nodes) == 1 and nodes[0]["completedAt"] < events[merged]["created_at"])
        return held == [True, True]
    @staticmethod
    def p33_port(via: str) -> list:
        """P-33.port: the sitting's reads of one kind, `graphql`, the closing references, or `rest`, the timeline."""
        return [copy.deepcopy(e) for e in exchanges("P-33.port") if e["request"]["via"] == via]

    def closing_read(self) -> bool:
        """P-33: pull requests 37, a draft, 38, merged since, 39 and 41, to another base, and 40, closed unmerged, each
        saying it closes issue 36, and each read with the person who opened it. P-33.port: the acceptance port's own read
        names issue 36, of the canary itself, on 37, 38 and 40, whole, and no issue on 39 and 41."""
        read = {e["request"]["body"]["variables"]["number"]: acceptance.closing(github.Replay([e]), {
            "number": e["request"]["body"]["variables"]["number"], "base": {"repo": {"full_name": canary()}}})
            for e in self.p33_port("graphql")}
        opened = body("P-33", 0)["data"]["repository"]
        authors = {opened[k]["number"]: (opened[k]["author"]["login"], opened[k]["author"]["__typename"])
                   for k in ("draft", "open", "merged", "closed", "nondefault")}
        # When P-33 read them, 38 was still open: it named issue 36 then too, as did the draft and the closed one.
        recorded = {opened[k]["number"]: [n["number"] for n in opened[k]["closingIssuesReferences"]["nodes"]]
                    for k in ("draft", "open", "merged", "closed", "nondefault")}
        named = ({36: False}, True)
        return read == {37: named, 38: named, 39: ({}, True), 40: named, 41: ({}, True)} \
            and authors == {n: ("don-petry", "User") for n in (37, 38, 39, 40, 41)} \
            and recorded == {37: [36], 38: [36], 39: [], 40: [36], 41: []} and opened["open"]["state"] == "OPEN" \
            and body("P-33", 4)["data"]["repository"]["merged"]["state"] == "MERGED"

    def draft_flag_read(self) -> bool:
        """P-33: pull request 38 was marked ready, converted to a draft and marked ready again, a second or two apart.
        P-33.port: the timeline port's own read of 38 is whole, and names who made each change, by account id and type,
        and when, the same three in that order."""
        canary38 = {"number": 38, "base": {"repo": {"full_name": canary()}}}
        events, whole = timeline.events(github.Replay(self.p33_port("rest")), canary38)
        accounts = timeline.Accounts(Router(github.Replay([]), {"don-petry": "admin"}), canary(), MACHINE, {})
        changed = [(e["event"], timeline.Accounts.account(e["actor"]), accounts.acted(e)["kind"], e["created_at"])
                   for e in events if e.get("event") in ("ready_for_review", "convert_to_draft")]
        recorded = [(n["__typename"], n["createdAt"])
                    for n in body("P-33", 0)["data"]["repository"]["open"]["timelineItems"]["nodes"]]
        return whole and [c[0] for c in changed] == ["ready_for_review", "convert_to_draft", "ready_for_review"] \
            and {c[1:3] for c in changed} == {(("don-petry", MAINTAINER, "User"), "human")} \
            and [c[3] for c in changed] == [at for _, at in recorded] \
            and [kind for kind, _ in recorded] == ["ReadyForReviewEvent", "ConvertToDraftEvent", "ReadyForReviewEvent"]

    @staticmethod
    def linked_join(name: str, at: int) -> dict:
        """The linked read's own query of an issue, as a `.linked` fixture's exchange `at` recorded it, through `joined`."""
        asked = exchanges(name)[at]
        issue = asked["response"]["body"]["data"]["repository"]["issue"]
        return linked.joined(github.Replay([copy.deepcopy(asked)]), canary(), issue["number"], issue["updatedAt"],
                             "2026-01-01T00:00:00Z")

    @staticmethod
    def linked_entry(name: str, at: int, join: dict) -> tuple:
        """`(entry, whole)` of the pull request a `.linked` fixture recorded at `at`, its timeline next, through `entry`.
        The sitting did not read who may write: a table answers."""
        router = Router(github.Replay(copy.deepcopy(exchanges(name)[at:at + 2])),
                        {"don-petry": "admin", "donpetry-bot": "write"})
        got = pull.read(router, canary(), exchanges(name)[at]["response"]["body"]["number"])
        made, whole, cut = linked.entry(router, got, person(), timeline.Accounts(router, canary(), MACHINE, {}), join, {})
        return made, whole and not cut and linked.on_default(got)

    def draft_changes_read(self) -> bool:
        """P-33.port: 38's three draft changes, from its REST timeline. P-33.linked: the linked read's entry of 38
        gives the same three and its flag, so its flag at a time; and of 37, a draft still, no event."""
        opened = body("P-33", 0)["data"]["repository"]
        recorded = [(n["__typename"], n["createdAt"]) for n in opened["open"]["timelineItems"]["nodes"]]
        events, whole = timeline.events(github.Replay(self.p33_port("rest")),
                                        {"number": 38, "base": {"repo": {"full_name": canary()}}})
        changes = linked.drafts(events)
        join = self.linked_join("P-33.linked", 0)
        (draft, draft_whole), (now, now_whole) = (self.linked_entry("P-33.linked", at, join) for at in (1, 3))
        return whole and draft_whole and now_whole and [(c["action"], c["at"]) for c in changes] == [
            ("ready_for_review", "2026-10-20T21:15:03Z"), ("converted_to_draft", "2026-10-20T21:15:04Z"),
            ("ready_for_review", "2026-10-20T21:15:06Z")] \
            and [c["at"] for c in changes] == [at for _, at in recorded] \
            and [kind for kind, _ in recorded] == ["ReadyForReviewEvent", "ConvertToDraftEvent", "ReadyForReviewEvent"] \
            and (now["number"], now["draft"], now["draft_events"]) == (38, False, changes) \
            and [linked.draft_at(now, "2026-10-20T21:15:0%dZ" % s) for s in (4, 5, 6, 7)] == [True, True, True, False] \
            and (draft["number"], draft["draft"], draft["draft_events"]) == (37, True, []) \
            and opened["draft"]["isDraft"] is True and opened["draft"]["timelineItems"]["nodes"] == []

    def links_by_hand_read(self) -> bool:
        """P-61: issue 123's two links by hand and the unlinking between them, each timed. P-61.linked: the linked
        read's own query gives pull request 120 the same three, whole, and its entry lists them."""
        p61 = [n for n in body("P-61", 10)["data"]["repository"]["issue"]["timelineItems"]["nodes"]
               if n["__typename"] in linked.LINKS]
        recorded = [{"action": linked.LINKS[n["__typename"]], "at": n["createdAt"]} for n in p61]
        join = self.linked_join("P-61.linked", 0)
        made, whole = self.linked_entry("P-61.linked", 1, join)
        return whole and join["whole"] and join["links"] == {120: recorded} and made["link_events"] == recorded \
            and [(e["action"], e["at"]) for e in recorded] == [
                ("connected", "2026-11-13T13:09:50Z"), ("disconnected", "2026-11-13T13:09:59Z"),
                ("connected", "2026-11-13T13:10:12Z")] \
            and {(n["subject"]["__typename"], n["subject"]["number"]) for n in p61} == {("PullRequest", 120)}

    def closes_and_reopenings_read(self) -> bool:
        """P-61: pull request 120's closes and reopenings, each timed, and closedAt null once reopened, which no later
        read shows of a merged one. P-61.linked: the linked read's entry of 120 gives each, the merge's close among
        them."""
        reads = [body("P-61", at)["data"]["repository"]["pullRequest"] for at in range(11)]
        kinds = {"ClosedEvent": "closed", "ReopenedEvent": "reopened"}
        recorded = [(kinds[n["__typename"]], n["createdAt"]) for n in reads[10]["timelineItems"]["nodes"]
                    if n["__typename"] in kinds]
        made, whole = self.linked_entry("P-61.linked", 1, self.linked_join("P-61.linked", 0))
        closes = made["close_events"]
        return whole and [(c["action"], c["at"]) for c in closes] == recorded \
            and [c["action"] for c in closes] == ["closed", "reopened", "closed", "reopened", "closed"] \
            and {(c["by"]["kind"], c["by"]["name"]) for c in closes} == {("machine_user", "donpetry-bot")} \
            and closes[-1]["at"] == made["merged_at"] == made["closed_at"] == reads[10]["mergedAt"] \
            and [r["closedAt"] for r in reads[7:10]] == [closes[2]["at"], None, closes[4]["at"]]

    def merge_closes_read(self) -> bool:
        """P-33.linked and P-67.linked: the linked read's own query names the pull request, never a commit, the closer
        of each issue its merge closed. P-46: an edit after the merge added a reference and closed nothing; undone, it
        is not read again."""
        merged = self.linked_join("P-33.linked", 0)
        made, whole = self.linked_entry("P-33.linked", 3, merged)
        squashed = [self.linked_join("P-67.linked", at) for at in (0, 1)]
        timed = body("P-67", 10)["data"]["repository"]
        p67 = [{t["timelineItems"]["nodes"][0]["closer"]["number"]: t["timelineItems"]["nodes"][0]["createdAt"]}
               for t in (timed["a"], timed["b"])]
        edited = [body("P-46", at)["data"]["repository"] for at in (1, 4)]
        named = [[n["number"] for n in e["pullRequest"]["closingIssuesReferences"]["nodes"]] for e in edited]
        return whole and merged["whole"] and merged["closers"] == {38: "2026-10-20T21:18:38Z"} \
            and merged["refs"] == {37, 38, 40} and not merged["commits"] and not merged["closed"] \
            and not merged["links"] and not made["link_events"] \
            and [(e["action"], e["at"]) for e in made["close_events"]] == [("closed", made["merged_at"])] \
            and (made["closed_issue_at"], made["merged_at"]) == ("2026-10-20T21:18:38Z", "2026-10-20T21:18:36Z") \
            and [j["closers"] for j in squashed] == p67 == [{114: "2026-11-13T13:06:35Z"}, {116: "2026-11-13T13:01:18Z"}] \
            and [j["refs"] for j in squashed] == [{114}, {116}] \
            and all(j["whole"] and not j["commits"] and not j["closed"] and not j["links"] for j in squashed) \
            and named == [[36], [36, 47]] and edited[1]["issue"]["state"] == "OPEN" \
            and [n["__typename"] for n in edited[1]["issue"]["timelineItems"]["nodes"]] == ["CrossReferencedEvent"]

    def type_changes_read(self) -> bool:
        """P-72: the issues port's own query reads issue 130's three changes of type, each listed one read late, as
        GitHub times it. P-61: issue 123's three name their types where the port's table looks for them."""
        reads = [issues.edits(replay("P-72", at), canary(), 130) for at in (5, 7, 9, 11)]
        p61 = [n for n in body("P-61", 10)["data"]["repository"]["issue"]["timelineItems"]["nodes"]
               if n["__typename"] in issues.TYPED]
        named = [tuple(n[key]["name"] if key else None for key in issues.TYPED[n["__typename"]]) for n in p61]
        last = reads[-1]["type_events"]
        return all(r["whole"] for r in reads) and last == [
            {"from": None, "to": "Task", "at": "2026-11-20T16:25:44Z"},
            {"from": "Task", "to": "Bug", "at": "2026-11-20T16:25:49Z"},
            {"from": "Bug", "to": None, "at": "2026-11-20T16:25:54Z"}] \
            and [r["type_events"] for r in reads] == [last[:n] for n in range(4)] \
            and named == [(None, "Task"), ("Task", "Bug"), ("Bug", None)] \
            and all(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", n["createdAt"]) for n in p61)

    def label_actor_read(self) -> bool:
        """P-32: each label event was read in GraphQL with who made it and when. P-32.port: the timeline port's own read of
        canary pull request 66, where P-41's controller App added and removed factory:hold, is whole, and every label
        event is read with its label, its actor, by account id and type, and its time."""
        def nodes(value):
            if isinstance(value, dict):
                yield value
                for v in value.values():
                    yield from nodes(v)
            elif isinstance(value, list):
                for v in value:
                    yield from nodes(v)
        graphql = [n for n in nodes(body("P-32", 1)) if n.get("__typename") in ("LabeledEvent", "UnlabeledEvent")]
        canary66 = {"number": 66, "base": {"repo": {"full_name": canary()}}}
        events, whole = timeline.events(github.Replay(copy.deepcopy(exchanges("P-32.port"))), canary66)
        raw = [e for e in events if e.get("event") in timeline.LABELS]
        read = timeline.label_events(events, timeline.Accounts(Router(github.Replay([])), canary(), MACHINE, {}))
        return bool(graphql) and all(n["actor"]["__typename"] in ("User", "Bot") and n["createdAt"] for n in graphql) \
            and whole and len(read) == len(raw) == 8 and {e["action"] for e in read} == {"labeled", "unlabeled"} \
            and all(e["by"] == P41_CONTROLLER for e in read) \
            and [(e["action"], e["label"], e["at"]) for e in read] == [
                (e["event"], e["label"]["name"], e["created_at"]) for e in raw] \
            and {e["label"]["name"] for e in raw} == {"factory:hold"} \
            and len({timeline.Accounts.account(e["actor"]) for e in raw}) == 1 and raw[0]["actor"]["type"] == "Bot"

    def upload_neutral_read(self) -> bool:
        """P-36: on pull requests 75 and 76 the upload turned CodeQL's check run from success to neutral, the same run by
        its id. P-36.port: a fortnight on, the port reads that check run, by its id, GitHub Advanced Security's, neutral."""
        found = exchanges("P-36.port")
        held = []
        for i, (number, at) in enumerate(((75, 3), (76, 5))):
            lines = exchanges("P-36")[at]["response"]["body"]
            before = [line for line in lines if "P36 before:" in line][0]
            said = [line for line in lines if "P36 after-merge-ref:" in line][0]
            run = int(said.split(" id=")[1].split()[0])
            if int(before.split(" id=")[1].split()[0]) != run or "conclusion=success" not in before \
                    or "conclusion=neutral" not in said:
                return False
            pr = found[i]["response"]["body"]["data"]["repository"]["pullRequest"]
            nodes = [n for n in pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
                     if n["__typename"] == "CheckRun"]
            pull = {"number": number, "base": {"repo": {"full_name": canary()}}, "head": {"sha": pr["headRefOid"]}}
            read = checks.read(github.Replay([copy.deepcopy(found[i])]), pull)
            held.append(read["complete"] is True and len(nodes) == len(read["checks"]) and [
                (c["name"], c["app_id"], c["conclusion"]) for n, c in zip(nodes, read["checks"]) if n["databaseId"] == run]
                == [("CodeQL", 57789, "neutral")])
        return held == [True, True]

    @staticmethod
    def threads_port(fixture: str, number: int, lenses=None, queue=None) -> tuple:
        """The threads port's own read of canary pull request `number`, replayed from `fixture`: the threads' query of it
        and the permission reads the port asked after it, in the order it asked them (issue 807)."""
        found = exchanges(fixture)
        asked = [i for i, e in enumerate(found) if e["request"]["via"] == "graphql"]
        start = next(i for i in asked if found[i]["request"]["body"]["variables"]["number"] == number)
        replayed = github.Replay(copy.deepcopy(found[start:next((i for i in asked if i > start), len(found))]))
        accounts = timeline.Accounts(replayed, canary(), MACHINE, lenses or {}, queue=queue)
        return threads.read(replayed, {"number": number, "base": {"repo": {"full_name": canary()}}}, accounts)

    def lens_thread_read(self) -> bool:
        """P-5: the trial-author App's review opened a thread on pull request 62. P-5.port: the threads port reads that
        thread as opened by the App, by its account id and type, and so as a Lens's where the caller names the App one."""
        reviewed = exchanges("P-5")[4]
        named, whole = self.threads_port("P-5.port", 62, {TRIAL_LENS[1:]: "trial-author"})
        plain, _ = self.threads_port("P-5.port", 62)
        opened = [t["id"] for t in named if t["opened_by"]["kind"] == "lens"]
        return reviewed["response"]["body"]["user"]["id"] == TRIAL_LENS[1] and whole and len(opened) == 1 and \
            [t["opened_by"] for t in plain if t["id"] in opened] == [{"kind": "app", "name": TRIAL_LENS[0], "can_write": False}]

    def app_resolved_any_read(self) -> bool:
        """P-5: the trial-author App was refused the two threads others opened on pull request 62 with pull_requests: write
        alone, and with contents: write beside it resolved both, a person's and CodeRabbit's. P-5.port: the threads port
        reads both resolved by that App, told by its account id through the permission read of its login."""
        found = exchanges("P-5")
        refused = [e["response"]["body"]["errors"][0]["type"] for e in found[17:19]]
        resolved = [e["response"]["body"]["data"]["resolveReviewThread"]["thread"]["id"] for e in found[24:26]]
        read, whole = self.threads_port("P-5.port", 62)
        others = [t for t in read if t["opened_by"]["name"] != TRIAL_LENS[0]]
        return refused == ["FORBIDDEN"] * 2 and whole and sorted(t["id"] for t in others) == sorted(resolved) and \
            {t["opened_by"]["kind"] for t in others} == {"human", "app"} and all(
                t["resolved"] and t["resolved_by"] == {"kind": "app", "name": TRIAL_LENS[0] + "[bot]", "can_write": False}
                for t in others)

    def actor_kind_read(self, reviews: list, labels: list) -> bool:
        """P-41: every actor on pull request 64's reviews and dismissals and on 66's label events is read with a kind.
        P-41.threads: GraphQL types the queue App that resolved threads a User. P-41.port: the threads port reads every
        opener and resolver of 70 and 74 with a kind, from the account's type, the queue App a Bot by its account id."""
        kinds = {r["by"]["kind"] for r in reviews} | {r["dismissed_by"]["kind"] for r in reviews if r["dismissed_by"]} \
            | {e["by"]["kind"] for e in labels}
        typed = {n["resolvedBy"]["__typename"] for e in exchanges("P-41.threads")[:2]
                 for n in e["response"]["body"]["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
                 if n["resolvedBy"]}
        person = {"kind": "human", "name": "don-petry", "can_write": True}
        queue = {"kind": "queue", "name": "combsmith-sf-queue[bot]", "can_write": False}
        author, codex, rabbit = ({"kind": "app", "name": name, "can_write": False}
                                 for name in ("combsmith-sf-trial-author", "chatgpt-codex-connector", "coderabbitai"))
        read = [self.threads_port("P-41.port", number, queue=(349593770, "Bot")) for number in (70, 74)]
        pairs = [[(t["opened_by"], t["resolved_by"]) for t in found] for found, _ in read]
        return kinds == {"human", "app", "machine_user"} and typed == {"User"} and all(whole for _, whole in read) \
            and pairs == [[(person, queue), (author, queue), (author, queue), (person, person)],
                          [(codex, queue), (codex, queue), (rabbit, queue), (rabbit, queue), (rabbit, queue)]]

    def p42_push(self, at: int) -> tuple:
        """P-42.push: canary pull request 113's read `at`: whether the port read it whole, its head, p2-queue-check as the
        port reads it, a status while it has not concluded, and, apart from the port, that check run's node as the fixture
        holds it and the read's own date (issue 807). Whole only where every p2-queue-check is its own App's, from its own
        workflow file."""
        found = exchanges("P-42.push")[at]
        pr = found["response"]["body"]["data"]["repository"]["pullRequest"]
        pull = {"number": 113, "base": {"repo": {"full_name": canary()}}, "head": {"sha": pr["headRefOid"]}}
        read = checks.read(github.Replay([copy.deepcopy(found)]), pull)
        nodes = [n for n in pr["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["nodes"]
                 if n.get("name") == "p2-queue-check"]
        when = email.utils.parsedate_to_datetime(found["response"]["headers"]["date"])
        # The required check is its own App's, from its own workflow file, as the Kernel reads a Lens's (kernel/derive.py).
        own = all((c["app_id"], c["workflow"]) == (15368, ".github/workflows/p2-queue.yml")
                  for c in read["checks"] if c["name"] == "p2-queue-check")
        return (read["complete"] is True and own, pr["headRefOid"],
                [c["conclusion"] for c in read["checks"] if c["name"] == "p2-queue-check"], nodes, when)

    def pushed_pending_read(self) -> bool:
        """P-42.push: p2-queue-check had concluded success on head A; read after head B was pushed, it is on B and queued,
        with no conclusion, its run started after A's had completed: the push set the required check pending again."""
        whole_a, a, on_a, node_a, read_a = self.p42_push(0)
        whole_b, b, on_b, node_b, read_b = self.p42_push(1)
        return (whole_a and whole_b and a != b and on_a == ["success"] and on_b in (["queued"], ["in_progress"])
                and read_a < read_b and len(node_a) == len(node_b) == 1 and node_a[0]["completedAt"] < node_b[0]["startedAt"])

    def reported_on_its_own_read(self) -> bool:
        """P-42.push: read again on head B with nothing asked of GitHub but reads, the same check run it had read pending,
        by its id, has concluded: it reported on its own."""
        whole_b, b, on_b, node_b, read_b = self.p42_push(1)
        whole_c, c, on_c, node_c, read_c = self.p42_push(2)
        return (whole_b and whole_c and b == c and read_b < read_c and on_b in (["queued"], ["in_progress"])
                and on_c in (["success"], ["failure"]) and len(node_b) == len(node_c) == 1
                and node_b[0]["databaseId"] == node_c[0]["databaseId"])

    def test_each_head_p42_port_read_is_read_whole_by_the_port(self):  # issue 807
        # Every read the sitting recorded is one the port reads whole, of its own head, every check run in it: 65, 92, 73
        # and 102, the last as P-65 recorded it.
        for number in (65, 92, 73, 102):
            read, nodes = self.p42_port(number)
            self.assertIs(read["complete"], True, number)
            self.assertEqual([(c["name"], c["run_id"]) for c in read["checks"]],
                             [(n["name"], (n["checkSuite"]["workflowRun"] or {}).get("databaseId")) for n in nodes], number)
        p65 = {(c["name"], c["run_id"], c["conclusion"]) for c in self.p65_read()}
        self.assertLessEqual(p65, {(c["name"], c["run_id"], c["conclusion"]) for c in self.p42_port(102)[0]["checks"]})

    def run_and_suite_read(self) -> bool:
        """P-65: each check run carries its workflow run's id and its suite's conclusion, and the re-run of R1 kept R1's
        id, its latest attempt alone listed."""
        got = self.p65_read()
        return (all(type(c["run_id"]) is int and c["suite_conclusion"] is not None for c in got)
                and [c["conclusion"] for c in got if c["name"] == "p65 / verify" and c["run_id"] == 43034844965] == ["failure"])

    def cancelled_beside_read(self) -> bool:
        """P-65: a run cancelled mid-way left its suite cancelled and its if: always() judging check failed, beside the
        later run the push back to A started, which passed, and the run the reopening started, cancelled too."""
        verify = {c["run_id"]: (c["conclusion"], c["suite_conclusion"]) for c in self.p65_read() if c["name"] == "p65 / verify"}
        return verify == {43034844965: ("failure", "cancelled"), 43035042206: ("success", "success"),
                          43035866555: ("failure", "cancelled")}

    def created_check_read(self) -> bool:
        """P-35: a job's created check borrows the name, App and file of the real one, and only the real one is its job's,
        so the port reads the created one with no file."""
        read = [checks.check(n) for n in rollup("P-35", self.p35_at("as the port reads them, gate"))
                if n["name"] == "p35-gated-lens"]
        return {(c["app_id"], c["workflow"]) for c in read} == {(15368, ".github/workflows/p35-gate.yml"), (15368, None)}

    def test_the_port_reads_each_grounded_rule_as_the_fake_assumes_it(self):
        # L-51 and sim/AGENTS.md: each rule of the fake GitHub a fixture grounds is read by the port from that same
        # fixture as the rule states it, or is named in NOT_READ with why. The fake is not run here: it answers no
        # request, so what it assumes is the rule's statement, which each reading holds.
        from sim import grounding
        grounded = {code: fixture for code, _, _, fixture, _ in grounding.RULES if fixture}
        reads = self.reads()
        self.assertEqual(set(grounded), set(reads) | set(NOT_READ))
        self.assertFalse(set(reads) & set(NOT_READ))
        self.assertLessEqual(set(NOT_READ.values()), WHY)
        for code, (replayed, holds) in reads.items():
            fixtures = grounded[code] if isinstance(grounded[code], tuple) else (grounded[code],)
            self.assertEqual({pathlib.PurePath(f).stem for f in fixtures}, replayed, code)
            self.assertTrue(holds, code)

    def test_a_check_a_job_creates_reads_as_the_first_suites_and_only_a_jobs_own_details_say_otherwise(self):
        # P-35: on a head with two workflows and no CodeQL, each job's created check run reads with the path of the first
        # suite, one of them another workflow's. A job's external id can be forged; its details URL was not, on the one try.
        landing = {n["name"]: n for n in rollup("P-35", 14)}
        borrowed = landing["p35-as-a-lens-from-p35-landing-b"]
        self.assertEqual(borrowed["checkSuite"]["workflowRun"]["file"]["path"], ".github/workflows/p35-landing-a.yml")
        self.assertIsNone(checks.check(borrowed)["workflow"])     # decision 0104: not its job's, so no file is read
        self.assertEqual(checks.check(landing["p35-landing-b"])["workflow"], ".github/workflows/p35-landing-b.yml")
        forged = {n["name"]: n for n in rollup("P-35", 22)}
        self.assertEqual(forged["p35-forged"]["externalId"], "ddce8ea8-5774-5163-b239-eb677c691bcc")     # as the job asked
        made = forged["p35-forged"]["detailsUrl"].rsplit("/", 2)
        self.assertEqual(made[1:], ["runs", str(forged["p35-forged"]["databaseId"])])
        for name in ("p35-forge-a", "p35-forge-b"):
            run, job = forged[name]["checkSuite"]["workflowRun"]["databaseId"], forged[name]["databaseId"]
            self.assertTrue(forged[name]["detailsUrl"].endswith("/actions/runs/%d/job/%d" % (run, job)), name)
        # And it can be posted to another branch's head, from a branch with no pull request, and reads with that head's path.
        other = {n["name"]: n for n in rollup("P-35", self.p35_at("as the port reads them, other"))}
        self.assertEqual(other["p35-from-elsewhere"]["checkSuite"]["workflowRun"]["file"]["path"], ".github/workflows/p35-other.yml")
        self.assertIsNone(checks.check(other["p35-from-elsewhere"])["workflow"])
        self.assertEqual(checks.check(other["p35-from-elsewhere"])["app_id"], 15368)
        self.assertIn("/runs/", other["p35-from-elsewhere"]["detailsUrl"])
        self.assertNotIn("/job/", other["p35-from-elsewhere"]["detailsUrl"])
        # A job cannot give its own created check a job's details: asked at the post and by PATCH, it stays /runs/{id}.
        own = rollup("P-35", self.p35_at("as the port reads them, self"))
        made = [n for n in own if n["name"].startswith("p35-self-") and n["name"] not in ("p35-self-a", "p35-self-b")]
        self.assertEqual(len(made), 4)
        for n in made:
            self.assertTrue(n["detailsUrl"].endswith("/runs/%d" % n["databaseId"]), n["name"])
        said = [e for e in exchanges("P-35") if e["request"]["via"] == "cli" and "p35-self-b" in e["request"]["call"]][0]["response"]["body"]
        self.assertEqual(len([line for line in said if " patch to run " in line and "HTTP/2.0 200" in line]), 4)
        self.assertEqual(len([line for line in said if "posted with a job's details: HTTP/2.0 201" in line]), 2)
        self.assertEqual({n["checkSuite"]["workflowRun"]["file"]["path"] for n in made}, {".github/workflows/p35-self-a.yml"})
        # CodeQL's check has no workflow run, and a dynamic run's file is null where the port reads it.
        by_name = {n["name"]: n for n in rollup("P-35", 7)}
        self.assertIsNone(by_name["CodeQL"]["checkSuite"]["workflowRun"])
        self.assertEqual(by_name["Analyze (actions)"]["checkSuite"]["workflowRun"]["event"], "dynamic")
        self.assertIsNone(checks.check(by_name["Analyze (actions)"])["workflow"])

    def test_a_forged_success_is_foreign_before_and_beside_the_real_check(self):
        # P-35: a job posts a success under the names of another workflow's jobs, before one fails and after the other. Each
        # borrows the App and path of the real one, and the Lens's own job fails it, while the forged one, read with no file,
        # leaves it unreadable for a person (decision 0104). Before a job gated by needs starts it has no check run, so the forged
        # one stands alone, and it no longer reads as passing. A forged check landing in a dynamic suite reads with no path, which makes its Lens unreadable, for the
        # Maintainer (decision 0026).
        from kernel import derive
        config = json.loads((ROOT / "config" / "defaults.json").read_text())
        found = exchanges("P-35")
        at = [i for i, e in enumerate(found) if e["request"]["call"].endswith("as the port reads them, hide")][0]
        read = [checks.check(n) for n in rollup("P-35", at)]
        for name in ("p35-hide-early", "p35-hide-late"):
            lens = {"lens": "a-lens", "check": name, "app_id": 15368, "workflow": ".github/workflows/p35-hide-a.yml"}
            under = [c for c in read if c["name"] == name]
            self.assertEqual(sorted(c["conclusion"] for c in under), ["failure", "success"], name)
            self.assertEqual({(c["app_id"], c["workflow"]) for c in under}, {(15368, lens["workflow"]), (15368, None)}, name)
            self.assertEqual(derive.lens_reading(read, lens, config), "failing", name)
            self.assertEqual(derive.foreign_checks(read, dict(config, required_lenses={"deterministic": [lens]})),
                             ["a-lens:from_workflow:unreadable"], name)
        early = {c["conclusion"]: c["completed_at"] for c in read if c["name"] == "p35-hide-early"}
        late = {c["conclusion"]: c["completed_at"] for c in read if c["name"] == "p35-hide-late"}
        self.assertLess(early["success"], early["failure"])
        self.assertLess(late["failure"], late["success"])
        # A job gated by needs has no check run until it starts: the forged success alone is no verdict, then the job fails.
        gate = self.p35_at("as the port reads them, gate")
        said = [e for e in found if e["request"]["via"] == "cli" and "p35-more" in e["request"]["call"]][0]["response"]["body"]
        self.assertNotIn("p35-gated-lens", [line for line in said if "P35 names before:" in line][0])
        lens = {"lens": "a-lens", "check": "p35-gated-lens", "app_id": 15368, "workflow": ".github/workflows/p35-gate.yml"}
        nodes = [n for n in rollup("P-35", gate) if n["name"] == "p35-gated-lens"]
        made = [checks.check(n) for n in nodes if "/job/" not in n["detailsUrl"]]
        self.assertEqual([(c["app_id"], c["workflow"], c["conclusion"]) for c in made], [(15368, None, "success")])
        self.assertEqual(derive.foreign_checks(made, dict(config, required_lenses={"deterministic": [lens]})),
                         ["a-lens:from_workflow:unreadable"])
        self.assertEqual(derive.lens_reading(made, lens, config), "pending")
        self.assertEqual(derive.lens_reading([checks.check(n) for n in nodes], lens, config), "failing")
        created = [checks.check(n) for n in rollup("P-35", 7) if n["name"] == "p35-created"][0]
        self.assertIsNone(created["workflow"])
        lens = {"lens": "a-lens", "check": "p35-created", "app_id": 15368, "workflow": ".github/workflows/p35-token-check.yml"}
        self.assertEqual(derive.foreign_checks([created], dict(config, required_lenses={"deterministic": [lens]})),
                         ["a-lens:from_workflow:unreadable"])

    def own_jobs_file_read(self) -> bool:
        """P-35: only a check whose details are its own job's reads with a file. A created one does not, here or on another
        branch's head; nor does a dynamic run's, whose file is null; nor CodeQL's, which has no run."""
        at, gate = rollup("P-35", 7), self.p35_at("as the port reads them, gate")
        by_name = {n["name"]: n for n in at}
        jobs = [n for n in at if n["checkSuite"]["app"]["databaseId"] == 15368 and "/job/" in n["detailsUrl"]
                and n["checkSuite"]["workflowRun"]["file"]]
        real = [n for n in rollup("P-35", gate) if n["name"] == "p35-gated-lens" and "/job/" in n["detailsUrl"]]
        elsewhere = {n["name"]: n for n in rollup("P-35", self.p35_at("as the port reads them, other"))}["p35-from-elsewhere"]
        return bool(jobs and real) and all(checks.check(n)["workflow"] == n["checkSuite"]["workflowRun"]["file"]["path"] for n in jobs + real) \
            and checks.check(by_name["p35-created"])["workflow"] is None and checks.check(elsewhere)["workflow"] is None \
            and "/job/" not in elsewhere["detailsUrl"] and elsewhere["checkSuite"]["workflowRun"]["file"]["path"] is not None \
            and checks.check(by_name["Analyze (actions)"])["workflow"] is None and by_name["CodeQL"]["checkSuite"]["workflowRun"] is None \
            and checks.check(by_name["CodeQL"])["workflow"] is None

    def p35_at(self, ending: str) -> int:
        return [i for i, e in enumerate(exchanges("P-35")) if e["request"]["call"].endswith(ending)][0]

    def test_a_created_check_under_a_lens_name_does_not_pass(self):
        # Issue 439: a created check's details are not its own job's, so it does not make the Lens pass, alone or beside
        # a real one. The port reads the real job's as its own.
        from kernel import derive
        config = json.loads((ROOT / "config" / "defaults.json").read_text())
        nodes = rollup("P-35", self.p35_at("as the port reads them, gate"))
        forged = [n for n in nodes if n["name"] == "p35-gated-lens" and "/job/" not in n["detailsUrl"]]
        self.assertTrue(forged)
        path = ".github/workflows/p35-gate.yml"
        self.assertEqual({n["checkSuite"]["workflowRun"]["file"]["path"] for n in forged}, {path})
        self.assertEqual({checks.check(n)["workflow"] for n in forged}, {None})
        real = [n for n in nodes if n["name"] == "p35-gated-lens" and "/job/" in n["detailsUrl"]]
        self.assertEqual({checks.check(n)["workflow"] for n in real}, {path})
        lens = {"lens": "a-lens", "check": "p35-gated-lens", "app_id": 15368, "workflow": path}
        read = [checks.check(n) for n in forged]
        self.assertNotEqual(derive.lens_reading(read, lens, config), "passing")
        self.assertEqual(derive.foreign_checks(read, dict(config, required_lenses={"deterministic": [lens]})),
                         ["a-lens:from_workflow:unreadable"])
        # So what the Kernel reads is what it already reads of any foreign check: a person looks, and no new fact carries it.
        given = dict(config, required_lenses={"deterministic": [lens]})
        self.assertEqual(derive.foreign_checks([checks.check(n) for n in real], given), [])

    def test_a_results_check_is_read_as_any_check_and_a_created_one_is_foreign_to_its_reporter(self):  # issue 445
        # The results' port reads the check that reported a result as the checks port reads any check (decision 0104): a
        # check a job created under the reporter's name, App and file is read with no file, so a result it gave is foreign
        # to the Lens that reports its criterion's kind, as the Kernel reads any result whose file cannot be read. No new
        # fact carries it.
        from kernel import derive
        from tests import support
        config = json.loads((ROOT / "config" / "defaults.json").read_text())
        nodes = rollup("P-35", self.p35_at("as the port reads them, gate"))
        forged = [n for n in nodes if n["name"] == "p35-gated-lens" and "/job/" not in n["detailsUrl"]]
        real = [n for n in nodes if n["name"] == "p35-gated-lens" and "/job/" in n["detailsUrl"]]
        self.assertTrue(forged and real)
        path = ".github/workflows/p35-gate.yml"
        for n in forged + real:
            read = checks.check(n)
            self.assertEqual(acceptance.result_check(n), {k: read[k] for k in ("name", "app_id", "workflow")})
        self.assertEqual({acceptance.result_check(n)["workflow"] for n in forged}, {None})
        self.assertEqual({acceptance.result_check(n)["workflow"] for n in real}, {path})
        lens = {"lens": "a-lens", "check": "p35-gated-lens", "app_id": 15368, "workflow": path}
        given = dict(config, acceptance_reporters={"test": "a-lens"},
                     required_lenses=dict(config["required_lenses"], deterministic=[lens]))
        facts_ = {"content_id": "sha256:aaaa"}

        def given_by(node):
            check = acceptance.result_check(node)
            return {"approved": {"criteria": [{"id": "AC-1", "kind": "test"}]},
                    "results": [support.evidence(check=check)]}
        for n in forged:
            self.assertEqual(derive.foreign_results(given_by(n), facts_, given), ["AC-1:from_workflow:unreadable"])
        for n in real:
            self.assertEqual(derive.foreign_results(given_by(n), facts_, given), [])
        # Where no workflow runs the reporting Lens, which only another App's may be (tools/check_workflows.py), a created
        # check's result is foreign from its App.
        other = {"lens": "b-lens", "check": "p35-gated-lens", "app_id": 57789, "workflow": None}
        elsewhere = dict(config, acceptance_reporters={"test": "b-lens"},
                         required_lenses=dict(config["required_lenses"], deterministic=[other]))
        for n in forged:
            self.assertEqual(derive.foreign_results(given_by(n), facts_, elsewhere), ["AC-1:from_app:15368"])
        # A result's check whose App GitHub does not show is refused, as any check it cannot read: no result is
        # reported by an App that cannot be named (decision 0181).
        hidden = copy.deepcopy(real[0])
        hidden["checkSuite"]["app"] = None
        with self.assertRaises(github.Unanswered):
            acceptance.result_check(hidden)

    def test_a_checks_details_are_its_own_jobs_only_in_that_form_with_those_ids(self):
        # Issue 439: the job's form, whole, its run's id and its own. That is what one forging attempt showed and no promise
        # of GitHub's, so everything else is not its own, a URL or an id that cannot be read among them.
        form = "https://github.com/o/r/actions/runs/%s/job/%s"
        self.assertIs(checks.own_job(form % (5, 7), 7, 5), True)
        self.assertIs(checks.own_job("https://github.com/o-1/r_2.x/actions/runs/5/job/7", 7, 5), True)
        for details, check_id, run_id in ((form % (5, 7), 8, 5), (form % (5, 7), 7, 6), (form % (7, 5), 7, 5),
                                          ("https://github.com/o/r/runs/7", 7, 5), ("https://github.com/o/r/runs/7", 7, None),
                                          (None, 7, 5), (7, 7, 5), ("", 7, 5), (form % (5, 7) + "?pr=1", 7, 5),
                                          (form % (5, 7) + "/", 7, 5), (form % (5, 7) + "\n", 7, 5),
                                          ("x" + form % (5, 7), 7, 5),
                                          (form.replace("https", "http") % (5, 7), 7, 5),
                                          (form.replace("github.com", "github.com.evil.example") % (5, 7), 7, 5),
                                          (form.replace("/o/r", "/o") % (5, 7), 7, 5), (form % ("05", 7), 7, 5),
                                          (form % (5, "07"), 7, 5), (form % (0, 0), 0, 0), (form % (5, 7), "7", 5),
                                          (form % (5, 7), 7, "5"), (form % (5, 7), None, 5), (form % (5, 7), 7, None),
                                          ("https://github.com/o/r/pull/9/actions/runs/5/job/7", 7, 5),
                                          ("https://github.com/o/r x/actions/runs/5/job/7", 7, 5),
                                          (form % ("1" * 5000, 7), 7, 5), (form % (5, "1" * 5000), 7, 5),
                                          (form % ("1" * 20, 7), 7, int("1" * 20)),
                                          (form % (5, "1" * 20), int("1" * 20), 5),
                                          (form % (1, 1), True, True), (form % (5, 7), 7.0, 5)):
            self.assertIs(checks.own_job(details, check_id, run_id), False, (details, check_id, run_id))
        # A check keeps its file only where its details are its own job's; the read asks for all three.
        node = {"name": "verify", "conclusion": "SUCCESS", "completedAt": "2026-10-20T01:01:25Z", "databaseId": 7,
                "detailsUrl": form % (5, 7), "checkSuite": {"app": {"databaseId": 15368},
                                                            "workflowRun": {"databaseId": 5, "file": {"path": "x.yml"}}}}
        self.assertEqual(checks.check(node)["workflow"], "x.yml")
        self.assertNotIn("own_job", checks.check(node))     # no new fact: decision 0104
        self.assertIsNone(checks.check(dict(node, detailsUrl=None))["workflow"])
        self.assertIsNone(checks.check(dict(node, databaseId=8))["workflow"])
        self.assertIsNone(checks.check(dict(node, checkSuite={"app": {"databaseId": 15368}, "workflowRun": None}))["workflow"])
        # Another App's check keeps what its suite names, so one that names a file stays foreign to a Lens no workflow runs:
        # code scanning, pinned to no file, is not handed it by this rule (the reads of #452).
        from kernel import derive
        config = json.loads((ROOT / "config" / "defaults.json").read_text())
        scanning = next(lens for lens in config["required_lenses"]["deterministic"] if lens["workflow"] is None)
        evil = ".github/workflows/evil.yml"
        other = dict(node, name=scanning["check"], detailsUrl="https://github.com/o/r/runs/7",
                     checkSuite={"app": {"databaseId": scanning["app_id"]}, "workflowRun": {"databaseId": 5, "file": {"path": evil}}})
        self.assertEqual(checks.check(other)["workflow"], evil)
        self.assertEqual(derive.foreign_checks([checks.check(other)], config), ["%s:from_workflow:%s" % (scanning["lens"], evil)])
        self.assertNotEqual(derive.lens_reading([checks.check(other)], scanning, config), "passing")
        self.assertIsNone(checks.check(dict(other, checkSuite={"app": {"databaseId": scanning["app_id"]}, "workflowRun": None}))["workflow"])
        for field in ("id databaseId name", "completedAt detailsUrl", "workflowRun { databaseId file"):
            self.assertIn(field, checks.QUERY)

    def test_a_jobs_token_changes_no_verdict_name_or_details_of_another_jobs_check(self):
        # P-35: status and conclusion are refused; name and details answer 200 and stay; external id and title do change.
        found = exchanges("P-35")
        said = [e for e in found if e["request"]["via"] == "cli" and "p35-token-check" in e["request"]["call"]][0]["response"]["body"]
        self.assertEqual(len([line for line in said if "P35 update status: HTTP/2.0 403" in line]), 2)
        self.assertEqual([line.split("after: ")[1].split("status=")[1] for line in said if "P35 after:" in line][0].split()[0], "queued")
        said = [e for e in found if e["request"]["via"] == "cli" and "p35-rename-b" in e["request"]["call"]][0]["response"]["body"]
        patched = [line for line in said if " patch " in line]
        then = [line for line in said if " then: " in line]
        self.assertEqual(len(patched), 6)
        self.assertTrue(all("HTTP/2.0 200" in line for line in patched))
        self.assertEqual(len(then), 6)
        for line in then:
            self.assertIn("name=p35-rename-real", line)
            self.assertIn("/job/", line)
        self.assertIn("conclusion=failure", then[-1])
        listed = [e["response"]["body"]["check_runs"] for e in found if "check-runs" in e["request"]["call"]
                  and "p35-rename-real" in json.dumps(e["response"]["body"])][0]
        real = [c for c in listed if c["name"] == "p35-rename-real"][0]
        self.assertEqual((real["external_id"], real["conclusion"]), ("forged", "failure"))
        self.assertIn("/job/", real["details_url"])

    def test_an_approval_a_persons_push_dismissed_stays_on_its_commit_with_its_reviewer(self):
        # P-38: both approvals, on the commit each approved, by each reviewer; and the push's commit is another.
        old = "c74cb7c417f8d5675f69d0eead8cd51a2ee6322b"
        read = self.p38_reviews()
        self.assertEqual({r["commit"] for r in read}, {old})
        self.assertEqual({r["state"] for r in read}, {"dismissed"})
        self.assertEqual(sorted(r["by"]["name"] for r in read), sorted(["don-petry", APPROVER]))
        pushed = body("P-38", 4)["commit"]["sha"]
        self.assertNotEqual(pushed, old)
        nodes = body("P-38", 7)["data"]["repository"]["pullRequest"]["timelineItems"]["nodes"]
        self.assertEqual({n["pullRequestCommit"]["commit"]["oid"] for n in nodes}, {pushed})
        self.assertEqual({n["review"]["commit"]["oid"] for n in nodes}, {old})

    def test_an_upload_turns_codeqls_verdict_neutral_though_it_failed_to_process(self):
        # P-36: the same check run, before and after, on each pull request. The lint's refusal is the rule.
        from kernel import derive
        found = exchanges("P-36")
        for at, sarif in ((3, 6), (5, 8)):
            said = found[at]["response"]["body"]
            before = [line for line in said if "P36 before:" in line][0]
            after = [line for line in said if "P36 after-merge-ref:" in line][0]
            self.assertIn("conclusion=success", before)
            self.assertIn("conclusion=neutral", after)
            self.assertEqual(before.split(" id=")[1].split()[0], after.split(" id=")[1].split()[0])
            self.assertEqual(found[sarif]["response"]["body"]["processing_status"], "failed")
        config = json.loads((ROOT / "config" / "defaults.json").read_text())
        self.assertEqual(derive.check_reading({"conclusion": "neutral"}, config), "unreadable")

    def test_a_merge_groups_base_is_the_head_of_the_group_ahead_and_the_parent_of_its_own(self):
        # P-37: read from the factory's own queue. Every group's head has one parent, the commit its branch names; and
        # each group built while the one ahead still ran says the same in the event's own base_sha.
        found = exchanges("P-37")
        runs = found[0]["response"]["body"]["workflow_runs"]
        parents = found[1]["response"]["body"]["parents"]
        heads = {r["head_sha"]: r for r in runs}
        for r in runs:
            self.assertEqual(parents[r["head_sha"]], r["head_branch"].rsplit("-", 1)[1], r["id"])
        by_id = {r["id"]: r for r in runs}
        read = found[2]["response"]["body"]["read"]
        self.assertEqual(len(read), 35)
        for row in read:
            run = by_id[row["run"]]
            base = row["BASE_SHA"][0]
            self.assertEqual(row["EVENT"], ["merge_group"])
            self.assertEqual(row["HEAD_SHA"], [run["head_sha"]])
            self.assertEqual(base, parents[run["head_sha"]])
            self.assertGreater(heads[base]["updated_at"], run["created_at"], "the group ahead had finished")

    def test_a_recorded_refusal_is_no_answer(self):
        # FR-56: every refusal a trial recorded is placed, and each a port asks is read as no answer: a list of runs
        # GitHub did not find refuses the pass's read, and a diff too large to serve is read as truncated.
        found = {(path.stem, at) for path in sorted((ROOT / "trials").glob("P-*.json"))
                 for at, e in enumerate(json.loads(path.read_text()).get("exchanges", []))
                 if (e.get("request") or {}).get("via") in ("rest", "graphql")
                 and isinstance(e.get("response", {}).get("status"), int)
                 and (e["response"]["status"] >= 400
                      or (isinstance(e["response"].get("body"), dict) and e["response"]["body"].get("errors")))}
        self.assertEqual(found, set(REFUSALS) | set(ABSENCES))
        self.assertFalse(set(REFUSALS) & set(ABSENCES))
        # An empty file's second create is refused, 422, in the words of a file's with content (P-101, P-87).
        again = [exchanges(name)[at]["response"] for name in ("P-87", "P-101") for at in (2, 3)]
        self.assertEqual({(answer["status"], answer["body"]["message"]) for answer in again},
                         {(422, 'Invalid request.\n\n"sha" wasn\'t supplied.')})
        # P-101's pass condition, of its own fixture: empty, empty, content, at one path; the blob and the head stay.
        made, second, third, read, head = exchanges("P-101")[1:6]
        bodies = [e["request"]["body"] for e in (made, second, third)]
        self.assertEqual([(sorted(body), body["content"] == "", body["branch"]) for body in bodies],
                         [(["branch", "content", "message"], empty, "trial/p-101") for empty in (True, True, False)])
        self.assertEqual(len({e["request"]["call"].split()[1].split("?")[0] for e in (made, second, third, read)}), 1)
        first = made["response"]["body"]
        self.assertEqual((made["response"]["status"], first["content"]["size"], read["response"]["body"]["size"]), (201, 0, 0))
        self.assertTrue(made["request"]["call"].split()[1].endswith("/contents/" + first["content"]["path"]))
        self.assertEqual((read["response"]["body"]["sha"], head["response"]["body"]["object"]["sha"]),
                         (first["content"]["sha"], first["commit"]["sha"]))
        # Each absence is asked by a port this test holds to its answer.
        self.assertEqual(set(ABSENCES.values()), {"push", "branches"})
        self.assertEqual(sorted({p for p in REFUSALS.values() if p}), ["apply", "diff", "dispatch", "graphql", "push", "runs", "view"])
        # The view port reads each refusal it asks as a file already there, never as one created (tests/test_view.py).
        from tests import test_view
        for name, at in sorted(k for k, port in REFUSALS.items() if port == "view"):
            self.assertEqual(test_view.replayed(name, at), (("already_there", None), True))
        # The push port hands back each refusal it asks, and the absent branch's 404, as GitHub gave it.
        for name, at in (k for k, port in ABSENCES.items() if port == "push"):
            absent = exchanges(name)[at]
            self.assertEqual(absent["request"]["call"].split()[:2], ["GET", "/repos/%s/git/ref/heads/%s" % (PUSHED, WORK)])
            self.assertEqual(absent["response"]["status"], 404)
        for name, at in sorted(k for k, port in list(REFUSALS.items()) + list(ABSENCES.items()) if port == "push"):
            exchange = exchanges(name)[at]
            self.assertEqual(sent(github.Replay([exchange]), pushed(exchange)),
                             {"status": str(exchange["response"]["status"]), "body": exchange["response"]["body"]})
        missing = exchanges("P-44")[3]
        call = missing["request"]["call"].split()[1].rstrip(",")
        workflow = call.split("/workflows/")[1].split("/")[0]
        with self.assertRaises(github.Unanswered):
            records.runs(github.Replay([asked(missing)]), canary(), "main", [workflow], DISPATCHER)
        self.assertTrue(pull.diff(compared("P-29.truncated", 4, body("P-29.truncated", 2)), body("P-29.truncated", 2),
                                  PINNED_BASE)["diff"]["truncated"])
        # A dispatch GitHub refuses, as P-27 recorded its 422, is a write that failed, never one sent.
        from tests import test_effects
        sending = test_effects.Effects()
        found = sending.dispatches()
        found[0]["response"] = copy.deepcopy(exchanges("P-27")[15]["response"])
        written, _ = sending.send(*found)
        self.assertEqual([(w["state"], w["reason"]) for w in written["writes"] if w["type"] in effects.DISPATCHES],
                         [("failed", "dispatch_refused"), ("sent", None), ("sent", None)])
        # A read by id answered 404, as P-91.lag recorded for a check run just made, is asked now only of a check run
        # recovered from the list (issue 1754): it claims nothing, never one applied.
        from tests import test_apply
        req = apply.requests(test_apply.the_task(), test_apply.result(), test_apply.HEAD, test_apply.ROLE)[1][2]
        made = {"id": 77, "node_id": "CR_kwDOA7", "external_id": "%s:e2" % test_apply.RUN, "head_sha": test_apply.HEAD,
                "name": "factory / pr-review", "status": "completed", "conclusion": "success",
                "app": {"slug": "combsmith-sf-pr-review"}, "output": {"annotations_count": 1}}
        repo = test_apply.ITEM["repo"]
        for name, at in (k for k, port in REFUSALS.items() if port == "apply"):
            lag = copy.deepcopy(exchanges(name)[at]["response"])
            self.assertEqual((lag["status"], exchanges(name)[at]["request"]["call"].split()[0]), (404, "GET"))
            hub = test_apply.GitHub(
                (("GET", "/repos/%s/commits/%s/check-runs?check_name=factory%%20%%2F%%20pr-review&filter=all&per_page=100"
                  % (repo, test_apply.HEAD)), test_apply.ok({"total_count": 1, "check_runs": [made]})),
                (("GET", "/repos/%s/check-runs/77" % repo), test_apply.ok(lag["body"], lag["status"])))
            self.assertEqual(effects.role_write(hub, test_apply.ITEM, "create_check_run", req, test_apply.LOGIN),
                             {"state": "sent", "key": None, "surfaces": {}, "reason": None})
        # A GraphQL read GitHub answers 200 with errors, as P-8 recorded over its resource limits, is no answer to any
        # port that reads GraphQL, even where the data it gave beside them would read: the checks, the threads and the
        # closing references.
        refused = exchanges("P-8")[1]["response"]["body"]["errors"]
        node = p32_pull()
        for port, answer, read in (
                ("checks", checks_answer(node), lambda t: checks.read(t, as_pull(node))),
                ("threads", threads_answer("o/r", 26, []),
                 lambda t: threads.read(t, Threads.PULL, timeline.Accounts(t, "o/r", MACHINE, {}))),
                ("acceptance", closing_answer("o/r", 26, []), lambda t: acceptance.closing(t, Acceptance.PULL)),
                ("edits", edits_answer("o/r", 26, None, []), lambda t: edits.last_edited_at(t, DescriptionEdits.PULL))):
            read(github.Replay([copy.deepcopy(answer)]))
            answer["response"]["body"]["errors"] = copy.deepcopy(refused)
            with self.assertRaises(github.Unanswered, msg=port):
                read(github.Replay([answer]))

    def test_trial_p92_shows_the_created_bound_keeps_its_own_second_below(self):  # issue 1737
        # The created bound at or before T lists the run of second T, the bound after T leaves it out, and the halves
        # sum to the whole, for T on that run's second and one second before it.
        found = exchanges("P-92")
        asked = [urllib.parse.urlsplit(e["request"]["call"].split()[1]) for e in found]
        query = [dict(urllib.parse.parse_qsl(a.query)) for a in asked]
        base = [("branch", "main"), ("event", "workflow_dispatch"), ("per_page", "100")]
        self.assertEqual([(e["request"]["call"].split()[0], urllib.parse.parse_qsl(a.query))
                          for e, a in zip(found, asked)],
                         [("GET", base + ([("created", q["created"])] if q.get("created") else [])) for q in query])
        self.assertEqual(len({a.path for a in asked}), 1)
        self.assertTrue(asked[0].path.endswith("/actions/workflows/machine-user-approves.yml/runs"), asked[0].path)
        self.assertEqual([e["response"]["status"] for e in found], [200] * 5)
        self.assertNotIn("created", query[0])
        whole = found[0]["response"]["body"]
        rows = whole["workflow_runs"]
        self.assertEqual(whole["total_count"], len(rows))
        self.assertEqual(len({r["id"] for r in rows}), len(rows))
        self.assertEqual([r["created_at"] for r in rows], sorted((r["created_at"] for r in rows), reverse=True))
        run = 40613055307
        for low, high, bound, low_has_run in ((1, 2, "2026-10-28T01:06:56Z", True),
                                              (3, 4, "2026-10-28T01:06:55Z", False)):
            self.assertEqual((query[low]["created"], query[high]["created"]), ("<=" + bound, ">" + bound))
            below, above = found[low]["response"]["body"], found[high]["response"]["body"]
            for half, keeps in ((below, lambda at: at <= bound), (above, lambda at: at > bound)):
                self.assertEqual(half["workflow_runs"], [r for r in rows if keeps(r["created_at"])])
                self.assertEqual(half["total_count"], len(half["workflow_runs"]))
            self.assertEqual(below["total_count"] + above["total_count"], whole["total_count"])
            self.assertEqual((run in [r["id"] for r in below["workflow_runs"]],
                              run in [r["id"] for r in above["workflow_runs"]]), (low_has_run, not low_has_run))
        self.assertEqual([r["created_at"] for r in rows if r["id"] == run], ["2026-10-28T01:06:56Z"])

    def test_trial_p91_shows_an_edit_moves_a_check_runs_completed_time(self):  # issue 890
        self.assertEqual(self.p91_moved("P-91"), [True])
        self.assertEqual(self.p91_moved("P-91.lag"), [False])

    def p91_moved(self, name: str) -> list:
        # For each edit that sent a later completed_at than the run read before it, whether every read that followed,
        # up to the next edit, gave that completed_at to the second with started_at unchanged (issue 890).
        found, before, sent, reads = [], None, None, []
        for e in exchanges(name) + [None]:
            method = e and e["request"]["call"].split()[0]
            if e is None or method in ("PATCH", "POST"):
                if sent is not None:
                    found.append(bool(reads) and all(r and r["completed_at"] == sent and r["id"] == before["id"]
                                                     and r["started_at"] == before["started_at"] for r in reads))
                sent, reads = None, []
                body = e and e["request"]["body"] or {}
                late = before and body.get("completed_at") and (
                    datetime.datetime.strptime(body["completed_at"], "%Y-%m-%dT%H:%M:%SZ")
                    - datetime.datetime.strptime(before["completed_at"], "%Y-%m-%dT%H:%M:%SZ")).total_seconds() >= 10
                if method == "PATCH" and late and e["response"]["status"] == 200:
                    sent = body["completed_at"]
            elif method == "GET":
                ok = e["response"]["status"] == 200
                if sent is not None:
                    reads.append(e["response"]["body"] if ok else None)
                elif ok and e["request"]["as"]["kind"] == "workflow":
                    before = e["response"]["body"]
        return found


HOME = "combsmith/software-factory"
POLLER = "poller.yml"


def a_pass(ident: int, **change) -> dict:
    """A completed pass, the row `trials/P-17.json` lists a run as, made a run of the poller's file on the home repo."""
    row = copy.deepcopy(exchanges("P-17")[4]["response"]["body"]["workflow_runs"][0])
    row.update(id=ident, path=".github/workflows/%s" % POLLER, event="schedule", status="completed",
               conclusion="success", head_branch="main")
    row["repository"] = dict(row["repository"], full_name=HOME)
    row["head_repository"] = dict(row["head_repository"], full_name=HOME)
    row.update(change)
    return row


def passes_listed(rows: list, total=None) -> dict:
    """The poller's runs, newest first, in the answer `trials/P-17.json` recorded for a list of runs."""
    found = copy.deepcopy(exchanges("P-17")[4])
    found["request"] = dict(found["request"], call="GET /repos/%s/actions/workflows/%s/runs?branch=main"
                            "&per_page=%d" % (HOME, POLLER, passes.PAGE), headers={"Cache-Control": "no-cache"})
    found["response"]["body"] = {"total_count": len(rows) if total is None else total, "workflow_runs": rows}
    return found


def a_record(now: str) -> dict:
    return dict(json.loads((ROOT / "examples" / "pass.json").read_text()), now=now)


def pass_stored(github_id: int, zipped, ident: int = 9, **listed) -> list:
    """A pass's artifact listed and downloaded, as `stored` gives an outcome's, under the pass's own names."""
    found = stored(HOME, github_id, zipped, ident, **listed)
    found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=pass")
    for artifact in found[0]["response"]["body"]["artifacts"]:
        artifact["name"] = passes.NAME
    return found


def pass_zip(record) -> bytes:
    return outcome_zip(record, passes.MEMBER)


def written_stored(github_id: int, record, **listed) -> list:
    """A pass's `written` artifact listed and downloaded, as `stored` gives an outcome's; `record` None lists none."""
    found = stored(HOME, github_id, outcome_zip(record, passes.WRITTEN_MEMBER) if record is not None else None, **listed)
    found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=written")
    for artifact in found[0]["response"]["body"]["artifacts"]:
        artifact["name"] = passes.WRITTEN
    return found


class EffectsRecorded(unittest.TestCase):
    """What reconciliation reads of what the Factory recorded, each read once (decisions 0061, 0112)."""
    SINCE = "2026-10-11T06:00:00Z"
    OWN = 1
    RUN = "r_01JA6Z"
    DONE = {"schema": "written/1", "pass": "p_01JA7Q", "release": "factory/v0.3.1", "writes": []}

    def page(self, rows, total=None, page=1):
        found = passes_listed(rows, total)
        found["request"]["call"] = ("GET /repos/%s/actions/workflows/%s/runs?branch=main&status=completed&created=%%3E%%3D%s"
                                    "&per_page=100&page=%d" % (HOME, POLLER, self.SINCE, page))
        return found

    def passes_(self, *found, known=(), slept=None, **kw):
        return passes.written(github.Replay([e for f in found for e in (f if isinstance(f, list) else [f])]), HOME, "main",
                              POLLER, self.OWN, self.SINCE, set(known), sleep=([] if slept is None else slept).append, **kw)

    def test_each_pass_in_the_window_is_read_once_and_what_cannot_be_read_is_read_again(self):
        made = "2026-10-11T12:00:00Z"
        got = self.passes_(self.page([a_pass(30, created_at=made, run_attempt=1), a_pass(10, created_at=made, run_attempt=1), a_pass(self.OWN, run_attempt=1)]),
                           written_stored(30, self.DONE), known=[(10, 1)])
        # One that recorded is read, with when it was made; one a record read is not; its own is not.
        self.assertEqual(got, {"written": [self.DONE], "read": [{"id": 30, "attempt": 1}], "at": {"p_01JA7Q": made}, "whole": True})
        # A re-run writes again, so an attempt is read by its attempt.
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=2)]), written_stored(30, self.DONE), known=[(30, 1)])["read"],
                         [{"id": 30, "attempt": 2}])
        none = {"written": [], "read": [], "at": {}, "whole": True}
        # What is no pass of the poller from the default branch is passed over.
        others = [a_pass(40, path=".github/workflows/run.yml"), a_pass(41, head_branch="other"), a_pass(43, event="push")]
        self.assertEqual(self.passes_(self.page(others)), none)
        # One that failed and lists none is looked at once more, and then read: it recorded nothing (decision 0190).
        self.assertEqual(self.passes_(self.page([a_pass(30, conclusion="failure", run_attempt=1)]), written_stored(30, None), written_stored(30, None)),
                         dict(none, read=[{"id": 30, "attempt": 1}]))
        # One that succeeded and lists none is lag or a deletion, and short; and is read again.
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1)]), written_stored(30, None), written_stored(30, None)), dict(none, whole=False))
        # Past its retention it recorded nothing that can be read: it is read, and not again.
        got = self.passes_(self.page([a_pass(30, run_attempt=1)]), written_stored(30, self.DONE, expired=True)[:1])
        self.assertEqual(got, dict(none, read=[{"id": 30, "attempt": 1}]))
        # A second page is read, and bounded: a list past the pages is read short, and what it did read is read on.
        rows = [a_pass(1000 + i, run_attempt=1) for i in range(100)]
        known = [(r["id"], 1) for r in rows]
        self.assertEqual(self.passes_(self.page(rows, total=101), self.page([a_pass(99, run_attempt=1)], total=101, page=2), known=known + [(99, 1)]), none)
        with unittest.mock.patch.object(passes, "WINDOW_PAGES", 1):
            self.assertEqual(self.passes_(self.page(rows[:1], total=101), written_stored(1000, self.DONE))["read"], [{"id": 1000, "attempt": 1}])
            # The cap holds though the next page would answer: a pass asks no more than it says.
            self.assertIs(self.passes_(self.page(rows, total=101), self.page([a_pass(99, run_attempt=1)], total=101, page=2), known=known + [(99, 1)])["whole"], False)
        self.assertEqual(passes.WINDOW_PAGES, 10)
        # A list shorter than it says, one that counts differently between pages, or lists a pass twice, is not whole; a pass
        # is read once though it is listed twice, so its dequeue is not counted twice.
        self.assertIs(self.passes_(self.page([a_pass(30, run_attempt=1)], total=2), self.page([], total=2, page=2), known=[(30, 1)])["whole"], False)
        self.assertIs(self.passes_(self.page(rows, total=101), self.page([a_pass(99, run_attempt=1)], total=102, page=2), self.page([], total=102, page=3), known=known + [(99, 1)])["whole"], False)
        got = self.passes_(self.page([a_pass(30, run_attempt=1), a_pass(30, run_attempt=1)]), written_stored(30, self.DONE), written_stored(30, self.DONE))
        self.assertEqual((got["written"], got["whole"]), ([self.DONE], False))
        # A list that cannot be read is not whole, and reads nothing.
        answered = self.page([])
        answered["response"]["status"] = 500
        for bad in (answered, self.page([], total="x"), self.page(["x"], total=1), self.page([{"id": 0}], total=1)):
            self.assertEqual(self.passes_(bad), dict(none, whole=False), bad["response"]["body"])
        self.assertEqual(self.passes_(), dict(none, whole=False))
        # An attempt that cannot be read is short: it could be one no record read.
        for attempt in (None, 0, "1"):
            self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=attempt)]), written_stored(30, self.DONE)), dict(none, whole=False), attempt)
        # A record that cannot be read leaves the pass unread, so a later pass reads it again, and the others stand.
        refused = written_stored(30, None)
        refused[0]["response"]["status"] = 500
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1), a_pass(20, run_attempt=1, created_at=made)]), refused, written_stored(20, self.DONE)),
                         {"written": [self.DONE], "read": [{"id": 20, "attempt": 1}], "at": {"p_01JA7Q": made}, "whole": False})

        def raw(text, how=zipfile.ZIP_DEFLATED):
            made_ = io.BytesIO()
            with zipfile.ZipFile(made_, "w", how) as archive:
                archive.writestr(passes.WRITTEN_MEMBER, text)
            found = stored(HOME, 30, made_.getvalue())
            found[0]["request"]["call"] = found[0]["request"]["call"].replace("name=outcome", "name=written")
            for artifact in found[0]["response"]["body"]["artifacts"]:
                artifact["name"] = passes.WRITTEN
            return found
        # Text that is no JSON, JSON too deep to read, and JSON that is no written/1, are each short, and read again.
        for text in ("not json", "[" * 200000, json.dumps({"schema": "written/2"})):
            self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1)]), raw(text)), dict(none, whole=False), text[:20])
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1)])), dict(none, whole=False))
        # A written record is held to a record's bound; only a pass record is downloaded under the wider one.
        row = {"id": "w1", "type": "not_built", "item": None, "run": None, "state": "refused", "key": None, "reason": "not_built"}
        wide = json.dumps(dict(self.DONE, writes=[dict(row, id="w%d" % (i + 1)) for i in range(800)]))
        self.assertGreater(len(wide), artifacts.ZIPPED)
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1)]), raw(wide, zipfile.ZIP_STORED)), dict(none, whole=False))
        # One older than the window is passed over though the list names it; one whose time cannot be read is short.
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1, created_at="2026-10-11T05:59:59Z")])), none)
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1, created_at=None)])), dict(none, whole=False))
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1, created_at=self.SINCE)]), written_stored(30, self.DONE))["read"], [{"id": 30, "attempt": 1}])
        # A pass reads no more than `most` of them, newest first: what it read stands, and the rest is short until a later one.
        self.assertEqual((passes.READS, applied.READS), (50, 50))
        two = self.page([a_pass(30, run_attempt=1), a_pass(20, run_attempt=1)])
        got = passes.written(github.Replay([two] + written_stored(30, self.DONE) + written_stored(20, self.DONE)), HOME, "main", POLLER, self.OWN, self.SINCE, set(), most=1)
        self.assertEqual((got["read"], got["whole"]), ([{"id": 30, "attempt": 1}], False))
        got = passes.written(github.Replay([two] + written_stored(30, self.DONE)), HOME, "main", POLLER, self.OWN, self.SINCE, {(20, 1)}, most=1)
        self.assertEqual(got["whole"], True)

    def test_a_pass_that_did_not_succeed_and_lists_none_is_read_after_a_second_look(self):  # issue 709, decision 0190
        none = {"written": [], "read": [], "at": {}, "whole": True}
        made = "2026-10-11T12:00:00Z"
        for conclusion in ("failure", "cancelled", "timed_out", "skipped"):
            slept = []
            got = self.passes_(self.page([a_pass(30, conclusion=conclusion, run_attempt=1)]), written_stored(30, None), written_stored(30, None), slept=slept)
            # Listing none twice, a wait apart, it recorded nothing: it is read, with no record, and no pass reads it again.
            self.assertEqual((got, slept), (dict(none, read=[{"id": 30, "attempt": 1}]), [passes.WAIT]), conclusion)
        self.assertEqual((passes.WAIT, records.WAIT), (5, 5))
        # One look is not two: with the second never answered it is not read, and what was read is short.
        slept = []
        failed = self.page([a_pass(30, conclusion="failure", run_attempt=1)])
        self.assertEqual((self.passes_(failed, written_stored(30, None), slept=slept), slept), (dict(none, whole=False), [passes.WAIT]))
        refused = written_stored(30, None)
        refused[0]["response"]["status"] = 500
        self.assertEqual(self.passes_(failed, written_stored(30, None), refused), dict(none, whole=False))
        # The list lagged: the record the second look lists is read as any is, and one that is no `written/1` is short.
        self.assertEqual(self.passes_(self.page([a_pass(30, conclusion="failure", run_attempt=1, created_at=made)]), written_stored(30, None), written_stored(30, self.DONE)),
                         {"written": [self.DONE], "read": [{"id": 30, "attempt": 1}], "at": {"p_01JA7Q": made}, "whole": True})
        self.assertEqual(self.passes_(failed, written_stored(30, None), written_stored(30, dict(self.DONE, schema="written/2"))), dict(none, whole=False))
        # Past its retention at the second look, it recorded nothing that can be read: it is read.
        self.assertEqual(self.passes_(failed, written_stored(30, None), written_stored(30, self.DONE, expired=True)[:1]), dict(none, read=[{"id": 30, "attempt": 1}]))
        # The wait is one for a pass, however many it looks at again: every first look comes before it and every second
        # after, and each that listed none is looked at again, its record dated as its own pass was made.
        slept, late, later = [], "2026-10-11T11:00:00Z", dict(self.DONE, **{"pass": "p_01JA7R"})
        three = self.page([a_pass(30, conclusion="cancelled", run_attempt=1, created_at="2026-10-11T13:00:00Z"), a_pass(20, run_attempt=1, created_at=made),
                           a_pass(10, conclusion="failure", run_attempt=2, created_at=late)])
        hub = Recording(github.Replay([three] + written_stored(30, None) + written_stored(20, self.DONE) + written_stored(10, None)
                                      + written_stored(30, None) + written_stored(10, later)))
        got = passes.written(hub, HOME, "main", POLLER, self.OWN, self.SINCE, set(), sleep=lambda seconds: slept.append((seconds, len(hub.sent))))
        self.assertEqual(got, {"written": [self.DONE, later], "read": [{"id": 20, "attempt": 1}, {"id": 30, "attempt": 1}, {"id": 10, "attempt": 2}],
                               "at": {"p_01JA7Q": made, "p_01JA7R": late}, "whole": True})
        self.assertEqual((slept, len(hub.sent)), ([(passes.WAIT, 5)], 8))
        # Each look is asked uncached, the first and the second: GitHub lets a list be held a minute (decision 0036), and
        # a second look answered from the first's would settle nothing.
        looks = [r["headers"] for r in hub.sent if "/artifacts?" in r["path"]]
        self.assertEqual(looks, [records.FRESH] * 5)
        self.assertIs(passes.written.__defaults__[-1], passes.time.sleep)
        # A second look that cannot be read leaves its own pass unread and what was read short; the next is still looked at.
        two = self.page([a_pass(30, conclusion="cancelled", run_attempt=1), a_pass(10, conclusion="failure", run_attempt=2)])
        self.assertEqual(self.passes_(two, written_stored(30, None), written_stored(10, None), refused, written_stored(10, None)),
                         dict(none, read=[{"id": 10, "attempt": 2}], whole=False))
        # A record that holds `null` is no `written/1`, whatever the pass concluded: short at its one look, never read as
        # one that listed none, and not looked at twice.
        for conclusion in ("success", "failure"):
            slept = []
            got = self.passes_(self.page([a_pass(30, conclusion=conclusion, run_attempt=1)]), written_stored(30, "null"), written_stored(30, "null"), slept=slept)
            self.assertEqual((got, slept), (dict(none, whole=False), []), conclusion)
        # A completed run with no conclusion does not say it did not succeed: it is not looked at twice and not read, so a
        # later pass asks of it again, and what was read is whole.
        slept = []
        got = self.passes_(self.page([a_pass(30, conclusion=None, run_attempt=1)]), written_stored(30, None), written_stored(30, None), slept=slept)
        self.assertEqual((got, slept), (none, []))
        # None with none to look at again. One that succeeded and lists none is short at its one look, never looked at twice.
        slept = []
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1)]), written_stored(30, self.DONE), slept=slept)["read"], [{"id": 30, "attempt": 1}])
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1)]), written_stored(30, None), written_stored(30, None), slept=slept), dict(none, whole=False))
        self.assertEqual(slept, [])
        # Read, it is known, and the next pass asks nothing of it.
        self.assertEqual(self.passes_(failed, known=[(30, 1)]), none)

    def test_more_passes_that_list_none_than_a_pass_reads_are_read_whole_by_the_next(self):  # issue 709, decision 0190
        # The poller cancels the run that waits when another is queued, and a cancelled run records nothing. With more of
        # them in the window than a pass reads, each is read by the pass that looks at it, so the next reads the rest whole.
        rows = [a_pass(200, run_attempt=1)] + [a_pass(100 + i, conclusion="cancelled", run_attempt=1) for i in range(passes.READS + 1)]
        nothing = lambda found: [e for row in found for e in written_stored(row["id"], None)]
        first, slept = rows[:passes.READS], []
        got = self.passes_(self.page(rows), written_stored(200, self.DONE), nothing(first[1:]), nothing(first[1:]), slept=slept)
        self.assertEqual((len(got["read"]), got["written"], got["whole"], slept), (passes.READS, [self.DONE], False, [passes.WAIT]))
        self.assertEqual({r["id"] for r in got["read"]}, {r["id"] for r in first})
        known = [(r["id"], r["attempt"]) for r in got["read"]]
        rest = rows[passes.READS:]
        self.assertEqual(self.passes_(self.page(rows), nothing(rest), nothing(rest), known=known),
                         {"written": [], "read": [{"id": r["id"], "attempt": 1} for r in rest], "at": {}, "whole": True})
        # As many as a pass reads are read whole by one pass: the second looks are not counted against the first.
        got = self.passes_(self.page(rows[1:passes.READS + 1]), nothing(rows[1:passes.READS + 1]), nothing(rows[1:passes.READS + 1]))
        self.assertEqual((len(got["read"]), got["whole"]), (passes.READS, True))

    def test_a_pass_still_running_is_not_looked_at_and_may_yet_record(self):  # issue 709, decision 0190
        none = {"written": [], "read": [], "at": {}, "whole": True}
        # A run not completed is no pass yet: nothing is asked of it, it is not read, and what was read is whole.
        for status in ("in_progress", "queued", "waiting", None):
            sent, slept = Recording(github.Replay([self.page([a_pass(30, status=status, conclusion=None, run_attempt=1)])] + written_stored(30, None) * 2)), []
            got = passes.written(sent, HOME, "main", POLLER, self.OWN, self.SINCE, set(), sleep=slept.append)
            self.assertEqual((got, len(sent.sent), slept), (none, 1, []), status)
        # So the pass after it has ended reads what it recorded.
        made = "2026-10-11T12:00:00Z"
        self.assertEqual(self.passes_(self.page([a_pass(30, run_attempt=1, created_at=made)]), written_stored(30, self.DONE)),
                         {"written": [self.DONE], "read": [{"id": 30, "attempt": 1}], "at": {"p_01JA7Q": made}, "whole": True})

    def test_a_write_by_a_pass_that_failed_and_recorded_nothing_is_unmatched_not_short(self):  # issue 709, decision 0190
        from controller import reconcile
        from tests.test_reconcile import ITEM, check, kinds, recorded, seen, wrote, written
        failed = self.page([a_pass(30, conclusion="failure", run_attempt=1)])
        got = self.passes_(failed, written_stored(30, None), written_stored(30, None))
        self.assertEqual((got["read"], got["written"], got["whole"]), ([{"id": 30, "attempt": 1}], [], True))
        # It wrote a status and failed before its record. Read as having recorded nothing, it vouches for no write: the
        # status is matched to nothing, and the alert is the unmatched write's, not a reconciliation that is short.
        status = seen(wrote("controller", "check_run", "CR_s"))
        found = check(status, recorded(written_=got["written"], whole=got["whole"]))
        self.assertEqual((kinds(found), found["short"], reconcile.alerts(found)),
                         ([("controller", "check_run")], False, ["write_unmatched"]))
        # Had it recorded the status, in a list that lagged at the first look, the second look's record matches the write.
        done = written(("status_on_item", ITEM, None, "CR_s", "applied"))
        got = self.passes_(failed, written_stored(30, None), written_stored(30, done))
        found = check(status, recorded(written_=got["written"], whole=got["whole"]))
        self.assertEqual((found["unmatched"], found["short"], reconcile.alerts(found)), ([], False, []))

    def test_a_run_that_did_not_succeed_and_lists_none_is_read_after_a_second_look(self):  # issue 709, decision 0210
        def run(name, **over):
            return dict(lens_run(name), started_at="2026-10-11T12:00:00Z", **over)
        none, done = {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}, lens_applied(self.RUN)
        nothing = lambda github_id: applied_stored("o/r", github_id, None)
        # The wait is one for a pass, however many Runs it looks at again: every first look comes before it and every
        # second after, and each that listed none is looked at again; a record the second look lists is read.
        slept, other = [], "r_01JA7R"
        three = listed_runs(run(self.RUN, conclusion="failure"), run("r_01JA7Q"), run(other, conclusion="cancelled"))
        hub = Recording(github.Replay(nothing(39100000000) + applied_stored("o/r", 39100000001, lens_applied("r_01JA7Q"))
                                      + nothing(39100000002) + nothing(39100000000)
                                      + applied_stored("o/r", 39100000002, lens_applied(other))))
        got = applied.effects(hub, "o/r", three, self.SINCE, set(), sleep=lambda seconds: slept.append((seconds, len(hub.sent))))
        self.assertEqual(got, {"applied": [lens_applied("r_01JA7Q"), lens_applied(other)], "read": ["r_01JA7Q", self.RUN, other],
                               "at": {"r_01JA7Q": "2026-10-11T12:00:00Z", other: "2026-10-11T12:00:00Z"},
                               "items": {"r_01JA7Q": lens_run("r_01JA7Q")["item"], other: lens_run(other)["item"]}, "whole": True})
        # Four requests are the first looks (a list each, and the one record downloaded); three are the second.
        self.assertEqual((slept, len(hub.sent)), ([(applied.WAIT, 4)], 7))
        self.assertEqual(applied.WAIT, 5)
        # Each look is asked uncached, the first and the second: GitHub lets a list be held a minute (decision 0036), and
        # a second look answered from the first's would settle nothing.
        looks = [r["headers"] for r in hub.sent if "/artifacts?" in r["path"]]
        self.assertEqual(looks, [records.FRESH] * 5)
        self.assertIs(applied.effects.__defaults__[-1], applied.time.sleep)
        # A second look that cannot be read leaves its own Run unread and what was read short; the next is still looked at.
        two = listed_runs(run(self.RUN, conclusion="failure"), run(other, conclusion="cancelled"))
        refused = nothing(39100000000)
        refused[0] = dict(refused[0], response=dict(refused[0]["response"], status=500))
        got = applied.effects(github.Replay(nothing(39100000000) + nothing(39100000001) + refused + nothing(39100000001)),
                              "o/r", two, self.SINCE, set(), sleep=lambda seconds: None)
        self.assertEqual(got, dict(none, read=[other], whole=False))
        # Past its retention at the second look, it recorded nothing that can be read: it is read.
        got = applied.effects(github.Replay(nothing(39100000000) + applied_stored("o/r", 39100000000, done, expired=True)[:1]),
                              "o/r", listed_runs(run(self.RUN, conclusion="failure")), self.SINCE, set(), sleep=lambda seconds: None)
        self.assertEqual(got, dict(none, read=[self.RUN]))
        # A completed Run with no conclusion does not say it did not succeed: it is not looked at twice and not read, so a
        # later pass asks of it again, and what was read is whole.
        slept = []
        got = applied.effects(github.Replay(nothing(39100000000) + nothing(39100000000)), "o/r",
                              listed_runs(run(self.RUN, conclusion=None)), self.SINCE, set(), sleep=slept.append)
        self.assertEqual((got, slept), (none, []))

    def test_each_run_in_the_window_is_read_once_and_only_a_listed_one(self):
        def run(name, **over):
            return dict(lens_run(name), started_at="2026-10-11T12:00:00Z", **over)

        def read(runs, *found, known=(), **kw):
            return applied.effects(github.Replay(list(found)), "o/r", runs, self.SINCE, set(known), **kw)
        done = lens_applied(self.RUN)
        none = {"applied": [], "read": [], "at": {}, "items": {}, "whole": True}
        one = listed_runs(run(self.RUN))
        self.assertEqual(read(one, *applied_stored("o/r", 39100000000, done)),
                         {"applied": [done], "read": [self.RUN], "at": {self.RUN: "2026-10-11T12:00:00Z"},
                          "items": {self.RUN: lens_run(self.RUN)["item"]}, "whole": True})
        # Read once; one still running, or older than the window, is not read: the replay holds no answer.
        self.assertEqual(read(one, known=[self.RUN]), none)
        self.assertEqual(read(listed_runs(run(self.RUN, status="in_progress", conclusion=None))), none)
        old = dict(lens_run(self.RUN), started_at="2026-10-11T05:59:59Z")
        self.assertEqual(read(listed_runs(old)), none)
        edge = dict(lens_run(self.RUN), started_at=self.SINCE)
        self.assertEqual(read(listed_runs(edge), *applied_stored("o/r", 39100000000, done))["read"], [self.RUN])
        # A Run that failed and lists none is looked at once more, after one wait: listing none again, it recorded
        # nothing, and is read, not short, so no later pass spends a read on it (issue 709); a record the second look
        # finds is read; a second look not answered leaves it unread and short.
        failed, slept = listed_runs(run(self.RUN, conclusion="failure")), []
        nothing = applied_stored("o/r", 39100000000, None)
        self.assertEqual(read(failed, *nothing, *nothing, sleep=slept.append), dict(none, read=[self.RUN]))
        self.assertEqual(slept, [applied.WAIT])
        self.assertEqual(read(failed, *nothing, *applied_stored("o/r", 39100000000, done), sleep=slept.append),
                         {"applied": [done], "read": [self.RUN], "at": {self.RUN: "2026-10-11T12:00:00Z"},
                          "items": {self.RUN: lens_run(self.RUN)["item"]}, "whole": True})
        self.assertEqual(read(failed, *nothing, sleep=slept.append), dict(none, whole=False))
        # Two such Runs share the one wait, and each is looked at once more; one that did not fail is not waited for.
        del slept[:]
        two = listed_runs(run(self.RUN, conclusion="failure"), run("r_01JA7Q", conclusion="cancelled"))
        second = applied_stored("o/r", 39100000001, None)
        self.assertEqual(read(two, *nothing, *second, *nothing, *second, sleep=slept.append),
                         dict(none, read=[self.RUN, "r_01JA7Q"]))
        self.assertEqual(slept, [applied.WAIT])
        read(one, *applied_stored("o/r", 39100000000, done), sleep=slept.append)
        self.assertEqual(slept, [applied.WAIT])
        # A read never answered is no first look: it is not looked at again, so a Run that succeeded and whose list,
        # asked again, held none is never taken for one that recorded nothing.
        unanswered = [dict(nothing[0], response=dict(nothing[0]["response"], status=302))]
        self.assertEqual(read(one, *unanswered, *nothing, sleep=slept.append), dict(none, whole=False))
        # Nor is one that succeeded and lists none: it was deleted, and a second look that held none too would read it as
        # having recorded nothing.
        self.assertEqual(read(one, *nothing, *nothing, sleep=slept.append), dict(none, whole=False))
        self.assertEqual(slept, [applied.WAIT])
        # Past its retention it recorded nothing that can be read: it is read, and not again.
        self.assertEqual(read(one, *applied_stored("o/r", 39100000000, done, expired=True)[:1]), dict(none, read=[self.RUN]))
        # What cannot be read leaves the Run unread, so a later pass reads it again: one that succeeded and lists none, a read
        # never answered, a Run named by two GitHub runs or by none.
        for runs, found in ((one, applied_stored("o/r", 39100000000, None)), (one, []),
                            (listed_runs(run(self.RUN), ids={self.RUN: [1, 2]}), []), (listed_runs(run(self.RUN), ids={}), [])):
            self.assertEqual(read(runs, *found), dict(none, whole=False), runs.get("github_ids"))
        # A list that cannot be read whole is not whole, and reads nothing: only a Run the list names is read.
        for runs in (None, listed_runs(run(self.RUN), complete=False), {"complete": True}, {"complete": True, "runs": [], "github_ids": None}):
            self.assertEqual(read(runs), dict(none, whole=False), runs)
        # Though each could be answered.
        self.assertEqual(read(listed_runs(run(self.RUN), complete=False), *applied_stored("o/r", 39100000000, done)), dict(none, whole=False))
        self.assertEqual(read(listed_runs(run(self.RUN), ids={self.RUN: [39100000000, 2]}), *applied_stored("o/r", 39100000000, done)), dict(none, whole=False))
        # Only the approving act's record vouches for an approval: any other Run's says nothing of one, and keeps the rest.
        vouching = dict(done, effects=[{"id": "e1", "type": "approve", "state": "applied", "key": "PRR_1", "reason": None},
                                       {"id": "e2", "type": "comment", "state": "applied", "key": "C", "reason": None}])
        got = read(one, *applied_stored("o/r", 39100000000, vouching))["applied"][0]["effects"]
        self.assertEqual([e["type"] for e in got], ["comment"])
        approving = listed_runs(run(self.RUN, intent="issue-approval"))
        got = read(approving, *applied_stored("o/r", 39100000000, vouching))["applied"][0]["effects"]
        self.assertEqual([e["type"] for e in got], ["approve", "comment"])
        # Nor does any Run but a queue act's own vouch for that act: each of the three by its own Intent alone, on its
        # Run's item, which is told beside it (issue 381).
        acts = {"enqueue": "enqueue-merge", "dequeue": "dequeue-merge", "resolve_thread": "resolve-thread"}
        queued = dict(done, effects=[{"id": "e%d" % (n + 1), "type": kind, "state": "applied", "key": "K", "reason": None}
                                     for n, kind in enumerate(list(acts) + ["approve", "comment"])])
        # A queue Run vouches for no approval, and the approving act for no queue act.
        for intent, kept in [("review-change", []), ("issue-approval", ["approve"])] + [(intent, [kind]) for kind, intent in acts.items()]:
            got = read(listed_runs(run(self.RUN, intent=intent, item=dict(lens_run(self.RUN)["item"], number=27))),
                       *applied_stored("o/r", 39100000000, queued))
            self.assertEqual([e["type"] for e in got["applied"][0]["effects"]], kept + ["comment"], intent)
            self.assertEqual(got["items"], {self.RUN: {"repo": "o/r", "type": "pull_request", "number": 27}})
        # Each Run of a pass is held to its own Intent and told its own item, whichever is read first.
        pair = [run(self.RUN, intent="enqueue-merge", item=dict(lens_run(self.RUN)["item"], number=27)),
                run("r_01JA7Z", intent="review-change", item=dict(lens_run(self.RUN)["item"], number=28))]
        for first, second in (pair, pair[::-1]):
            got = read(listed_runs(first, second), *applied_stored("o/r", 39100000000, dict(queued, run=first["run"])),
                       *applied_stored("o/r", 39100000001, dict(queued, run=second["run"])))
            self.assertEqual({a["run"]: [e["type"] for e in a["effects"]] for a in got["applied"]},
                             {self.RUN: ["enqueue", "comment"], "r_01JA7Z": ["comment"]})
            self.assertEqual({r: i["number"] for r, i in got["items"].items()}, {self.RUN: 27, "r_01JA7Z": 28})
        # The port's list of the queue App's acts is the one the pass dispatches them by.
        from controller import writes
        self.assertEqual(applied.QUEUE, writes.QUEUE_INTENTS)
        # A pass reads no more than `most`: the rest is short until a later one.
        two = listed_runs(run(self.RUN), run("r_01JA7Z"))
        got = read(two, *applied_stored("o/r", 39100000000, done), *applied_stored("o/r", 39100000001, lens_applied("r_01JA7Z")), most=1)
        self.assertEqual((got["read"], got["whole"]), ([self.RUN], False))
        got = read(two, *applied_stored("o/r", 39100000000, done), known=["r_01JA7Z"], most=1)
        self.assertEqual((got["read"], got["whole"]), ([self.RUN], True))


LATER = "2026-10-18T01:30:00Z"    # after the runs `a_pass` makes were created


def p94_listed(at: int, *added) -> dict:
    """A list trial P-94 recorded, its runs made the poller's on the home repo with their ids, times, states and order,
    and its count; `added` runs, the first before its rows and the rest after, are each counted."""
    recorded = body("P-94", at)
    rows = [a_pass(r["id"], **{k: r[k] for k in ("status", "conclusion", "run_attempt", "created_at", "run_started_at")})
            for r in recorded["workflow_runs"]]
    return passes_listed([*added[:1], *rows, *added[1:]], recorded["total_count"] + len(added))


class PassRecords(unittest.TestCase):
    OWN = 1

    def read(self, *found, running=True):
        """The records read from `found`; with `running`, its list, naming no run of this pass, is given it first, counted."""
        found = [copy.deepcopy(e) for f in found for e in (f if isinstance(f, list) else [f])]
        if running:
            listed = found[0]["response"]["body"]
            rows = listed["workflow_runs"]
            assert all(not isinstance(r, dict) or type(r.get("id")) is not int or r["id"] != self.OWN for r in rows)
            listed["total_count"] += 1
            rows.insert(0, a_pass(self.OWN, status="in_progress", conclusion=None))
        return passes.records(github.Replay(found), HOME, "main", POLLER, self.OWN)

    def test_the_last_two_pass_records_are_read(self):
        last, before = a_record("2026-10-18T12:57:00Z"), a_record("2026-10-18T12:54:00Z")
        rows = [a_pass(self.OWN), a_pass(30, conclusion="cancelled"), a_pass(20, conclusion="failure"), a_pass(10),
                a_pass(5)]
        got = self.read(passes_listed(rows), pass_stored(30, None), pass_stored(20, pass_zip(last)),
                        pass_stored(10, pass_zip(before)), running=False)
        self.assertEqual(got, [before, last])
        # Runs that are not passes of the poller, from the default branch, of this repo, completed, are passed over.
        others = [a_pass(40, path=".github/workflows/run.yml"), a_pass(41, head_branch="other"),
                  a_pass(42, status="queued", created_at=LATER), a_pass(43, event="push"),
                  a_pass(44, repository={"full_name": "a/fork"}), a_pass(45, head_repository={"full_name": "a/fork"}),
                  a_pass(46, repository=HOME), a_pass(47, head_repository=None)]
        got = self.read(passes_listed(others + [a_pass(10)]), pass_stored(10, pass_zip(before)))
        self.assertEqual(got, [before])
        # No pass before this one is none, and a record past its retention ends the reading.
        self.assertEqual(self.read(passes_listed([a_pass(self.OWN)]), running=False), [])
        self.assertEqual(self.read(passes_listed([a_pass(20), a_pass(10)]), pass_stored(20, pass_zip(last), expired=True)),
                         [])

    def test_a_pass_that_succeeded_and_lists_no_record_is_unread(self):  # issue 1368
        # A pass that succeeded uploaded its record before it wrote, so one it does not list, failed to upload or not
        # shown yet, is unread, never passed over for an older one; past its retention it ends the reading. One that ran
        # no step or was cancelled, and lists none, is passed over.
        last, before = a_record("2026-10-18T12:57:00Z"), a_record("2026-10-18T12:54:00Z")
        for first in (0, 1):
            rows = [a_pass(30), a_pass(20), a_pass(10)]
            stored_ = [pass_stored(30, pass_zip(last)), pass_stored(20, None), pass_stored(10, pass_zip(before))]
            self.assertIsNone(self.read(passes_listed(rows[first:]), *stored_[first:]), first)
        self.assertEqual(self.read(passes_listed([a_pass(20), a_pass(10)]), pass_stored(20, pass_zip(last), expired=True)), [])
        # The last pass listed, as much as one with older ones behind it (Astra).
        self.assertIsNone(self.read(passes_listed([a_pass(20)]), pass_stored(20, None)))
        # One that names no conclusion, or one that is not passed over, is unread too (Muse, Astra, Carbon).
        for said in (None, 1, ["failure"], {"cancelled": 1}, "", "neutral", "success", "Cancelled", "a_new_one"):
            got = self.read(passes_listed([a_pass(30), a_pass(20, conclusion=said), a_pass(10)]),
                            pass_stored(30, pass_zip(last)), pass_stored(20, None), pass_stored(10, pass_zip(before)))
            self.assertIsNone(got, said)
        for conclusion in ("cancelled", "skipped", "startup_failure", "stale", "action_required"):
            got = self.read(passes_listed([a_pass(30), a_pass(20, conclusion=conclusion), a_pass(10)]),
                            pass_stored(30, pass_zip(last)), pass_stored(20, None), pass_stored(10, pass_zip(before)))
            self.assertEqual(got, [before, last], conclusion)
            # A re-run's attempt, or one whose attempt cannot be read, may hide a first that recorded: it is unread.
            for attempt in (2, 0, -1, None, True, "1"):
                got = self.read(passes_listed([a_pass(30), a_pass(20, conclusion=conclusion, run_attempt=attempt), a_pass(10)]),
                                pass_stored(30, pass_zip(last)), pass_stored(20, None), pass_stored(10, pass_zip(before)))
                self.assertIsNone(got, (conclusion, attempt))

    def test_trial_p83_shows_a_rerun_lists_none_of_its_first_attempts_record(self):  # issue 1445
        # Asked as the records port asks, the run listed attempt 1's record after it failed, none while attempt 2 ran
        # before its upload, and then attempt 2's alone: attempt 1's record is lost to attempt 2 (record 1446).
        found = exchanges("P-83")
        repo = json.loads((ROOT / "trials" / "P-83.json").read_text())["repo"]
        run = 48084133237
        self.assertEqual([e["response"]["status"] for e in found], [200, 200, 201] + [200] * 12)
        lists = [i for i, e in enumerate(found) if "/artifacts?" in e["request"]["call"]]
        self.assertEqual(lists, [0, 3, 8, 11])
        for at in lists:
            self.assertEqual(found[at]["request"]["call"].split()[1],
                             "/repos/%s/actions/runs/%d/artifacts?name=%s&per_page=100" % (repo, run, passes.NAME))
            self.assertEqual(found[at]["request"]["headers"]["cache-control"], "no-cache")
        listed = [body("P-83", at)["artifacts"] for at in lists]
        self.assertEqual([[a["id"] for a in rows] for rows in listed], [[16179250612], [], [16178012813], [16178012813]])
        self.assertEqual([body("P-83", at)["total_count"] for at in lists], [1, 0, 1, 1])
        # As `passes.records` asks, which reads the list as GitHub may cache it: the trial asked it uncached.
        self.assertEqual(artifacts.read(github.Replay([found[3]]), repo, run, name=passes.NAME, member=passes.MEMBER,
                                        zipped_most=passes.PASSED, held_most=passes.HELD), (None, True))
        during, first = body("P-83", 4), body("P-83", 5)
        self.assertEqual((during["run_attempt"], during["status"]), (2, "in_progress"))
        self.assertEqual((first["run_attempt"], first["status"], first["conclusion"]), (1, "completed", "failure"))
        # The one job of attempt 2 had started before the empty list was asked, and had not uploaded after it.
        jobs = body("P-83", 7)
        self.assertEqual((jobs["total_count"], len(jobs["jobs"])), (1, 1))
        job = jobs["jobs"][0]
        self.assertEqual((job["run_id"], job["run_attempt"], job["status"]), (run, 2, "in_progress"))
        asked = [re.search(r"\(gh api, at (\S+)\)", e["request"]["call"]).group(1) for e in found]
        self.assertLess(job["started_at"], asked[3])
        self.assertLess(asked[3], asked[7])
        self.assertEqual({s["name"]: s["status"] for s in job["steps"]}["Upload the pass record"], "pending")
        # The workflow at the run's head: the pinned upload of `pass`, `overwrite` left at its default.
        workflow = body("P-83", 14)
        self.assertEqual(found[14]["request"]["call"].split()[1].split("?ref=")[1], during["head_sha"])
        self.assertIn("actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9", workflow)
        self.assertIn("name: pass\n", workflow)
        self.assertNotIn("overwrite", workflow)
        # Listed, it would have been told apart by time; no artifact names its attempt.
        self.assertLess(listed[0][0]["created_at"], during["run_started_at"])
        self.assertTrue(all("run_attempt" not in a["workflow_run"] for rows in listed for a in rows))

    def test_a_reruns_attempt_reads_the_passes_before_it_never_its_first_attempts_record(self):  # issue 1368, part 2
        # P-83: attempt 1's record is unlisted during attempt 2. The own row is a stale list (P-94 saw a running
        # re-run left out), kept completed and started last, so it sorts first and only the own-id filter skips it.
        last, before = a_record("2026-10-18T12:57:00Z"), a_record("2026-10-18T12:54:00Z")
        own = a_pass(self.OWN, run_attempt=1, conclusion="failure", run_started_at=LATER)
        for rows in ([own, a_pass(20), a_pass(10)], [a_pass(20), own, a_pass(10)]):   # P-94: a newer pass lists first
            found = [passes_listed(rows), pass_stored(20, pass_zip(last)), pass_stored(10, pass_zip(before))]
            sent = Recording(github.Replay([e for f in found for e in (f if isinstance(f, list) else [f])]))
            self.assertEqual(passes.records(sent, HOME, "main", POLLER, self.OWN), [before, last], [r["id"] for r in rows])
            self.assertFalse([r["path"] for r in sent.sent if "/actions/runs/%d/" % self.OWN in r["path"]])

    def test_a_pass_that_failed_or_timed_out_and_lists_no_record_is_unread(self):  # issue 1368
        # A pass that failed or timed out ran steps, and may have told a yes before it stopped: one that lists no record is
        # unread, never passed over (the Solution Architect, 2026-12-02). Only two later passes that record leave it
        # behind, since the read stops at two records, so it holds the records unread for those two passes alone.
        last, before, older = (a_record("2026-10-18T12:%d:00Z" % m) for m in (57, 54, 51))
        for conclusion in ("failure", "timed_out"):
            got = self.read(passes_listed([a_pass(30), a_pass(20, conclusion=conclusion), a_pass(10)]),
                            pass_stored(30, pass_zip(last)), pass_stored(20, None), pass_stored(10, pass_zip(before)))
            self.assertIsNone(got, conclusion)
            self.assertIsNone(self.read(passes_listed([a_pass(20, conclusion=conclusion), a_pass(10)]),
                                        pass_stored(20, None), pass_stored(10, pass_zip(before))), conclusion)
            got = self.read(passes_listed([a_pass(40), a_pass(30), a_pass(20, conclusion=conclusion), a_pass(10)]),
                            pass_stored(40, pass_zip(last)), pass_stored(30, pass_zip(before)))
            self.assertEqual(got, [before, last], conclusion)
            # One that lists its record is read as any other (Astra).
            got = self.read(passes_listed([a_pass(30), a_pass(20, conclusion=conclusion), a_pass(10)]),
                            pass_stored(30, pass_zip(last)), pass_stored(20, pass_zip(before)))
            self.assertEqual(got, [before, last], conclusion)
        # Cancelled, the other side, is passed over still.
        got = self.read(passes_listed([a_pass(30), a_pass(20, conclusion="cancelled"), a_pass(10)]),
                        pass_stored(30, pass_zip(last)), pass_stored(20, None), pass_stored(10, pass_zip(older)))
        self.assertEqual(got, [older, last])

    def test_the_last_two_records_are_found_behind_twenty_cancelled_passes(self):  # issue 1491
        last, before = a_record("2026-10-18T12:57:00Z"), a_record("2026-10-18T12:54:00Z")

        def hundred(rows, total=None):      # the page asked of a hundred runs, written out, not read from PAGE
            listed = passes_listed(rows, total)
            listed["request"]["call"] = listed["request"]["call"].replace("per_page=%d" % passes.PAGE, "per_page=100")
            return listed
        cancelled = [a_pass(200 - i, conclusion="cancelled") for i in range(20)]
        got = self.read(hundred(cancelled + [a_pass(20), a_pass(10)]),
                        *[pass_stored(r["id"], None) for r in cancelled], pass_stored(20, pass_zip(last)),
                        pass_stored(10, pass_zip(before)))
        self.assertEqual(got, [before, last])
        # The hundredth run counts: this pass's own run, 97 cancelled passes, then the two records, while GitHub counts
        # more. A full page under a larger count is not torn.
        own = a_pass(self.OWN, status="in_progress")
        cancelled = [a_pass(500 - i, conclusion="cancelled") for i in range(97)]
        got = self.read(hundred([own] + cancelled + [a_pass(20), a_pass(10)], total=150),
                        *[pass_stored(r["id"], None) for r in cancelled], pass_stored(20, pass_zip(last)),
                        pass_stored(10, pass_zip(before)), running=False)
        self.assertEqual(got, [before, last])
        # A page that holds fewer than two records while GitHub counts more is unread, never a guess.
        self.assertIsNone(self.read(hundred([own] + cancelled + [a_pass(30, conclusion="cancelled"), a_pass(20)], total=150),
                                    *[pass_stored(r["id"], None) for r in cancelled], pass_stored(30, None),
                                    pass_stored(20, pass_zip(last)), running=False))
        # A timed-out pass that lists no record is still unread in front of them (record 1453): this page fixes the
        # cancelled passes alone.
        self.assertIsNone(self.read(hundred([a_pass(30, conclusion="timed_out")] + cancelled[:3] + [a_pass(20), a_pass(10)]),
                                    pass_stored(30, None)))

    def test_the_records_behind_a_pass_that_lists_none_are_read_for_the_cache(self):  # issue 1491, part 2
        # Behind a pass that failed, timed out or was re-run and lists no record, `records` is None. `behind` passes over
        # any pass that lists none, whatever its conclusion or attempt, and keeps the newest two, oldest first.
        last, before, older = (a_record("2026-10-18T12:%d:00Z" % m) for m in (57, 54, 51))

        def behind(*found):
            return passes.behind(github.Replay([e for f in found for e in (f if isinstance(f, list) else [f])]),
                                 HOME, "main", POLLER, self.OWN)
        rows = [a_pass(self.OWN), a_pass(40, conclusion="timed_out"), a_pass(35, conclusion="failure", run_attempt=2),
                a_pass(30), a_pass(25, conclusion="cancelled"), a_pass(20), a_pass(10), a_pass(5)]
        held = [pass_stored(40, None), pass_stored(35, None), pass_stored(30, None), pass_stored(25, None),
                pass_stored(20, pass_zip(last)), pass_stored(10, pass_zip(before)), pass_stored(5, pass_zip(older))]
        self.assertIsNone(self.read(passes_listed(rows), *held, running=False))
        self.assertEqual(behind(passes_listed(rows), *held), [before, last])
        # A run that is not a pass of this poller, from this repo and branch, is passed over unread, whatever it holds
        # (Astra): its artifact is never asked.
        for other in (dict(head_repository={"full_name": "a/fork"}), dict(head_branch="other"), dict(event="push"),
                      dict(path=".github/workflows/run.yml"), dict(status="in_progress")):
            self.assertEqual(behind(passes_listed([a_pass(50, **other), a_pass(20), a_pass(10)]), pass_stored(20, pass_zip(last)),
                                    pass_stored(10, pass_zip(before))), [before, last], other)
        # No more than the page asked for is read, whatever GitHub sends (Astra).
        cancelled = [a_pass(500 - i, conclusion="cancelled") for i in range(passes.PAGE)]
        self.assertEqual(behind(passes_listed(cancelled + [a_pass(20)]), *[pass_stored(r["id"], None) for r in cancelled],
                                pass_stored(20, pass_zip(last))), [])
        self.assertEqual(behind(passes_listed(cancelled[1:] + [a_pass(20)]), *[pass_stored(r["id"], None) for r in cancelled[1:]],
                                pass_stored(20, pass_zip(last))), [last])
        # What cannot be read ends the reading and keeps what was found before it: an artifact listed wrong, a file that
        # is no JSON, a row with no id, a record past its retention, an answer missing. Never None.
        rows = [a_pass(40, conclusion="timed_out"), a_pass(20), a_pass(10), a_pass(5)]
        ahead = [pass_stored(40, None), pass_stored(20, pass_zip(last))]
        zipped = pass_zip(before)
        for wrong in (pass_stored(10, zipped, size_in_bytes=len(zipped) + 1), pass_stored(10, pass_zip(b"not json")),
                      pass_stored(10, pass_zip(b"[" * 100000)), pass_stored(10, zipped, expired=True)[:1], []):
            self.assertEqual(behind(passes_listed(rows), *ahead, wrong, pass_stored(5, pass_zip(older))), [last])
        for row in (dict(a_pass(10), id=True), "a row", None):     # a row that is no run, as much as one with no id (Carbon)
            self.assertEqual(behind(passes_listed(rows[:2] + [row] + rows[3:]), *ahead, pass_stored(5, pass_zip(older))),
                             [last], row)
        # A page GitHub counts past, or one with fewer than two records, keeps what it holds; an answer that is no page
        # keeps nothing.
        self.assertEqual(behind(passes_listed(rows[:2], total=500), *ahead), [last])
        unanswered = passes_listed([])
        unanswered["response"]["status"] = 502
        for answer in ([], [unanswered], [dict(passes_listed([]), response=dict(unanswered["response"], status=200, body=[]))]):
            self.assertEqual(behind(*answer), [])
        # An answer that is no 200 is no page, whatever its body lists (Muse).
        failed = passes_listed([a_pass(20)])
        failed["response"]["status"] = 502
        self.assertEqual(behind(failed, pass_stored(20, pass_zip(last))), [])

    def test_unreadable_pass_records_are_none(self):
        last = pass_zip(a_record("2026-10-18T12:57:00Z"))
        self.assertIsNone(self.read(passes_listed([a_pass(20)]), pass_stored(20, last, size_in_bytes=len(last) + 1)))
        self.assertIsNone(self.read(passes_listed([a_pass(20)]), pass_stored(20, outcome_zip({}, "other.json"))))
        self.assertIsNone(self.read(passes_listed([a_pass(20)]), pass_stored(20, pass_zip(b"not json"))))
        self.assertIsNone(self.read(passes_listed([a_pass(20)], total=0), pass_stored(20, last)))
        other = dict(a_pass(20, path=".github/workflows/run.yml"), id="20")
        self.assertIsNone(self.read(passes_listed([other, a_pass(10)]), pass_stored(10, last)))
        # A page short of the count GitHub gives is not every pass.
        self.assertIsNone(self.read(passes_listed([a_pass(20)], total=passes.PAGE + 1), pass_stored(20, last)))
        unanswered = passes_listed([])
        unanswered["response"]["status"] = 502
        self.assertIsNone(self.read(unanswered))
        self.assertIsNone(passes.records(github.Replay([]), HOME, "main", POLLER, self.OWN))

    def test_a_pass_record_alone_is_downloaded_under_a_wider_bound(self):
        sent = Recording(github.Replay([passes_listed([a_pass(self.OWN, status="in_progress"), a_pass(20)])]
                                       + pass_stored(20, pass_zip(a_record("2026-10-18T12:57:00Z")))))
        passes.records(sent, HOME, "main", POLLER, self.OWN)
        self.assertEqual([r.get("bound") for r in sent.sent if r.get("follow")], [github.PASSED])
        self.assertEqual(github.download("/repos/o/r/actions/artifacts/9/zip")["bound"], github.STORED)
        for bound in (github.STORED + 1, github.PASSED + 1, True, "1048576"):
            with self.assertRaises(github.Unanswered, msg=bound):
                github.download("/repos/o/r/actions/artifacts/9/zip", bound)
        with self.assertRaises(github.Unanswered):
            github.request("GET", "/repos/o/r/actions/runs/1", bound=github.PASSED)
        # Over 64 KiB zipped, a record is read under the pass's bound and refused under any other.
        big = {"status": 200, "headers": {}, "body": "z" * (github.STORED + 1)}
        listed = pass_stored(20, b"z" * (github.STORED + 1))
        listed[-1]["response"] = big
        self.assertEqual(github.Replay(listed[1:]).send(
            github.download("/repos/%s/actions/artifacts/9/zip" % HOME, github.PASSED))["status"], 200)
        with self.assertRaises(github.Unanswered):
            github.Replay(listed[1:]).send(github.download("/repos/%s/actions/artifacts/9/zip" % HOME))
        # The zip's file is read out to 8 MiB and no further, whatever the zip says.
        self.assertIsNone(artifacts._member(pass_zip(b"x" * (passes.HELD + 1)), passes.MEMBER, passes.HELD))
        self.assertEqual(len(artifacts._member(pass_zip(b"x" * passes.HELD), passes.MEMBER, passes.HELD)), passes.HELD)

    @pending
    def test_a_pass_record_a_trial_downloaded_is_read_as_the_port_reads_it(self):
        # No trial has recorded a pass's artifact yet: the first pass that uploads one, read back by the next, records it.
        # A list of the name with no download after it, as P-83's, records no artifact's bytes.
        calls = {name.stem: [str((e.get("request") or {}).get("call")) for e in json.loads(name.read_text()).get("exchanges", [])]
                 for name in sorted((ROOT / "trials").glob("P-*.json"))}
        found = [(stem, at) for stem, said in calls.items() for at, call in enumerate(said)
                 if "artifacts?name=pass" in call and any("/zip" in later.split(" (")[0] for later in said[at + 1:])]
        self.assertTrue(found)

    def test_a_pass_is_started_by_its_own_run(self):
        recorded = copy.deepcopy(exchanges("P-9")[10])
        repo, ident = recorded["response"]["body"]["repository"]["full_name"], recorded["response"]["body"]["id"]
        got = passes.started(github.Replay([recorded]), repo, str(ident))
        self.assertEqual(got, {"event": "workflow_dispatch", "actor": {"id": MAINTAINER, "type": "User"}, "attempt": 1})
        for change in ({"id": ident + 1}, {"repository": {"full_name": "a/fork"}}, {"repository": repo}, {"run_attempt": 0},
                       {"run_attempt": True}, {"event": None}):
            varied = copy.deepcopy(recorded)
            varied["response"]["body"].update(change)
            self.assertIsNone(passes.started(github.Replay([varied]), repo, str(ident)), change)
        varied = copy.deepcopy(recorded)
        varied["response"]["body"]["actor"] = {"id": "1", "type": "User"}
        self.assertEqual(passes.started(github.Replay([varied]), repo, str(ident))["actor"], None)
        for bad in ("", "0", "1/../2", "1?x=2", 1, None):
            sent = Recording(github.Replay([]))
            self.assertIsNone(passes.started(sent, repo, bad), bad)
            self.assertEqual(sent.sent, [], bad)
        self.assertIsNone(passes.started(github.Replay([]), repo, str(ident)))

    def test_trial_p94_shows_the_runs_list_keeps_a_rerun_at_its_first_place(self):  # issue 1751
        # Asked with status=completed, as the port once asked, the list left run A out from its re-run until it
        # completed, then gave it behind B, created after it: a re-run's created_at stays; run_started_at and updated_at move.
        found = exchanges("P-94")
        repo = json.loads((ROOT / "trials" / "P-94.json").read_text())["repo"]
        a, b, workflow, branch = 48104228387, 48104317793, "p94-rerun-order.yml", "trial/p-94"
        self.assertEqual([e["response"]["status"] for e in found], [200] * 3 + [201] + [200] * 13)
        self.assertEqual(found[3]["request"]["call"].split()[:2],
                         ["POST", "/repos/%s/actions/runs/%d/rerun" % (repo, a)])
        lists = [0, 4, 6, 10, 13, 14]
        self.assertEqual([i for i, e in enumerate(found) if "status=completed" in e["request"]["call"].split()[1]], lists)
        for at in lists[:-1] + [7]:
            self.assertEqual(found[at]["request"]["headers"].get("cache-control"), "no-cache", at)
        self.assertNotIn("cache-control", found[14]["request"]["headers"])
        asked = [re.search(r"\(gh api, at (\S+)\)", e["request"]["call"]).group(1) for e in found]
        rows = {at: body("P-94", at)["workflow_runs"] for at in lists + [7]}
        self.assertEqual([[r["id"] for r in rows[at]] for at in lists], [[b, a], [b], [b], [b], [b, a], [b, a]])
        self.assertEqual([body("P-94", at)["total_count"] for at in lists], [2, 2, 1, 1, 2, 2])
        self.assertEqual([(r["run_attempt"], r["status"], r["conclusion"]) for r in rows[0]], [(1, "completed", "success")] * 2)
        self.assertEqual(rows[0][0], body("P-94", 2))
        self.assertEqual([(r["id"], r["run_attempt"], r["status"]) for r in rows[7]],
                         [(b, 1, "completed"), (a, 2, "in_progress")])
        self.assertNotIn("status=", found[7]["request"]["call"].split()[1])
        first, queued, running, after, attempt_1 = (body("P-94", at) for at in (1, 5, 8, 11, 12))
        self.assertEqual([(r["run_attempt"], r["status"]) for r in (first, queued, running, after, attempt_1)],
                         [(1, "completed"), (1, "queued"), (2, "in_progress"), (2, "completed"), (1, "completed")])
        job = body("P-94", 9)
        self.assertEqual([(j["run_id"], j["run_attempt"], j["status"]) for j in job["jobs"]], [(a, 2, "in_progress")])
        # The list that left A out after it completed was asked after A's last update, and gave a count true to its rows.
        self.assertLess(after["updated_at"], asked[10])
        self.assertEqual(asked[10], asked[11])
        last = rows[13][1]
        self.assertEqual(rows[13], rows[14])
        self.assertEqual(last, after)
        self.assertEqual((last["run_attempt"], last["status"], last["conclusion"]), (2, "completed", "success"))
        self.assertEqual({r["created_at"] for r in (first, queued, running, after, attempt_1, last)}, {first["created_at"]})
        self.assertLess(first["run_started_at"], queued["run_started_at"])
        self.assertEqual(queued["run_started_at"], last["run_started_at"])
        self.assertLess(first["updated_at"], last["updated_at"])
        self.assertEqual((attempt_1["run_started_at"], attempt_1["updated_at"]), (first["run_started_at"], first["updated_at"]))
        # B is newer than A by created_at, id and run number, which a re-run leaves; by run_started_at or updated_at,
        # which it moves, A's re-run would come first.
        later = rows[13][0]
        self.assertGreater((later["created_at"], later["id"], later["run_number"]),
                           (last["created_at"], last["id"], last["run_number"]))
        self.assertGreater(last["run_started_at"], later["run_started_at"])
        self.assertGreater(last["updated_at"], later["updated_at"])
        # The trial workflow at B's head, which differs from A's by one file outside it: a wait on a re-run alone.
        said = body("P-94", 15)
        self.assertTrue(found[15]["request"]["call"].split()[1].startswith(
            "/repos/%s/contents/%s?ref=%s" % (repo, last["path"], later["head_sha"])))
        self.assertIn("permissions: {}\n", said)
        self.assertIn("if: github.run_attempt != '1'\n        run: sleep 150\n", said)
        compared = body("P-94", 16)
        self.assertTrue(found[16]["request"]["call"].split()[1].endswith(
            "/compare/%s...%s" % (last["head_sha"], later["head_sha"])))
        self.assertEqual([f["filename"] for f in compared["files"]], ["p94/b.txt"])
        self.assertEqual((compared["ahead_by"], compared["behind_by"]), (1, 0))

    def test_trial_p95_shows_the_unfiltered_list_keeps_a_rerun_as_it_completes(self):  # issue 1773
        # The list records reads gave run A with its re-run's attempt at once when attempt 2 completed and at each read
        # through the minute after, where the completed list left it out; A's artifacts list gave none once it re-ran.
        found = exchanges("P-95")
        repo = json.loads((ROOT / "trials" / "P-95.json").read_text())["repo"]
        a, b = 48332819556, 48332870227
        runs = "/repos/%s/actions/workflows/p95-rerun-completion.yml/runs?branch=trial/p-95&per_page=100" % repo
        run = "/repos/%s/actions/runs/%d" % (repo, a)
        art = run + "/artifacts?name=pass&per_page=100"
        first, last = body("P-95", 2), body("P-95", 19)["workflow_runs"][0]
        said = [("GET", runs), ("GET", art), ("GET", run), ("POST", run + "/rerun"), ("GET", run), ("GET", runs),
                ("GET", art), ("GET", run), ("GET", runs), ("GET", runs + "&status=completed"), ("GET", art)]
        said += [("GET", runs)] * 9 + [("GET", runs + "&status=completed"), ("GET", art), ("GET", run + "/attempts/1"),
                                       ("GET", run + "/attempts/2"),
                                       ("GET", "/repos/%s/contents/.github/workflows/p95-rerun-completion.yml?ref=%s"
                                        % (repo, last["head_sha"])),
                                       ("GET", "/repos/%s/compare/%s...%s" % (repo, first["head_sha"], last["head_sha"]))]
        self.assertEqual([tuple(e["request"]["call"].split()[:2]) for e in found], said)
        self.assertEqual([e["response"]["status"] for e in found], [200] * 3 + [201] + [200] * 22)
        unfiltered, completed, artifacts = [0, 5, 8] + list(range(11, 20)), [9, 20], [1, 6, 10, 21]
        for at in unfiltered + completed + artifacts:
            self.assertEqual(found[at]["request"]["headers"].get("cache-control"), "no-cache", at)
        asked = [datetime.datetime.strptime(re.search(r"\(gh api, at (\S+)\)", e["request"]["call"]).group(1),
                                            "%Y-%m-%dT%H:%M:%SZ") for e in found]
        rows = {at: body("P-95", at)["workflow_runs"] for at in unfiltered + completed}
        # (1): every unfiltered list counts the rows it gives, B then A.
        self.assertEqual({(body("P-95", at)["total_count"], len(rows[at])) for at in unfiltered}, {(2, 2)})
        self.assertEqual([[r["id"] for r in rows[at]] for at in unfiltered], [[b, a]] * 12)
        self.assertEqual([(r["run_attempt"], r["status"], r["conclusion"]) for r in rows[0]],
                         [(1, "completed", "success")] * 2)
        self.assertEqual(rows[0][1], first)
        self.assertEqual({r["id"]: r for at in unfiltered + completed for r in rows[at]}[b], rows[0][0])
        running = body("P-95", 4)
        self.assertEqual((running["run_attempt"], running["status"]), (2, "in_progress"))
        self.assertEqual((rows[5][1]["run_attempt"], rows[5][1]["status"]), (2, "in_progress"))
        # (2): from the first read of A that gives attempt 2 completed, at each read through 60 seconds after.
        done = body("P-95", 7)
        self.assertEqual((done["run_attempt"], done["status"], done["conclusion"]), (2, "completed", "failure"))
        self.assertEqual((asked[7] - datetime.datetime.strptime(done["updated_at"], "%Y-%m-%dT%H:%M:%SZ")).seconds, 3)
        self.assertEqual([(asked[at] - asked[7]).seconds for at in [8] + list(range(11, 20))],
                         [0, 1, 3, 5, 10, 15, 20, 30, 45, 60])
        for at in [8] + list(range(11, 20)):
            self.assertEqual(rows[at][1], done, at)
        self.assertEqual(last, rows[0][0])
        # The completed list left A out at once and a minute after.
        self.assertEqual([(asked[at] - asked[7]).seconds for at in completed + artifacts[2:]], [0, 60, 1, 61])
        self.assertEqual([([r["id"] for r in rows[at]], body("P-95", at)["total_count"]) for at in completed],
                         [([b], 1)] * 2)
        # A's artifacts list: attempt 1's before the re-run, none while attempt 2 ran, nor after it failed.
        before = body("P-95", 1)["artifacts"]
        self.assertEqual([(x["id"], x["name"], x["expired"], x["workflow_run"]["id"]) for x in before],
                         [(16298612880, "pass", False, a)])
        self.assertLess(before[0]["created_at"], running["run_started_at"])
        self.assertEqual([body("P-95", at) for at in artifacts[1:]], [{"total_count": 0, "artifacts": []}] * 3)
        one, two = body("P-95", 22), body("P-95", 23)
        self.assertEqual(one, first)
        self.assertEqual((two["run_attempt"], two["conclusion"], two["run_started_at"]),
                         (2, "failure", running["run_started_at"]))
        # The trial workflow at B's head: a re-run fails before the upload, which differs from A's by one file outside it.
        workflow = body("P-95", 24)
        self.assertIn("permissions: {}\n", workflow)
        fail = workflow.index("if: github.run_attempt != '1'\n        run: |\n          sleep 60\n          exit 1\n")
        upload = workflow.index("uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2\n"
                                "        with:\n          name: pass\n")
        self.assertLess(fail, upload)
        self.assertEqual(workflow.count("uses: "), 1)
        compared = body("P-95", 25)
        self.assertEqual([f["filename"] for f in compared["files"]], ["p95/b.txt"])
        self.assertEqual((compared["ahead_by"], compared["behind_by"]), (1, 0))

    # Trial P-94's lists 0, 4 and 13 were asked with status=completed: the tests on them are rules on P-94's rows, read
    # as the unfiltered list would give them, not replays. List 7 alone was asked as the port now asks.
    A, B, C, D = 48104228387, 48104317793, 48104100000, 48104500000

    def own(self, **change):
        return a_pass(48104400000, status="in_progress", conclusion=None, created_at="2026-12-08T16:25:00Z",
                      run_started_at="2026-12-08T16:25:00Z", **change)

    def p94(self, *found, own=48104400000):
        return passes.records(github.Replay([e for f in found for e in (f if isinstance(f, list) else [f])]),
                              HOME, "main", POLLER, own)

    def test_on_p94s_rows_before_the_rerun_both_records_are_read_oldest_first(self):  # issue 1764
        first, second = a_record("2026-12-08T16:18:20Z"), a_record("2026-12-08T16:18:45Z")
        got = self.p94(p94_listed(0, self.own()), pass_stored(self.B, pass_zip(second)), pass_stored(self.A, pass_zip(first)))
        self.assertEqual(got, [first, second])

    def test_on_p94s_rows_a_count_ahead_of_its_rows_is_refused_whatever_was_found(self):  # issue 1764
        # One second after the re-run: a count of 2 over B alone. A third pass found beside B changes nothing.
        older, second = a_record("2026-12-08T16:10:00Z"), a_record("2026-12-08T16:18:45Z")
        third = a_pass(self.C, created_at="2026-12-08T16:10:00Z", run_started_at="2026-12-08T16:10:00Z")
        self.assertIsNone(self.p94(p94_listed(4, self.own()), pass_stored(self.B, pass_zip(second))))
        self.assertIsNone(self.p94(p94_listed(4, self.own(), third), pass_stored(self.B, pass_zip(second)),
                                   pass_stored(self.C, pass_zip(older))))

    def test_trial_p94_a_rerun_still_running_makes_the_records_unread(self):  # issue 1764
        # Attempt 2 running, which only the unfiltered list showed; `behind` reads past it, for the cache alone.
        second = a_record("2026-12-08T16:18:45Z")
        self.assertIsNone(self.p94(p94_listed(7, self.own()), pass_stored(self.B, pass_zip(second))))
        self.assertEqual(passes.behind(github.Replay([p94_listed(7, self.own())] + pass_stored(self.B, pass_zip(second))),
                                       HOME, "main", POLLER, 48104400000), [second])

    def test_on_p94s_rows_a_completed_rerun_is_the_newest_pass(self):  # issue 1764
        # GitHub lists B first, by creation; A's attempt 2 started after B, so its record is the newest.
        rerun, second = a_record("2026-12-08T16:21:40Z"), a_record("2026-12-08T16:18:45Z")
        held = pass_stored(self.A, pass_zip(rerun)) + pass_stored(self.B, pass_zip(second))
        self.assertEqual(self.p94(p94_listed(13, self.own()), held), [second, rerun])
        self.assertEqual(passes.behind(github.Replay([p94_listed(13, self.own())] + held), HOME, "main", POLLER,
                                       48104400000), [second, rerun])

    def test_on_p94s_rows_a_list_without_this_passs_own_run_is_unread(self):  # issue 1764
        rerun, second = a_record("2026-12-08T16:21:40Z"), a_record("2026-12-08T16:18:45Z")
        held = pass_stored(self.A, pass_zip(rerun)) + pass_stored(self.B, pass_zip(second))
        self.assertIsNone(self.p94(p94_listed(13), held))
        # A first attempt queued after this one, itself a first attempt, is passed over; behind a re-run of this pass,
        # or with a time that cannot be read, the records are unread.
        queued = a_pass(self.D, status="queued", conclusion=None, created_at="2026-12-08T16:26:00Z",
                        run_started_at="2026-12-08T16:26:00Z")
        self.assertEqual(self.p94(p94_listed(13, self.own(), queued), held), [second, rerun])
        self.assertEqual(self.p94(p94_listed(13, self.own(), dict(queued, status="in_progress")), held), [second, rerun])
        self.assertIsNone(self.p94(p94_listed(13, self.own(run_attempt=2), queued), held))
        for made in ("2026-12-08T16:25:00Z", "2026-12-08T16:24:00Z"):
            self.assertIsNone(self.p94(p94_listed(13, self.own(), dict(queued, created_at=made)), held), made)
        # A re-run created after this one is no first attempt: it may yet record.
        self.assertIsNone(self.p94(p94_listed(13, self.own(), dict(queued, run_attempt=2)), held))
        for change in ({"run_started_at": None}, {"run_started_at": "2026-12-08 16:26:00"}, {"created_at": 1},
                       {"status": None}, {"run_attempt": 0}):
            self.assertIsNone(self.p94(p94_listed(13, self.own(), dict(queued, **change)), held), change)

    def test_trial_p94_the_records_port_asks_as_list_7_was_asked(self):  # issue 1764
        call = exchanges("P-94")[7]["request"]
        sent = Recording(github.Replay([]))
        passes.records(sent, json.loads((ROOT / "trials" / "P-94.json").read_text())["repo"], "trial/p-94",
                       "p94-rerun-order.yml", self.D)
        self.assertEqual([(r["method"], r["path"]) for r in sent.sent], [tuple(call["call"].split()[:2])])
        self.assertEqual((sent.sent[0]["accept"], {k.lower(): v for k, v in sent.sent[0]["headers"].items()}),
                         (call["headers"]["accept"], {"cache-control": call["headers"]["cache-control"]}))

    def test_on_p94s_rows_a_rerun_listing_an_earlier_attempts_record_is_unread(self):  # issue 1764
        # The artifact is read by run, not attempt: A's attempt 2, failed before its upload, may list attempt 1's record.
        first, rerun, second = (a_record("2026-12-08T16:%s" % t) for t in ("18:20Z", "21:40Z", "18:45Z"))
        failed = p94_listed(13, self.own())
        failed["response"]["body"]["workflow_runs"][2]["conclusion"] = "failure"
        self.assertIsNone(self.p94(failed, pass_stored(self.A, pass_zip(first)), pass_stored(self.B, pass_zip(second))))
        self.assertEqual(self.p94(failed, pass_stored(self.A, pass_zip(rerun)), pass_stored(self.B, pass_zip(second))),
                         [second, rerun])
        # A re-run's record past its retention is unread; a first attempt's ends the reading.
        self.assertIsNone(self.p94(failed, pass_stored(self.A, pass_zip(rerun), expired=True),
                                   pass_stored(self.B, pass_zip(second))))
        self.assertEqual(self.p94(p94_listed(0, self.own()), pass_stored(self.B, pass_zip(second)),
                                  pass_stored(self.A, pass_zip(first), expired=True)), [second])

    def test_on_p94s_rows_a_list_naming_a_run_twice_is_unread(self):  # issue 1764
        twice = p94_listed(13, self.own())
        rows = twice["response"]["body"]["workflow_runs"]
        rows.insert(1, copy.deepcopy(rows[2]))
        twice["response"]["body"]["total_count"] += 1
        self.assertIsNone(self.p94(twice, pass_stored(self.A, pass_zip(a_record("2026-12-08T16:21:40Z"))) * 2,
                                   pass_stored(self.B, pass_zip(a_record("2026-12-08T16:18:45Z")))))

    def test_on_p94s_rows_passes_started_together_are_ordered_by_id(self):  # issue 1764
        newer, older = a_record("2026-12-08T16:21:40Z"), a_record("2026-12-08T16:18:45Z")
        tied = p94_listed(13, self.own())
        rows = tied["response"]["body"]["workflow_runs"]
        rows[1:] = [dict(rows[2], run_attempt=1, run_started_at=rows[1]["run_started_at"]), rows[1]]
        self.assertEqual(self.p94(tied, pass_stored(self.B, pass_zip(newer)), pass_stored(self.A, pass_zip(older))),
                         [older, newer])

    def test_on_p94s_rows_runs_past_the_page_asked_for_are_unread(self):  # issue 1764
        at, late = "2026-12-08T16:00:00Z", 48104600000
        filler = [a_pass(late - 9 - i, conclusion="cancelled", created_at=at, run_started_at=at) for i in range(97)]
        rerun, second = a_record("2026-12-08T16:21:40Z"), a_record("2026-12-08T16:18:45Z")
        held = pass_stored(self.A, pass_zip(rerun)) + pass_stored(self.B, pass_zip(second))
        self.assertEqual(self.p94(p94_listed(13, self.own(), *filler), held), [second, rerun])
        last = a_pass(late, created_at="2026-12-08T16:30:00Z", run_started_at="2026-12-08T16:30:00Z")
        self.assertIsNone(self.p94(p94_listed(13, self.own(), *filler, last),
                                   pass_stored(late, pass_zip(a_record("2026-12-08T16:31:00Z"))), held))

def open_page(numbers: list, total=None, more: bool = False, after=None, cursor="Y3Vyc29y", repo=HOME) -> dict:
    """A page of open pull requests, in the answer's shape `trials/P-32.json` recorded, asked as the items port asks."""
    found = copy.deepcopy(exchanges("P-32")[1])
    owner, name = repo.split("/")
    found["request"] = dict(found["request"], call="POST /graphql",
                            body={"query": items.QUERY, "variables": {"owner": owner, "name": name, "after": after}})
    shape = found["response"]["body"]["data"]["repository"]
    found["response"]["body"] = {"data": {"repository": {
        "nameWithOwner": shape["nameWithOwner"],
        "pullRequests": {"totalCount": len(numbers) if total is None else total,
                         "pageInfo": {"hasNextPage": more, "endCursor": cursor},
                         "nodes": [{"number": n} for n in numbers]}}}}
    return found


class Items(unittest.TestCase):
    def read(self, *pages):
        return items.open_pull_requests(github.Replay(list(pages)), HOME)

    def test_open_pull_requests_are_whole_only_if_each_was_read(self):  # L-53
        self.assertEqual(self.read(open_page([216])), ([216], True))
        self.assertEqual(self.read(open_page([])), ([], True))
        self.assertEqual(self.read(open_page([1, 2], total=3, more=True, cursor="c1"), open_page([3], total=3, after="c1")),
                         ([1, 2, 3], True))
        # A count that moved, a pull request read twice, or fewer read than counted is not the whole.
        self.assertEqual(self.read(open_page([1, 2], total=3, more=True, cursor="c1"), open_page([3], total=4, after="c1"))[1],
                         False)
        self.assertEqual(self.read(open_page([1, 2], total=3, more=True, cursor="c1"), open_page([2], total=3, after="c1"))[1],
                         False)
        self.assertEqual(self.read(open_page([1], total=2))[1], False)
        self.assertEqual(self.read(open_page([1], more=True, cursor=None))[1], False)
        self.assertEqual(self.read(open_page([0]))[1], False)
        self.assertEqual(self.read(open_page([True]))[1], False)
        broken = open_page([1])
        broken["response"]["body"]["data"]["repository"]["pullRequests"]["pageInfo"] = {}
        self.assertEqual(self.read(broken)[1], False)
        # A page past the most read is never the whole.
        many = [open_page([n], total=items.PAGES, more=True, after=None if n == 1 else "c%d" % (n - 1), cursor="c%d" % n)
                for n in range(1, items.PAGES + 1)]
        self.assertEqual(self.read(*many)[1], False)

    def test_each_listed_items_creation_is_handed_by_its_number(self):  # issue 1742
        self.assertIn("nodes { number createdAt }", items.QUERY)
        self.assertIn("nodes { number createdAt }", items.ISSUES)
        pulls, issues = open_page([3, 4]), open_page([4, 8])
        pulls["response"]["body"]["data"]["repository"]["pullRequests"]["nodes"] = [
            {"number": 3, "createdAt": "2026-10-01T00:00:00Z"}, {"number": 4}]
        created = {}
        self.assertEqual(items.open_pull_requests(github.Replay([pulls]), HOME, created), ([3, 4], True))
        self.assertEqual(created, {3: "2026-10-01T00:00:00Z", 4: None})
        issues["request"]["body"] = {"query": items.ISSUES, "variables": dict(issues["request"]["body"]["variables"],
                                                                               since="2026-09-30T23:59:59Z")}
        listed = issues["response"]["body"]["data"]["repository"]
        listed["issues"] = listed.pop("pullRequests")
        listed["issues"]["nodes"] = [{"number": 4, "createdAt": "2026-09-01T00:00:00Z"}, {"number": 8, "createdAt": "x"}]
        created = {}
        self.assertEqual(items.open_issues(github.Replay([issues]), HOME, "2026-10-01T00:00:00Z", apart=[8], created=created),
                         ([4], True))
        self.assertEqual(created, {4: "2026-09-01T00:00:00Z", 8: "x"})

    def test_open_issues_are_listed_from_served_from_by_the_same_pages_and_none_with_no_date(self):  # S3, decision 0218
        # Only those updated at or after `issues.served_from`, asked in this query: an issue that has not moved since
        # cannot be served, so the turn-on sweeps no backlog. The pages are the pull requests', held to their wholeness.
        self.assertIn("issues(states: OPEN, first: 100, after: $after, filterBy: {since: $since}, "
                      "orderBy: {field: CREATED_AT, direction: ASC})", items.ISSUES)
        since = "2026-10-01T00:00:00Z"

        def page(numbers, total=None, more=False, after=None, cursor="c1"):
            # Asked from a second before the date: whether GitHub's `since` holds that second is not grounded, and the
            # Kernel's `served` leaves out an issue whose life began before it.
            found = open_page(numbers, total, more, after, cursor)
            found["request"]["body"] = {"query": items.ISSUES, "variables": dict(found["request"]["body"]["variables"],
                                                                                 since="2026-09-30T23:59:59Z")}
            found["response"]["body"]["data"]["repository"]["issues"] = \
                found["response"]["body"]["data"]["repository"].pop("pullRequests")
            return found

        def read(*pages, apart=()):
            return items.open_issues(github.Replay(list(pages)), HOME, since, apart=apart)
        self.assertEqual(read(page([4, 5], total=3, more=True), page([9], total=3, after="c1")), ([4, 5, 9], True))
        self.assertEqual(read(page([4, 5], total=3, more=True), page([9], total=4, after="c1"))[1], False)
        self.assertEqual(read(page([4], total=2))[1], False)
        # With no date no issue is served: none is listed, and nothing is asked. One that is no time lists nothing.
        self.assertEqual(items.open_issues(github.Replay([]), HOME, None, apart=()), ([], True))
        # A date that is no text is no time either, never a crash (issue 965).
        for unreadable in ("2026-10-01", "0001-01-01T00:00:00Z", 20261001, False, 0, ""):  # no time, or none a second before it (Carbon)
            with self.assertRaises(github.Unanswered):
                items.open_issues(github.Replay([]), HOME, unreadable, apart=())
        # The Controller's tracking issue, 5, open and updated since the date, is one GitHub lists and counts. It is
        # left out by the number handed, whoever its author is, and the list is whole by all three (issue 901).
        self.assertEqual(read(page([4, 5, 9]), apart=[5]), ([4, 9], True))
        # A number that is no open issue's leaves out none; a list read short is short with or without it.
        self.assertEqual(read(page([4, 5, 9]), apart=[8]), ([4, 5, 9], True))
        # Every number handed is left out, not the first alone (Astra).
        self.assertEqual(read(page([8, 41]), apart=[4, 8]), ([41], True))
        self.assertEqual(read(page([4, 5], total=3), apart=[5]), ([4], False))

    def test_open_pull_requests_of_another_repo_or_with_errors_are_refused(self):
        other = open_page([1])
        other["response"]["body"]["data"]["repository"]["nameWithOwner"] = "a/fork"
        erred = open_page([1])
        erred["response"]["body"]["errors"] = [{"type": "RATE_LIMITED"}]
        failed = open_page([1])
        failed["response"]["status"] = 502
        for answer in (other, erred, failed):
            with self.assertRaises(github.Unanswered):
                self.read(answer)


STRANGER = ("stranger", 7, "User")  # a person without write access
CONTROLLER_APP = ("combsmith-sf-controller[bot]", 41, "Bot")  # a Factory App, as REST names its Bot
CREATED = "2026-10-11T09:00:00Z"
UPDATED = "2026-10-11T11:00:00Z"


def minute(m: int) -> str:
    """`m` minutes after ten, the day the issue was opened at nine."""
    return "2026-10-11T%02d:%02d:00Z" % divmod(600 + m, 60)


def rest_answer(path: str, body, link: str = "") -> dict:
    return {"request": {"via": "rest", "call": "GET " + path, "headers": {}, "body": None},
            "response": {"status": 200, "headers": {"link": link}, "body": body}}


def issue_event(kind: str, m: int, actor=PERSON, via=None, **more) -> dict:
    """An event of an issue's REST timeline, as trials/P-34.rest.json recorded one."""
    login, account, typed = actor
    return dict({"event": kind, "actor": {"login": login, "id": account, "type": typed}, "created_at": minute(m),
                 "performed_via_github_app": via}, **more)


def linked_read(refs=(), events=(), total=None, more=False, updated=UPDATED, repo="o/r", number=41) -> dict:
    """`adapters/linked.py`'s GraphQL read of an issue: its references, each `(number, repo)`, and timeline events."""
    issue = {"number": number, "updatedAt": updated, "closedByPullRequestsReferences": {
        "totalCount": len(refs) if total is None else total,
        "nodes": [{"number": n, "repository": {"nameWithOwner": r}} for n, r in refs]},
        "timelineItems": {"pageInfo": {"hasNextPage": more}, "nodes": list(events)}}
    owner, name = repo.split("/")
    asked = {"query": linked.QUERY, "variables": {"owner": owner, "name": name, "number": number}}
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
            "response": {"status": 200, "headers": {}, "body": {"data": {"repository": {"nameWithOwner": repo, "issue": issue}}}}}


def crossed(source: str = "PullRequest") -> dict:
    """A cross-reference on the issue's timeline, from a pull request or an issue (P-33)."""
    return {"__typename": "CrossReferencedEvent", "source": {"__typename": source}}


def referenced(oid="c" * 40) -> dict:
    """A reference on the issue's timeline by a commit, as a commit's closing keyword leaves one, or by one not read."""
    return {"__typename": "ReferencedEvent", "commit": None if oid is None else {"oid": oid}}


IDENTITIES = {"agent": {CONTROLLER_APP[1:]}, "maintainer": {(MAINTAINER, "User")}, "dependency": set()}


def p72_read() -> tuple:
    """`(facts, title, the transport)`: trials/P-72.json's read after the reopening, through `adapters/issues.py`'s
    read() as the port sends it, the Maintainer's permission answered as P-53 records it. The linked pull requests'
    query has asked commit references since P-72 ran (issue 734), so its read is a stub holding what P-72's answer said:
    no reference and one close with no closer. The issue's own reads are P-72's."""
    recorded = exchanges("P-72")
    said = recorded[15]["response"]["body"]["data"]["repository"]["issue"]
    stub = linked_read(events=said["timelineItems"]["nodes"], total=said["closedByPullRequestsReferences"]["totalCount"],
                       updated=said["updatedAt"], repo=canary(), number=130)
    router = Router(github.Replay(recorded[12:15] + [stub, recorded[16]]), {"don-petry": "admin"})
    found, title = issues.read(router, canary(), 130, timeline.Accounts(router, canary(), MACHINE, {}),
                               lambda: "2026-11-20T16:26:04Z", identities=IDENTITIES, earlier=[])
    return found, title, router


def issue_read(events=(), more=False, last=None, types=(), edits=None, closing=None, **change) -> list:
    """The issues port's reads of issue 41 of o/r: the issue and its timeline by REST, its edits by GraphQL, in the
    port's query as trials/P-72.json recorded it (decision 0218), and its linked pull requests' reads, `closing`, by
    default none."""
    issue = dict({"number": 41, "state": "open", "title": "A title", "body": "A body", "created_at": CREATED,
                  "updated_at": UPDATED, "user": {"login": "don-petry", "id": MAINTAINER, "type": "User"},
                  "type": {"name": "Task"}, "labels": [{"name": "kernel"}], "assignees": [{"login": "don-petry"}],
                  "performed_via_github_app": None},
                 **change)
    edited = {"number": 41, "updatedAt": UPDATED, "lastEditedAt": last,
              "timelineItems": {"pageInfo": {"hasNextPage": False}, "nodes": list(types)}}
    edited.update(edits or {})
    asked = {"query": issues.QUERY, "variables": {"owner": "o", "name": "r", "number": 41}}
    return [rest_answer("/repos/o/r/issues/41", issue),
            rest_answer("/repos/o/r/issues/41/timeline?per_page=100", list(events),
                        '<https://x>; rel="next"' if more else ""),
            {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
             "response": {"status": 200, "headers": {},
                          "body": {"data": {"repository": {"nameWithOwner": "o/r", "issue": edited}}}}}] \
        + (list(closing) if closing is not None else [linked_read(updated=issue["updated_at"])]) \
        + [rest_answer("/repos/o/r/issues/41", issue)]


class Branches(unittest.TestCase):
    """The work branch's head (issue 1059, decision 0242): a commit, no branch, or not told, three values apart."""
    OPENER = (77, "Bot")
    SHA = "9f2c41d07a3be58e1c6d0b4a7e25f3c18d90ab6e"

    @staticmethod
    def pulls(k: int, number: int = 41) -> str:
        query = urllib.parse.urlencode({"state": "all", "head": "o:factory-work/issue-%d-%d" % (number, k), "per_page": 100})
        return "/repos/o/r/pulls?" + query

    @staticmethod
    def ref(k: int, number: int = 41) -> str:
        return "/repos/o/r/git/ref/heads/factory-work/issue-%d-%d" % (number, k)

    def opened(self, k: int, by=OPENER, number: int = 41) -> dict:
        return {"number": 100 + k, "user": {"id": by[0], "type": by[1], "login": "x"},
                "head": {"ref": "factory-work/issue-%d-%d" % (number, k), "repo": {"full_name": "o/r"}}}

    def head(self, answers: dict, opener=OPENER, number: int = 41) -> tuple:
        asked = []

        class Answers:
            def send(self, req):
                asked.append(req["path"])
                if req["path"] not in answers:
                    raise github.Unanswered("not in the table")
                status, body, headers = answers[req["path"]]
                return {"status": status, "headers": headers, "body": body}
        *got, self.named = branches.work_head(Answers(), "o/r", number, opener)
        return tuple(got), asked

    def branch(self, k: int, sha=SHA) -> tuple:
        return 200, {"ref": "refs/heads/factory-work/issue-41-%d" % k, "object": {"type": "commit", "sha": sha}}, {}

    def test_the_head_is_a_commit_no_branch_or_not_told_and_the_branch_is_named_from_the_factorys_pull_requests(self):
        # No pull request the Factory opened: branch 1, which stands, or which GitHub says does not (trials/P-71.json).
        none = (200, [], {})
        self.assertEqual(self.head({self.pulls(1): none, self.ref(1): self.branch(1)}),
                         ((self.SHA, True), [self.pulls(1), self.ref(1)]))
        self.assertEqual(self.named, "factory-work/issue-41-1")     # the name read, which a push must name (1208)
        self.assertEqual(self.head({self.pulls(1): none, self.ref(1): (404, {"message": "Not Found"}, {})})[0],
                         (None, True))
        self.assertEqual(self.named, "factory-work/issue-41-1")
        # Two the Factory opened, closed or merged, of any state, beside a person's: branch 3.
        got = self.head({self.pulls(1): (200, [self.opened(1, by=(5, "User")), self.opened(1)], {}),
                         self.pulls(2): (200, [self.opened(2)], {}), self.pulls(3): (200, [], {}), self.ref(3): self.branch(3)})
        self.assertEqual(got, ((self.SHA, True), [self.pulls(1), self.pulls(2), self.pulls(3), self.ref(3)]))
        self.assertEqual(self.named, "factory-work/issue-41-3")
        # A branch whose pull requests are none of the opener's, a person's or one of the opener's on another branch
        # than the one asked of, cannot be told the Factory's or not: not told. Nor can the opener's from another repo.
        stray = dict(self.opened(1), head={"ref": "factory-work/issue-41-9", "repo": {"full_name": "o/r"}})
        forked = dict(self.opened(1), head={"ref": "factory-work/issue-41-1", "repo": {"full_name": "p/r"}})
        flat = dict(self.opened(1), head={"ref": "factory-work/issue-41-1", "repo": "o/r"})
        aside = [self.opened(1), dict(stray, user={"id": 5, "type": "User"})]  # a person's row off the branch, beside
        # Each half of the opener's account is read: the same id of another type, or another Bot, is not the opener. Two
        # of the opener's on one branch are no count of one, and a row whose author or branch cannot be read is no row.
        twice = [self.opened(1), dict(self.opened(1), number=108)]
        unread = [self.opened(1), dict(self.opened(1), user={"id": 77})]
        unid = [self.opened(1), dict(self.opened(1), user={"id": "77", "type": "Bot"})]
        # A stranger's pull request from a fork's branch of the same name, were the head filter to list it: no fork can
        # be made for trial P-80, so its unfavourable answer is taken, and a branch from a fork is never the Factory's.
        stranger = dict(forked, user={"id": 5, "type": "User"})
        for rows in ([self.opened(1, by=(5, "User"))], [stray], [forked], [self.opened(1), forked], [flat], [stranger],
                     [self.opened(1, by=(77, "User"))], [self.opened(1, by=(5, "Bot"))], twice, unread, unid, aside):
            self.assertEqual(self.head({self.pulls(1): (200, rows, {}), self.pulls(2): (200, [], {}),
                                        self.ref(1): self.branch(1), self.ref(2): self.branch(2)})[0], (None, False), rows)
        # So it is where the stranger's fork alone holds the name and the repo holds no such branch: its ref is not asked.
        self.assertEqual(self.head({self.pulls(1): (200, [stranger], {}), self.ref(1): (404, {}, {})}),
                         ((None, False), [self.pulls(1)]))
        # A branch name not of the Kernel's shape, as for issue 0, is not told, and its ref is not asked.
        self.assertEqual(self.head({self.pulls(1, 0): (200, [], {})}, number=0), ((None, False), [self.pulls(1, 0)]))
        # Not told, and never read as no branch: no opener, or one untold, asks nothing.
        for opener in (None, acceptance.UNTOLD):
            self.assertEqual(self.head({}, opener=opener), ((None, False), []), opener)
        # A count that cannot be read: a list not answered whole, one read short, one that is no list of pull requests.
        for answer in ((500, [], {}), (206, [self.opened(1)], {}),
                       (200, [self.opened(1)], {"link": '<https://api.github.com/x?page=2>; rel="next"'}),
                       (200, [], {"link": '<https://api.github.com/x?page=2>; type="application/json"; rel="next"'}),
                       (200, [], {"link": '<https://api.github.com/x?page=2>; rel=next'}),
                       (200, {"message": "x"}, {}), (200, [{"user": None, "head": {}}], {}), (200, ["7"], {})):
            self.assertEqual(self.head({self.pulls(1): answer, self.ref(1): self.branch(1)}),
                             ((None, False), [self.pulls(1)]), answer)
        self.assertEqual(self.head({self.ref(1): self.branch(1)})[0], (None, False))
        # More branches than it reads: not told.
        self.assertEqual(branches.MOST, 100)
        many = {self.pulls(k): (200, [self.opened(k)], {}) for k in range(1, 102)}
        many.update({self.ref(k): self.branch(k) for k in (100, 101)})
        self.assertEqual(self.head(many), ((None, False), [self.pulls(k) for k in range(1, 101)]))
        # The hundredth branch the first with none: read, and its head with it.
        many[self.pulls(100)] = (200, [], {})
        self.assertEqual(self.head(many), ((self.SHA, True), [self.pulls(k) for k in range(1, 101)] + [self.ref(100)]))
        # A head that cannot be read: any answer but a commit of that very ref, or GitHub's 404.
        good = self.branch(1)
        for answer in ((500, {}, {}), (403, {}, {}), (206, good[1], {}), (201, good[1], {}), self.branch(1, sha=self.SHA[:12]),
                       self.branch(1, sha=self.SHA.upper()), self.branch(1, sha=self.SHA + "0"), self.branch(1, sha="g" * 40),
                       (200, {"ref": "refs/heads/factory-work/issue-41-10", "object": {"type": "commit", "sha": self.SHA}}, {}),
                       (200, {"ref": "refs/heads/factory-work/issue-41-1", "object": {"type": "tag", "sha": self.SHA}}, {}),
                       (200, [], {})):
            self.assertEqual(self.head({self.pulls(1): none, self.ref(1): answer})[0], (None, False), answer)
            self.assertIsNone(self.named, answer)
        self.assertEqual(self.head({self.pulls(1): none})[0], (None, False))
        self.assertIsNone(self.named)

    def test_the_port_reads_trial_p80s_answers_as_its_pass_needs(self):  # issue 1075
        trial = json.loads((ROOT / "trials" / "P-80.json").read_text())
        self.assertEqual(trial["verdict"], "pass")
        both = "narrowed to contents: read and pull_requests: read"
        reads = [e for e in trial["exchanges"] if e["request"]["call"].startswith("GET ") and both in e["request"]["call"]]
        answers = {e["request"]["call"].split(" ")[1]: (e["response"]["status"], e["response"]["body"],
                                                         e["response"]["headers"]) for e in reads}
        app = (344141469, "Bot")        # the trial-author App
        repo = trial["repo"]
        lists = [a for path, a in answers.items() if "/pulls?" in path]
        self.assertEqual([(status, "link" in headers, [(r["state"], r["merged_at"] is not None, r["user"]["id"],
                                                        r["user"]["type"], r["head"]["repo"]["full_name"]) for r in rows])
                          for status, rows, headers in lists],
                         [(200, False, [(state, merged, *app, repo)]) for state, merged in
                          (("open", False), ("closed", False), ("closed", True))] + [(200, False, [])] * 2)
        self.assertEqual(self.head_of(answers, repo, app), ("e0685a8b66f7a783f99a29146426d99782eca9c5", True,
                                                      "factory-work/issue-80-4"))
        # The open branch; the merged, deleted one; a name never used.
        for count, told in ((0, ("925897fa258c013318ad50f3ade3beab4f1a07ac", True, "factory-work/issue-80-1")),
                            (2, (None, True, "factory-work/issue-80-3")), (4, (None, True, "factory-work/issue-80-5"))):
            with mock.patch.object(branches, "opened_count", lambda *a, c=count: c):
                self.assertEqual(self.head_of(answers, repo, app), told, count)
        self.assertEqual({k for k, port in ABSENCES.items() if port == "branches"}, {("P-80", 6), ("P-80", 10)})
        # Another opener: not told.
        self.assertEqual(self.head_of(answers, repo, self.OPENER), (None, False, None))

    @staticmethod
    def head_of(answers: dict, repo: str, opener) -> tuple:
        class Answers:
            def send(self, req):
                status, body, headers = answers[req["path"]] if req["method"] == "GET" else (None, None, None)
                return {"status": status, "headers": headers, "body": body}
        return branches.work_head(Answers(), repo, 80, opener)

    def test_the_issues_port_hands_the_work_branchs_head_and_whether_it_was_told(self):
        told = []

        def head(transport, repo, number, opener):
            told.append((transport is router, repo, number, opener))
            return answer + ("factory-work/issue-41-1",)
        for answer in ((self.SHA, True), (None, True), (None, False)):
            router = Router(github.Replay(issue_read()), {"don-petry": "admin", "stranger": "read"})
            accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]})
            with mock.patch.object(issues.branches, "work_head", head), \
                    mock.patch.object(issues.applied, "landed", lambda *a: ({self.SHA}, True)):
                found, _ = issues.read(router, "o/r", 41, accounts, lambda: Issues.NOW, identities=IDENTITIES, earlier=[],
                                       opener=self.OPENER)
            self.assertEqual((found["branch_head"], found["complete"]["branch"]), answer)
        self.assertEqual(told, [(True, "o/r", 41, self.OPENER)] * 3)

    def test_a_work_branch_head_the_factory_never_pushed_is_not_its_own(self):
        # The Solution Architect's rulings of 2026-11-25: a head that stands is the Factory's only where an earlier
        # opening Run of the issue recorded pushing it, a landed push_commits keyed by that commit's sha in its
        # applied/1 (adapters/applied.py's `landed`). The records are read only where the ref read finds a branch.
        role, other, mine = "dev-lead", "e" * 40, "factory-work/issue-41-2"

        def run(name, status="completed", conclusion="success", intent="open-pull-request", number=41, who=role,
                repo="o/r", kind="issue"):
            return {"run": name, "role": who, "intent": intent, "status": status, "conclusion": conclusion,
                    "item": {"repo": repo, "type": kind, "number": number}}

        def listed(*runs, ids=None, **over):
            return dict({"complete": True, "unidentified": [], "runs": list(runs),
                         "github_ids": ids if ids is not None else {r["run"]: [900 + i] for i, r in enumerate(runs)}}, **over)

        def record(name, *pushes, state="applied", kind="push_commits", branch=mine):
            return {"schema": "applied/1", "run": name, "release": "factory/v1.0.0", "findings": [],
                    "effects": [{"id": "e%d" % i, "type": kind, "state": state, "key": key, "reason": None,
                                 "branch": branch} for i, key in enumerate(pushes, 1)]}

        def landed(runs, kept, role_=role):
            asked = []

            def read(transport, repo, github_id, name, required=False):
                asked.append((repo, github_id, name, required))
                found = kept.get(name, (None, True))
                if found == "unanswered":
                    raise github.Unanswered("no answer")
                return found
            with mock.patch.object(applied.artifacts, "applied", read):
                return applied.landed(object(), "o/r", runs, role_, 41, mine), asked
        # Every opening Run of this issue is read, and each commit it landed is one the Factory pushed.
        r1, r2 = run("r_A1"), run("r_A2", conclusion="failure")
        got, asked = landed(listed(r1, r2), {"r_A1": (record("r_A1", self.SHA), True), "r_A2": (record("r_A2", other), True)})
        self.assertEqual(got, ({self.SHA, other}, True))
        self.assertEqual(asked, [("o/r", 900, "r_A1", True), ("o/r", 901, "r_A2", False)])
        # A push refused or failed landed nothing; another Effect's key is no push. A Run of another Role, Intent,
        # issue, repo or item kind is not read at all.
        for kept in ((record("r_A1", self.SHA, state="refused"), True), (record("r_A1", self.SHA, state="failed"), True),
                     (record("r_A1", self.SHA, kind="open_pull_request"), True), (record("r_A1", self.SHA, kind="comment"), True),
                     (None, True), (artifacts.EXPIRED, True)):
            self.assertEqual(landed(listed(r1), {"r_A1": kept})[0], (set(), True), kept)
        self.assertEqual(landed(listed(r1), {"r_A1": (record("r_A1", self.SHA, state="already_applied"), True)})[0],
                         ({self.SHA}, True))
        # The Solution Architect's ruling on record 1207's limit: a push vouches only for the branch it names, the one
        # asked of (record 1208). One to another slot, or another issue's branch, vouches for none of this one.
        for elsewhere in ("factory-work/issue-41-1", "factory-work/issue-41-3", "factory-work/issue-42-2"):
            self.assertEqual(landed(listed(r1), {"r_A1": (record("r_A1", self.SHA, branch=elsewhere), True)})[0],
                             (set(), True), elsewhere)
        split = record("r_A1", self.SHA, other)
        split["effects"][1]["branch"] = "factory-work/issue-41-1"
        self.assertEqual(landed(listed(r1), {"r_A1": (split, True)})[0], ({self.SHA}, True))
        # A landed push that names no work branch is read as a record not read whole, as one keyed by no whole sha is.
        for odd in (None, 7, "main", "factory-work/issue-41-0", "factory-work/issue-41-2x", "refs/heads/" + mine):
            self.assertEqual(landed(listed(r1), {"r_A1": (record("r_A1", self.SHA, branch=odd), True)})[0],
                             (set(), False), odd)
        unnamed = record("r_A1", self.SHA, other)
        del unnamed["effects"][1]["branch"]     # after a push that matches, in the same record
        self.assertEqual(landed(listed(r1), {"r_A1": (unnamed, True)})[0], (set(), False))
        # A push refused names nothing it landed on, and is not read for it.
        self.assertEqual(landed(listed(r1), {"r_A1": (record("r_A1", None, state="refused", branch=None), True)})[0],
                         (set(), True))
        # Every Effect of a record is read. A Run that opened its pull request pushed to that pull request's branch,
        # never the next one, so its push vouches for nothing; one whose opening did not land still does.
        both = record("r_A1", self.SHA)
        for state, found in (("applied", set()), ("already_applied", set()), ("refused", {self.SHA}), ("failed", {self.SHA})):
            kept = dict(both, effects=both["effects"] + [{"id": "e2", "type": "open_pull_request", "state": state,
                                                          "key": "146", "reason": None}])
            self.assertEqual(landed(listed(r1), {"r_A1": (kept, True)})[0], (found, True), state)
            kept = dict(kept, effects=kept["effects"][::-1])
            self.assertEqual(landed(listed(r1), {"r_A1": (kept, True)})[0], (found, True), state)
        # A Run skipped, as opened or past its retention, ends nothing: a later Run's push is still read.
        opened_pr = dict(both, effects=both["effects"] + [{"id": "e2", "type": "open_pull_request", "state": "applied",
                                                           "key": "146", "reason": None}])
        for first in ((opened_pr, True), (artifacts.EXPIRED, True)):
            self.assertEqual(landed(listed(r1, r2), {"r_A1": first, "r_A2": (record("r_A2", other), True)})[0],
                             ({other}, True), first[0])
        for stranger in (run("r_B1", who="qa-lead"), run("r_B1", intent="investigate-issue"), run("r_B1", number=42),
                         run("r_B1", repo="o/other"), run("r_B1", kind="pull_request")):
            self.assertEqual(landed(listed(stranger), {"r_B1": "unanswered"}), ((set(), True), []), stranger)
        # Not whole, never none: a Run in flight, one named by no GitHub run or two, a record not read whole or not
        # answered, a push keyed by no whole sha; a run list short or naming a Run before its name; no Role.
        for runs, kept in ((listed(run("r_A1", status="in_progress")), {}),
                           (listed(r1, ids={}), {}), (listed(r1, ids={"r_A1": [1, 2]}), {}),
                           (listed(r1), {"r_A1": (None, False)}), (listed(r1), {"r_A1": "unanswered"}),
                           (listed(r1), {"r_A1": (record("r_A1", self.SHA[:7]), True)}),
                           (listed(r1), {"r_A1": (record("r_A1", self.SHA + "0"), True)}),
                           (listed(r1), {"r_A1": (record("r_A1", "g" * 40), True)}),
                           (listed(r1, r2), {"r_A1": (record("r_A1", self.SHA), True), "r_A2": (None, False)}),
                           (listed(r1, r2), {"r_A1": (record("r_A1", self.SHA), True), "r_A2": "unanswered"}),
                           (listed(r1), {"r_A1": (record("r_A1", None), True)}),
                           (listed(r1, complete=False), {}), (listed(r1, unidentified=["x"]), {}), (None, {})):
            self.assertEqual(landed(runs, kept)[0], (set(), False), (runs, kept))
        self.assertEqual(landed(listed(r1), {}, role_=None)[0], (set(), False))
        # The port: a head no opening Run recorded is told false; one recorded, true; records not whole leave the branch
        # not told; no branch asks nothing and tells nothing.
        runs = listed(r1)
        for head, found, told in (((self.SHA, True, mine), ({self.SHA}, True), (self.SHA, True, True)),
                                  ((self.SHA, True, mine), ({other}, True), (self.SHA, True, False)),
                                  ((self.SHA, True, mine), (set(), True), (self.SHA, True, False)),
                                  ((self.SHA, True, mine), ({self.SHA}, False), (None, False, None)),
                                  ((None, True, mine), None, (None, True, None)), ((None, False, None), None, (None, False, None))):
            asked = []

            def read(transport, repo, runs_, role_, number, branch):
                asked.append((transport is router, repo, runs_ is runs, role_, number, branch))
                return found
            router = Router(github.Replay(issue_read()), {"don-petry": "admin", "stranger": "read"})
            accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]})
            with mock.patch.object(issues.branches, "work_head", lambda *a: head), \
                    mock.patch.object(issues.applied, "landed", read):
                facts_, _ = issues.read(router, "o/r", 41, accounts, lambda: Issues.NOW, identities=IDENTITIES, earlier=[],
                                        opener=self.OPENER, runs=runs, role=role)
            self.assertEqual((facts_["branch_head"], facts_["complete"]["branch"], facts_["branch_pushed"]), told, head)
            self.assertEqual(asked, [(True, "o/r", True, role, 41, mine)] if found is not None else [], head)


class Issues(unittest.TestCase):
    NOW = "2026-10-11T12:00:00Z"
    HEAD = "3b8e5d1c0a9f7e6d5c4b3a291807f6e5d4c3b2a1"

    def test_the_default_branchs_head_is_read_by_its_ref_and_given_to_the_facts_or_left_out(self):  # decision 0242
        # The repo names its default branch; that branch's ref, never a name a tag could share, gives its head, a
        # commit's whole name. Anything else is none, and the issue's facts leave `base_head` out (decision 0226).
        def asked(exchanges):
            # An answer in no shape is none, never a raise out of the port (issue 1478): a raise fails the test as
            # an assertion, with its cause kept.
            transport = github.Replay(copy.deepcopy(exchanges))
            try:
                got, named = issues.default_head(transport, "o/r"), issues.default_branch(github.Replay(exchanges), "o/r")
            except Exception as err:
                raise self.failureException("default_head raised on %r" % (exchanges,)) from err
            self.assertEqual(named, None if got is None else (named[0], got), exchanges)  # none is none, never a pair
            return got

        def head(repo, ref=None, branch="main", status=200, first=200):
            exchanges = [rest_answer("/repos/o/r", repo)] + ([rest_answer("/repos/o/r/git/ref/heads/" + branch, ref)]
                                                              if ref is not None else [])
            exchanges[-1]["response"]["status"] = status if ref is not None else 200
            exchanges[0]["response"]["status"] = first
            return asked(exchanges)

        def ref(name="refs/heads/main", kind="commit", sha=self.HEAD):
            return {"ref": name, "object": {"type": kind, "sha": sha}}

        main = {"default_branch": "main"}
        self.assertEqual(head(main, ref()), self.HEAD)
        self.assertEqual(head({"default_branch": "rel/1#2"}, ref("refs/heads/rel/1#2"), "rel/1%232"), self.HEAD)
        # `default_branch` gives the branch's name beside its head, for a caller that opens on a configured branch.
        self.assertEqual(issues.default_branch(github.Replay([
            rest_answer("/repos/o/r", {"default_branch": "Rel/1#2"}),
            rest_answer("/repos/o/r/git/ref/heads/Rel/1%232", ref("refs/heads/Rel/1#2"))]), "o/r"), ("Rel/1#2", self.HEAD))
        for repo, answer in (({}, None), ({"default_branch": ""}, None), ({"default_branch": 7}, None), (main, []),
                             (main, ref("refs/tags/main")), (main, ref("refs/heads/other")), (main, ref(kind="tag")),
                             (main, ref(sha="main")), (main, ref(sha=self.HEAD.upper())), (main, ref(sha=self.HEAD + "0")), (main, ref(sha=self.HEAD[:7])), (main, ref(sha=None)),
                             ({"default_branch": "\ud800"}, None), (main, {"ref": "refs/heads/main", "object": "x"}),
                             (main, {"ref": "refs/heads/main", "object": [ref()["object"]]}),
                             (main, {"ref": "refs/heads/main", "object": None})):
            self.assertIsNone(head(repo, answer), (repo, answer))
        self.assertIsNone(head({"default_branch": ""}, ref("refs/heads/"), ""))     # no branch is named: not asked
        # An answer of another status than 200 is none, and a read GitHub does not answer is none too, never a raise
        # that leaves the issue unread: the repo's, or the ref's after it.
        self.assertIsNone(head(main, ref(), status=206))
        self.assertIsNone(head(main, ref(), first=206))
        self.assertIsNone(asked([]))
        self.assertIsNone(asked([rest_answer("/repos/o/r", main)]))
        # The issue's facts carry what the pass read, and leave it out where it read none.
        def facts():
            try:
                return self.read(issue_read())
            except Exception as err:
                raise self.failureException("the issue's read raised with the base %r" % (self.HEAD,)) from err
        self.assertEqual(facts().get("base_head"), self.HEAD)
        self.HEAD = None
        self.assertNotIn("base_head", facts())

    def read(self, exchanges, clock=None, transport=None, earlier=()):
        router = transport or Router(github.Replay(exchanges), {"don-petry": "admin", "stranger": "read"})
        accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]})
        found, title = issues.read(router, "o/r", 41, accounts, clock or (lambda: self.NOW), identities=IDENTITIES,
                                   earlier=None if earlier is None else list(earlier), base_head=self.HEAD)
        # The title is handed beside the facts, never in them.
        self.assertEqual(title, (exchanges or issue_read())[0]["response"]["body"]["title"])
        self.assertNotIn(title, json.dumps(found))
        return found

    def test_how_an_issue_stands_is_read_from_its_state_and_its_own_label_events_alone(self):  # decision 0232
        # The issue, its timeline, and the issue once more: no edit, no content and no linked pull request is asked.
        def stood(events=(), more=False, again=None, **change):
            read = issue_read(list(events), more=more, **change)
            later = [rest_answer("/repos/o/r/issues/41/timeline?per_page=100&page=2", {})] if more else []
            exchanges = read[:2] + later + [again or read[-1]]
            router = Router(github.Replay(exchanges), {"don-petry": "admin", "sf-machine": "write"})
            accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]})
            return issues.stood(router, "o/r", 41, accounts)
        held = stood([issue_event("labeled", 1, label={"name": "factory:hold"}), issue_event("commented", 2)])
        self.assertEqual(held, {"state": "open", "complete": {"timeline": True}, "label_events": [
            {"label": "factory:hold", "action": "labeled", "at": minute(1),
             "by": {"kind": "human", "name": "don-petry", "can_write": True}}]})
        # A closed issue is closed from its state alone: its timeline is not asked, so one that cannot be read keeps
        # nothing from being closed (Muse).
        router = Router(github.Replay(issue_read(state="closed")[:1]), {"don-petry": "admin"})
        self.assertEqual(issues.stood(router, "o/r", 41, timeline.Accounts(router, "o/r", MACHINE, {})),
                         {"state": "closed", "label_events": [], "complete": {"timeline": False}})
        # Each label is told by the account reader the caller hands it: the machine user's is the machine user's, never
        # a person's, so its removal of a person's Hold releases nothing (Astra).
        machine = stood([issue_event("labeled", 1, actor=("sf-machine", MACHINE[0], "User"), label={"name": "factory:hold"})])
        self.assertEqual(machine["label_events"][0]["by"]["kind"], "machine_user")
        # A timeline whose next page cannot be read is not whole, so `stands` reads the labels as unread.
        self.assertFalse(stood(more=True)["complete"]["timeline"])
        # Anyone can comment, so the timeline is read to ten pages, as `read` reads it (issue 1132). Ten that end there
        # are whole; a tenth that names an eleventh is not, and the eleventh is never asked: every request is kept, and
        # none names it (Astra).
        asked = []

        class Kept(github.Replay):
            def send(self, req):
                asked.append(req["path"])
                return super().send(req)

        def paged(last_more):
            read = issue_read([issue_event("commented", 1)], more=True)
            later = [rest_answer("/repos/o/r/issues/41/timeline?per_page=100&page=%d" % n,
                                 [issue_event("labeled", n, label={"name": "factory:hold"})] if n == 10 else [],
                                 '<https://x>; rel="next"' if n < 10 or last_more else "") for n in range(2, 11)]
            router = Router(Kept(read[:2] + later + [read[-1]]), {"don-petry": "admin"})
            return issues.stood(router, "o/r", 41, timeline.Accounts(router, "o/r", MACHINE, {}))
        whole, cut = paged(False), paged(True)
        self.assertEqual([p for p in asked if "/timeline" in p][-1], "/repos/o/r/issues/41/timeline?per_page=100&page=10")
        self.assertFalse([p for p in asked if p.endswith("page=11")])
        self.assertEqual((whole["complete"]["timeline"], [e["at"] for e in whole["label_events"]]), (True, [minute(10)]))
        self.assertEqual((cut["complete"]["timeline"], [e["at"] for e in cut["label_events"]]), (False, [minute(10)]))
        # A state GitHub does not give is refused; so is an issue that moved while it was read.
        with self.assertRaises(github.Unanswered):
            stood(state="Closed")
        last = issue_read()[-1]
        # Moved: its time, or in the same second its state or its labels, since a time is to the second (Astra).
        for change in ({"updated_at": "2026-10-11T12:59:00Z"}, {"state": "closed"}, {"labels": [{"name": "factory:hold"}]}):
            moved = dict(last, response=dict(last["response"], body=dict(last["response"]["body"], **change)))
            with self.assertRaises(facts.Moved, msg=change):
                stood(again=moved)

    def test_an_issues_timeline_is_whole_only_when_its_last_page_names_no_next(self):  # P-33, decision 0218
        said = issue_event("commented", 0)
        whole = self.read(issue_read([said]))
        self.assertEqual((whole["complete"]["timeline"], whole["last_writer_comment_at"]), (True, minute(0)))
        # A page that names a next one is read on, however short, and the next page ends it.
        first = issue_read([said], more=True)
        later = rest_answer("/repos/o/r/issues/41/timeline?per_page=100&page=2", [issue_event("commented", 5)])
        read = self.read(first[:2] + [later] + first[2:])
        self.assertEqual((read["complete"]["timeline"], read["last_writer_comment_at"]), (True, minute(5)))
        # A next page that is no list, or changes of type that name a next page, are not the whole.
        later["response"]["body"] = {}
        self.assertFalse(self.read(first[:2] + [later] + first[2:])["complete"]["timeline"])
        more = {"timelineItems": {"pageInfo": {"hasNextPage": True}, "nodes": []}}
        self.assertFalse(self.read(issue_read([said], edits=more))["complete"]["timeline"])
        # A last page names its previous and first pages and no next, or carries no link at all: whole, and no page
        # past it is asked (Carbon).
        later = rest_answer("/repos/o/r/issues/41/timeline?per_page=100&page=2", [issue_event("commented", 5)],
                            '<https://x>; rel="prev", <https://x>; rel="first"')
        self.assertTrue(self.read(first[:2] + [later] + first[2:])["complete"]["timeline"])
        bare = issue_read([said])
        bare[1]["response"]["headers"] = {}
        self.assertTrue(self.read(bare)["complete"]["timeline"])

    def test_a_factory_app_is_named_by_the_id_the_configuration_holds_and_a_person_never_is(self):  # decision 0218
        # The Controller's label and the investigating App's comment, by Bots the configuration names by their ids under
        # logins they no longer show; and a User whose login is the Controller's name without `[bot]`, through an App.
        names = {(41, "Bot"): "combsmith-sf-controller[bot]", (42, "Bot"): "combsmith-sf-business-analyst[bot]"}
        events = [issue_event("labeled", 1, actor=("old[bot]", 41, "Bot"), label={"name": "factory:triage"}),
                  issue_event("commented", 2, actor=("older[bot]", 42, "Bot")),
                  issue_event("labeled", 3, actor=("combsmith-sf-controller", 77, "User"), via={"id": 9},
                              label={"name": "factory:ready"}),
                  issue_event("labeled", 4, actor=("dependabot[bot]", 99, "Bot"), label={"name": "x"})]
        router = Router(github.Replay(issue_read(events)), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory=set(names), apps=names)
        found, _ = issues.read(router, "o/r", 41, accounts, lambda: self.NOW, identities=IDENTITIES, earlier=[])
        # An App the configuration does not name keeps its login (Carbon).
        self.assertEqual([e["by"]["name"] for e in found["label_events"]],
                         ["combsmith-sf-controller[bot]", "combsmith-sf-controller", "dependabot[bot]"])
        self.assertEqual(found["role_comments"], [{"by": "combsmith-sf-business-analyst[bot]", "at": minute(2)}])
        # Each App whose account `controller/1` holds, the Controller's and each Role's, by config/apps.json's name; an
        # account whose App the catalogue does not name is named by its login.
        held = {"accounts": {"controller": {"id": 41}, "roles": {"business-analyst": {"id": 42}, "dev-lead": None}}}
        catalogue = {"controller": {"name": "combsmith-sf-controller"}, "business-analyst": {"name": "combsmith-sf-business-analyst"}}
        self.assertEqual(facts.app_names_of(held, catalogue), names)
        self.assertEqual(facts.app_names_of(held, {"controller": catalogue["controller"]}), {(41, "Bot"): names[(41, "Bot")]})
        # One the catalogue names whose account `controller/1` does not hold is named by no id (Carbon).
        self.assertEqual(facts.app_names_of(held, dict(catalogue, **{"dev-lead": {"name": "combsmith-sf-dev-lead"}})), names)
        # One the catalogue holds with no name, or an empty one, is named by its login, never by the suffix alone (issue 965).
        for unnamed in ({}, {"name": ""}):
            self.assertEqual(facts.app_names_of({"accounts": {"controller": {"id": 41}, "roles": {}}}, {"controller": unnamed}),
                             {}, unnamed)

    def test_an_account_showing_a_configured_apps_name_by_another_id_is_refused(self):  # decision 0218, Astra
        # A slug reused after a rename: another Bot under the Controller's name, labelling or commenting. It is not that
        # App, and the read cannot say whose act it was: refused, so the issue defers, never decided on it.
        names = {(41, "Bot"): "combsmith-sf-controller[bot]"}
        spoof = ("combsmith-sf-controller[bot]", 99, "Bot")
        for event in (issue_event("labeled", 1, actor=spoof, label={"name": "factory:triage"}), issue_event("commented", 1, actor=spoof)):
            router = Router(github.Replay(issue_read([event])), {"don-petry": "admin"})
            accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory=set(names), apps=names)
            with self.assertRaises(github.Unanswered, msg=event["event"]):
                issues.read(router, "o/r", 41, accounts, lambda: self.NOW, identities=IDENTITIES, earlier=[])
        # A name the configuration declares, though it holds no account of that App's, no account may show (Carbon).
        event = issue_event("labeled", 1, actor=("combsmith-sf-dev-lead[bot]", 99, "Bot"), label={"name": "factory:ready"})
        router = Router(github.Replay(issue_read([event])), {"don-petry": "admin"})
        reserved = timeline.Accounts(router, "o/r", MACHINE, {}, apps=names, reserved={"combsmith-sf-dev-lead[bot]"})
        with self.assertRaises(github.Unanswered):
            issues.read(router, "o/r", 41, reserved, lambda: self.NOW, identities=IDENTITIES, earlier=[])
        # A name reserved refuses only the account that shows it: another Bot is read by its login (issue 965).
        event = issue_event("labeled", 1, actor=("dependabot[bot]", 99, "Bot"), label={"name": "x"})
        router = Router(github.Replay(issue_read([event])), {"don-petry": "admin"})
        reserved = timeline.Accounts(router, "o/r", MACHINE, {}, apps=names, reserved={"combsmith-sf-dev-lead[bot]"})
        found, _ = issues.read(router, "o/r", 41, reserved, lambda: self.NOW, identities=IDENTITIES, earlier=[])
        self.assertEqual(found["label_events"][0]["by"]["name"], "dependabot[bot]")
        # The queue App is read by its id as the queue, but under a name the configuration holds or reserves it is
        # refused too: renamed onto it, it could be read as that App (issue 965).
        queued = timeline.Accounts(router, "o/r", MACHINE, {}, queue=(99, "Bot"), apps=names,
                                   reserved={"combsmith-sf-dev-lead[bot]"})
        for login in ("combsmith-sf-controller[bot]", "combsmith-sf-dev-lead[bot]"):
            with self.assertRaises(github.Unanswered, msg=login):
                queued.actor({"login": login, "id": 99, "type": "Bot"})
        self.assertEqual(queued.actor({"login": "combsmith-sf-queue[bot]", "id": 99, "type": "Bot"}),
                         {"kind": "queue", "name": "combsmith-sf-queue[bot]", "can_write": False})
        # A queue whose id is held among the Apps too is held to the login it shows, and named by it: another App's name
        # is refused, a name of its own is read, and so is its own App's name, reserved or not (issue 965).
        own = timeline.Accounts(router, "o/r", MACHINE, {}, queue=(99, "Bot"),
                                apps={**names, (99, "Bot"): "combsmith-sf-queue[bot]"},
                                reserved={"combsmith-sf-queue[bot]"})
        with self.assertRaises(github.Unanswered):
            own.actor({"login": "combsmith-sf-controller[bot]", "id": 99, "type": "Bot"})
        for login in ("renamed-queue[bot]", "combsmith-sf-queue[bot]"):
            self.assertEqual(own.actor({"login": login, "id": 99, "type": "Bot"}),
                             {"kind": "queue", "name": login, "can_write": False}, login)
        # A Lens is told by its id and read as its own name whatever login it shows, so no name it shows is read as an
        # App's (issue 901).
        lens = timeline.Accounts(router, "o/r", MACHINE, {(77, "Bot"): "verify"}, apps=names)
        self.assertEqual(lens.actor({"login": "combsmith-sf-controller[bot]", "id": 77, "type": "Bot"}),
                         {"kind": "lens", "name": "verify", "can_write": False})
        # A User's login is compared as it is: a person may hold an App's name without its suffix (issue 965).
        self.assertEqual(queued.named("combsmith-sf-controller", 17, "User"), "combsmith-sf-controller")
        # GraphQL spells a Bot's login with no suffix, as the threads port passes it on: another account under either
        # name is refused as REST's is, and the App itself is named by its id (issue 965).
        for login in ("combsmith-sf-controller", "combsmith-sf-dev-lead"):
            with self.assertRaises(github.Unanswered, msg=login):
                queued.actor(threads._account({"__typename": "Bot", "login": login, "databaseId": 98}))
        self.assertEqual(queued.actor(threads._account({"__typename": "Bot", "login": "combsmith-sf-controller",
                                                        "databaseId": 41}))["name"], names[(41, "Bot")])
        self.assertEqual(queued.actor(threads._account({"__typename": "Bot", "login": "dependabot", "databaseId": 98}))["name"],
                         "dependabot")
        # The App itself, by its id, is read.
        events = [issue_event("labeled", 1, actor=("combsmith-sf-controller[bot]", 41, "Bot"), label={"name": "factory:triage"})]
        router = Router(github.Replay(issue_read(events)), {"don-petry": "admin"})
        found, _ = issues.read(router, "o/r", 41, timeline.Accounts(router, "o/r", MACHINE, {}, apps=names), lambda: self.NOW, identities=IDENTITIES, earlier=[])
        self.assertEqual(found["label_events"][0]["by"]["name"], names[(41, "Bot")])

    def test_an_issues_timeline_is_read_to_its_bound_and_past_it_is_bounded_and_not_whole(self):  # issue 849, decision 0234
        # Anyone can comment, so an issue's timeline is read to ten pages at most. Ten that end there are whole; a tenth
        # that names an eleventh leaves it not whole and bounded, and the eleventh is never asked (the replay holds none).
        said = issue_event("commented", 0)
        nxt = '<https://x>; rel="next"'

        def pages(count, last_more):
            first = issue_read([said], more=True)
            later = [rest_answer("/repos/o/r/issues/41/timeline?per_page=100&page=%d" % n, [issue_event("commented", n)],
                                 nxt if n < count or last_more else "") for n in range(2, count + 1)]
            return first[:2] + later + first[2:]
        whole = self.read(pages(10, False))
        self.assertEqual((whole["complete"]["timeline"], whole["timeline_bounded"], whole["last_writer_comment_at"]),
                         (True, False, minute(10)))
        cut = self.read(pages(10, True))
        self.assertEqual((cut["complete"]["timeline"], cut["timeline_bounded"], cut["last_writer_comment_at"]),
                         (False, True, minute(10)))
        self.assertEqual(timeline.BOUND, 10)
        # A page that is no list is short, never bounded; one page with no next is whole.
        short = pages(3, True)
        short[3]["response"]["body"] = {}
        found = self.read(short)
        self.assertEqual((found["complete"]["timeline"], found["timeline_bounded"]), (False, False))
        self.assertEqual(self.read(issue_read([said]))["timeline_bounded"], False)
        # A linked pull request's timeline cut at its bound says so too, the issue's own whole: the issue calls a person
        # (decision 0234, ruling A1). Its pull requests are read whatever the issue's own bound did (decision 0186).
        linked_pages = [pull_timeline(5, [issue_event("commented", 1)], more=True)] + [
            rest_answer("/repos/o/r/issues/5/timeline?per_page=100&page=%d" % n, [issue_event("commented", n)],
                        '<https://x>; rel="next"') for n in range(2, 11)]
        found = self.read(issue_read([said], closing=[linked_read(ref(5)), pull_read(5)] + linked_pages))
        self.assertEqual((found["complete"]["timeline"], found["complete"]["linked"], found["timeline_bounded"]),
                         (True, False, True))
        both = pages(10, True)
        both[-2:-1] = [linked_read(ref(5)), pull_read(5), pull_timeline(5)]
        found = self.read(both)
        self.assertEqual(([p["number"] for p in found["linked"]], found["timeline_bounded"]), ([5], True))

    def test_an_issues_content_time_is_the_newer_of_its_edit_and_its_rename(self):  # P-34
        def changed(events=(), **change):
            return self.read(issue_read(list(events), **change))["content_changed_at"]
        self.assertEqual(changed(), CREATED)
        self.assertEqual(changed(last=minute(-30)), minute(-30))
        self.assertEqual(changed([issue_event("renamed", -20)]), minute(-20))
        self.assertEqual(changed([issue_event("renamed", -40)], last=minute(-30)), minute(-30))
        self.assertEqual(changed([issue_event("renamed", -20), issue_event("renamed", -10)], last=minute(-30)), minute(-10))
        # A comment, a label, a close and updatedAt move nothing.
        self.assertEqual(changed([issue_event("commented", 0), issue_event("labeled", 1, label={"name": "bug"}),
                                  issue_event("closed", 2)], state="closed"), CREATED)

    def test_the_ports_own_read_names_one_time_and_is_read_whole_as_trial_p72_recorded_it(self):  # P-72, issue 831
        # trials/P-72.json: canary issue 130 edited, renamed, typed Task, Bug and none, closed and reopened by the
        # Maintainer; after each act but the last, the port's REST read and its own query back to back (decision 0218),
        # and after the reopening the read as read() sends it. Each read's state, type and time are its act's.
        recorded, at = exchanges("P-72"), "2026-11-20T16:2%sZ"
        acts = [("open", None, "5:33"), ("open", None, "5:38"), ("open", "Task", "5:42"), ("open", "Bug", "5:47"),
                ("open", None, "5:51"), ("closed", None, "5:56"), ("open", None, "6:01")]
        for (rest, asked), (state, kind, when) in zip([(n, n + 1) for n in range(0, 12, 2)] + [(12, 14)], acts):
            issue = recorded[rest]["response"]["body"]
            self.assertEqual((issue["state"], (issue["type"] or {}).get("name"), issue["updated_at"]),
                             (state, kind, at % when), rest)
            self.assertEqual(recorded[asked]["request"]["body"]["query"], issues.QUERY)
            self.assertNotIn("errors", recorded[asked]["response"]["body"])
            self.assertEqual(issues.edits(github.Replay([recorded[asked]]), canary(), 130)["updated_at"],
                             recorded[rest]["response"]["body"]["updated_at"], rest)
        # The read after the reopening, through read(), every exchange asked; the Maintainer's permission, unrecorded,
        # answered as P-53 recorded it.
        found, title, router = p72_read()
        self.assertEqual((title, router.asked, router.replay._left),
                         (recorded[12]["response"]["body"]["title"], ["don-petry"], []))
        self.assertEqual(found["type_events"], [{"from": None, "to": "Task", "at": at % "5:44"},
                                                {"from": "Task", "to": "Bug", "at": at % "5:49"},
                                                {"from": "Bug", "to": None, "at": at % "5:54"}])
        self.assertIsNone(found["type"])
        # an_issues_content_time_is_read_apart: the rename, after the body's edit, before the last update.
        last_edited = recorded[14]["response"]["body"]["data"]["repository"]["issue"]["lastEditedAt"]
        self.assertEqual((found["content_changed_at"], last_edited), (at % "5:38", at % "5:33"))
        # a_reopening_names_its_actor and an_issues_close_and_reopening_say_when: the Maintainer's began a life.
        self.assertEqual([found[k] for k in ("life_started_at", "reopened_last_by", "reopened_last_at", "closed_first_at")],
                         [at % "6:01", "writer", at % "6:01", None])
        self.assertEqual((found["state"], found["author"]["kind"], found["complete"]),
                         ("open", "human", {"timeline": True, "linked": True, "runs": True, "branch": False}))

    def test_an_issue_whose_type_is_not_its_last_changes_is_refused_as_moved(self):  # P-72, issue 831
        # A change of type is timed seconds after the update it made, so a read between gives REST's type changed with
        # no change listed for it, under one updatedAt (trials/P-72.json): changed, Bug with only the first change;
        # removed, none with the first two. Each such read is refused as moved, and every other passes; set, Task with
        # no change yet, is read, REST's type standing (the Factory Builder's ruling, decision 0218).
        recorded, refused = exchanges("P-72"), []
        for rest, asked in [(n, n + 1) for n in range(0, 12, 2)] + [(12, 14)]:
            issue = issues.own(github.Replay([recorded[rest]]), canary(), 130)
            try:
                issues.typed(issue, issues.edits(github.Replay([recorded[asked]]), canary(), 130))
            except facts.Moved:
                refused.append(rest)
        self.assertEqual(refused, [6, 8])
        # Through read(): the type is the last change's, never an earlier one's; with none, REST's, a type among them.
        added = {"__typename": "IssueTypeAddedEvent", "createdAt": minute(-50), "issueType": {"name": "Bug"}}
        moved = {"__typename": "IssueTypeChangedEvent", "createdAt": minute(-40), "prevIssueType": {"name": "Bug"},
                 "issueType": {"name": "Task"}}
        for types, kind in (([], None), ([], {"name": "Task"}), ([added], {"name": "Bug"}), ([added, moved], {"name": "Task"})):
            self.assertEqual(self.read(issue_read(types=types, type=kind))["type"], kind and kind["name"])
        for types, kind in (([added], {"name": "Task"}), ([added], None), ([added, moved], {"name": "Bug"})):
            with self.assertRaises(facts.Moved):
                self.read(issue_read(types=types, type=kind))
        # A type with no change logged, as examples/issue-facts.json holds one, is read whole, never deferred for good.
        stable = self.read(issue_read(types=[], type={"name": "Task"}))
        self.assertEqual((stable["type"], stable["type_events"], stable["complete"]["timeline"]), ("Task", [], True))
        # The changes read short end on no known change: the timeline is not whole, and the issue defers on that.
        short = self.read(issue_read(type={"name": "Task"}, edits={"timelineItems": {"pageInfo": {"hasNextPage": True},
                                                                                       "nodes": [added]}}))
        self.assertEqual((short["type"], short["complete"]["timeline"]), ("Task", False))

    def test_a_reopening_by_a_writer_begins_a_life_and_anyone_elses_does_not(self):
        from kernel import issue

        def life(state, *steps):
            events = [issue_event(kind, m, actor, via) for kind, m, actor, via in ((s + (None,))[:4] for s in steps)]
            f = self.read(issue_read(events, state=state))
            self.assertTrue(issue.readable_close(f) and issue.readable_reopening(f), steps)
            return f["life_started_at"], f["reopened_last_by"], f["reopened_last_at"], f["closed_first_at"]
        closed, reopened = "closed", "reopened"
        self.assertEqual(life("open"), (CREATED, "never", None, None))
        self.assertEqual(life("closed", (closed, 0, PERSON)), (CREATED, "never", None, minute(0)))
        # Anyone else's reopening, a stranger's, an App's or an App's with a person's token, leaves the life as it was.
        for other in ((STRANGER,), (CONTROLLER_APP,), (PERSON, {"id": 9})):
            self.assertEqual(life("open", (closed, 0, PERSON), (reopened, 5) + other), (CREATED, "other", minute(5), minute(0)))
        self.assertEqual(life("closed", (closed, 0, PERSON), (reopened, 5, STRANGER), (closed, 10, STRANGER)),
                         (CREATED, "other", minute(5), minute(0)))
        # A writer's begins a new life, whose first close is the first since.
        self.assertEqual(life("open", (closed, 0, PERSON), (reopened, 5, PERSON)), (minute(5), "writer", minute(5), None))
        self.assertEqual(life("closed", (closed, 0, PERSON), (reopened, 5, PERSON), (closed, 20, STRANGER)),
                         (minute(5), "writer", minute(5), minute(20)))
        self.assertEqual(life("open", (closed, 0, PERSON), (reopened, 5, PERSON), (closed, 10, PERSON),
                              (reopened, 15, STRANGER)), (minute(5), "other", minute(15), minute(10)))

    def test_label_events_are_read_with_who_made_them_in_the_timelines_order(self):
        events = [issue_event("labeled", 0, CONTROLLER_APP, label={"name": "factory:triage"}),
                  issue_event("unlabeled", 5, PERSON, label={"name": "factory:triage"}),
                  issue_event("labeled", 3, STRANGER, label={"name": "bug"}),
                  issue_event("labeled", 6, PERSON, {"id": 9}, label={"name": "factory:ready"})]
        f = self.read(issue_read(events))
        writer, app = {"kind": "human", "name": "don-petry", "can_write": True}, {"can_write": False}
        self.assertEqual(f["label_events"], [
            {"label": "factory:triage", "action": "labeled", "at": minute(0),
             "by": dict(app, kind="app", name="combsmith-sf-controller[bot]")},
            {"label": "factory:triage", "action": "unlabeled", "at": minute(5), "by": writer},
            {"label": "bug", "action": "labeled", "at": minute(3), "by": dict(app, kind="human", name="stranger")},
            # An App's label with a person's token is the App's (decision 0218).
            {"label": "factory:ready", "action": "labeled", "at": minute(6), "by": dict(app, kind="app", name="don-petry")}])
        self.assertEqual(f["author"], writer)
        # An issue an App opened with a person's token is the App's (decision 0218).
        self.assertEqual(self.read(issue_read(performed_via_github_app={"id": 9}))["author"],
                         dict(app, kind="app", name="don-petry"))
        with self.assertRaises(github.Unanswered):
            self.read(issue_read([issue_event("labeled", 0, label=None)]))

    def test_the_writers_last_acts_and_each_apps_latest_comment_are_read(self):
        other_app = ("github-actions[bot]", 41898282, "Bot")  # an App outside the Factory
        events = [issue_event("commented", 0, CONTROLLER_APP), issue_event("commented", 6, PERSON),
                  issue_event("commented", 2, PERSON), issue_event("labeled", 7, CONTROLLER_APP, label={"name": "x"}),
                  issue_event("commented", 8, CONTROLLER_APP), issue_event("commented", 5, CONTROLLER_APP),
                  issue_event("commented", 9, other_app), issue_event("commented", 10, STRANGER),
                  issue_event("commented", 11, PERSON, {"id": 9})]
        f = self.read(issue_read(events))
        self.assertEqual(f["role_comments"], [{"by": "combsmith-sf-controller[bot]", "at": minute(8)}])
        self.assertEqual((f["last_writer_action_at"], f["last_writer_comment_at"], f["acts_since_writer"]),
                         (minute(6), minute(6), 1))
        # A writer's label is an act and no comment: the two are read apart (Carbon).
        f = self.read(issue_read([issue_event("commented", 2, PERSON), issue_event("labeled", 6, PERSON, label={"name": "x"})]))
        self.assertEqual((f["last_writer_action_at"], f["last_writer_comment_at"]), (minute(6), minute(2)))
        # A comment whose App cannot be told refuses the read, a Factory App's as a person's.
        for who in (CONTROLLER_APP, PERSON):
            with self.assertRaises(github.Unanswered):
                self.read(issue_read([issue_event("commented", 0, who, {"name": "an App"})]))

    def test_a_role_apps_comment_is_its_roles_and_no_act_of_its_is_counted_on_an_issue_or_a_pull_request(self):  # issue 901
        # controller/1 holds the investigating Role's App under `roles` alone, and the Controller's, whose label is an act.
        from adapters import facts as facts_
        role = ("combsmith-sf-business-analyst[bot]", 42, "Bot")
        held = json.loads((ROOT / "config" / "controller.json").read_text())
        held["accounts"].update(controller={"id": 41, "type": "Bot", "login": CONTROLLER_APP[0]},
                                roles=dict(held["accounts"]["roles"], **{"dev-lead": None, "business-analyst": {
                                    "id": 42, "type": "Bot", "login": role[0]}}))
        _, approver, lenses, factory = facts_.accounts_of(held)
        self.assertEqual(facts_.roles_of(held) - factory, {role[1:]})
        events = [issue_event("commented", 1, role), issue_event("labeled", 2, role, label={"name": "x"}),
                  issue_event("labeled", 3, CONTROLLER_APP, label={"name": "y"})]
        router = Router(github.Replay(issue_read(events)), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, "o/r", approver, lenses, factory, roles=facts_.roles_of(held))
        found, _ = issues.read(router, "o/r", 41, accounts, lambda: self.NOW, identities=IDENTITIES, earlier=[])
        # The Role's comment is read as its own; its label is no act, and the Controller's is the one counted.
        self.assertEqual((found["role_comments"], found["acts_since_writer"]), ([{"by": role[0], "at": minute(1)}], 1))
        # A pull request's timeline is counted by the same reader: what `acts_since_writer` counts there is as it was,
        # each label and queue entry of the agents, the Lenses, the Controller and the queue App, and no Role's.
        self.assertEqual(timeline.since_writer(events, accounts), {"last_writer_action_at": None, "acts_since_writer": 1})
        # With no Role's account told, the comment is no Role's.
        bare = timeline.Accounts(Router(github.Replay(issue_read(events)), {"don-petry": "admin"}), "o/r", approver, lenses, factory)
        self.assertEqual(issues.comments(events, bare)[0], [])
        # A Role's App that is also a Lens's, as controller/1 holds pr-review's, is counted as a Lens's: its label is an
        # act, on an issue and on a pull request.
        both = ("combsmith-sf-pr-review[bot]", held["accounts"]["roles"]["pr-review"]["id"], "Bot")
        self.assertIn(both[1:], facts_.roles_of(held) & set(lenses) & factory)
        events.append(issue_event("labeled", 4, both, label={"name": "z"}))
        router = Router(github.Replay(issue_read(events)), {"don-petry": "admin"})
        accounts = timeline.Accounts(router, "o/r", approver, lenses, factory, roles=facts_.roles_of(held))
        found, _ = issues.read(router, "o/r", 41, accounts, lambda: self.NOW, identities=IDENTITIES, earlier=[])
        self.assertEqual((found["acts_since_writer"], timeline.since_writer(events, accounts)["acts_since_writer"]), (2, 2))
        # And it is read as that Lens, never as an App, wherever who acted is told: its label on an issue and on a pull request.
        lens = {"kind": "lens", "name": "pr-review", "can_write": False}
        self.assertEqual((found["label_events"][-1]["by"], timeline.label_events(events, accounts)[-1]["by"]), (lens, lens))

    def test_an_issue_github_did_not_answer_whole_is_refused(self):  # decision 0218
        def edits(drop=None, **change):
            found = issue_read(**change)
            if drop:
                *path, key = drop
                node = found[2]["response"]["body"]
                for step in path:
                    node = node[step]
                del node[key]
            return found
        erred = issue_read()
        erred[2]["response"]["body"]["errors"] = [{"type": "RATE_LIMITED"}]
        failed = issue_read()
        failed[0]["response"]["status"] = 404
        other = issue_read()
        other[2]["response"]["body"]["data"]["repository"]["nameWithOwner"] = "a/fork"
        issue = ("data", "repository", "issue")
        refused = [erred, failed, other, issue_read(number=42), issue_read(pull_request={}), issue_read(state="merged"),
                   issue_read(title=None), issue_read(user=None), issue_read(labels=[{}]), issue_read(edits={"number": 42}),
                   issue_read([issue_event("closed", 0, via={"name": "an App"})]), issue_read([issue_event("closed", 0, created_at="yesterday")]),
                   issue_read(types=[{"__typename": "LabeledEvent", "createdAt": minute(0)}]),
                   issue_read(types=[{"__typename": ["IssueTypeAddedEvent"], "createdAt": minute(0)}])]
        # A key GraphQL left out is never read as null.
        refused += [edits(issue + (key,)) for key in ("lastEditedAt", "updatedAt", "number", "timelineItems")]
        refused += [edits(issue + ("timelineItems", "pageInfo", "hasNextPage")),
                    issue_read(types=[{"__typename": "IssueTypeChangedEvent", "createdAt": minute(0), "issueType": None}])]
        # A next page that is no boolean, edits answered other than 200, an answer that is no object where one is asked,
        # and labels or assignees that are no list, or no objects, are no answer, never none (issue 973).
        refused += [issue_read(edits={"timelineItems": {"pageInfo": {"hasNextPage": more}, "nodes": []}}) for more in (None, 0)]
        for status in (502, 206):
            refused.append(issue_read())
            refused[-1][2]["response"]["status"] = status
        unissued, unrepo, listed = issue_read(), issue_read(), issue_read()
        unissued[2]["response"]["body"]["data"]["repository"]["issue"] = None
        unrepo[2]["response"]["body"]["data"]["repository"] = None
        listed[2]["response"]["body"]["data"]["repository"] = ["issue"]
        refused += [unissued, unrepo, listed, issue_read(labels=None), issue_read(assignees=None), issue_read(labels={}), issue_read(assignees={}),
                    issue_read(labels=["kernel"]), issue_read(assignees=["don-petry"])]
        # So is a key REST's issue left out that the facts rest on; an empty body is null, and read.
        for key in ("type", "body", "title", "updated_at", "performed_via_github_app"):
            left_out = issue_read()
            del left_out[0]["response"]["body"][key]
            refused.append(left_out)
        for at, found in enumerate(refused):
            with self.assertRaises(github.Unanswered, msg=at):
                self.read(found)

    def test_an_issue_that_changed_while_it_was_read_is_refused(self):
        for edits, issue in (("2026-10-11T11:00:01Z", UPDATED), (UPDATED, "2026-10-11T11:00:01Z")):
            with self.assertRaises(facts.Moved):
                self.read(issue_read(edits={"updatedAt": edits}, updated_at=issue, closing=[linked_read(updated=edits)]))
        # Or while its pull requests were read, its last read newer or older than its first (issue 972).
        for last in ("2026-10-11T11:00:01Z", "2026-10-11T10:59:59Z"):
            moved = issue_read()
            moved[-1]["response"]["body"] = dict(moved[-1]["response"]["body"], updated_at=last)
            with self.assertRaises(facts.Moved, msg=last):
                self.read(moved)

    def test_the_controllers_tracking_issue_is_told_at_its_first_read_by_its_opener_and_its_body(self):  # decision 0233
        record = {"pass": "p_01JA7Q", "now": "2026-10-11T10:00:00Z", "release": "factory/v0.3.1"}
        body = effects.rendered(record, ["write_failed"])
        app, mine = {"login": CONTROLLER_APP[0], "id": CONTROLLER_APP[1], "type": CONTROLLER_APP[2]}, CONTROLLER_APP[1:]

        def read(exchanges, controller=mine):
            router = Router(github.Replay(exchanges), {"don-petry": "admin", "stranger": "read"})
            accounts = timeline.Accounts(router, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]})
            return issues.read(router, "o/r", 41, accounts, lambda: self.NOW, identities=IDENTITIES, earlier=[], controller=controller)[0]
        # Opened by the Controller's App with the body its write step writes, whenever that was: it is refused at its
        # first read, and nothing more is asked, its timeline among them (the replay holds the first read alone).
        with self.assertRaises(issues.Tracking):
            read(issue_read(user=app, body=body)[:1])
        self.assertTrue(effects.causes_of(body) == ["write_failed"] and issues.tracking({"user": app, "body": body}, mine))
        # So is one whose body lists no cause, as the write step writes one once its causes have cleared (Muse).
        empty = effects.rendered(record, [])
        self.assertTrue(effects.causes_of(empty) == [] and issues.tracking({"user": app, "body": empty}, mine))
        # The App's issue with any other body is a Work item, a follow-on a Role opens among them, and so is one whose
        # body anyone edited; and that body on a person's issue, another App's, or an account of the App's id that is no
        # Bot. With no App named, none is the tracking issue. Each is read whole, as any issue is.
        for change, controller in ((dict(user=app), mine), (dict(user=app, body=body + "More.\n"), mine),
                                   (dict(body=body), mine),
                                   (dict(user={"login": "dependabot[bot]", "id": 99, "type": "Bot"}, body=body), mine),
                                   (dict(user={"login": "stranger", "id": CONTROLLER_APP[1], "type": "User"}, body=body), mine),
                                   (dict(user=app, body=body), None)):
            self.assertEqual(read(issue_read(**change), controller)["item"]["number"], 41, change)
        # An opener that cannot be read refuses the issue at the test itself: it is never served for want of it.
        for user in (None, {"login": CONTROLLER_APP[0], "id": CONTROLLER_APP[1]}, dict(app, id=str(CONTROLLER_APP[1]))):
            with self.assertRaises(github.Unanswered, msg=user):
                issues.tracking({"user": user, "body": body}, mine)
            with self.assertRaises(github.Unanswered, msg=user):
                read(issue_read(user=user, body=body)[:1])
        # So does a body left out of the App's issue: never read as null (Kimi).
        with self.assertRaises(github.Unanswered):
            issues.tracking({"user": app}, mine)

    def test_the_issues_own_facts_hold_to_the_schema_with_its_linked_pull_requests(self):
        from kernel import issue
        from tests.support import CONFIG
        from tools.jsonschema_lite import validate
        types = [{"__typename": "IssueTypeAddedEvent", "createdAt": minute(-50), "issueType": {"name": "Bug"}},
                 {"__typename": "IssueTypeChangedEvent", "createdAt": minute(-40), "prevIssueType": {"name": "Bug"},
                  "issueType": {"name": "Task"}},
                 {"__typename": "IssueTypeRemovedEvent", "createdAt": minute(-30), "issueType": {"name": "Task"}}]
        sent, seen = [], []

        class Counted:
            def send(self, req):
                sent.append(req)
                return router.send(req)
        router = Router(github.Replay(issue_read(types=types, type=None)), {"don-petry": "admin"})
        f = self.read(None, transport=Counted(), clock=lambda: seen.append(len(sent)) or self.NOW)
        self.assertEqual(validate(f, issues.SCHEMA), [])
        # The reads, each asking what the facts need, written out; the time is taken after the last.
        self.assertEqual([r["path"] for r in sent], ["/repos/o/r/issues/41", "/repos/o/r/issues/41/timeline?per_page=100",
                                                     "/graphql", "/repos/o/r/collaborators/don-petry/permission",
                                                     "/graphql", "/repos/o/r/issues/41"])
        query = " ".join(sent[2]["body"]["query"].split())
        for need in ("nameWithOwner", "issue(number: $number) { number updatedAt lastEditedAt",
                     "itemTypes: [ISSUE_TYPE_ADDED_EVENT, ISSUE_TYPE_CHANGED_EVENT, ISSUE_TYPE_REMOVED_EVENT]",
                     "pageInfo { hasNextPage }", "__typename", "... on IssueTypeAddedEvent { createdAt issueType { name } }",
                     "... on IssueTypeChangedEvent { createdAt prevIssueType { name } issueType { name } }",
                     "... on IssueTypeRemovedEvent { createdAt issueType { name } }"):
            self.assertIn(need, query)
        self.assertEqual(seen, [len(sent)])
        # No pull request names it: the list read is empty and whole (adapters/linked.py).
        self.assertEqual(sent[4]["body"]["query"], linked.QUERY)
        # With no opener given, the work branch cannot be named: not told, never read as no branch (issue 1059).
        self.assertEqual((f["linked"], f["branch_head"], f["complete"]),
                         ([], None, {"timeline": True, "linked": True, "runs": True, "branch": False}))
        self.assertEqual((f["type"], f["label_names"], f["assignees"]), (None, ["kernel"], ["don-petry"]))
        self.assertEqual(f["type_events"], [{"from": None, "to": "Bug", "at": minute(-50)},
                                            {"from": "Bug", "to": "Task", "at": minute(-40)},
                                            {"from": "Task", "to": None, "at": minute(-30)}])
        # The content is the title and the body, each apart, an empty body as none, and nothing else.
        content = lambda **change: self.read(issue_read(**change))["content_id"]
        self.assertEqual(f["content_id"], "sha256:" + hashlib.sha256(b'["A title", "A body"]').hexdigest())
        self.assertNotEqual(content(title="A ", body="B"), content(title="A", body=" B"))
        self.assertEqual(content(body=None), content(body=""))
        self.assertEqual(content(updated_at="2026-10-11T11:30:00Z", edits={"updatedAt": "2026-10-11T11:30:00Z"},
                                 last=minute(-30)), f["content_id"])
        # An issue with no labels and no one assigned is read so.
        bare = self.read(issue_read(labels=[], assignees=[]))
        self.assertEqual((bare["label_names"], bare["assignees"]), ([], []))
        # The Kernel reads them as an issue's facts, whole; with its linked pull requests read short, it defers.
        self.assertIsNotNone(issue.derive(f, [], CONFIG)["state"])
        deferred = issue.derive(dict(f, complete=dict(f["complete"], linked=False)), [], CONFIG)
        self.assertEqual((deferred["state"], deferred["reason"], deferred["evidence"]), (None, "facts_incomplete", ["linked"]))
        # The port hands the linked read the pass records it was given: with those not read, they are not whole.
        self.assertEqual(self.read(issue_read(), earlier=None)["complete"], {"timeline": True, "linked": False, "runs": True,
                                                                                    "branch": False})
        with self.assertRaises(github.Unanswered):
            self.read(issue_read(), clock=lambda: "noon")


def pull_read(number, base="main", default="main", opened=-30, merged=None, closed=None, draft=False, user=PERSON,
              files=1, sha=None, head_repo=1, created=None, repo="o/r") -> dict:
    """REST's read of pull request `number` of `repo`; times in minutes after ten."""
    login, ident, typed = user
    body = {"number": number, "state": "closed" if closed is not None else "open", "draft": draft,
            "created_at": created or minute(opened), "merged_at": None if merged is None else minute(merged),
            "closed_at": None if closed is None else minute(closed), "changed_files": files, "merge_commit_sha": sha,
            "user": {"login": login, "id": ident, "type": typed},
            "head": {"sha": "a" * 40, "ref": "work", "repo": {"id": head_repo}},
            "base": {"ref": base, "repo": {"id": 1, "full_name": repo, "default_branch": default}}}
    return rest_answer("/repos/%s/pulls/%d" % (repo, number), body)


def pull_timeline(number, events=(), more=False, repo="o/r") -> dict:
    return rest_answer("/repos/%s/issues/%d/timeline?per_page=100" % (repo, number), list(events),
                       '<https://x>; rel="next"' if more else "")


def ref(*numbers, repo="o/r") -> list:
    return [(n, repo) for n in numbers]


def closed_by(m: int, number=None, oid=None, repo="o/r") -> dict:
    """A close on the issue's GraphQL timeline, its closer a pull request by repository and number, as the queue's squash
    named one (trials/P-67.json), or a commit, or none."""
    closer = None
    if number is not None:
        closer = {"__typename": "PullRequest", "number": number, "repository": {"nameWithOwner": repo}}
    elif oid is not None:
        closer = {"__typename": "Commit", "oid": oid}
    return {"__typename": "ClosedEvent", "createdAt": minute(m), "closer": closer}


def link(kind: str, m: int, number: int, repo="o/r", typed="PullRequest") -> dict:
    """A link by hand or an unlinking on the issue's timeline, its pull request the subject, as P-33 and P-46 asked it."""
    return {"__typename": kind, "createdAt": minute(m),
            "subject": {"__typename": typed, "number": number, "repository": {"nameWithOwner": repo}}}


class Linked(unittest.TestCase):
    """The pull requests that close an issue (decisions 0028, 0141)."""

    def accounts(self, router):
        return timeline.Accounts(router, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]})

    def listed(self, exchanges, began=CREATED, repo="o/r", number=41, updated=UPDATED) -> tuple:
        router = Router(github.Replay(exchanges), {"don-petry": "admin", "stranger": "read"})
        return linked.listing(router, repo, number, updated, began, IDENTITIES, self.accounts(router), {})[:2]

    def read(self, exchanges, earlier=()) -> tuple:
        """The linked pull requests as the port reads them, `(number, keyword, spans)` each, and whether whole."""
        router = Router(github.Replay(exchanges), {"don-petry": "admin", "stranger": "read"})
        found, whole, _, _ = linked.read(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router),
                                         None if earlier is None else list(earlier))
        return [(p["number"], p["keyword"], p["keyword_spans"]) for p in found], whole

    def test_only_a_pull_request_to_the_default_branch_is_listed_as_linked(self):  # P-33, P-69, decisions 0028, 0236
        # 8 is to another base, which carries no closing reference (P-33), and 9 was linked by hand and unlinked: neither
        # is listed, and the list is whole.
        def listing(*hand):
            return self.listed([
                linked_read(ref(7, 8), list(hand) + [link("ConnectedEvent", 5, 10)]),
                pull_read(7), pull_timeline(7), pull_read(8, base="trial"), pull_read(9, base="trial"), pull_read(10),
                pull_timeline(10)])
        found, whole = listing(link("ConnectedEvent", 1, 9), link("DisconnectedEvent", 2, 9))
        self.assertEqual([(p["number"], p["keyword"], p["link_events"]) for p in found],
                         [(7, True, []), (10, False, [{"action": "connected", "at": minute(5)}])])
        self.assertTrue(whole)
        # 9 linked by hand now, on another base, keeps its link there (trials/P-69.json): it is not listed, and the list
        # is not whole, since it could have been linked before any pass saw it (decision 0236). The last of its links
        # and unlinkings is read, never the first.
        for hand in ([link("ConnectedEvent", 1, 9)], [link("DisconnectedEvent", 1, 9), link("ConnectedEvent", 2, 9)]):
            found, whole = listing(*hand)
            self.assertEqual(([p["number"] for p in found], whole), ([7, 10], False), hand)
        self.assertEqual(listing(link("DisconnectedEvent", 2, 9))[1], True)
        # As P-69 recorded it, the pull request linked by hand on another base is still among the references (Muse).
        found, whole = self.listed([linked_read(ref(7, 9), [link("ConnectedEvent", 1, 9)]), pull_read(7), pull_timeline(7),
                                    pull_read(9, base="trial")])
        self.assertEqual(([p["number"] for p in found], whole), ([7], False))
        # Merged or closed on another base, as a stacked pull request is, it still leaves the list not whole until it is
        # unlinked, as record 0236's cost row says (Muse).
        for done in (dict(merged=20, closed=20), dict(closed=20)):
            found, whole = self.listed([linked_read(ref(7), [link("ConnectedEvent", 1, 9)]), pull_read(7), pull_timeline(7),
                                        pull_read(9, base="trial", **done)])
            self.assertEqual(([p["number"] for p in found], whole), ([7], False), done)
        # In the same second, the timeline's order says which came last, never the time (Astra).
        self.assertEqual(listing(link("DisconnectedEvent", 2, 9), link("ConnectedEvent", 2, 9))[1], False)
        self.assertEqual(listing(link("ConnectedEvent", 2, 9), link("DisconnectedEvent", 2, 9))[1], True)
        # The default branch is the repo's, whatever its name: where it is `trunk`, one to `main` is to another base
        # (issue 970).
        found, whole = self.listed([linked_read(ref(7, 8)), pull_read(7, base="trunk", default="trunk"), pull_timeline(7),
                                    pull_read(8, default="trunk")])
        self.assertEqual(([p["number"] for p in found], whole), ([7], True))
        # A base or default branch that cannot be read is refused, never left out.
        held = pull_read(7)
        held["response"]["body"]["base"]["repo"] = "o/r"
        for broken in (pull_read(7, default=None), pull_read(7, base=""), held):
            with self.assertRaises(github.Unanswered):
                self.listed([linked_read(ref(7)), broken])

    def test_a_closer_of_the_present_life_is_listed_whatever_its_references(self):  # P-33, P-46, P-67
        # The life began at 10:10. 12 closed the issue in it, its reference edited out since (trials/P-46.json); 13 in a
        # life before, not read whatever its base; 14's merge commit closed it at 10:30; a commit's close of a past life
        # is passed over.
        began = minute(10)
        found, whole = self.listed([
            linked_read(ref(14), [closed_by(3, 12), closed_by(5, 13), closed_by(8, oid="c" * 40), closed_by(20, 12),
                                  closed_by(30, oid="b" * 40)]),
            pull_read(12, merged=19, closed=19), pull_timeline(12),
            pull_read(14, merged=29, closed=29, sha="b" * 40), pull_timeline(14)], began)
        self.assertEqual([(p["number"], p["keyword"], p["closed_issue_at"]) for p in found],
                         [(12, False, minute(20)), (14, True, minute(30))])
        self.assertTrue(whole)
        # A commit closer with no id is refused, never matched to a merge that names none.
        no_id = {"__typename": "ClosedEvent", "createdAt": minute(30), "closer": {"__typename": "Commit", "oid": None}}
        with self.assertRaises(github.Unanswered):
            self.listed([linked_read(ref(14), [no_id]), pull_read(14, merged=29, closed=29), pull_timeline(14)], began)
        # A commit closer of this life that no listed pull request merged may be one whose reference an edit took out;
        # a closer of another repo cannot be listed by its number: neither is the whole.
        _, short = self.listed([linked_read((), [closed_by(30, oid="d" * 40)])], began)
        self.assertFalse(short)
        _, short = self.listed([linked_read((), [closed_by(30, 12, repo="a/fork")])], began)
        self.assertFalse(short)
        # Nor is the commit's close credited to a listed pull request whose merge is another commit.
        found, short = self.listed([linked_read(ref(14), [closed_by(30, oid="d" * 40)]),
                                    pull_read(14, merged=29, closed=29, sha="b" * 40), pull_timeline(14)], began)
        self.assertEqual(([p["closed_issue_at"] for p in found], short), ([None], False))
        # Nor where the two merges share only a short prefix: the whole id is compared.
        found, short = self.listed([linked_read(ref(14), [closed_by(30, oid="abcdef0" + "1" * 33)]),
                                    pull_read(14, merged=29, closed=29, sha="abcdef0" + "2" * 33), pull_timeline(14)], began)
        self.assertEqual(([p["closed_issue_at"] for p in found], short), ([None], False))
        # A closer that names no type, or a type that is no name, is a read that failed, in any life, never a person's
        # close; so is a commit closer whose id is no string, even one whose digits would spell one.
        for m in (20, 5):
            for typed in (None, False, 0, ""):
                untyped = {"__typename": "ClosedEvent", "createdAt": minute(m), "closer": {"__typename": typed}}
                with self.assertRaises(github.Unanswered):
                    self.listed([linked_read((), [untyped])], began)
        numeric = {"__typename": "ClosedEvent", "createdAt": minute(30), "closer": {"__typename": "Commit", "oid": int("1" * 40)}}
        with self.assertRaises(github.Unanswered):
            self.listed([linked_read((), [numeric])], began)
        # One that cannot be listed, of a life before, is passed over, however often the timeline is read: a closer of
        # another repo or another kind, a commit's that no listed pull request merged or that has no id. In the second
        # the life began, it is of it.
        kind = lambda m: {"__typename": "ClosedEvent", "createdAt": minute(m), "closer": {"__typename": "ProjectV2"}}
        no_oid = lambda m: {"__typename": "ClosedEvent", "createdAt": minute(m), "closer": {"__typename": "Commit", "oid": None}}
        absent = {"__typename": "ClosedEvent", "createdAt": minute(5), "closer": {"__typename": "Commit"}}
        for past in (closed_by(5, 12, repo="a/fork"), kind(5), closed_by(5, oid="d" * 40), no_oid(5), absent):
            self.assertEqual(self.listed([linked_read(ref(7), [past]), pull_read(7), pull_timeline(7)], began)[1], True, past)
            # Passed over, it leaves a list read short as short.
            self.assertEqual(self.listed([linked_read(ref(7), [past], total=2), pull_read(7), pull_timeline(7)], began)[1],
                             False, past)
        for now in (closed_by(10, 12, repo="a/fork"), kind(10)):
            self.assertEqual(self.listed([linked_read((), [now])], began), ([], False), now)
        with self.assertRaises(github.Unanswered):
            self.listed([linked_read((), [no_oid(10)])], began)
        # Nor is one whose merge is that of a pull request to another base, or of one not merged; and a pull request's
        # close is the first of this life, its own or its merge commit's, of which the first is read.
        for pr in (pull_read(15, base="trial", merged=29, closed=29, sha="e" * 40), pull_read(15, sha="e" * 40),
                   pull_read(15, closed=29, sha="e" * 40)):
            _, short = self.listed([linked_read(ref(15), [closed_by(30, oid="e" * 40)]), pr, pull_timeline(15)], began)
            self.assertFalse(short)
        found, _ = self.listed([linked_read(ref(14), [closed_by(20, 14), closed_by(30, oid="b" * 40)]),
                                pull_read(14, merged=19, closed=19, sha="b" * 40), pull_timeline(14)], began)
        self.assertEqual(found[0]["closed_issue_at"], minute(20))
        for closes, first in (([closed_by(20, 14), closed_by(15, oid="b" * 40)], 15), ([closed_by(5, 14), closed_by(30, oid="b" * 40)], 30),
                              ([closed_by(15, oid="b" * 40), closed_by(30, oid="b" * 40)], 15)):
            found, _ = self.listed([linked_read(ref(14), closes), pull_read(14, merged=4, closed=4, sha="b" * 40),
                                    pull_timeline(14)], began)
            self.assertEqual(found[0]["closed_issue_at"], minute(first), closes)
        # One that closed it twice in the present life closed it at the first; one that closed it twice in a life before
        # alone, at the first of those (issue 970).
        found, _ = self.listed([linked_read((), [closed_by(20, 12), closed_by(25, 12)]), pull_read(12, merged=19, closed=19),
                                pull_timeline(12)], began)
        self.assertEqual([p["closed_issue_at"] for p in found], [minute(20)])
        found, _ = self.listed([linked_read(ref(12), [closed_by(2, 12), closed_by(5, 12)]), pull_read(12, merged=1, closed=1),
                                pull_timeline(12)], began)
        self.assertEqual([p["closed_issue_at"] for p in found], [minute(2)])
        # A person's close names no closer, and is passed over; a pull request that closed it in a life before alone is
        # not read, whatever its base.
        self.assertEqual(self.listed([linked_read(ref(7), [closed_by(12)]), pull_read(7), pull_timeline(7)], began)[1], True)
        self.assertEqual(self.listed([linked_read((), [closed_by(5, 13)])], began), ([], True))
        # A close in the very second the life began is of it, a pull request's or a commit's.
        found, _ = self.listed([linked_read((), [closed_by(2, 16), closed_by(10, 16)]),
                                pull_read(16, merged=9, closed=9), pull_timeline(16)], began)
        self.assertEqual([(p["number"], p["closed_issue_at"]) for p in found], [(16, minute(10))])
        found, _ = self.listed([linked_read((), [closed_by(10, 16), closed_by(30, oid="b" * 40)]),
                                pull_read(16, merged=9, closed=9, sha="b" * 40), pull_timeline(16)], began)
        self.assertEqual([(p["number"], p["closed_issue_at"]) for p in found], [(16, minute(10))])
        self.assertFalse(self.listed([linked_read((), [closed_by(10, oid="d" * 40)])], began)[1])
        # A closer of this life to another base is no link, and could be one; a closer of another kind, or a merge commit
        # two pull requests name, cannot be told: none is the whole.
        found, short = self.listed([linked_read((), [closed_by(20, 12)]), pull_read(12, base="trial", merged=19, closed=19)], began)
        self.assertEqual((found, short), ([], False))
        other = {"__typename": "ClosedEvent", "createdAt": minute(20), "closer": {"__typename": "ProjectV2"}}
        self.assertEqual(self.listed([linked_read((), [other])], began), ([], False))
        _, short = self.listed([linked_read(ref(14, 15), [closed_by(30, oid="b" * 40)]),
                                pull_read(14, merged=29, closed=29, sha="b" * 40), pull_timeline(14),
                                pull_read(15, merged=29, closed=29, sha="b" * 40), pull_timeline(15)], began)
        self.assertFalse(short)

    def test_the_queues_squash_and_a_link_by_hand_are_read_as_their_trials_recorded_them(self):  # P-67, P-61
        # trials/P-67.json: the queue squashed 114, whose description closes issue 118. The references list 114, and the
        # close, three seconds after the merge, names it the closer by repository and number. The trial asked no kind of
        # the event and kept a part of the pull request's own read; the rest is this test's, as the port asks it.
        repo = canary()
        issue, merged = body("P-67", 5), body("P-67", 4)
        refs = [(n["number"], repo) for n in body("P-67", 8)["data"]["repository"]["issue"]["closedByPullRequestsReferences"]["nodes"]]
        close = body("P-67", 10)["data"]["repository"]["a"]["timelineItems"]["nodes"][0]
        own = pull_read(114, repo=repo, closed=0, base=merged["base"]["ref"])
        own["response"]["body"].update({k: merged[k] for k in ("state", "merged_at", "closed_at", "merge_commit_sha")})
        found, whole = self.listed([linked_read(refs, [dict(close, __typename="ClosedEvent")], updated=issue["updated_at"],
                                                repo=repo, number=118), own, pull_timeline(114, repo=repo)],
                                   repo=repo, number=118, updated=issue["updated_at"])
        self.assertEqual([(p["number"], p["keyword"], p["merged_at"], p["closed_issue_at"]) for p in found],
                         [(114, True, "2026-11-13T13:06:32Z", "2026-11-13T13:06:35Z")])
        self.assertTrue(whole)
        # The port asks the references as the trial did, closed pull requests among them, 25 at most and 100 events: a
        # replay answers the query the port sends, so only this holds it (issue 970).
        asked = exchanges("P-67")[8]["request"]["body"]["query"]
        arguments = re.search(r"closedByPullRequestsReferences\(first:\d+,([^)]*)\)", asked).group(1)
        self.assertEqual(arguments, "includeClosedPrs:true")
        sent = re.sub(r"\s", "", linked.QUERY)
        self.assertIn("closedByPullRequestsReferences(first:25,%s)" % arguments, sent)
        self.assertIn("REFERENCED_EVENT],first:100)", sent)
        # trials/P-61.json: 120 linked to issue 123 by hand, unlinked and linked again, then merged, which closed the
        # issue and named 120 the closer; the pull request's references name the issue. The trial asked neither the
        # subject's repository nor the closer's, which the port asks: those are this test's.
        last = body("P-61", 10)["data"]["repository"]
        self.assertEqual(last["pullRequest"]["closingIssuesReferences"]["nodes"], [{"number": 123}])
        events = [dict(e, **{k: dict(e[k], repository={"nameWithOwner": repo}) for k in ("subject", "closer") if k in e})
                  for e in last["issue"]["timelineItems"]["nodes"] if not e["__typename"].startswith("IssueType")]
        own = pull_read(120, repo=repo, closed=0)
        own["response"]["body"].update(merged_at=last["pullRequest"]["mergedAt"], closed_at=last["pullRequest"]["closedAt"])
        (found,), whole = self.listed([linked_read(ref(120, repo=repo), events, repo=repo, number=123), own,
                                       pull_timeline(120, repo=repo)], repo=repo, number=123)
        self.assertEqual((found["keyword"], found["closed_issue_at"], found["link_events"]),
                         (True, "2026-11-13T13:16:14Z", [{"action": "connected", "at": "2026-11-13T13:09:50Z"},
                                                         {"action": "disconnected", "at": "2026-11-13T13:09:59Z"},
                                                         {"action": "connected", "at": "2026-11-13T13:10:12Z"}]))
        self.assertTrue(whole)

    def test_a_linked_drafts_flag_at_a_time_undoes_its_later_changes(self):  # P-33, 0141
        # trials/P-33.json: 37 a draft from its opening, with no event; 38 marked ready, converted and marked ready again.
        recorded = exchanges("P-33")[0]["response"]["body"]["data"]["repository"]
        named = {"ReadyForReviewEvent": "ready_for_review", "ConvertToDraftEvent": "convert_to_draft"}
        rest = lambda pr: [dict(issue_event(named[n["__typename"]], 0), created_at=n["createdAt"])
                           for n in pr["timelineItems"]["nodes"]]
        draft, opened = recorded["draft"], recorded["open"]
        found, _ = self.listed([
            linked_read(ref(37, 38)),
            pull_read(37, draft=draft["isDraft"], created=draft["createdAt"]), pull_timeline(37, rest(draft)),
            pull_read(38, draft=opened["isDraft"], created=opened["createdAt"]), pull_timeline(38, rest(opened))])
        left, changed = found
        self.assertEqual((left["draft"], left["draft_events"]), (True, []))
        self.assertEqual(changed["draft_events"], [{"action": "ready_for_review", "at": "2026-10-20T21:15:03Z"},
                                                   {"action": "converted_to_draft", "at": "2026-10-20T21:15:04Z"},
                                                   {"action": "ready_for_review", "at": "2026-10-20T21:15:06Z"}])
        # Its flag at a time, read either way in a change's own second: a draft at :03 and :06, as before each change.
        self.assertEqual([linked.draft_at(changed, "2026-10-20T21:15:%02dZ" % s) for s in (2, 3, 4, 5, 6, 7)],
                         [True, True, True, True, True, False])
        self.assertEqual([linked.draft_at(left, "2026-10-20T21:15:%02dZ" % s) for s in (2, 7)], [True, True])
        # A draft now, marked ready and converted since, was none between; converted and marked ready in one second, it was
        # a draft at a moment of that second.
        back = [{"action": "ready_for_review", "at": minute(1)}, {"action": "converted_to_draft", "at": minute(5)}]
        self.assertEqual([linked.draft_at({"draft": True, "draft_events": back}, minute(m)) for m in (0, 3, 6)], [True, False, True])
        both = [{"action": "converted_to_draft", "at": minute(1)}, {"action": "ready_for_review", "at": minute(1)}]
        self.assertTrue(linked.draft_at({"draft": False, "draft_events": both}, minute(1)))

    def test_a_linked_pull_requests_own_facts_are_read_as_a_pull_requests_are(self):
        # 5, the Controller's App's, named, merged with no file changed; closed by an App with the Maintainer's token,
        # reopened by a stranger and closed by its merge; labelled by an App with the Maintainer's token. 6, a stranger's
        # from a fork, open, linked by hand and unlinked.
        app = {"kind": "app", "name": "don-petry", "can_write": False}
        stranger = {"kind": "human", "name": "stranger", "can_write": False}
        writer = {"kind": "human", "name": "don-petry", "can_write": True}
        events = [issue_event("labeled", 1, PERSON, {"id": 9}, label={"name": "factory:hold"}), issue_event("commented", 2),
                  issue_event("closed", 5, PERSON, {"id": 9}), issue_event("reopened", 6, STRANGER),
                  issue_event("merged", 9), issue_event("closed", 9)]
        found, whole = self.listed([
            linked_read(ref(5), [link("ConnectedEvent", 2, 6), link("DisconnectedEvent", 3, 6)]),
            pull_read(5, user=CONTROLLER_APP, merged=9, closed=9, files=0), pull_timeline(5, events),
            pull_read(6, user=STRANGER, head_repo=2, files=3), pull_timeline(6)])
        self.assertTrue(whole)
        self.assertEqual(found, [
            {"number": 5, "class": "agent", "opener": {"kind": "app", "name": CONTROLLER_APP[0], "can_write": False},
             "open": False, "draft": False, "opened_at": minute(-30), "merged_at": minute(9), "closed_at": minute(9),
             "empty": True, "label_events": [{"label": "factory:hold", "action": "labeled", "by": app, "at": minute(1)}],
             "closed_issue_at": None, "draft_events": [], "link_events": [], "keyword": True, "keyword_spans": [],
             "close_events": [{"action": "closed", "by": app, "at": minute(5)},
                              {"action": "reopened", "by": stranger, "at": minute(6)},
                              {"action": "closed", "by": writer, "at": minute(9)}]},
            {"number": 6, "class": "outside", "opener": stranger, "open": True, "draft": False, "opened_at": minute(-30),
             "merged_at": None, "closed_at": None, "empty": False, "label_events": [], "closed_issue_at": None,
             "draft_events": [], "link_events": [{"action": "connected", "at": minute(2)},
                                                 {"action": "disconnected", "at": minute(3)}],
             "keyword": False, "keyword_spans": [], "close_events": []}])
        # One closed without a merge reads no merge, whatever its close.
        (closed,), _ = self.listed([linked_read(ref(6)), pull_read(6, closed=9), pull_timeline(6)])
        self.assertEqual((closed["open"], closed["merged_at"], closed["closed_at"]), (False, None, minute(9)))
        # Each one's timeline is read to ten pages at most, as the issue's is: a tenth that names an eleventh leaves the
        # list not whole, and the eleventh is never asked (decision 0234).
        for last, want in ((False, True), (True, False)):
            pages = [pull_timeline(5, [issue_event("commented", 1)], more=True)] + [
                rest_answer("/repos/o/r/issues/5/timeline?per_page=100&page=%d" % n, [issue_event("commented", n)],
                            '<https://x>; rel="next"' if n < 10 or last else "") for n in range(2, 11)]
            router = Router(github.Replay([linked_read(ref(5)), pull_read(5)] + pages), {"don-petry": "admin"})
            found, whole, _, cut = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
            self.assertEqual(([e["number"] for e in found], whole, cut), ([5], want, not want), last)
        # Twenty-five pull requests to read are read; a twenty-sixth leaves none read, the list not whole and cut, so the
        # issue calls a person; within the bound one not whole is read on, so its keywords are seen (decisions 0234, 0186).
        many = lambda count: [linked_read(ref(*range(1, count + 1)))] + sum(
            ([pull_read(n), pull_timeline(n)] for n in range(1, count + 1)), [])
        router = Router(github.Replay(many(25)), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual((len(got[0]), got[1], got[3]), (25, True, False))
        router = Router(github.Replay(many(26)[:1]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual((got[0], got[1], got[3]), ([], False, True))
        self.assertEqual(linked.CANDIDATES, 25)
        # Pull requests linked by hand count toward the bound as referenced ones do (Muse).
        router = Router(github.Replay([linked_read((), [link("ConnectedEvent", 1, n) for n in range(1, 27)])]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual((got[0], got[1], got[3]), ([], False, True))
        # A pull request a pass saw with its keyword counts toward the bound as a referenced one does (Astra).
        router = Router(github.Replay([linked_read(ref(*range(1, 26)))]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router),
                             {26: [{"seen_at": minute(1), "gone_at": None}]})
        self.assertEqual((got[0], got[1], got[3]), ([], False, True))
        # So does a closer of the present life that no reference names now; one of a life before counts nothing (issue 1179).
        # The answers past the bound are there to be asked, so a read past it is told by what it lists and asks.
        replay = github.Replay([linked_read(ref(*range(1, 26)), [closed_by(15, 26)])] + many(25)[1:]
                               + [pull_read(26), pull_timeline(26)])
        router = Router(replay, {})
        got = linked.listing(router, "o/r", 41, UPDATED, minute(10), IDENTITIES, self.accounts(router), {})
        self.assertEqual((got[0], got[1], got[3], len(replay._left)), ([], False, True, 52))
        # A closer a reference names too is one pull request, counted once.
        router = Router(github.Replay([linked_read(ref(*range(1, 26)), [closed_by(15, 25)])] + many(25)[1:]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, minute(10), IDENTITIES, self.accounts(router), {})
        self.assertEqual((len(got[0]), got[3]), (25, False))
        router = Router(github.Replay([linked_read(ref(*range(1, 26)), [closed_by(5, 26)])] + many(25)[1:]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, minute(10), IDENTITIES, self.accounts(router), {})
        self.assertEqual((len(got[0]), got[1], got[3]), (25, True, False))
        # One pull request's timeline cut, another's whole: both are read and listed, the list cut (Astra).
        cut_pages = [pull_timeline(5, [issue_event("commented", 1)], more=True)] + [
            rest_answer("/repos/o/r/issues/5/timeline?per_page=100&page=%d" % n, [issue_event("commented", n)],
                        '<https://x>; rel="next"') for n in range(2, 11)]
        router = Router(github.Replay([linked_read(ref(5, 7)), pull_read(5)] + cut_pages + [pull_read(7), pull_timeline(7)]),
                        {"don-petry": "admin"})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual(([e["number"] for e in got[0]], got[1], got[3]), ([5, 7], False, True))
        # More references than the read's one page holds, or more of the issue's timeline, are cut too (Claude): the list
        # is not whole and the issue calls a person; those read are read on.
        router = Router(github.Replay([linked_read(ref(*range(1, 26)), total=26)] + many(25)[1:]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual((len(got[0]), got[1], got[3]), (25, False, True))
        router = Router(github.Replay([linked_read(ref(1, 2, 3), [crossed("Issue")] * 100, more=True)] + many(3)[1:]), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual(([e["number"] for e in got[0]], got[1], got[3]), ([1, 2, 3], False, True))
        # A page not full that says there is more is a read short, not a bound: not whole, and not cut.
        for found in (linked_read(ref(1, 2, 3), total=4), linked_read(ref(1, 2, 3), more=True)):
            router = Router(github.Replay([found] + many(3)[1:]), {})
            got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
            self.assertEqual(([e["number"] for e in got[0]], got[1], got[3]), ([1, 2, 3], False, False))
        short = many(3)
        short[0] = linked_read(ref(1, 2, 3), total=2)
        router = Router(github.Replay(short), {})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual(([e["number"] for e in got[0]], got[1], got[3]), ([1, 2, 3], False, False))
        # A count of files that cannot be read is refused.
        for files in (None, -1, True, False):
            with self.assertRaises(github.Unanswered, msg=files):
                self.listed([linked_read(ref(5)), pull_read(5, files=files), pull_timeline(5)])

    def test_a_pull_request_whose_keyword_a_pass_saw_stays_listed_after_an_edit_takes_it_out_and_no_other_does(self):  # 0186 (1)
        from kernel import issue
        # A pass listed 7 with its keyword and 8 with none, linked by hand then. The references name neither now, and no
        # link by hand is read: 7 is listed, with no keyword and the span that pass began, and 8 is not read at all.
        before = [seen_by(3, [(7, True, []), (8, False, [])])]
        found = self.read([linked_read(), pull_read(7), pull_timeline(7)], before)
        self.assertEqual(found, ([(7, False, [span(3)])], True))
        # The Kernel reads it as listed for something; with no span it would be listed for nothing.
        router = Router(github.Replay([linked_read(), pull_read(7), pull_timeline(7)]), {})
        (kept,), _, _, _ = linked.read(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), before)
        self.assertTrue(issue.readable_keyword(kept))
        self.assertFalse(issue.readable_keyword(dict(kept, keyword_spans=[])))
        # The pass after, whose record holds the span and the keyword gone, ends it; the pull request stays listed.
        later = [seen_by(6, [(7, False, [span(3)])])]
        self.assertEqual(self.read([linked_read(), pull_read(7), pull_timeline(7)], later), ([(7, False, [span(3, 6)])], True))
        # Each is given its own spans, and one still named is listed once, with its keyword and its span.
        two = [seen_by(3, [(7, True, [span(0, 2)]), (9, True, [])])]
        found, _ = self.read([linked_read(ref(9)), pull_read(7), pull_timeline(7), pull_read(9), pull_timeline(9)], two)
        self.assertEqual(found, [(7, False, [span(0, 2), span(3)]), (9, True, [span(3)])])
        # Once seen, it is read as any listed: to another base now it is left out and the list is not whole, as its
        # author may retarget it after a merge; and its timeline read short is not whole.
        self.assertEqual(self.read([linked_read(), pull_read(7, base="next")], before), ([], False))
        short = [linked_read(), pull_read(7), pull_timeline(7, more=True), rest_answer("/repos/o/r/issues/7/timeline?per_page=100&page=2", {})]
        self.assertEqual(self.read(short, before), ([(7, False, [span(3)])], False))
        # Pass records that could not be read give no time and could hide one once seen: the list is not whole.
        self.assertEqual(self.read([linked_read()], None), ([], False))

    def test_the_linked_pull_requests_are_whole_where_the_list_and_the_spans_were_read_whole(self):  # decision 0186
        # A pull request that names the issue is read, whole, with the spans the pass records give: none, where no pass
        # before this one listed it.
        named = lambda: [linked_read(ref(7)), pull_read(7), pull_timeline(7)]
        self.assertEqual(self.read([linked_read()]), ([], True))
        self.assertEqual(self.read(named()), ([(7, True, [])], True))
        self.assertEqual(self.read(named(), [seen_by(0), seen_by(3, [(7, True, [])])]), ([(7, True, [span(3)])], True))
        # Records not read give no time: not whole.
        self.assertEqual(self.read(named(), None), ([(7, True, [])], False))
        self.assertEqual(self.read([linked_read()], None), ([], False))
        # A list read short is not whole; the spans are still handed on.
        short = [linked_read(ref(7), total=2), pull_read(7), pull_timeline(7)]
        self.assertEqual(self.read(short, [seen_by(3, [(7, True, [])])]), ([(7, True, [span(3)])], False))
        # One named to another base is left out, and the list is whole.
        self.assertEqual(self.read([linked_read(ref(8)), pull_read(8, base="next")]), ([], True))
        # A broken chain is whole only where nothing names the issue now.
        broken = [seen_by(3, issues=[], alerts=["issue_apps_unreadable"])]
        self.assertEqual(self.read([linked_read((), [crossed("Issue")])], broken), ([], True))
        # Nor read short, or with a span listed.
        self.assertEqual(self.read([linked_read((), total=1)], broken), ([], False))
        self.assertEqual(self.read([linked_read((), more=True)], broken), ([], False))
        left = [seen_by(3, [(7, True, [])]), seen_by(6, issues=[], left_out=[{"item": KeywordSpans.ITEM, "code": "not_facts"}])]
        self.assertEqual(self.read([linked_read((), [crossed("Issue")]), pull_read(7), pull_timeline(7)], left),
                         ([(7, False, [span(3)])], False))
        ended = [seen_by(12, [(7, False, [span(3)])]), seen_by(15, issues=[], left_out=left[1]["left_out"])]
        self.assertEqual(self.read([linked_read(), pull_read(7), pull_timeline(7)], ended), ([(7, False, [span(3, 12)])], False))
        # What names it, which leaves the list whole where the chain is whole: a pull request's cross-reference, or one
        # of no source, a commit's, read or not, a reference, a link by hand, or a closer of any life or base, one that
        # cannot be listed among them.
        for named in ([linked_read((), [crossed()])], [linked_read((), [crossed(None)])], [linked_read((), [crossed("Commit")])],
                      [linked_read((), [crossed(), crossed("Issue")])], [linked_read((), [{"__typename": "CrossReferencedEvent", "source": None}])],
                      [linked_read((), [referenced()])], [linked_read((), [referenced(None)])],
                      [linked_read((), [crossed("Issue"), referenced()])],
                      [linked_read(ref(8)), pull_read(8, base="next")],
                      [linked_read((), [closed_by(-70, 13)])],
                      [linked_read((), [closed_by(-70, 13, repo="a/fork"), closed_by(-65)])], [linked_read((), [closed_by(-70, oid="d" * 40)])],
                      [linked_read((), [{"__typename": "ClosedEvent", "createdAt": minute(-70), "closer": {"__typename": "ProjectV2"}}])],
                      [linked_read((), [{"__typename": "ClosedEvent", "createdAt": minute(-70), "closer": {"__typename": "Commit", "oid": None}}])]):
            self.assertEqual((self.read(named, broken), self.read(named)), (([], False), ([], True)), named)
        # A link by hand now to another base names it too, and leaves the list not whole even where the chain is whole
        # (decision 0236).
        named = [linked_read((), [link("ConnectedEvent", 1, 8)]), pull_read(8, base="next")]
        self.assertEqual((self.read(named, broken), self.read(named)), (([], False), ([], False)))
        # A link by hand now to the default base names it as well: listed, and whole only where the chain is whole.
        named = [linked_read((), [link("ConnectedEvent", 1, 7)]), pull_read(7), pull_timeline(7)]
        self.assertEqual((self.read(named, broken), self.read(named)), (([(7, False, [])], False), ([(7, False, [])], True)))
        # A person's close names no closer, and so names nothing.
        self.assertEqual(self.read([linked_read((), [closed_by(-65)])], broken), ([], True))
        # Read on past a commit's reference.
        self.assertEqual(self.read([linked_read((), [referenced(), link("ConnectedEvent", 1, 7)]), pull_read(7), pull_timeline(7)], broken),
                         ([(7, False, [])], False))
        self.assertIn("itemTypes: [CLOSED_EVENT, CONNECTED_EVENT, DISCONNECTED_EVENT, CROSS_REFERENCED_EVENT, REFERENCED_EVENT]",
                      linked.QUERY)
        self.assertIn("... on CrossReferencedEvent { source { __typename } }", linked.QUERY)
        self.assertIn("... on ReferencedEvent { commit { oid } }", linked.QUERY)

    def test_a_commits_reference_names_the_issue_and_the_timeline_is_read_on_past_it(self):  # issue 990
        # A commit's closing keyword leaves a reference by the commit, not a cross-reference: it names the issue, and so
        # does one whose commit cannot be read. The timeline is read on past it: a link by hand after it is listed.
        named = [seen_by(3, issues=[], alerts=["issue_apps_unreadable"])]
        self.assertIn("CROSS_REFERENCED_EVENT, REFERENCED_EVENT]", linked.QUERY)
        self.assertIn("... on ReferencedEvent { commit { oid } }", linked.QUERY)
        for events in ([referenced()], [referenced(None)], [crossed("Issue"), referenced()]):
            self.assertEqual(self.read([linked_read((), events)], named), ([], False), events)
        self.assertEqual(self.read([linked_read((), [referenced(), link("ConnectedEvent", 1, 7)]), pull_read(7), pull_timeline(7)], named),
                         ([(7, False, [])], False))

    def rival(self, earlier, refs=(5, 6)):
        """The issue's facts: the Controller's App's 5 merged at 10:19 and closed it; the Maintainer's 6 named it too."""
        merge = [issue_event("closed", 19, CONTROLLER_APP)]
        router = Router(github.Replay(issue_read([issue_event("closed", 20, CONTROLLER_APP)], state="closed", closing=[
            linked_read(ref(*refs), [closed_by(20, 5)]),
            pull_read(5, user=CONTROLLER_APP, merged=19, closed=19, files=2), pull_timeline(5, merge),
            pull_read(6), pull_timeline(6)])), {"don-petry": "admin"})
        return issues.read(router, "o/r", 41, self.accounts(router), lambda: Issues.NOW, identities=IDENTITIES, earlier=earlier)[0]

    def test_a_merge_beside_a_rival_keyword_link_is_read_by_the_spans_the_pass_records_give(self):  # decision 0186
        from kernel import issue
        from tests.support import CONFIG
        facts_of = self.rival
        reason = lambda f: issue.derive(f, [], CONFIG)["reason"]
        # A pass saw both keywords before the merge: the issue is held.
        both = [seen_by(3, [(5, True, []), (6, True, [])])]
        f = facts_of(both)
        self.assertEqual(([(p["number"], p["keyword"], p["keyword_spans"]) for p in f["linked"]], f["complete"]["linked"]),
                         ([(5, True, [span(3)]), (6, True, [span(3)])], True))
        self.assertEqual(reason(f), "merged_while_held")
        # Three passes that left the issue unread carry the rival seen before them to the merge (issue 985).
        records = list(both)
        for at in (6, 9, 12):
            copy = keyword_spans.read(records[-2:], KeywordSpans.ITEM)[0]
            records.append(seen_by(at, issues=[], left_out=[{"item": KeywordSpans.ITEM, "code": "issue_budget",
                                                              "spans": [{"number": n, "keyword_spans": s} for n, s in copy.items()]}]))
        self.assertEqual(reason(facts_of(records[-2:])), "merged_while_held")
        # An edit taking the rival's keyword out after the merge moves nothing: it stays listed, the issue held,
        # also once a pass has seen the keyword gone.
        self.assertEqual(reason(facts_of(both, refs=(5,))), "merged_while_held")
        gone = [seen_by(30, [(5, True, [span(3)]), (6, False, [span(3)])])]
        self.assertEqual(reason(facts_of(gone, refs=(5,))), "merged_while_held")
        # No pass saw either before the merge: no link stood at it, and it is done.
        self.assertEqual(reason(facts_of([])), "merged")
        self.assertEqual(reason(facts_of([seen_by(25, [(5, True, []), (6, True, [])])])), "merged")
        # Records not read: the issue defers.
        unread = facts_of(None)
        self.assertEqual(([p["number"] for p in unread["linked"]], unread["complete"]["linked"]), ([5, 6], False))
        deferred = issue.derive(unread, [], CONFIG)
        self.assertEqual((deferred["state"], deferred["reason"], deferred["evidence"]), (None, "facts_incomplete", ["linked"]))
        # The life a writer's reopening began: a pushed commit closed it, merged by no listed pull request.
        events = [issue_event("closed", 0), issue_event("reopened", 5), issue_event("closed", 8)]
        router = Router(github.Replay(issue_read(events, state="closed", closing=[
            linked_read((), [closed_by(8, oid="d" * 40)])])), {"don-petry": "admin"})
        f, _ = issues.read(router, "o/r", 41, self.accounts(router), lambda: Issues.NOW, identities=IDENTITIES, earlier=[])
        self.assertEqual((f["life_started_at"], f["complete"]["linked"]), (minute(5), False))

    def test_a_merge_beside_a_rival_defers_where_the_pass_records_at_hand_break_the_chain_of_spans(self):  # 0186
        from kernel import issue
        from tests.support import CONFIG
        derived = lambda earlier: issue.derive(self.rival(earlier), [], CONFIG)
        both = lambda at, whole=True, **more: seen_by(at, [(5, True, []), (6, True, [])], whole, **more)
        # (i) A record not whole after a whole one that saw both keywords: the issue is held.
        self.assertEqual(derived([both(3), both(25, False)])["reason"], "merged_while_held")
        left = {"item": KeywordSpans.ITEM, "code": "not_facts"}
        for broken in ([both(22, False), both(25, False)],     # (i) no record at hand holds the issue whole
                       [seen_by(22, issues=[], left_out=[left]), seen_by(25, issues=[], left_out=[left])],   # (ii) left out
                       [seen_by(22, issues=[]), seen_by(25, issues=[], alerts=["issue_apps_unreadable"])],   # (iii) Apps untold
                       [both(3), seen_by(25, issues=[], left_out=[left])]):     # a record newer than the base left it out
            # While pull requests name the issue, no later pass mends the chain: it defers on its own code and calls a
            # person (decision 0234's ruling B1 (C), live now that the records are handed on).
            d = derived(broken)
            self.assertEqual((d["state"], d["reason"], d["evidence"]), (None, "spans_broken", ["linked"]), broken)
        # Once nothing names the issue, a broken chain is whole again.
        router = Router(github.Replay(issue_read(closing=[linked_read((), [crossed("Issue")])])), {"don-petry": "admin"})
        f = issues.read(router, "o/r", 41, self.accounts(router), lambda: Issues.NOW, identities=IDENTITIES,
                        earlier=[seen_by(25, issues=[], alerts=["issue_apps_unreadable"])])[0]
        self.assertEqual((f["linked"], f["complete"]["linked"]), ([], True))
        self.assertNotEqual(issue.derive(f, [], CONFIG)["reason"], "facts_incomplete")

    def test_a_chain_of_spans_the_records_broke_while_something_names_the_issue_is_said(self):  # decision 0253, (C)
        # The records break the chain while a pull request names the issue: the linked read says so, and the issue's facts
        # carry it, so the Kernel calls a person; with nothing naming the issue, nothing is said.
        from kernel import issue
        from tests.support import CONFIG
        broke = [seen_by(3, issues=[], alerts=["issue_apps_unreadable"])]
        router = Router(github.Replay([linked_read(ref(7)), pull_read(7), pull_timeline(7)]), {"don-petry": "admin"})
        found, whole, cut, broken = linked.read(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), broke)
        self.assertEqual(([p["number"] for p in found], whole, cut, broken), ([7], False, False, True))
        router = Router(github.Replay([linked_read(ref(7)), pull_read(7), pull_timeline(7)]), {"don-petry": "admin"})
        self.assertIs(linked.read(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), [])[3], False)
        router = Router(github.Replay(issue_read(closing=[linked_read(ref(7)), pull_read(7), pull_timeline(7)])),
                        {"don-petry": "admin"})
        f = issues.read(router, "o/r", 41, self.accounts(router), lambda: Issues.NOW, identities=IDENTITIES, earlier=broke)[0]
        self.assertEqual((f["complete"]["linked"], f["spans_broken"]), (False, True))
        self.assertEqual((issue.derive(f, [], CONFIG)["reason"], issue.derive(f, [], CONFIG)["state"]), ("spans_broken", None))
        router = Router(github.Replay(issue_read(closing=[linked_read((), [crossed("Issue")])])), {"don-petry": "admin"})
        f = issues.read(router, "o/r", 41, self.accounts(router), lambda: Issues.NOW, identities=IDENTITIES, earlier=broke)[0]
        self.assertEqual((f["linked"], f["spans_broken"]), ([], False))
        # A pull request's cross-reference alone, its keyword gone, names the issue too: the break is said (Carbon).
        router = Router(github.Replay(issue_read(closing=[linked_read((), [crossed("PullRequest")])])), {"don-petry": "admin"})
        f = issues.read(router, "o/r", 41, self.accounts(router), lambda: Issues.NOW, identities=IDENTITIES, earlier=broke)[0]
        self.assertEqual((f["linked"], f["complete"]["linked"], f["spans_broken"]), ([], False, True))
        # A broken chain that gives 7 a span while nothing names the issue says no break: the list is short while the
        # span is in the records at hand, and whole once it has left them, two passes on (decision 0253, ruling (d)).
        nothing = lambda *more: Router(github.Replay([linked_read((), [crossed("Issue")])] + list(more)), {"don-petry": "admin"})
        gave = [seen_by(3, [(7, True, [])], False)]
        steps = [(gave, [7], False), (gave + [seen_by(4, [(7, False, [span(3)])], False)], [7], False),
                 ([seen_by(4, [(7, False, [span(3)])], False), seen_by(5, [], False)], [], True)]
        for earlier, listed, whole in steps:
            router = nothing(*([pull_read(7), pull_timeline(7)] if listed else []))
            found, *said = linked.read(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), earlier)
            self.assertEqual(([p["number"] for p in found], said), (listed, [whole, False, False]), earlier)

    def test_the_linked_pull_requests_read_short_are_not_whole_and_one_not_answered_refuses_the_issue(self):
        def short7(*after, refs=(7, 8), events=()):
            """7's timeline read short, then what is read after it."""
            return [linked_read(ref(*refs), events), pull_read(7), pull_timeline(7, more=True),
                    rest_answer("/repos/o/r/issues/7/timeline?per_page=100&page=2", {})] + list(after)
        short = [[linked_read((), total=1)], [linked_read(more=True)], [linked_read(ref(3, repo="a/fork"))],
                 [linked_read((), [link("ConnectedEvent", 1, 3, repo="a/fork")])],
                 [linked_read(ref(7)), pull_read(7), pull_timeline(7, more=True),
                  rest_answer("/repos/o/r/issues/7/timeline?per_page=100&page=2", {})],
                 [linked_read(ref(7), total=2), pull_read(7), pull_timeline(7)],
                 [linked_read(ref(7, 7)), pull_read(7), pull_timeline(7)],
                 # What was read short is not forgotten by what is read after it: a link by hand after the references, or a
                 # pull request read whole, one to another base, or a merge commit's close after a timeline (issue 970).
                 [linked_read(ref(7), [link("ConnectedEvent", 1, 7)], total=2), pull_read(7), pull_timeline(7)],
                 short7(pull_read(8), pull_timeline(8)), short7(pull_read(8, base="trial")),
                 short7(pull_read(14, merged=29, closed=29, sha="b" * 40), pull_timeline(14), refs=(7, 14),
                        events=[closed_by(30, oid="b" * 40)])]
        for at, found in enumerate(short):
            self.assertFalse(self.listed(found)[1], at)

        def answer(drop=None, **change):
            found = linked_read(**change)
            if drop:
                node = found["response"]["body"]["data"]["repository"]["issue"]
                for step in drop[:-1]:
                    node = node[step]
                del node[drop[-1]]
            return found
        erred, failed, other, another = answer(), answer(), answer(), answer()
        erred["response"]["body"]["errors"] = [{"type": "RATE_LIMITED"}]
        failed["response"]["status"] = 502
        other["response"]["body"]["data"]["repository"]["nameWithOwner"] = "a/fork"
        another["response"]["body"]["data"]["repository"]["issue"]["number"] = 42
        refused = [erred, failed, other, another, answer(("closedByPullRequestsReferences",)),
                   answer(("closedByPullRequestsReferences", "totalCount")), answer(("timelineItems", "pageInfo", "hasNextPage")),
                   answer(("timelineItems", "nodes")), answer(more=None), answer(more=0), answer(refs=[("7", "o/r")]),
                   answer(events=[link("ConnectedEvent", 1, 41, repo="a/fork", typed="Issue")]), answer(refs=[(0, "a/fork")]),
                   answer(events=[{"__typename": "LabeledEvent", "createdAt": minute(1)}]),
                   answer(events=[{"__typename": "ConnectedEvent", "createdAt": minute(1)}]),
                   answer(events=[referenced("x")]), answer(events=[{"__typename": "ReferencedEvent", "commit": "c" * 40}]),
                   answer(events=[{"__typename": "ReferencedEvent", "commit": {}}]), answer(events=[{"__typename": "ReferencedEvent"}]),
                   answer(events=[referenced(int("1" * 40))]),
                   answer(events=[referenced(), {"__typename": "CrossReferencedEvent", "source": {}}]),
                   answer(events=[crossed(), {"__typename": "CrossReferencedEvent", "source": {}}])]
        for at, found in enumerate(refused):
            with self.assertRaises(github.Unanswered, msg=at):
                self.listed([found])
        # A number that is a boolean is none, though a pull request 1 could be read.
        with self.assertRaises(github.Unanswered):
            self.listed([linked_read([(True, "o/r")]), pull_read(1), pull_timeline(1)])
        # An issue that changed while its pull requests were read, newer or older, is read again at the next pass.
        for updated in ("2026-10-11T11:00:01Z", "2026-10-11T10:59:59Z"):
            with self.assertRaises(facts.Moved, msg=updated):
                self.listed([answer(updated=updated)])

    def test_a_pull_request_is_read_though_another_is_read_short(self):  # issue 1243, decision 1239
        # 5's timeline is read short on its first page, a page that is no list, far from its bound: 7 is still read and
        # listed, and the list is not whole but not cut, as a read short is never a bound (Astra on #1239).
        # 7's own timeline is read too, so its close is in its entry and every answer is asked (Astra).
        failed = rest_answer("/repos/o/r/issues/5/timeline?per_page=100", {"message": "not a list"})
        replay = github.Replay([linked_read(ref(5, 7)), pull_read(5), failed, pull_read(7),
                                pull_timeline(7, [issue_event("closed", 4)])])
        router = Router(replay, {"don-petry": "admin"})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual(([e["number"] for e in got[0]], got[1], got[3]), ([5, 7], False, False))
        self.assertEqual(([e["at"] for e in got[0][1]["close_events"]], replay._left), ([minute(4)], []))
        # Beside a cut one, a short one is read on too, and the list is cut: the cut is 5's, never the short read's.
        cut_pages = [pull_timeline(5, [issue_event("commented", 1)], more=True)] + [
            rest_answer("/repos/o/r/issues/5/timeline?per_page=100&page=%d" % n, [issue_event("commented", n)],
                        '<https://x>; rel="next"') for n in range(2, 11)]
        short = rest_answer("/repos/o/r/issues/7/timeline?per_page=100", {"message": "not a list"})
        replay = github.Replay([linked_read(ref(5, 7, 9)), pull_read(5)] + cut_pages + [pull_read(7), short, pull_read(9),
                                                                                        pull_timeline(9)])
        router = Router(replay, {"don-petry": "admin"})
        got = linked.listing(router, "o/r", 41, UPDATED, CREATED, IDENTITIES, self.accounts(router), {})
        self.assertEqual(([e["number"] for e in got[0]], got[1], got[3], replay._left), ([5, 7, 9], False, True, []))


def seen_by(at: int, pulls=(), linked_whole=True, repo="o/r", number=41, **more) -> dict:
    """A pass record as far as the spans' reader reads one: the facts of issue `number`, read at minute `at`, each of its
    linked pull requests `(number, keyword, spans)` as that pass handed them on."""
    listed = [{"number": n, "keyword": keyword, "keyword_spans": spans} for n, keyword, spans in pulls]
    facts = {"item": {"repo": repo, "type": "issue", "number": number}, "linked": listed, "read_at": minute(at),
             "complete": {"timeline": True, "linked": linked_whole, "runs": True}}
    return dict({"schema": "pass/1", "now": minute(at - 1), "issues": [{"facts": facts}], "left_out": [], "alerts": []}, **more)


def span(seen: int, gone=None) -> dict:
    return {"seen_at": minute(seen), "gone_at": None if gone is None else minute(gone)}


class KeywordSpans(unittest.TestCase):
    """A closing keyword's link is timed by the pass records that saw it (decision 0186, issue 734)."""
    ITEM = {"repo": "o/r", "type": "issue", "number": 41}

    def spans(self, *records):
        return keyword_spans.read(list(records), self.ITEM)

    def test_a_keyword_is_seen_from_the_first_pass_record_that_listed_it_until_the_first_that_saw_it_gone(self):
        # The first record that listed 7 with its keyword opens a span, at the read of the issue's facts in it, which is
        # after the pass's own `now`; the record before it, which saw no pull request, gives nothing.
        first = seen_by(3, [(7, True, [])])
        self.assertEqual(self.spans(seen_by(0), first), ({7: [span(3)]}, True))
        # The pass after hands the span on, and its record, the keyword still read, opens no second one.
        self.assertEqual(self.spans(first, seen_by(6, [(7, True, [span(3)])])), ({7: [span(3)]}, True))
        # The first record after it that saw the keyword gone ends the span at its own read, and the pull request is
        # kept, by its span, when its keyword is read no more.
        gone = seen_by(9, [(7, False, [span(3)])])
        self.assertEqual(self.spans(first, gone), ({7: [span(3, 9)]}, True))
        self.assertEqual(self.spans(gone, seen_by(12, [(7, False, [span(3, 9)])])), ({7: [span(3, 9)]}, True))
        # A keyword put back begins a new span at the record that saw it again, which reaches back to nothing.
        back = seen_by(15, [(7, True, [span(3, 9)])])
        self.assertEqual(self.spans(gone, back), ({7: [span(3, 9), span(15)]}, True))
        self.assertEqual(self.spans(back, seen_by(18, [(7, False, [span(3, 9), span(15)])])),
                         ({7: [span(3, 9), span(15, 18)]}, True))
        # Each pull request has its own; one a pass listed with no keyword and no span, linked by hand, has none.
        both = seen_by(3, [(7, True, []), (8, False, []), (9, True, [span(0)])])
        self.assertEqual(self.spans(both), ({7: [span(3)], 9: [span(0)]}, True))
        # The record read is left as it was.
        self.assertEqual(gone, seen_by(9, [(7, False, [span(3)])]))
        self.assertEqual(back["issues"][0]["facts"]["linked"][0]["keyword_spans"], [span(3, 9)])

    def test_a_keyword_is_seen_gone_only_by_a_record_that_read_the_linked_pull_requests_whole(self):
        # A record read short, newer than the base, may have missed the reference: its own spans aside, it opens one for
        # a keyword it read and ends none; a later whole read ends it then.
        short = seen_by(9, [(7, False, []), (8, True, [])], linked_whole=False)
        self.assertEqual(self.spans(seen_by(3, [(7, True, []), (8, False, [])]), short), ({7: [span(3)], 8: [span(9)]}, True))
        self.assertEqual(self.spans(short, seen_by(12, [(7, False, [span(3)])])), ({7: [span(3, 12)]}, True))
        # Records that hold the issue, none of them whole, break the chain (`None`).
        self.assertEqual(self.spans(seen_by(6, [(7, True, [])], linked_whole=False), short), ({7: [span(6)], 8: [span(9)]}, None))

    def test_the_spans_are_read_from_the_newest_record_that_holds_the_issue_and_no_record_gives_no_time(self):
        older, newer = seen_by(3, [(7, True, [])]), seen_by(6, [(7, False, [span(3)])])
        self.assertEqual(self.spans(older, newer), ({7: [span(3, 6)]}, True))
        # The issue's facts are found in a record whatever issue it holds before them.
        self.assertEqual(self.spans(older, dict(newer, issues=seen_by(6, number=42)["issues"] + newer["issues"])),
                         ({7: [span(3, 6)]}, True))
        # A record that holds no issue and leaves none out, as with no `served_from` or none open, or that served issues
        # and not this one, closed then, saw nothing of it: the one before it is read.
        for none in (seen_by(6, issues=[]), seen_by(6, number=42)):
            self.assertEqual(self.spans(older, none), ({7: [span(3)]}, True))
        # One newer than the base that left the issue out, or an item it cannot name, or whose issues' Apps could not be
        # told, breaks the chain, wherever it stands in `left_out`; another item left out does not.
        apps = {"alerts": ["issue_apps_unreadable"]}
        other = {"item": dict(self.ITEM, number=42), "code": "facts_unanswered"}
        for left, more, chained in (([{"item": self.ITEM, "code": "not_facts"}], {}, None),
                                    ([{"item": None, "code": "not_facts"}], {}, None), ([], apps, None),
                                    ([other], {}, True),
                                    ([other, {"item": self.ITEM, "code": "listed_twice"}], {}, None),
                                    ([other, {"item": None, "code": "not_facts"}], {}, None)):
            self.assertEqual(self.spans(older, seen_by(6, issues=[], left_out=left, **more)), ({7: [span(3)]}, chained))
            self.assertEqual(self.spans(seen_by(6, issues=[], left_out=left, **more)), ({}, chained))
        self.assertEqual(keyword_spans.ISSUE_APPS, "issue_apps_unreadable")
        # Another issue's facts, or the same number's in another repo, are not this issue's.
        for other in (seen_by(6, [(7, False, [span(3)])], number=42), seen_by(6, [(7, False, [span(3)])], repo="a/fork")):
            self.assertEqual(self.spans(older, other), ({7: [span(3)]}, True))
            self.assertEqual(self.spans(other), ({}, True))
        # No record at all, or none that holds the issue: no pass saw a keyword, and that is read whole.
        self.assertEqual(self.spans(), ({}, True))
        self.assertEqual(self.spans(seen_by(3, number=42)), ({}, True))

    def test_a_pass_that_read_no_issue_is_passed_over_and_with_none_but_such_passes_the_chain_is_broken(self):  # issue 849
        # A record whose pass read no issue at all leaves one entry with no item and its own code: it is passed over, so
        # the record before it is the base and the chain holds; any other itemless entry still breaks it.
        older, unread = seen_by(3, [(7, True, [])]), {"item": None, "code": "issue_list_unreadable"}
        self.assertEqual(self.spans(older, seen_by(6, issues=[], left_out=[unread])), ({7: [span(3)]}, True))
        self.assertEqual(self.spans(older, seen_by(6, issues=[], left_out=[dict(unread, code="not_facts")])),
                         ({7: [span(3)]}, None))
        # With every record at hand passed over, no base is left: the chain is broken, never first sight.
        self.assertEqual(self.spans(seen_by(3, issues=[], left_out=[unread]), seen_by(6, issues=[], left_out=[unread])),
                         ({}, None))
        # A record that holds an issue is read as any other, the entry among what it left out: this issue's facts make it
        # the base, and another issue's leave the chain broken by the itemless entry.
        self.assertEqual(self.spans(older, seen_by(6, [(7, True, [span(3)]), (8, True, [])], left_out=[unread])),
                         ({7: [span(3)], 8: [span(6)]}, True))
        self.assertEqual(self.spans(older, seen_by(6, number=42, left_out=[unread])), ({7: [span(3)]}, None))
        # So is one that leaves out anything beside the one entry, even the same again, or raised that its issues' Apps
        # could not be told; and one whose issues cannot be read is no pass record.
        for left in ([unread, dict(unread, code="not_facts")], [dict(unread, code="not_facts"), unread], [unread, dict(unread)],
                     [unread, {"item": self.ITEM, "code": "facts_unanswered"}], [dict(unread, item=self.ITEM)],
                     [unread, {"item": dict(self.ITEM, number=42), "code": "facts_unanswered"}]):
            self.assertEqual(self.spans(older, seen_by(6, issues=[], left_out=left)), ({7: [span(3)]}, None), left)
        self.assertEqual(self.spans(older, seen_by(6, issues=[], left_out=[unread], alerts=["issue_apps_unreadable"])),
                         ({7: [span(3)]}, None))
        self.assertEqual(self.spans(older, seen_by(6, issues=None, left_out=[unread])), ({}, False))
        for bad in ({"alerts": "x"}, {"alerts": None}, {"left_out": dict(unread)}, {"left_out": [{"item": None}]}):
            self.assertEqual(self.spans(older, dict(seen_by(6, issues=[], left_out=[unread]), **bad)), ({}, False), bad)
        # One that holds the issue whole is the base, and what it left out or raised itself breaks nothing.
        for more in ({}, {"alerts": ["issue_apps_unreadable"]}):
            self.assertEqual(self.spans(older, seen_by(6, [(7, True, [span(3)])], left_out=[unread], **more)), ({7: [span(3)]}, True))
            self.assertEqual(self.spans(seen_by(6, [(7, True, [])], left_out=[unread], **more)), ({7: [span(6)]}, True))
        # A record read after one passed over is read as if that were not at hand; one that holds and leaves out nothing
        # is not passed over, and alone is first sight.
        self.assertEqual(self.spans(seen_by(3, issues=[], left_out=[unread]), seen_by(6, [(7, True, [])])), ({7: [span(6)]}, True))
        self.assertEqual(self.spans(seen_by(3, issues=[], left_out=[unread]), seen_by(6, issues=[], left_out=[dict(unread, code="not_facts")])),
                         ({}, None))
        self.assertEqual(self.spans(seen_by(6, issues=[])), ({}, True))
        self.assertEqual(keyword_spans.UNLISTED, "issue_list_unreadable")

    def left(self, *rows, code="issue_budget", **more) -> dict:
        entry = {"item": self.ITEM, "code": code, "spans": [{"number": n, "keyword_spans": spans} for n, spans in rows]}
        return seen_by(6, issues=[], left_out=[entry], **more)

    def test_a_record_that_left_the_issue_out_by_its_budget_is_passed_over_for_it_alone(self):  # decision 0234, (B)
        # A pass that did not finish reading the issue saw nothing of it: the base before stands (issue 994).
        older = seen_by(3, [(7, True, [])])
        for code in ("issue_budget", "pull_moved", "facts_unanswered"):
            unread = {"item": self.ITEM, "code": code}
            self.assertEqual(self.spans(older, seen_by(6, issues=[], left_out=[unread])), ({7: [span(3)]}, True), code)
            self.assertEqual(self.spans(seen_by(3, issues=[], left_out=[unread]), seen_by(6, issues=[], left_out=[unread])),
                             ({}, None), code)
            # What its pass broke for every issue is still told; beside a record naming no issue it is no first sight.
            for more in ({"left_out": [unread, {"item": None, "code": "not_facts"}]}, {"left_out": [unread], "alerts": ["issue_apps_unreadable"]}):
                self.assertEqual(self.spans(older, seen_by(6, issues=[], **more)), ({7: [span(3)]}, None), code)
            for silent in ((seen_by(3, issues=[]), seen_by(6, issues=[], left_out=[unread])),
                           (seen_by(3, issues=[], left_out=[unread]), seen_by(6, issues=[]))):
                self.assertEqual(self.spans(*silent), ({}, None), code)
            # Another issue's entry passes nothing over.
            other = dict(unread, item=dict(self.ITEM, number=42))
            self.assertEqual(self.spans(seen_by(3, [(7, True, [])], left_out=[other])), ({7: [span(3)]}, True), code)
        # A fault of the facts still breaks the chain, with a copy or without.
        for code in ("not_facts", "listed_twice"):
            for fault in (seen_by(6, issues=[], left_out=[{"item": self.ITEM, "code": code}]), self.left((7, [span(1)]), code=code),
                          dict(self.left((7, [span(1)])), left_out=self.left((7, [span(1)]))["left_out"]
                               + [{"item": self.ITEM, "code": code}])):
                self.assertEqual(self.spans(older, fault), ({7: [span(3)]}, None), code)
                self.assertEqual(self.spans(fault), ({}, None), code)

    def test_a_carried_copy_keeps_an_unread_issues_spans(self):  # issues 985 and 994
        # Each pass that leaves the issue unread copies the spans the two records before gave; the next reads on.
        for code in ("issue_budget", "pull_moved", "facts_unanswered"):
            records = [seen_by(3, [(7, True, []), (8, False, [span(1)])])]
            for at in (6, 9, 12, 15):
                found = keyword_spans.read(records[-2:], self.ITEM)
                self.assertEqual(found, ({7: [span(3)], 8: [span(1, 3)]}, True), (code, at))
                entry = {"item": self.ITEM, "code": code,
                         "spans": [{"number": n, "keyword_spans": found[0][n]} for n in sorted(found[0])]}
                records.append(seen_by(at, issues=[], left_out=[entry]))
            self.assertEqual(shared.errors(dict(json.loads((ROOT / "examples" / "pass.json").read_text()),
                                                  left_out=records[-1]["left_out"]), "pass"), [])
        # A copy is the newest base, and its record adds nothing of its own.
        older = seen_by(3, [(7, True, []), (9, True, [])])
        self.assertEqual(self.spans(older, self.left((7, [span(1, 2)]), (8, [span(1)]))), ({7: [span(1, 2)], 8: [span(1)]}, True))
        # A copy with no span is a base too: first sight.
        self.assertEqual(self.spans(self.left()), ({}, True))
        self.assertEqual(self.spans(dict(self.left(), now=minute(2)), self.left()), ({}, True))
        # The base's own record breaks nothing; a record after it is read as after any base.
        apps = {"alerts": ["issue_apps_unreadable"]}
        beside = self.left((7, [span(1)]), **apps)
        beside["left_out"].append({"item": None, "code": "not_facts"})
        self.assertEqual(self.spans(beside), ({7: [span(1)]}, True))
        copied = dict(self.left((7, [span(1)])), now=minute(2))
        self.assertEqual(self.spans(copied, seen_by(6, [(7, False, []), (8, True, [])], linked_whole=False)),
                         ({7: [span(1)], 8: [span(6)]}, True))
        self.assertEqual(self.spans(copied, seen_by(6, [(7, False, [span(1)])])), ({7: [span(1, 6)]}, True))
        self.assertEqual(self.spans(copied, seen_by(6, issues=[], left_out=[{"item": self.ITEM, "code": "pull_moved"}])),
                         ({7: [span(1)]}, True))
        for more in ({"left_out": [{"item": None, "code": "not_facts"}]}, apps):
            self.assertEqual(self.spans(copied, seen_by(6, issues=[], **more)), ({7: [span(1)]}, None), more)
        # Two entries for the issue are no base, whichever carries: the record is passed over.
        older, twice = seen_by(3, [(7, True, [])]), self.left((7, [span(1)]))
        for second in (twice["left_out"][0], {"item": self.ITEM, "code": "pull_moved"}):
            for both in ([twice["left_out"][0], second], [second, twice["left_out"][0]]):
                self.assertEqual(self.spans(older, dict(twice, left_out=both)), ({7: [span(3)]}, True))
                self.assertEqual(self.spans(dict(twice, left_out=both)), ({}, None))
        # Another issue's copy is not this one's.
        theirs = self.left((7, [span(1)]))
        for other in (dict(self.ITEM, number=42), dict(self.ITEM, repo="o/s")):
            theirs["left_out"][0]["item"] = other
            self.assertEqual(self.spans(theirs), ({}, True), other)
        # A malformed copy gives no time.
        for bad in ({}, {7: [span(1)]}, "x", None, ["x"], [[["number", 7], ["keyword_spans", [span(1)]]]], [{"number": 7}],
                    [{"number": 7, "keyword_spans": {}}], [{"number": 7, "keyword_spans": [span(1), "x"]}],
                    [{"number": 7, "keyword_spans": [span(1)]}, {"number": 8, "keyword_spans": [span(2)]},
                     {"number": 7, "keyword_spans": [span(3)]}],
                    [{"number": 7, "keyword_spans": [[["seen_at", minute(1)], ["gone_at", None]]]}]):
            wrong = self.left()
            wrong["left_out"][0]["spans"] = bad
            self.assertEqual(self.spans(older, wrong), ({}, False), bad)

    def test_pass_records_that_could_not_be_read_give_no_time_and_are_not_whole(self):
        self.assertEqual(keyword_spans.read(None, self.ITEM), ({}, False))
        # The newest at hand, where it is no pass record, gives no time either, whatever the one before it holds.
        good = seen_by(3, [(7, True, [])])
        for bad in ({"schema": "pass/1"}, dict(good, issues=[{"facts": {"item": self.ITEM}}]), dict(good, issues=None), "p",
                    seen_by(6, [(7, True, ["x"])]), seen_by(6, [(7, True, [[], span(3)])]), seen_by(6, [(7, False, ["", span(3)])]),
                    seen_by(6, [(7, True, {})]), seen_by(6, [(7, True, [span(0, 1), [["seen_at", minute(2)], ["gone_at", None]]])])):
            self.assertEqual(self.spans(good, bad), ({}, False), bad)


class Rules(unittest.TestCase):
    """config/hooks.json and config/defaults.json as a commit holds them, in the shape trials/P-51.json recorded a file
    read at a commit (issue 139)."""
    SHA = "b" * 40
    ROOT = pathlib.Path(__file__).resolve().parent.parent

    def answer(self, data: bytes = None, of: str = "config/hooks.json", **over) -> dict:
        found = copy.deepcopy(exchanges("P-51")[5])
        data = (self.ROOT / of).read_bytes() if data is None else data
        found["request"]["call"] = "GET /repos/o/r/contents/%s?ref=%s" % (of, self.SHA)
        found["response"]["body"].update(name=of.rsplit("/", 1)[-1], path=of, size=len(data),
                                         content=base64.encodebytes(data).decode(), encoding="base64", type="file")
        found["response"]["body"].update(over)
        return found

    def defaults(self, data: bytes = None, **over) -> dict:
        return self.answer(data, "config/defaults.json", **over)

    def read(self, *found, repo="o/r", sha=SHA, transport=None):
        return rules.listed_at(transport or github.Replay(list(found)), repo, sha)

    def test_the_list_is_the_bases_every_protected_path_and_model_lens_input_once(self):
        from tools.hooks import protected
        patterns, why = self.read(self.answer(), self.defaults())
        self.assertIsNone(why)
        held = protected.load()
        self.assertEqual(patterns, protected.push_of(held, ["pr-review"]))
        self.assertEqual(len(patterns), len(set(patterns)))
        self.assertTrue({p for p, _ in held["protected"]} | set(protected.model_lens_inputs(["pr-review"])) == set(patterns))
        # A deterministic Lens's input alone is not on it: it is pushed, and held at convergence (decision 0020).
        for alone in ("kernel/", "tests/", "*", ".gitleaks.toml"):
            self.assertNotIn(alone, patterns)
        # Another commit's list is that commit's: a pattern its hooks.json holds, and no other.
        data = json.loads((self.ROOT / "config" / "hooks.json").read_text())
        data["protected"].append({"path": "docs/frozen.md", "is": "a test"})
        patterns, _ = self.read(self.answer(json.dumps(data).encode()), self.defaults())
        self.assertIn("docs/frozen.md", patterns)
        # And which Lens is a model Lens is that commit's word too: one that names verify a model Lens lists its inputs.
        said = json.loads((self.ROOT / "config" / "defaults.json").read_text())
        said["required_lenses"]["model"] = ["pr-review", "verify"]
        patterns, _ = self.read(self.answer(), self.defaults(json.dumps(said).encode()))
        self.assertIn("kernel/", patterns)

    def test_a_commit_that_names_no_model_lens_is_unreadable(self):
        unreadable = (None, "push_list_unreadable")
        said = json.loads((self.ROOT / "config" / "defaults.json").read_text())
        for model in ([], "pr-review", [""], [1], None):
            data = json.dumps(dict(said, required_lenses=dict(said["required_lenses"], model=model))).encode()
            self.assertEqual(self.read(self.answer(), self.defaults(data)), unreadable, model)
        for data in (b"{", b"[]", json.dumps({"required_lenses": {}}).encode(), b"\xff\xfe"):
            self.assertEqual(self.read(self.answer(), self.defaults(data)), unreadable, data)
        for over in ({"path": "config/hooks.json"}, {"size": 3}, {"type": "dir"}):
            self.assertEqual(self.read(self.answer(), self.defaults(**over)), unreadable, over)
        gone = self.defaults()
        gone["response"]["status"] = 404
        self.assertEqual(self.read(self.answer(), gone), unreadable)
        # Read, and nothing after: the transport answers the list alone.
        self.assertEqual(self.read(self.answer()), unreadable)

    def test_a_list_that_cannot_be_read_is_unreadable_never_empty(self):
        unreadable = (None, "push_list_unreadable")
        # Each with the base's config/defaults.json answered whole after it, so that the list alone is what fails.
        for over in ({"type": "dir"}, {"path": "config/other.json"}, {"size": 3}, {"size": 0}, {"size": True},
                     {"encoding": "utf-8"}, {"content": "!!not base64!!"}, {"content": None}):
            self.assertEqual(self.read(self.answer(**over), self.defaults()), unreadable, over)
        for data in (b"{", b"[]", json.dumps({"protected": []}).encode(), b"\xff\xfe"):
            self.assertEqual(self.read(self.answer(data), self.defaults()), unreadable, data)
        gone = self.answer()
        gone["response"].update(status=404, body={"message": "Not Found"})
        self.assertEqual(self.read(gone, self.defaults()), unreadable)
        # An answer that is no 200 is none, though its body is the file's.
        refused = self.answer()
        refused["response"]["status"] = 404
        self.assertEqual(self.read(refused, self.defaults()), unreadable)
        # A size that is no integer is none, though it counts the file's bytes.
        whole = self.answer()
        self.assertEqual(self.read(self.answer(size=float(whole["response"]["body"]["size"])), self.defaults()), unreadable)
        # A directory's answer is a list of its entries.
        listing = self.answer()
        listing["response"]["body"] = [listing["response"]["body"]]
        self.assertEqual(self.read(listing, self.defaults()), unreadable)
        # And the two answered whole are read, so that each case above fails by its own answer.
        self.assertIsNone(self.read(self.answer(), self.defaults())[1])
        # Coordinates that cannot name a commit of a repo are not asked at all.
        class Unasked:
            def send(self, req):
                raise AssertionError("asked %s" % req)
        for repo, sha in (("o", self.SHA), ("o/..", self.SHA), ("o/.", self.SHA), ("o/r/x", self.SHA), ("o/r", "main"), ("o/r", "B" * 40),
                          (None, self.SHA), ("o/r", None)):
            self.assertEqual(self.read(repo=repo, sha=sha, transport=Unasked()), unreadable, (repo, sha))
        # A read the transport cannot answer is unreadable.
        self.assertEqual(self.read(), unreadable)

    def test_a_working_trees_list_that_is_no_utf8_is_unreadable_to_the_hook_too(self):
        # load() reads the working tree's file as parse() reads a commit's: what cannot be read is Unreadable.
        import tempfile
        from tools.hooks import protected
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "hooks.json"
            path.write_bytes(b"\xff\xfe{")
            with self.assertRaises(protected.Unreadable):
                protected.load(path)
            with self.assertRaises(protected.Unreadable):
                protected.load(pathlib.Path(d) / "nowhere.json")


class Workflows(unittest.TestCase):
    """Every workflow a commit holds, its folder listed in the shape trials/P-4.json recorded a folder's listing, and
    each file read as trials/P-51.json recorded one read at a commit (record 0239's re-read at a push)."""
    SHA = Rules.SHA
    ROOT = Rules.ROOT
    LISTED = "GET /repos/o/r/contents/.github/workflows?ref=" + Rules.SHA
    answer = Rules.answer

    def listing(self, *names, kind: str = "file", **over) -> dict:
        found = copy.deepcopy(exchanges("P-4")[8])
        entry = found["response"]["body"][0]
        found["request"]["call"] = self.LISTED
        found["response"]["body"] = [dict(entry, name=name, path=".github/workflows/%s" % name, type=kind) for name in names]
        for entry in found["response"]["body"]:
            entry.update(over)
        return found

    def workflow(self, name: str, data: bytes = b"name: x\n", **over) -> dict:
        return self.answer(data, ".github/workflows/" + name, **over)

    def workflows(self, *found, repo="o/r", sha=SHA, transport=None):
        return rules.workflows_at(transport or github.Replay(list(found)), repo, sha)

    def test_every_workflow_a_commit_holds_is_read_whole(self):
        own = (self.ROOT / ".github" / "workflows" / "sonarcloud.yml").read_bytes()
        listing = self.listing("sonarcloud.yml", "README.md", "x.YAML", "y.yaml.txt")
        listing["response"]["body"].append(dict(listing["response"]["body"][1], name="sub", path=".github/workflows/sub", type="dir"))
        files, why = self.workflows(listing, self.workflow("sonarcloud.yml", own), self.workflow("x.YAML", b"name: y\n"))
        self.assertIsNone(why)
        self.assertEqual(files, {".github/workflows/sonarcloud.yml": own.decode(), ".github/workflows/x.YAML": "name: y\n"})
        # What it hands over is what the guard reads at a commit: the repo's own scan, against its own list, passes.
        from guards import workflows
        listed = [e["path"] for e in json.loads((self.ROOT / "config" / "hooks.json").read_text())["protected"]]
        self.assertIsNone(workflows.refusal_at({p: t for p, t in files.items() if p.endswith("sonarcloud.yml")}, listed, "main", "combsmith/software-factory"))
        # A folder that holds no workflow holds none, read whole.
        self.assertEqual(self.workflows(self.listing("README.md")), ({}, None))
        self.assertEqual(self.workflows(self.listing()), ({}, None))
        # A listing one short of GitHub's cut is whole, and a link or a folder not named as a workflow is passed over.
        found = self.listing(*["f%d.md" % n for n in range(999)])
        found["response"]["body"][0]["type"] = "symlink"
        self.assertEqual(self.workflows(found), ({}, None))
        # As many as the bound are read.
        names = ["w%d.yml" % n for n in range(rules.MOST)]
        found = self.workflows(self.listing(*names), *[self.workflow(name) for name in names])
        self.assertEqual((len(found[0]), found[1]), (rules.MOST, None))

    def test_a_folder_or_a_workflow_that_cannot_be_read_whole_is_unreadable(self):
        unreadable = (None, "workflows_unreadable")
        gone = self.listing("a.yml")
        gone["response"].update(status=404, body={"message": "Not Found"})
        refused = self.listing("a.yml")
        refused["response"]["status"] = 403
        file_answer = self.listing("a.yml")
        file_answer["response"]["body"] = file_answer["response"]["body"][0]
        no_body = self.listing("a.yml")
        no_body["response"]["body"] = None
        cut = self.listing(*["f%d.md" % n for n in range(1000)])
        odd = self.listing("a.yml")
        odd["response"]["body"].append("b.yml")
        many = ["w%d.yml" % n for n in range(rules.MOST + 1)]
        # Each with what a read past it would need answered after it, so that the listing alone is what fails.
        for found in ((gone,), (refused, self.workflow("a.yml")), (file_answer,), (no_body,), (cut,), (odd, self.workflow("a.yml")),
                      (self.listing("a.yml", path=".github/workflows/b.yml"), self.workflow("a.yml")),
                      (self.listing("a.yml", path="a.yml"), self.workflow("a.yml")), (self.listing("a.yml", name=None),),
                      (self.listing(""),), (self.listing("a/b.yml"), self.workflow("a/b.yml")),
                      (self.listing("a.yml", "a.yml"), self.workflow("a.yml"), self.workflow("a.yml")),
                      (self.listing("a.md", "a.md"),), (self.listing(*many),) + tuple(self.workflow(name) for name in many),
                      # A link listed under a workflow's name, or a name a request's path would not carry as it is.
                      (self.listing("a.yml", kind="symlink"), self.workflow("a.yml")),
                      (self.listing("a.yml", kind="submodule"), self.workflow("a.yml")),
                      (self.listing("a?b.yml"), self.workflow("a?b.yml")), (self.listing("a b.yml"), self.workflow("a b.yml")),
                      (self.listing("a%62.yml"), self.workflow("a%62.yml")), (self.listing("a#b.yml"), self.workflow("a#b.yml"))):
            self.assertEqual(self.workflows(*found), unreadable, found[0]["response"]["status"])
        # One workflow that cannot be read as its one file refuses the commit, wherever it stands: a link or a submodule
        # listed under a workflow's name among them.
        for over in ({"status": 404}, {"type": "symlink"}, {"type": "submodule"}, {"path": ".github/workflows/c.yml"}, {"size": 3}):
            status = over.pop("status", 200)
            bad = self.workflow("b.yml", **over)
            bad["response"]["status"] = status
            self.assertEqual(self.workflows(self.listing("a.yml", "b.yml"), self.workflow("a.yml"), bad), unreadable, over)
            self.assertEqual(self.workflows(self.listing("b.yml", "c.yml"), bad, self.workflow("c.yml")), unreadable, over)
        # A read the transport cannot answer is unreadable, the listing or a workflow after it.
        self.assertEqual(self.workflows(), unreadable)
        self.assertEqual(self.workflows(self.listing("a.yml")), unreadable)
        # Coordinates that cannot name a commit of a repo are not asked at all.
        class Unasked:
            def send(self, req):
                raise AssertionError("asked %s" % req)
        for repo, sha in (("o", self.SHA), ("o/..", self.SHA), ("o/r", "main"), (None, self.SHA), ("o/r", None)):
            self.assertEqual(self.workflows(repo=repo, sha=sha, transport=Unasked()), unreadable, (repo, sha))

class DraftChecks(unittest.TestCase):
    """A linked draft the Factory opened carries its head's required checks, where the issue rule would act on them
    (decision 0217, issue 878: the Factory Builder's rulings Q1 to Q5, option A each)."""

    @staticmethod
    def kernel(author="dev-lead"):
        from tests.support import CONFIG
        return dict(CONFIG, author_role=author)

    @staticmethod
    def check(name, conclusion="success", app=15368, workflow=None, suite="success", run=7):
        return {"name": name, "app_id": app, "workflow": workflow, "conclusion": conclusion,
                "completed_at": "2026-10-20T00:51:22Z", "run_id": run, "suite_conclusion": suite}

    def passing(self):
        return [self.check("verify", workflow=".github/workflows/verify.yml", run=1),
                self.check("Secret scan (gitleaks)", workflow=".github/workflows/ci.yml", run=2),
                self.check("CodeQL", app=57789, run=None, suite=None)]

    def test_a_drafts_checks_are_read_as_the_pull_requests_kernel_reads_each_required_lens(self):
        kernel, ok = self.kernel(), self.passing()
        self.assertEqual([lens["check"] for lens in kernel["required_lenses"]["deterministic"]],
                         ["verify", "Secret scan (gitleaks)", "CodeQL"])
        self.assertEqual(draft_checks.verdict(ok, kernel), "passing")
        failed = [dict(ok[0], conclusion="failure")] + ok[1:]
        self.assertEqual(draft_checks.verdict(failed, kernel), "failing")
        # A failing Lens is failing beside one pending, not yet listed or concluding (Astra).
        self.assertEqual(draft_checks.verdict(failed[:2], kernel), "failing")
        self.assertEqual(draft_checks.verdict(failed[:2] + [dict(ok[2], conclusion="in_progress", completed_at=None)], kernel),
                         "failing")
        # A Lens not yet listed, as for a few seconds after a push (P-42), or still running, is pending, never failing.
        self.assertEqual(draft_checks.verdict(ok[:2], kernel), "pending")
        self.assertEqual(draft_checks.verdict([dict(ok[0], conclusion="in_progress", suite_conclusion=None)] + ok[1:], kernel), "pending")
        # A failing check whose suite has not concluded is concluding: pending, since its run may yet be stopped (Q5).
        self.assertEqual(draft_checks.verdict([dict(ok[0], conclusion="failure", suite_conclusion=None)] + ok[1:], kernel),
                         "pending")
        # A Lens with no verdict, or a check under a Lens's name from another App, leaves the checks unread, even beside
        # a failing Lens: an unreadable fact defers (Q5).
        for bad in ([dict(ok[0], conclusion="neutral")] + ok[1:],
                    ok + [self.check("verify", app=99, workflow=".github/workflows/verify.yml")],
                    [dict(ok[0], conclusion="neutral"), dict(ok[1], conclusion="failure"), ok[2]],
                    [dict(ok[0], conclusion="failure"), dict(ok[1], conclusion="neutral"), ok[2]],
                    [dict(ok[0], conclusion="failure")] + ok[1:] + [self.check("CodeQL", app=99)]):
            self.assertIsNone(draft_checks.verdict(bad, kernel), bad)
        # Read through the checks port: one it refuses, or reads short, leaves them unread (Q3).
        def port(whole):
            def read(t, p, kept, branches):
                kept["check_runs"] = ([{"checkSuite": {"branch": {"name": "work"}}} for _ in failed], whole)
                return {"checks": failed, "complete": whole, "queue": False}
            return read
        mine = {"head": {"ref": "work"}}
        with mock.patch.object(draft_checks.checks, "read", port(True)):
            self.assertEqual(draft_checks.read(None, mine, kernel), "failing")
        with mock.patch.object(draft_checks.checks, "read", port(False)):
            self.assertIsNone(draft_checks.read(None, mine, kernel))

        def moved(t, p, kept, branches):
            raise github.Unanswered("the pull request's head moved while its checks were read")
        with mock.patch.object(draft_checks.checks, "read", moved):
            self.assertIsNone(draft_checks.read(None, mine, kernel))
        # Through the real checks port, of REST's read of the draft: its rollup asked by owner, name and number, read of
        # its head; one of another head is null.
        def run(name, workflow, conclusion, n, app=15368):
            return {"__typename": "CheckRun", "id": "c%d" % n, "name": name, "status": "COMPLETED", "conclusion": conclusion,
                    "completedAt": "2026-10-20T00:51:22Z", "databaseId": n,
                    "detailsUrl": "https://github.com/o/r/actions/runs/%d/job/%d" % (100 + n, n) if workflow else None,
                    "checkSuite": {"app": {"databaseId": app}, "conclusion": conclusion, "branch": {"name": "work"},
                                   "workflowRun": {"databaseId": 100 + n, "file": {"path": workflow}} if workflow else None}}

        def answer(head, nodes):
            asked = {"query": checks.OF_BRANCHES, "variables": {"owner": "o", "name": "r", "number": 5, "after": None}}
            node = {"headRefOid": head, "mergeQueueEntry": None, "commits": {"nodes": [{"commit": {"oid": head,
                    "statusCheckRollup": {"contexts": {"totalCount": len(nodes), "pageInfo": {"hasNextPage": False,
                                                                                            "endCursor": None},
                                                       "nodes": nodes}}}}]}}
            return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
                    "response": {"status": 200, "headers": {}, "body": {"data": {"repository": {"pullRequest": node}}}}}
        nodes = [run("verify", ".github/workflows/verify.yml", "FAILURE", 1),
                 run("Secret scan (gitleaks)", ".github/workflows/ci.yml", "SUCCESS", 2),
                 run("CodeQL", None, "SUCCESS", 3, app=57789)]
        draft = pull_read(5, user=CONTROLLER_APP, draft=True)["response"]["body"]
        self.assertEqual(draft_checks.read(github.Replay([answer("a" * 40, nodes)]), draft, kernel), "failing")
        self.assertIsNone(draft_checks.read(github.Replay([answer("b" * 40, nodes)]), draft, kernel))
        # A configuration that cannot be read leaves the checks unread, never raising out of the port.
        self.assertIsNone(draft_checks.read(github.Replay([answer("a" * 40, nodes)]), draft, {}))

    def test_a_check_under_a_lenss_name_is_held_to_the_drafts_own_branch(self):  # issue 995, decision 1976
        # trials/P-99.json: the read that asks each suite's branch is the port's second query, the one the trial sent.
        trial = exchanges("P-99")
        self.assertEqual(checks.OF_BRANCHES, trial[4]["request"]["body"]["query"])
        self.assertNotEqual(checks.OF_BRANCHES, checks.QUERY)
        self.assertEqual(checks.OF_BRANCHES.replace(" branch { name }", ""), checks.QUERY)
        kernel, ok = self.kernel(), self.passing()
        suite = lambda branch: {"checkSuite": {"branch": branch}}
        on = lambda *names: [suite(None if n is None else {"name": n}) for n in names]
        # The draft's own: each Lens's check on its branch decides, and a check under no Lens's name is not judged by
        # its branch, as the one code scanning's default setup starts, whose suite names none.
        other = self.check("Analyze (actions)")
        self.assertEqual(draft_checks.own(ok, on("work", "work", "work"), "work", kernel), ok)
        self.assertEqual(draft_checks.own(ok + [other], on("work", "work", "work", None), "work", kernel), ok + [other])
        self.assertEqual(draft_checks.own(ok + [other], on("work", "work", "work", "else"), "work", kernel), ok + [other])
        # Another pull request's check under a Lens's name, failing on the same commit, is left out: it adds no round.
        failed = dict(ok[0], conclusion="failure", run_id=9)
        self.assertEqual(draft_checks.verdict(ok + [failed], kernel), "failing")
        mine = draft_checks.own(ok + [failed], on("work", "work", "work", "else"), "work", kernel)
        self.assertEqual((mine, draft_checks.verdict(mine, kernel)), (ok, "passing"))
        # So is one of another App or file there, which on the draft's own branch leaves the checks unread (I-13).
        for foreign in (dict(ok[0], app_id=99), dict(ok[0], workflow=".github/workflows/other.yml")):
            self.assertNotEqual(foreign, ok[0])
            mine = draft_checks.own(ok + [foreign], on("work", "work", "work", "else"), "work", kernel)
            self.assertEqual((mine, draft_checks.verdict(mine, kernel)), (ok, "passing"))
            mine = draft_checks.own(ok + [foreign], on("work", "work", "work", "work"), "work", kernel)
            self.assertEqual((mine, draft_checks.verdict(mine, kernel)), (ok + [foreign], None))
        # With the draft's own left out and another's listed, the Lens is not yet listed: pending, never the other's.
        mine = draft_checks.own([failed] + ok[1:], on("else", "work", "work"), "work", kernel)
        self.assertEqual((mine, draft_checks.verdict(mine, kernel)), (ok[1:], "pending"))
        self.assertEqual(draft_checks.own(ok, on("work", "work", "work-2"), "work", kernel), ok[:2])
        self.assertEqual(draft_checks.own(ok, on("work", "work", "WORK"), "work", kernel), ok[:2])
        # A suite under a Lens's name that names no branch, or one that cannot be read, is no one's: `checks` is null.
        for bad in (None, {}, {"name": None}, {"name": ""}, {"name": 5}, {"name": ["work"]}, "work", ["work"]):
            for place in range(3):
                nodes = on("work", "work", "work")
                nodes[place] = suite(bad)
                self.assertIsNone(draft_checks.own(ok, nodes, "work", kernel), (bad, place))
        for bad in ({}, {"checkSuite": None}, {"checkSuite": "work"}, None):
            self.assertIsNone(draft_checks.own(ok, [bad] + on("work", "work"), "work", kernel), bad)
        # Nor is a draft whose own branch cannot be read, or a check read with no node beside it.
        for ref in (None, "", 5, ["work"]):
            self.assertIsNone(draft_checks.own([other], on("work"), ref, kernel), ref)
            self.assertIsNone(draft_checks.own(ok, [suite({"name": ref})] * 3, ref, kernel), ref)
        self.assertIsNone(draft_checks.own(ok, on("work", "work"), "work", kernel))
        self.assertIsNone(draft_checks.own(ok[:2], on("work", "work", "work"), "work", kernel))
        # Through the port, as the canary answered draft 147: `CodeQL` on its branch passes, and the two Lenses the
        # canary does not run are not listed. Read as the second draft, it is not its own.
        draft, asked = trial[3]["response"]["body"], []

        class Once(github.Replay):
            def send(self, request):
                asked.append(request["body"]["query"])
                return super().send(request)
        lenses = lambda *given: dict(kernel, required_lenses=dict(kernel["required_lenses"], deterministic=list(given)))
        codeql = kernel["required_lenses"]["deterministic"][2]
        queue = {"lens": "verify", "check": "p2-queue-check", "app_id": 15368, "workflow": ".github/workflows/p2-queue.yml"}
        setup = {"lens": "verify", "check": "Analyze (actions)", "app_id": 15368, "workflow": None}
        self.assertEqual((draft["number"], draft["head"]["ref"]), (147, "trial/p-99"))
        self.assertEqual(draft_checks.read(Once([trial[4]]), draft, kernel), "pending")
        self.assertEqual(asked, [checks.OF_BRANCHES])
        self.assertEqual(draft_checks.read(Once([trial[4]]), draft, lenses(queue, codeql)), "passing")
        second = dict(draft, head=dict(draft["head"], ref="trial/p-99-other"))
        self.assertEqual(draft_checks.read(Once([trial[4]]), second, lenses(queue, codeql)), "pending")
        self.assertIsNone(draft_checks.read(Once([trial[4]]), draft, lenses(queue, setup)))
        self.assertIsNone(draft_checks.read(Once([trial[4]]), dict(draft, head=dict(draft["head"], ref=None)), kernel))
        # The pull requests' own read asks no branch, and one that asks none cannot be a draft's.
        got = {}
        plain = copy.deepcopy(trial[4])
        plain["request"]["body"]["query"] = checks.QUERY
        self.assertEqual(len(checks.read(Once([plain]), draft, got)["checks"]), 5)
        self.assertEqual((asked[-1], len(got["check_runs"][0])), (checks.QUERY, 5))
        for word in ("yes", 1):
            self.assertEqual(len(checks.read(Once([copy.deepcopy(plain)]), draft, None, branches=word)["checks"]), 5)
        # Every page of a draft's read asks the branches, not the first alone.
        first, last = copy.deepcopy(trial[4]), copy.deepcopy(trial[4])
        for page, rows, more in ((first, slice(0, 3), True), (last, slice(3, 5), False)):
            listed = page["response"]["body"]["data"]["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]
            listed = listed["statusCheckRollup"]["contexts"]
            listed.update(nodes=listed["nodes"][rows], pageInfo={"hasNextPage": more, "endCursor": "c1" if more else None})
        last["request"]["body"]["variables"]["after"] = "c1"
        self.assertEqual(draft_checks.read(Once([first, last]), draft, lenses(queue, codeql)), "passing")
        self.assertEqual(asked[-2:], [checks.OF_BRANCHES] * 2)

    def test_only_the_factorys_open_draft_with_an_author_role_named_has_its_checks_read(self):  # Q2
        mine = {"class": "agent", "state": "open", "is_draft": True}
        self.assertTrue(draft_checks.asked(self.kernel(), mine))
        for kernel, own in ((self.kernel(None), mine), (None, mine), (self.kernel(), dict(mine, **{"class": "maintainer"})),
                            (self.kernel(), dict(mine, state="closed")), (self.kernel(), dict(mine, is_draft=False))):
            self.assertFalse(draft_checks.asked(kernel, own), (kernel and kernel["author_role"], own))
        # Through the linked read: the Factory's draft carries `checks`, read of its own head, and with no author Role
        # named, or another's draft, none is read and none carried.
        asked = []

        def read(transport, got, kernel):
            asked.append((got["number"], got["head"]["sha"]))
            self.assertIs(kernel, given)
            return "failing"
        given = self.kernel()
        router = lambda: Router(github.Replay([linked_read(ref(5, 6)), pull_read(5, user=CONTROLLER_APP, draft=True),
                                               pull_timeline(5), pull_read(6, draft=True), pull_timeline(6)]),
                                {"don-petry": "admin"})
        with mock.patch.object(draft_checks, "read", read):
            transport = router()
            found = linked.listing(transport, "o/r", 41, UPDATED, CREATED, IDENTITIES, Linked().accounts(transport), {},
                                   given)[0]
            self.assertEqual([(p["number"], p.get("checks")) for p in found], [(5, "failing"), (6, None)])
            self.assertEqual(("checks" in found[1], asked), (False, [(5, "a" * 40)]))
            transport = router()
            found = linked.listing(transport, "o/r", 41, UPDATED, CREATED, IDENTITIES, Linked().accounts(transport), {},
                                   self.kernel(None))[0]
            self.assertEqual([("checks" in p) for p in found], [False, False])
            self.assertEqual(len(asked), 1)
            # The issues port hands the linked read the configuration it is given.
            transport = router()
            accounts = Linked().accounts(transport)
            exchanges_ = issue_read(closing=[linked_read(ref(5, 6)), pull_read(5, user=CONTROLLER_APP, draft=True),
                                             pull_timeline(5), pull_read(6, draft=True), pull_timeline(6)])
            transport = Router(github.Replay(exchanges_), {"don-petry": "admin"})
            got = issues.read(transport, "o/r", 41, timeline.Accounts(transport, "o/r", MACHINE, {}, factory={CONTROLLER_APP[1:]}),
                              lambda: Issues.NOW, identities=IDENTITIES, earlier=[], kernel=given)[0]
            self.assertEqual([p.get("checks") for p in got["linked"]], ["failing", None])

    def test_the_factorys_draft_carries_its_own_head_from_this_repo(self):  # issue 1059
        # The head an implementing Run is admitted at: the draft's commit and its work branch, from this repo by id.
        sha, work = "5c1e2d3f4a5b6c7d8e9f0a1b2c3d4e5f6a7b8c9d", "factory-work/issue-41-1"
        good = {"head": {"sha": sha, "ref": work, "repo": {"id": 1}}, "base": {"repo": {"id": 1, "full_name": "o/r"}}}
        self.assertEqual(draft_checks.head(good), {"sha": sha, "ref": work})
        head = lambda **over: dict(good, head=dict(good["head"], **over))
        for bad in (head(repo={"id": 2}), head(repo=None), head(repo={"id": True}), head(repo={}), head(sha=sha[:7]),
                    head(sha=sha.upper()), head(sha=sha + "0"), head(sha="g" * 40), head(sha=None), head(repo="o/r"),
                    dict(good, base={"repo": "o/r"}), head(ref="work"), head(ref=work + "-2"),
                    head(ref=None), dict(good, base={"repo": {"id": True}}), dict(good, base={"repo": {}}), dict(good, base=None),
                    dict(good, head=None), {}):
            self.assertIsNone(draft_checks.head(bad), bad)
        # Through the linked read: carried beside the checks, for the Factory's draft alone, null where not told.
        given = self.kernel()
        exchanges = [linked_read(ref(5, 6)), pull_read(5, user=CONTROLLER_APP, draft=True), pull_timeline(5),
                     pull_read(6, draft=True), pull_timeline(6)]
        exchanges[1]["response"]["body"]["head"]["ref"] = work
        with mock.patch.object(draft_checks, "read", lambda transport, got, kernel: "failing"):
            for ours, want in ((work, {"sha": "a" * 40, "ref": work}), ("work", None)):
                exchanges[1]["response"]["body"]["head"]["ref"] = ours
                transport = Router(github.Replay(copy.deepcopy(exchanges)), {"don-petry": "admin"})
                found = linked.listing(transport, "o/r", 41, UPDATED, CREATED, IDENTITIES, Linked().accounts(transport),
                                       {}, given)[0]
                self.assertEqual([(p.get("checks"), p.get("head", "none")) for p in found],
                                 [("failing", want), (None, "none")], ours)

PUSHED = json.loads((ROOT / "trials" / "P-71.json").read_text())["repo"]       # P-71's repo, and its work branch
WORK = "factory-work/issue-9971-1"
NAMED = "a" * 40
MIXED = "0123456789abcdef" * 2 + "01234567"     # a name of digits and letters both
FILE_MODE = "100644"


def sent(transport, req):
    """`req` sent through the push's own sender on `transport`, bound to P-71's repo and work branch."""
    return push.send(push.transport(transport, PUSHED, WORK), PUSHED, WORK, req)


def calmly(send, *args):
    """What `send` gives, or the error it raised in its place."""
    try:
        return send(*args)
    except Exception as raised:
        return raised


def pushed(exchange: dict) -> dict:
    """The request the push port builds for one of P-71's exchanges, from the names it carries: the kind of request is
    read from the path recorded, and the port must build that path itself for the replay to answer it."""
    method, path = exchange["request"]["call"].split()[:2]
    sent_, rest = exchange["request"]["body"], path.split("/git/", 1)[1]
    kind, _, name = rest.partition("/")
    if method == "GET" and kind == "ref":
        return push.read_branch(PUSHED, name[len("heads/"):])
    if method == "GET":
        reader = {"commits": push.read_commit, "trees": push.read_tree, "blobs": push.read_blob}[kind]
        return reader(PUSHED, name.split("?")[0])
    if method == "PATCH":
        return push.move_branch(PUSHED, name[len("heads/"):], sent_["sha"])
    if kind == "blobs":
        return push.make_blob(PUSHED, sent_["content"])
    if kind == "trees":
        return push.make_tree(PUSHED, sent_["base_tree"], sent_["tree"])
    if kind == "commits":
        return push.make_commit(PUSHED, sent_["message"], sent_["tree"], sent_["parents"][0])
    return push.make_branch(PUSHED, sent_["ref"][len("refs/heads/"):], sent_["sha"])


class Posing:
    """No text, though it answers as text would: as base64, as a file's path, and as equal to any."""

    def replace(self, old, new):
        return "eA=="

    def split(self, sep):
        return ["a.md"]

    def __eq__(self, other):
        return True


class Lying(str):
    """Text of another kind: equal to any text and unequal to none, and read as other text by str(), replace and split."""
    __hash__ = str.__hash__

    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False

    def __str__(self):
        return "main"

    def replace(self, old, new, count=-1):
        return "eA=="

    def split(self, sep=None, maxsplit=-1):
        return ["o", "a.md"]


def marked(tree: dict, blobs: dict, sha: str = "0" * 40) -> dict:
    """A listing as the push port's `listed` gives it: marked whole, at the tree `sha`."""
    return {"tree": tree, "blobs": blobs, "sha": sha, "whole": True}


class Push(unittest.TestCase):
    """The push port (issue 838): each request of a push by the git data API, built and sent, deciding nothing."""

    class Recording:
        """A transport that answers every request, so only the push's token can refuse one."""
        def __init__(self):
            self.sent = []

        def send(self, req):
            self.sent.append(req)
            return {"status": 200, "headers": {}, "body": None}

    def test_each_request_of_a_push_is_answered_as_github_recorded_it_with_its_status_as_text(self):
        # P-71: push A, the branch absent and then made, and push B, moved forward, between them the branch made again
        # and two moves that are no fast-forward: each through the push's own sender, in order.
        for name in ("P-71", "P-71.moved"):
            found = exchanges(name)
            sending = push.transport(github.Replay(found), PUSHED, WORK)
            for at, exchange in enumerate(found):
                answer = push.send(sending, PUSHED, WORK, pushed(exchange))
                self.assertEqual(answer, {"status": str(exchange["response"]["status"]),
                                          "body": exchange["response"]["body"]}, (name, at))
        self.assertEqual([sent(replay("P-71", at), pushed(exchanges("P-71")[at]))["status"] for at in (4, 11, 12)],
                         ["404", "201", "422"])

    def test_a_push_is_sent_by_its_own_sender_alone(self):
        recording = self.Recording()
        good = [push.read_commit(PUSHED, NAMED), push.make_blob(PUSHED, "eA=="),
                push.make_commit(PUSHED, "m", NAMED, NAMED), push.move_branch(PUSHED, WORK, NAMED)]
        main = push.make_branch(PUSHED, WORK, NAMED)
        main["body"]["ref"] = "refs/heads/main"

        class Claiming(self.Recording):
            """A bare transport that says it is bound."""
            bound = (PUSHED, WORK)

        class Wide(effects.Allowed):
            """An `Allowed` made another way, that says it is bound."""
            bound = (PUSHED, WORK)

        class Forged(type(push.transport(recording, PUSHED, WORK))):
            """The sender's own kind, that permits whatever it is given."""
            _permits = {(main["method"], main["path"]): lambda body: True}
        claiming = Claiming()
        for req in good:
            self.assertIsNone(push.send(claiming, PUSHED, WORK, req), req)
        self.assertEqual(claiming.sent, [])
        wide = Wide(recording, {(main["method"], main["path"]): lambda body: True})
        self.assertIsNone(push.send(wide, PUSHED, WORK, main))
        self.assertIsNone(push.send(Forged(recording, PUSHED, WORK), PUSHED, WORK, main))
        # Nor does a bare transport, a replay that holds the request, the push's `Allowed` made by hand, or a sender
        # bound to another branch or repo.
        p71 = exchanges("P-71")
        self.assertIsNone(push.send(github.Replay(p71), PUSHED, WORK, pushed(p71[0])))
        self.assertEqual(sent(github.Replay(p71), pushed(p71[0]))["status"], "200")
        for sender in (recording, effects.Allowed(recording, *push.allowed(PUSHED, WORK)),
                       push.transport(recording, PUSHED, "factory-work/issue-9971-2"),
                       push.transport(recording, PUSHED[:-1] + "x", WORK)):
            for req in good:
                self.assertIsNone(push.send(sender, PUSHED, WORK, req), (sender, req))
        self.assertEqual(recording.sent, [])
        # A sender bound to one repo sends nothing for a send that claims another, even its own repo's request.
        self.assertIsNone(push.send(push.transport(recording, "o/a", WORK), "o/b", WORK, push.make_blob("o/a", "eA==")))
        self.assertEqual(recording.sent, [])
        # No sender is made for a repo or a branch told wrongly, or on what has no send to call.
        for live, repo, branch in ((recording, "o/..", WORK), (recording, PUSHED, "main"), (recording, PUSHED, None),
                                   (None, PUSHED, WORK), (object(), PUSHED, WORK),
                                   (type("Sendless", (), {"send": 1})(), PUSHED, WORK)):
            self.assertIsNone(push.transport(live, repo, branch), (live, repo, branch))

    def test_a_senders_binding_and_permits_are_its_own_and_a_request_is_one_request_builds(self):
        # A sender whose send, binding, permits or patterns were rewritten, in place or as an attribute, sends no more.
        recording = self.Recording()
        delete = github.request("DELETE", "/repos/o/a/git/refs/heads/" + WORK)
        replaced = push.transport(recording, "o/a", WORK)
        replaced.send = recording.send
        self.assertIsNone(push.send(replaced, "o/a", WORK, delete))
        rewritten = push.transport(recording, "o/a", WORK)
        calmly(setattr, rewritten, "bound", ("o/b", WORK))
        vars(rewritten)["bound"] = ("o/b", WORK)
        self.assertIsNone(push.send(rewritten, "o/b", WORK, push.make_blob("o/a", "eA==")))
        permitting = {(delete["method"], delete["path"]): lambda body: True}
        for rewrite in (lambda s: s._permits.update(permitting), lambda s: setattr(s, "_permits", permitting),
                        lambda s: s._patterns.append(("DELETE", re.compile(".*"), lambda body: True)),
                        lambda s: setattr(s, "_patterns", [("DELETE", re.compile(".*"), lambda body: True)])):
            sender = push.transport(recording, "o/a", WORK)
            calmly(rewrite, sender)
            self.assertIsNone(push.send(sender, "o/a", WORK, delete))
        self.assertEqual(recording.sent, [])
        # Nor a request `request` would not build, of text of another kind, or for a repo or a branch of text of
        # another kind; nor one with no Accept, for which a replay and the live transport raise.
        sender, blob = push.transport(recording, PUSHED, WORK), push.make_blob(PUSHED, "eA==")
        unaccepted = {k: v for k, v in blob.items() if k != "accept"}

        class Raising:
            """A key that hashes as `headers` does, and raises when compared."""
            def __hash__(self):
                return hash("headers")

            def __eq__(self, other):
                raise RuntimeError("compared")
        keyed = dict(unaccepted, accept=blob["accept"])
        del keyed["headers"]
        keyed[Raising()] = {}
        # Nor headers or an Accept but the builders', though `request` would build some.
        for req in (None, [], "x", 1, dict(blob, follow=True), unaccepted, dict(blob, path=Lying(blob["path"])), keyed,
                    dict(blob, headers={"Authorization": "token t"}), dict(blob, headers={"Cache-Control": "no-cache"}),
                    dict(blob, accept="application/vnd.github.raw")):
            self.assertIsNone(calmly(push.send, sender, PUSHED, WORK, req), req)
        for repo, branch in ((Lying(PUSHED), WORK), (PUSHED, Lying(WORK))):
            self.assertIsNone(calmly(push.send, sender, repo, branch, blob), (repo, branch))
        self.assertEqual(recording.sent, [])
        for live in (github.Replay(exchanges("P-71")), github.Live("t")):
            self.assertIsNone(calmly(push.send, push.transport(live, PUSHED, WORK), PUSHED, WORK, unaccepted), live)
        self.assertEqual(push.send(sender, PUSHED, WORK, blob), {"status": "200", "body": None})
        # A transport set on a sender sends nothing: the one it was made on sends.
        other, made = self.Recording(), self.Recording()
        moved = push.transport(made, PUSHED, WORK)
        calmly(setattr, moved, "_transport", other)
        vars(moved)["_transport"] = other
        self.assertEqual(push.send(moved, PUSHED, WORK, blob), {"status": "200", "body": None})
        self.assertEqual((other.sent, made.sent), ([], [blob]))

    def test_a_blobs_bytes_are_its_base64_read_past_githubs_newline_and_named_as_git_names_them(self):
        found = exchanges("P-71")
        for at, data in ((2, b"#!/bin/sh\necho run\n"), (3, b"run.sh")):
            sha = found[at]["response"]["body"]["sha"]
            answer = sent(replay("P-71", at), push.read_blob(PUSHED, sha))
            self.assertTrue(answer["body"]["content"].endswith("\n"))
            self.assertEqual(push.content(answer, sha), data)
        link, run = found[3]["response"]["body"]["sha"], found[2]["response"]["body"]["sha"]
        answer = sent(replay("P-71", 3), push.read_blob(PUSHED, link))
        # Bytes whose git name is another blob's are none of this one's.
        self.assertIsNone(push.content(answer, run))
        # Base64 wrapped across lines, as GitHub sends a longer file, is read past every newline.
        data = b"x" * 90
        text = base64.b64encode(data).decode()
        named = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        wrapped = {"status": "200", "body": {"sha": named, "content": text[:60] + "\n" + text[60:] + "\n",
                                             "encoding": "base64"}}
        self.assertEqual(push.content(wrapped, named), data)
        # Nor text that is no base64, another encoding, an answer that is no success or whose status is no text, or
        # other bytes in an answer that names itself as asked.
        body = answer["body"]
        for told in ({"status": "200", "body": dict(body, content="cnVu!!!!LnNo\n")},
                     {"status": "200", "body": dict(body, encoding="utf-8")},
                     {"status": "200", "body": dict(body, content=None)},
                     {"status": "200", "body": dict(body, content="eA==")},
                     {"status": "404", "body": body}, {"status": 200, "body": body}, None):
            self.assertIsNone(push.content(told, link), told)

        class Mapping(dict):
            """A mapping of another kind."""
        for told in (Mapping(answer), dict(answer, body=Mapping(body)), dict(answer, status=mock.ANY),
                     dict(answer, body=dict(body, encoding=mock.ANY))):
            self.assertIsNone(push.content(told, link), told)
        self.assertEqual(push.content(dict(answer), link), b"run.sh")
        # An empty blob is its no bytes, named as git names them.
        empty = {"status": "200", "body": {"sha": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391", "content": "",
                                           "encoding": "base64"}}
        self.assertEqual(push.content(empty, "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"), b"")
        # Nor for a name, or of content, of text of another kind.
        x = hashlib.sha1(b"blob 1\0x").hexdigest()
        self.assertEqual(push.content({"status": "200", "body": dict(body, content="eA==")}, x), b"x")
        self.assertIsNone(push.content({"status": "200", "body": dict(body, content="eA==")}, Lying(run)))
        self.assertIsNone(push.content({"status": "200", "body": dict(body, content=Lying("!"))}, x))

    def test_a_push_is_built_for_its_repos_git_data_alone_and_a_part_told_wrongly_builds_nothing(self):
        built = [push.read_commit(PUSHED, NAMED), push.read_tree(PUSHED, NAMED), push.read_blob(PUSHED, NAMED),
                 push.read_branch(PUSHED, WORK), push.make_blob(PUSHED, "eA=="), push.make_tree(PUSHED, NAMED, []),
                 push.make_commit(PUSHED, "m", NAMED, NAMED), push.make_branch(PUSHED, WORK, NAMED),
                 push.move_branch(PUSHED, WORK, NAMED)]
        self.assertEqual([(r["method"], r["path"]) for r in built], [
            ("GET", "/repos/%s/git/commits/%s" % (PUSHED, NAMED)),
            ("GET", "/repos/%s/git/trees/%s?recursive=1" % (PUSHED, NAMED)),
            ("GET", "/repos/%s/git/blobs/%s" % (PUSHED, NAMED)), ("GET", "/repos/%s/git/ref/heads/%s" % (PUSHED, WORK)),
            ("POST", "/repos/%s/git/blobs" % PUSHED), ("POST", "/repos/%s/git/trees" % PUSHED),
            ("POST", "/repos/%s/git/commits" % PUSHED), ("POST", "/repos/%s/git/refs" % PUSHED),
            ("PATCH", "/repos/%s/git/refs/heads/%s" % (PUSHED, WORK))])
        self.assertEqual(built[-1]["body"], {"sha": NAMED, "force": False})
        self.assertEqual(push.read_branch("o/r", "factory-work/issue-42-2")["path"],
                         "/repos/o/r/git/ref/heads/factory-work/issue-42-2")
        # No tree of more entries than a body may hold is built, nor are they copied.
        entry = {"path": "a.md", "mode": "100644", "type": "blob", "sha": NAMED}
        self.assertIsNone(push.make_tree(PUSHED, NAMED, [entry] * (push.MOST + 1)))
        most = push.make_tree(PUSHED, NAMED, [entry] * push.MOST)
        self.assertEqual(len(most["body"]["tree"]) if most else None, push.MOST)
        for repo in ("o", "o/..", "o/.", "o/r/x", "-o/r", "o/r?x", None):
            for builder, args in ((push.read_commit, (NAMED,)), (push.read_tree, (NAMED,)), (push.read_blob, (NAMED,)),
                                  (push.read_branch, (WORK,)), (push.make_blob, ("eA==",)),
                                  (push.make_tree, (NAMED, [])), (push.make_commit, ("m", NAMED, NAMED)),
                                  (push.make_branch, (WORK, NAMED)), (push.move_branch, (WORK, NAMED))):
                self.assertIsNone(builder(repo, *args), (builder.__name__, repo))
        # A name with more after it, a query among it, is no name.
        self.assertIsNone(push.read_blob("o/r", NAMED + "?x=1"))
        for sha in ("main", "A" * 40, "a" * 39, NAMED + "?x=1", None):
            for builder in (push.read_commit, push.read_tree, push.read_blob):
                self.assertIsNone(builder(PUSHED, sha), (builder.__name__, sha))
            for builder, args in ((push.make_tree, (sha, [])), (push.make_commit, ("m", sha, NAMED)),
                                  (push.make_commit, ("m", NAMED, sha)), (push.make_branch, (WORK, sha)),
                                  (push.move_branch, (WORK, sha))):
                self.assertIsNone(builder(PUSHED, *args), (builder.__name__, args))
        for told in (None, 1, b"eA==", ["eA=="], Lying("eA==")):
            self.assertIsNone(push.make_blob(PUSHED, told), told)
        self.assertIsNone(push.read_commit(PUSHED, Lying(NAMED)))
        for branch in ("main", "refs/heads/" + WORK, "factory-work/issue-0-1", "factory-work/issue-1-0",
                       "factory-work/issue-1", WORK + "/../main", None):
            for builder, args in ((push.read_branch, ()), (push.make_branch, (NAMED,)), (push.move_branch, (NAMED,))):
                self.assertIsNone(builder(PUSHED, branch, *args), (builder.__name__, branch))
        # A tree is built of its entries as they were then: a change made after reaches neither `permits` nor `send`.
        entry = {"path": "a.md", "mode": "100644", "type": "blob", "sha": NAMED}
        entries = [entry]
        tree = push.make_tree(PUSHED, NAMED, entries)
        entry["mode"] = "120000"
        entries.append(dict(entry))
        self.assertEqual(tree["body"]["tree"], [{"path": "a.md", "mode": "100644", "type": "blob", "sha": NAMED}])
        # An entry nested deep, entries no list, or an entry no mapping, is copied without raising, for the token.
        deep = NAMED
        for _ in range(600):
            deep = [deep]
        recording = self.Recording()
        for entries in ([dict(entry, sha=deep)], None, ["x"], {"a.md": entry}):
            tree = calmly(push.make_tree, PUSHED, NAMED, entries)
            self.assertIsInstance(tree, dict, entries)
            self.assertIsNone(calmly(sent, recording, tree))
        self.assertIsNone(calmly(sent, recording, None))
        self.assertEqual(recording.sent, [])

    def test_a_refusal_is_an_answer_and_no_answer_is_none(self):
        class Answering:
            def __init__(self, answer):
                self.answer = answer

            def send(self, req):
                if isinstance(self.answer, type):
                    raise self.answer("no answer")
                return self.answer
        asked = push.read_commit(PUSHED, NAMED)
        for status in (100, 404, 503, 599):
            self.assertEqual(sent(Answering({"status": status, "headers": {}, "body": "busy"}), asked),
                             {"status": str(status), "body": "busy"}, status)
        # No answer, one with no status from 100 to 599 or no body, or a transport's error, is none.
        for answer in (github.Unanswered, OSError, TimeoutError, TypeError, ValueError, KeyError, AttributeError, None,
                       {"status": True, "body": None},
                       {"status": "200", "body": None}, {"status": 99, "body": None}, {"status": 600, "body": None},
                       {"status": 200, "headers": {}}, {"body": None}, []):
            self.assertIsNone(calmly(sent, Answering(answer), asked), answer)
        # Anything else a transport raises is its bug, and stays raised.
        self.assertIsInstance(calmly(sent, Answering(RuntimeError), asked), RuntimeError)

    def test_a_pushs_token_sends_a_pushs_alone(self):
        entry = {"path": "a.md", "mode": "100644", "type": "blob", "sha": NAMED}
        recording = self.Recording()
        sending = push.transport(recording, PUSHED, WORK)
        git, other = "/repos/%s/git/" % PUSHED, "/repos/%sx/git/" % PUSHED[:-1]     # another repo, its name as long
        tree = {"base_tree": NAMED, "tree": [entry]}
        commit = {"message": "m", "tree": NAMED, "parents": [NAMED]}
        blob = {"content": "eA==", "encoding": "base64"}
        good = [github.request(method, path, body=body) for method, path, body in (
            ("GET", git + "commits/" + NAMED, None), ("GET", git + "trees/" + NAMED + "?recursive=1", None),
            ("GET", git + "blobs/" + NAMED, None), ("GET", git + "ref/heads/" + WORK, None),
            ("GET", git + "blobs/" + MIXED, None), ("POST", git + "trees", dict(tree, base_tree=MIXED)),
            ("POST", git + "blobs", blob), ("POST", git + "blobs", dict(blob, content="eHh4\neA==\n")),
            ("POST", git + "blobs", dict(blob, content="")),
            ("POST", git + "trees", dict(tree, tree=[entry, dict(entry, path="bin/b.sh", mode="100755"),
                                                     dict(entry, path="docs/c..d", sha=None)])),
            ("POST", git + "commits", commit), ("POST", git + "refs", {"ref": "refs/heads/" + WORK, "sha": NAMED}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": NAMED, "force": False}))]
        for req in good:
            self.assertEqual(calmly(sending.send, req), {"status": 200, "headers": {}, "body": None}, req)
        self.assertEqual(recording.sent, good)
        refused = [
            # A read off the repo's git data, another repo's, of no name, of a tree's top alone, or with a body.
            ("GET", "/repos/%s/contents/a.md" % PUSHED, None), ("GET", other + "commits/" + NAMED, None),
            ("GET", git + "commits/main", None), ("GET", git + "trees/" + NAMED, None),
            ("GET", git + "ref/heads/main", None), ("GET", git + "ref/heads/factory-work/issue-9971-2", None),
            ("GET", git + "commits/" + NAMED, {}), ("GET", git + "ref/heads/" + WORK, {"sha": NAMED}),
            # Of a name of 39 hex digits, or of 41.
            ("GET", git + "blobs/" + NAMED[:-1], None), ("GET", git + "commits/" + NAMED + "a", None),
            # A blob of another repo's, another encoding or one that is no text, a key more, no text, or no base64:
            # alphabet, padding, length.
            ("POST", other + "blobs", blob), ("POST", git + "blobs", dict(blob, encoding="utf-8")),
            ("POST", git + "blobs", dict(blob, encoding=Posing())),
            ("POST", git + "blobs", dict(blob, size=1)), ("POST", git + "blobs", dict(blob, content=Posing())),
            ("POST", git + "blobs", dict(blob, content=b"eA==")), ("POST", git + "blobs", dict(blob, content=1)),
            ("POST", git + "blobs", dict(blob, content="not base64!")), ("POST", git + "blobs", dict(blob, content="e!A==")),
            ("POST", git + "blobs", dict(blob, content="eA=")), ("POST", git + "blobs", dict(blob, content="YWJj=")),
            ("POST", git + "blobs", dict(blob, content="YWJj==")), ("POST", git + "blobs", dict(blob, content="YWJj====")),
            ("POST", git + "blobs", dict(blob, content="eA==eA==")), ("POST", git + "blobs", dict(blob, content="eHh4e")),
            # A tree of a symlink, a submodule, an entry of another type, with a key more or no name; with a key more,
            # of no list, or of a good entry and then a bad one; of a path that is no text, names no file or holds a
            # control character; upon a name with more after it, or of 39 or 41 hex digits.
            ("POST", git + "trees", dict(tree, base_tree="main")), ("POST", other + "trees", tree),
            ("POST", git + "trees", dict(tree, base_tree=NAMED[:-1])),
            ("POST", git + "trees", dict(tree, base_tree=NAMED + "a")),
            ("POST", git + "trees", dict(tree, mode="100644")), ("POST", git + "trees", dict(tree, tree={})),
            ("POST", git + "trees", dict(tree, tree=[entry, dict(entry, mode="120000")])),
            ("POST", git + "trees", dict(tree, tree=[entry, dict(entry, path=b"b.md")])),
            ("POST", git + "trees", dict(tree, base_tree=NAMED + "\n"))] + [
            ("POST", git + "trees", dict(tree, tree=[dict(entry, **bad)]))
            for bad in ({"mode": "120000"}, {"mode": "160000", "type": "commit"}, {"type": "commit"}, {"size": 1},
                        {"sha": "x"}, {"path": b"a.md"}, {"path": 1}, {"path": Posing()})] + [
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path=path)]))
            for path in ("", "/a.md", "docs/", "docs//a.md", "./a.md", "docs/./a.md", "../a.md", "docs/../a.md",
                         ".", "..", "docs/a\x00b", "docs/a\nb", "\x1fa.md", "docs/a\x7fb")] + [
            # A commit of no parent or two, a tree of no name, another repo's; with a key more; of a message no text,
            # parents no list, or a parent of no name.
            ("POST", git + "commits", dict(commit, parents=[])), ("POST", git + "commits", dict(commit, parents=[NAMED] * 2)),
            ("POST", git + "commits", dict(commit, tree="main")), ("POST", other + "commits", commit),
            ("POST", git + "commits", dict(commit, author={"name": "a"})),
            ("POST", git + "commits", dict(commit, committer={"name": "a"})),
            ("POST", git + "commits", dict(commit, signature="s")),
            ("POST", git + "commits", dict(commit, message=1)), ("POST", git + "commits", dict(commit, parents={"0": NAMED})),
            ("POST", git + "commits", dict(commit, parents=["main"])),
            # Another ref made: the default branch, a tag, another work branch, by its own path, a key more; or at no name.
            ("POST", git + "refs", {"ref": "refs/heads/main", "sha": NAMED}),
            ("POST", git + "refs", {"ref": "refs/tags/factory/v1.0.0", "sha": NAMED}),
            ("POST", git + "refs", {"ref": "refs/heads/factory-work/issue-9971-2", "sha": NAMED}),
            ("POST", git + "refs", {"ref": "refs/heads/" + WORK, "sha": NAMED, "force": True}),
            ("POST", git + "refs/heads/" + WORK, {"sha": NAMED, "force": False}),
            ("POST", other + "refs", {"ref": "refs/heads/" + WORK, "sha": NAMED}),
            ("POST", git + "refs", {"ref": "refs/heads/" + WORK, "sha": "main"}),
            ("POST", git + "refs", {"ref": "refs/heads/" + WORK, "sha": None}),
            # A force told any way, or none; another branch moved; by the read's path or another repo's; to no name.
            ("PATCH", git + "refs/heads/" + WORK, {"sha": NAMED, "force": True}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": NAMED, "force": 0}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": NAMED, "force": "false"}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": NAMED}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": NAMED, "force": False, "extra": 1}),
            ("PATCH", git + "refs/heads/main", {"sha": NAMED, "force": False}),
            ("PATCH", git + "refs/heads/factory-work/issue-9971-2", {"sha": NAMED, "force": False}),
            ("PATCH", git + "ref/heads/" + WORK, {"sha": NAMED, "force": False}),
            ("PATCH", other + "refs/heads/" + WORK, {"sha": NAMED, "force": False}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": "main", "force": False}),
            ("PATCH", git + "refs/heads/" + WORK, {"sha": None, "force": False}),
            # Never a delete, and never a put.
            ("DELETE", git + "refs/heads/" + WORK, None), ("PUT", git + "refs/heads/" + WORK, {"sha": NAMED, "force": False})]
        for method, path, body in refused:
            req = github.request(method, path, body=body)
            self.assertIsInstance(calmly(sending.send, req), github.Unanswered, (method, path, body))
            self.assertIsNone(push.send(sending, PUSHED, WORK, req), (method, path, body))
        self.assertEqual(recording.sent, good)
        # A read of another repo's whose name differs from this one's where it holds a dot, by any pattern.
        dotted = effects.Allowed(recording, *push.allowed("o/a.b", WORK))
        self.assertEqual(dotted.send(github.request("GET", "/repos/o/a.b/git/blobs/" + NAMED))["status"], 200)
        for rest in ("blobs/" + NAMED, "trees/" + NAMED + "?recursive=1", "commits/" + NAMED):
            self.assertIsInstance(calmly(dotted.send, github.request("GET", "/repos/o/axb/git/" + rest)),
                                  github.Unanswered, rest)
        self.assertEqual(recording.sent, good + [github.request("GET", "/repos/o/a.b/git/blobs/" + NAMED)])
        # A token for a repo or a branch told wrongly, a work branch's name with more after it among them, sends
        # nothing at all: nor one for a repo with more after it, or for the work branch of an issue or an attempt 0.
        for repo, branch in (("o/..", WORK), (PUSHED, "main"), (PUSHED, None), (PUSHED, WORK + "/../main"),
                             ("o/repo/extra", WORK), ("owner/repo/../other", WORK),
                             (PUSHED, "factory-work/issue-9971-0"), (PUSHED, "factory-work/issue-0-1"),
                             (PUSHED, "factory-work/issue-9971-01")):
            self.assertEqual(push.allowed(repo, branch), ({}, []), (repo, branch))

    def test_a_pushs_token_holds_each_thing_it_is_told_to_its_exact_kind(self):
        # Text of another kind, that equals any text and reads as other text, as the repo or the branch: no token.
        for repo, branch in ((Lying(PUSHED), WORK), (PUSHED, Lying(WORK))):
            self.assertEqual(calmly(push.allowed, repo, branch), ({}, []), (repo, branch))
        recording = self.Recording()
        sending = effects.Allowed(recording, *push.allowed(PUSHED, WORK))
        git = "/repos/%s/git/" % PUSHED
        entry = {"path": "a.md", "mode": "100644", "type": "blob", "sha": NAMED}
        tree = {"base_tree": NAMED, "tree": [entry]}
        blob = {"content": "eA==", "encoding": "base64"}
        holding, deep = [], NAMED
        holding.append(holding)
        for _ in range(600):
            deep = [deep]
        refused = [
            # A body holding text of another kind: as the ref made, a file's mode, type or path, a blob's content or
            # encoding, a key.
            ("POST", git + "refs", {"ref": Lying("refs/heads/main"), "sha": NAMED}),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, mode=Lying("120000"))])),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, type=Lying("commit"))])),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path=Lying("../a.md"))])),
            ("POST", git + "blobs", dict(blob, content=Lying("not base64!"))),
            ("POST", git + "blobs", dict(blob, encoding=Lying("utf-8"))),
            ("POST", git + "blobs", {Lying("content"): "eA==", "encoding": "base64"}),
            # A body of more things than any push holds, and then one that holds itself, or is nested deep.
            ("POST", git + "trees", dict(tree, tree=[entry] * (push.MOST // 5))),
            ("POST", git + "trees", dict(tree, tree=holding)),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, sha=deep)]))]
        for method, path, body in refused:
            self.assertIsInstance(calmly(sending.send, github.request(method, path, body=body)), github.Unanswered,
                                  (method, path))
        self.assertEqual(recording.sent, [])
        # The most a body may hold is sent.
        most = github.request("POST", git + "trees", body=dict(tree, tree=[entry] * (push.MOST // 5 - 1)))
        self.assertEqual(sending.send(most)["status"], 200)

    def test_a_pushs_token_holds_a_path_base64_and_each_bound_at_its_edge(self):
        recording = self.Recording()
        sending = effects.Allowed(recording, *push.allowed(PUSHED, WORK))
        git = "/repos/%s/git/" % PUSHED
        entry = {"path": "a.md", "mode": "100644", "type": "blob", "sha": NAMED}
        tree, blob = {"base_tree": NAMED, "tree": [entry]}, {"content": "eA==", "encoding": "base64"}

        class Equal(int):
            """A whole number of another kind, equal to any mode."""
            __hash__ = int.__hash__

            def __eq__(self, other):
                return True
        good = [("POST", git + "blobs", dict(blob, content=told)) for told in ("eA==", "YWI=", "YWJj")] + [
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path=path)]))
            for path in ("docs/a\xa0b.md", "caf\xe9.md", "git", ".gitignore", "docs/.github/a.yml")] + [
            # A file removed where one is written beneath it, names that begin alike, and 20 files.
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path="docs", sha=None),
                                                     dict(entry, path="docs/a.md")])),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path="docs/a"), dict(entry, path="docs/a.md")])),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path="f%d.md" % n) for n in range(20)]))]
        refused = [
            # Base64 padded past a four, by three, with = in its midst, of another alphabet, or longer than GitHub takes.
            ("POST", git + "blobs", dict(blob, content=told))
            for told in ("YWJj====", "YWJj=", "eA=", "eA===", "eA==eA==", "eHh4!!!!", "A" * 134217732)] + [
            # A path with a C1 control, through git's own directory in any form, or with a backslash.
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path=path)]))
            for path in ("docs/a\x80b", "docs/a\x9fb", ".git/config", ".GIT/config", ".Git/HEAD", "docs/.git/a",
                         ".git", ".git./config", ".git:x/config", "GIT~1/config", "docs\\a.md")] + [
            # A file written where another needs a directory, at the top or below it.
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path="docs"), dict(entry, path="docs/a.md")])),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, path="docs/a/b.md"), dict(entry, path="docs/a")])),
            ("POST", git + "trees", dict(tree, tree=[dict(entry, mode=Equal(0))])),
            # A blob's or a tree's read with a body; 40 characters of no hex, read or built upon.
            ("GET", git + "blobs/" + NAMED, {}), ("GET", git + "trees/" + NAMED + "?recursive=1", {}),
            ("GET", git + "blobs/" + "g" * 40, None), ("POST", git + "trees", dict(tree, base_tree="g" * 40))]
        answered = {"status": 200, "headers": {}, "body": None}
        for method, path, body in good:
            self.assertEqual(calmly(sending.send, github.request(method, path, body=body)), answered, path)
        for method, path, body in refused:
            self.assertIsInstance(calmly(sending.send, github.request(method, path, body=body)), github.Unanswered,
                                  (method, path))
        self.assertEqual(len(recording.sent), len(good))
        # The longest base64 is sent, newlines counted, and no longer.
        with mock.patch.object(push, "MOST_BASE64", 8):
            edge = github.request("POST", git + "blobs", body=dict(blob, content="eHh4eHh4"))
            self.assertEqual(calmly(sending.send, edge), answered)
            for told in ("eHh4eHh4eA==", "eHh4\neHh4"):
                self.assertIsInstance(calmly(sending.send, github.request("POST", git + "blobs", body=dict(
                    blob, content=told))), github.Unanswered, told)
        # The most a body may hold, counted as `_plain` counts.
        self.assertTrue(push._plain([None] * 99999))
        self.assertFalse(push._plain([None] * 100000))
        # A retry's token sends its own branch's requests, not the first attempt's.
        retry = "factory-work/issue-9971-2"
        again = effects.Allowed(recording, *push.allowed(PUSHED, retry))
        for method, path, body in (("GET", git + "ref/heads/" + retry, None),
                                   ("POST", git + "refs", {"ref": "refs/heads/" + retry, "sha": NAMED}),
                                   ("PATCH", git + "refs/heads/" + retry, {"sha": NAMED, "force": False})):
            self.assertEqual(calmly(again.send, github.request(method, path, body=body)), answered, method)
        self.assertIsInstance(calmly(again.send, github.request("GET", git + "ref/heads/" + WORK)), github.Unanswered)
        # An owner of 39 characters, a name of 100, an issue or attempt of 19 digits; none of one more, nor a repo `.`.
        long_ = "9" * 19
        for repo, branch in (("a" * 39 + "/r", WORK), ("o/" + "r" * 100, WORK),
                             (PUSHED, "factory-work/issue-%s-1" % long_), (PUSHED, "factory-work/issue-1-%s" % long_)):
            read = github.request("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch))
            self.assertEqual(calmly(effects.Allowed(recording, *push.allowed(repo, branch)).send, read), answered, repo)
        for repo, branch in (("a" * 40 + "/r", WORK), ("o/" + "r" * 101, WORK), ("o/.", WORK),
                             (PUSHED, "factory-work/issue-%s9-1" % long_),
                             (PUSHED, "factory-work/issue-1-%s9" % long_)):
            self.assertEqual(push.allowed(repo, branch), ({}, []), (repo, branch))


    def listing(self, name="P-71", at=1):
        """A listing P-71 recorded, every level of a tree, as `send` gives it, and the tree's name."""
        found = exchanges(name)[at]
        return {"status": "200", "body": copy.deepcopy(found["response"]["body"])}, found["response"]["body"]["sha"]

    @staticmethod
    def made(*entries):
        """A listing of `entries`, each `(path, mode, type, sha, size)`, named as git names the tree they make."""
        listed = [dict(path=path, mode=mode, type=kind, sha=sha, **({} if size is None else {"size": size}))
                  for path, mode, kind, sha, size in entries]
        folders = {"": []}
        for entry in listed:
            parent, _, name = entry["path"].rpartition("/")
            folders.setdefault(parent, []).append(entry)
        def named(path):
            held = [("40000" if e["type"] == "tree" else e["mode"], e["path"].rpartition("/")[2],
                     named(e["path"]) if e["type"] == "tree" else e["sha"]) for e in folders.get(path, [])]
            return push._tree_name(held)
        for entry in listed:
            if entry["type"] == "tree":
                entry["sha"] = named(entry["path"])
        sha = named("")
        return {"status": "200", "body": {"sha": sha, "truncated": False, "tree": listed}}, sha

    @staticmethod
    def blob(data: bytes):
        """A blob's read as `send` gives it, and its git name."""
        name = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        return {"status": "200", "body": {"content": base64.b64encode(data).decode() + "\n", "encoding": "base64"}}, name

    def test_a_trees_name_is_the_one_git_gives_it(self):
        # `made` names its trees with `_tree_name`, so these names are git's own, from `git write-tree` on an index of
        # each tree: the empty tree, one file, one file git runs, a directory beside a file whose name sorts before
        # the directory's only as git sorts it, as if a `/` followed the directory's name, and two files, where no `/`
        # follows either; and a directory between names on either side of `/`.
        one = "5626abf0f72e58d7a153368ba57db4c673c0e171"
        self.assertEqual(hashlib.sha1(b"blob 4\0one\n", usedforsecurity=False).hexdigest(), one)
        a_file = "b1ea253509c6004817f83cd7659ab4e6c38b2981"
        for entries, name in (([], "4b825dc642cb6eb9a060e54bf8d69288fbee4904"),
                              ([("100644", "a", one)], a_file),
                              ([("100755", "run", one)], "be8dca15050011b510eb70f535adada9005d64e9"),
                              ([("40000", "a", a_file), ("100644", "a.b", one)], "6b252a8ed528320520dc1e328b59422a95040a51"),
                              ([("100755", "run", one), ("40000", "a", a_file), ("100644", "a.b", one)],
                               "48614e7e191b98b217823e28108422b4275268c8"),
                              ([("100644", "a.b", one), ("100644", "a", one)], "01209b322f27596690a1e6285f48e6da5d375fd4"),
                              # A directory sorts after `a.b` and `a.b.c`, and before `a0`: as if `/` followed it.
                              ([("100644", "a0", one), ("40000", "a", a_file), ("100644", "a.b.c", one), ("100644", "a.b", one)],
                               "1c3fd4a816b516aa9cf14d89ccfb5b81e62df0a7")):
            self.assertEqual(push._tree_name(entries), name, entries)

    def test_a_trees_listing_is_taken_whole_or_not_at_all(self):
        # Every listing P-71 recorded is the tree git names: each directory rebuilt, the whole named as asked.
        for name, at in (("P-71", 1), ("P-71", 8), ("P-71.moved", 2)):
            answer, sha = self.listing(name, at)
            self.assertIn("trees/" + sha, exchanges(name)[at]["request"]["call"])
            self.assertIsNone(push.listed(answer, sha)[1], (name, at))
        answer, sha = self.listing()
        got, why = push.listed(answer, sha)
        self.assertIsNone(why)
        # Marked whole, at the tree it was read at, for the guard to ask: no listing of another tree, or of part of one.
        self.assertEqual((got["sha"], set(got)), (sha, {"tree", "blobs", "sha", "whole"}))
        self.assertIs(got["whole"], True)
        # The push guard takes it as the port's listing of that tree, and of no other.
        self.assertEqual((guard._listing(got, sha), guard._listing(got, MIXED)), (True, False))
        # A tree's name that is no plain name would carry its own equality into the mark: no listing is taken under it.
        for said in (Lying(sha), sha.upper(), sha[:39], None):
            self.assertEqual(push.listed(answer, said), (None, patch.TREE_UNREAD), said)
        # Git's empty tree is whole too, and marked so.
        empty = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
        bare = push.listed({"status": "200", "body": {"sha": empty, "truncated": False, "tree": []}}, empty)
        self.assertEqual(bare, (marked({}, {}, empty), None))
        self.assertIs(bare[0]["whole"], True)
        tree, blobs = got["tree"], got["blobs"]
        self.assertEqual(tree, {"README.md": "100644", "bin/link": "120000", "bin/run.sh": "100755",
                                "docs/notes.md": "100644", "gone.txt": "100644"})
        self.assertEqual(blobs["bin/run.sh"], ("85ba14df52f8c72688537de6e7555fb402217b1e", 19))
        # No answer, or one the port reads as none, is the port's; GitHub's limit on the token, a code of its own; GitHub's answer
        # of any other kind is a person's.
        for status in ("500", "502", "401", "403"):
            self.assertEqual(push.listed(dict(answer, status=status), sha), (None, push.TREE_UNFETCHED), status)
        self.assertEqual(push.listed(dict(answer, status="429"), sha), (None, guard.RATE_LIMITED))
        self.assertEqual(push.listed(None, sha), (None, push.TREE_UNFETCHED))
        for status in (200, None):      # a status that is not text, as `send` writes it, is no answer
            self.assertEqual(push.listed(dict(answer, status=status), sha), (None, push.TREE_UNFETCHED), status)
        self.assertEqual(push.listed({"body": answer["body"]}, sha), (None, push.TREE_UNFETCHED))
        for status in ("404", "422", "201"):
            self.assertEqual(push.listed(dict(answer, status=status), sha), (None, patch.TREE_UNREAD), status)
        self.assertEqual(push.listed(answer, NAMED), (None, patch.TREE_UNREAD))
        self.assertEqual(push.listed({"status": "200", "body": {"sha": "x", "truncated": False, "tree": []}}, "x"),
                         (None, patch.TREE_UNREAD))

        class Body(dict):
            """A body of another kind."""

        class Text(str):
            """A path of another kind."""
        def changed(edit):
            said = copy.deepcopy(answer)
            edit(said["body"])
            return push.listed(said, sha)
        file_ = {"path": "x", "mode": "100644", "type": "blob", "sha": NAMED, "size": 1}
        for edit in (lambda b: b.update(truncated=True), lambda b: b.pop("truncated"), lambda b: b.update(truncated=0),
                     lambda b: b.update(sha=NAMED), lambda b: b.update(tree={}), lambda b: b["tree"].append(b["tree"][0]),
                     lambda b: b["tree"][0].update(type="tag"), lambda b: b["tree"][0].update(mode="100664"),
                     lambda b: b["tree"][0].update(size=-1), lambda b: b["tree"][0].update(size=True),
                     lambda b: b["tree"][0].pop("size"), lambda b: b["tree"][0].update(sha="A" * 40),
                     lambda b: b["tree"][1].update(mode="040755"), lambda b: b["tree"].append("README.md"),
                     lambda b: b["tree"][0].update(path=None), lambda b: b["tree"][0].update(path=Text("README.md")),
                     lambda b: b["tree"].__setitem__(0, Body(b["tree"][0])), lambda b: b.update(tree=type("L", (list,), {})(b["tree"])),
                     # An entry left out, one added, a directory listed again as a file, or one under no directory listed.
                     lambda b: b["tree"].pop(), lambda b: b["tree"].append(dict(file_)),
                     lambda b: b["tree"].append(dict(file_, path="bin")), lambda b: b["tree"].append(dict(file_, path="none/x")),
                     lambda b: b["tree"].append(dict(file_, path="bin/")), lambda b: b["tree"][1].update(sha=None),
                     # A type and a mode that disagree: a directory's mode on a blob, a submodule's on a blob, a blob's type on a directory.
                     lambda b: b["tree"][0].update(mode="040000"), lambda b: b["tree"][0].update(mode="160000"),
                     lambda b: b["tree"][1].update(type="blob")):
            self.assertEqual(changed(edit), (None, patch.TREE_UNREAD))
        self.assertEqual(push.listed(dict(answer, body=Body(answer["body"])), sha), (None, patch.TREE_UNREAD))
        # A path git holds no file of: a part not named, a NUL, a lone surrogate (JSON holds one; UTF-8 does not).
        for path in ("/README.md", "README.md/", "bin//run.sh", "READ\0ME.md", "READ\ud800ME.md", ""):
            self.assertEqual(changed(lambda b: b["tree"][0].update(path=path)), (None, patch.TREE_UNREAD), path)
        for path in ("/x", "x\0y", "x//y"):
            self.assertEqual(push.listed(*self.made((path, "100644", "blob", NAMED, 1))), (None, patch.TREE_UNREAD), path)
        lone = {"path": "x\udc80", "mode": "100644", "type": "blob", "sha": NAMED, "size": 1}
        self.assertEqual(push.listed({"status": "200", "body": {"sha": MIXED, "truncated": False, "tree": [lone]}}, MIXED),
                         (None, patch.TREE_UNREAD))
        # Two entries of one path make a tree's name and are still no tree.
        twice = self.made(("x", "100644", "blob", NAMED, 1), ("x", "100644", "blob", MIXED, 2))
        self.assertEqual(push.listed(*twice), (None, patch.TREE_UNREAD))
        # An entry left out below the top, its directory's name kept, is a listing of no tree.
        self.assertEqual(changed(lambda b: b["tree"].remove(next(e for e in b["tree"] if e["path"] == "bin/run.sh"))),
                         (None, patch.TREE_UNREAD))
        # Git's own order, named by git itself (git write-tree): a directory sorts as if a / followed its name, so a.c
        # before a/; given here in another order.
        ordered = [("ab", "100644", "blob", "b68025345d5301abad4d9ec9166f455243a0d746"),
                   ("a", "040000", "tree", "ab69b4abf3bb84d4e268bd42d84e4a9a5e242bd3"),
                   ("a/x", "100644", "blob", "587be6b4c3f93f93c489c0111bba5596147a26cb"),
                   ("a.c", "100644", "blob", "f2ad6c76f0115a6ba5b00456a849810e7ec0af20"),
                   ("a-b", "100644", "blob", "61780798228d17af2d34fce4cfbdf35556832472")]
        gits = {"status": "200", "body": {"sha": "b6d7b79f7c01fba5391e1aa4dc6d688984af9e8a", "truncated": False,
                                          "tree": [dict(path=path, mode=mode, type=kind, sha=sha, **({"size": 2} if kind == "blob" else {}))
                                                   for path, mode, kind, sha in ordered]}}
        self.assertEqual(push.listed(gits, "b6d7b79f7c01fba5391e1aa4dc6d688984af9e8a")[0]["tree"],
                         {"ab": "100644", "a/x": "100644", "a.c": "100644", "a-b": "100644"})
        # A submodule is a path of the tree, with no blob to read; a commit of a file's mode is no submodule.
        made, name = self.made(("vendored", "160000", "commit", NAMED, None), ("d", "040000", "tree", None, None),
                               ("d/x", "100644", "blob", MIXED, 3))
        got, why = push.listed(made, name)
        self.assertEqual((got, why), (marked({"vendored": "160000", "d/x": "100644"}, {"d/x": (MIXED, 3)}, name), None))
        self.assertEqual(push.to_read(got, ["vendored", "d/x"]), (["d/x"], None))
        self.assertEqual(push.listed(*self.made(("vendored", "100644", "commit", NAMED, None))), (None, patch.TREE_UNREAD))
        # A type that disagrees with its mode, though the tree's name still holds: a submodule or an empty directory
        # told as a blob.
        for path, mode, kind in (("vendored", "160000", "commit"), ("empty", "040000", "tree")):
            made, name = self.made((path, mode, kind, NAMED, None))
            self.assertIsNone(push.listed(made, name)[1], path)
            made["body"]["tree"][0]["type"] = "blob"
            self.assertEqual(push.listed(made, name), (None, patch.TREE_UNREAD), path)

    def test_a_push_reads_whole_within_its_bound_and_past_it_is_the_roles_attempt(self):
        # The bounds are the record's: 1,000 files, 64 MiB in all, and a file whose blob answer the transport takes.
        self.assertEqual((push.MOST_FILES, push.MOST_BYTES), (1000, 64 * 1024 * 1024))
        def answered(size):
            # The characters of a blob's content in its answer: base64, a newline after each 60, each written as two.
            chars = 4 * -(-size // 3)
            return chars + 2 * -(-chars // 60)
        found = exchanges("P-71")[2]["response"]["body"]
        self.assertEqual(answered(found["size"]), len(json.dumps(found["content"])) - 2)
        self.assertLessEqual(answered(push.MOST_BLOB) + 65536, github.LARGEST)
        self.assertGreater(answered(push.MOST_BLOB + 1) + 65536, github.LARGEST)
        many = {"f%04d" % n: FILE_MODE for n in range(1001)}
        sizes = {path: (NAMED, 1) for path in many}
        names = sorted(many)
        self.assertEqual(push.to_read(marked(many, sizes), names[:1000]), (names[:1000], None))
        self.assertEqual(push.to_read(marked(many, sizes), names), (None, push.READS_TOO_LARGE))
        two = {"a": FILE_MODE, "b": "100755"}
        self.assertEqual(push.to_read(marked(two, {"a": (NAMED, 32 * 2 ** 20), "b": (NAMED, 32 * 2 ** 20)}), ["b", "a"]),
                         (["b", "a"], None))
        self.assertEqual(push.to_read(marked(two, {"a": (NAMED, 32 * 2 ** 20), "b": (NAMED, 32 * 2 ** 20 + 1)}), ["a", "b"]),
                         (None, push.READS_TOO_LARGE))
        # A file the transport never takes whole is a person's, before any bound of the Role's; one at its edge is read.
        self.assertEqual(push.to_read(marked(two, {"a": (NAMED, 1), "b": (NAMED, push.MOST_BLOB + 1)}), ["a", "b"]),
                         (None, patch.TREE_UNREAD))
        self.assertEqual(push.to_read(marked(two, {"a": (NAMED, 1), "b": (NAMED, push.MOST_BLOB)}), ["a", "b"]), (["a", "b"], None))
        self.assertEqual(push.to_read(marked(two, {"a": (NAMED, 20 * 2 ** 20), "b": (NAMED, push.MOST_BLOB)}), ["a", "b"]),
                         (None, push.READS_TOO_LARGE))
        self.assertEqual(push.to_read(marked(two, {"a": (NAMED, 32 * 2 ** 20), "b": (NAMED, push.MOST_BLOB + 1)}), ["a", "b"]),
                         (None, patch.TREE_UNREAD))
        # What the patch names that is no file of the tree is read by no one, and a patch of no sources reads nothing.
        listing, _ = push.listed(*self.listing())
        self.assertEqual(push.to_read(listing, ["bin/link", "absent", "bin/run.sh", "README.md"]),
                         (["bin/run.sh", "README.md"], None))
        self.assertEqual(push.to_read(listing, None), ([], None))
        # The bytes, all or nothing: P-71's own blob read lands as its bytes.
        got = {"bin/run.sh": {"status": "200", "body": found}}
        self.assertEqual(push.read_whole(listing, ["bin/run.sh"], got.get), ({"bin/run.sh": b"#!/bin/sh\necho run\n"}, None))
        one, first = self.blob(b"one\n")
        other, second = self.blob(b"two\n")
        wrong = self.blob(b"three\n")[0]
        listing = marked({"a": FILE_MODE, "b": FILE_MODE}, {"a": (first, 4), "b": (second, 4)})
        self.assertEqual(push.read_whole(listing, ["a", "b"], {"a": one, "b": other}.get), ({"a": b"one\n", "b": b"two\n"}, None))
        # The first file that gives no bytes ends the read: the port's where it was not read, a person's where GitHub
        # refused it or gave other bytes.
        for gone in (None, {"status": "502", "body": None}, {"status": "401", "body": {}}, "no answer"):
            self.assertEqual(push.read_whole(listing, ["a", "b"], {"a": one, "b": gone}.get), (None, push.TREE_UNFETCHED))
            self.assertEqual(push.read_whole(listing, ["a", "b"], {"a": gone, "b": wrong}.get), (None, push.TREE_UNFETCHED))
        self.assertEqual(push.read_whole(listing, ["a", "b"], {"a": one, "b": {"status": "429", "body": {}}}.get),
                         (None, guard.RATE_LIMITED))
        self.assertEqual(push.read_whole(listing, ["a", "b"], {"a": one}.get), (None, push.TREE_UNFETCHED))
        self.assertEqual(push.read_whole(listing, ["a", "b"], {"a": one, "b": other}), (None, push.TREE_UNFETCHED))
        for refused in ({"status": "404", "body": {}}, {"status": "422", "body": {"message": "not a blob"}}, wrong,
                        {"status": "403", "body": {"message": "Forbidden"}}):
            for answers in ({"a": one, "b": refused}, {"a": refused, "b": None}):
                self.assertEqual(push.read_whole(listing, ["a", "b"], answers.get), (None, patch.TREE_UNREAD), answers)
        # Each file is asked for in order, and none after the first that gives a code.
        for first_answer in (wrong, None, {"status": "429", "body": {}}):
            asked = []
            push.read_whole(listing, ["a", "b"], lambda path: asked.append(path) or {"a": first_answer, "b": other}[path])
            self.assertEqual(asked, ["a"])
        # More bytes than the bound, though the listing said fewer, are the Role's, and nothing is cut short.
        fewer = marked({"a": FILE_MODE, "b": FILE_MODE}, {"a": (first, 1), "b": (second, 1)})
        with mock.patch.object(push, "MOST_BYTES", 7):
            self.assertEqual(push.read_whole(fewer, ["a", "b"], {"a": one, "b": other}.get), (None, push.READS_TOO_LARGE))
        with mock.patch.object(push, "MOST_BYTES", 8):
            self.assertEqual(push.read_whole(fewer, ["a", "b"], {"a": one, "b": other}.get)[1], None)

    def test_a_rate_limits_403_is_no_answer_and_a_blobs_other_403_is_a_persons(self):
        class Answering:
            """A transport that gives every request one answer."""
            def __init__(self, status, headers):
                self.answer = {"status": status, "headers": headers, "body": {"message": "limited"}}

            def send(self, req):
                return self.answer
        blob = push.read_blob(PUSHED, NAMED)
        # A 403 with no request left or a time to wait is a rate limit's (decision 1138): `send` gives it as GitHub's
        # other answer of a limit, a 429, so that the guard and the port tell it from a refusal.
        made = push.make_blob(PUSHED, "QQo=")
        for headers in ({"x-ratelimit-remaining": "0"}, {"x-ratelimit-remaining": 0}, {"retry-after": "60"}):
            for req in (blob, made):
                self.assertEqual(sent(Answering(403, headers), req), {"status": "429", "body": {"message": "limited"}}, headers)
        # Any other 403, and another status with a time to wait, is an answer.
        for status, headers in ((403, {}), (403, {"x-ratelimit-remaining": "5"}), (404, {"retry-after": "60"}),
                                (200, {"retry-after": "60"}), (403, None), (403, ["retry-after"]),
                                (201, {"x-ratelimit-remaining": "0"})):
            self.assertEqual(sent(Answering(status, headers), blob), {"status": str(status), "body": {"message": "limited"}},
                             (status, headers))
        # A listing's 403 is the port's; a blob's, read after the listing by the same token, a person's; a blob's rate
        # limit, a code of its own.
        one, first = self.blob(b"one\n")
        listing = marked({"a": FILE_MODE}, {"a": (first, 4)})
        answer, sha = self.listing()
        refused = sent(Answering(403, {}), blob)
        self.assertEqual(push.listed(dict(answer, status="403"), sha), (None, push.TREE_UNFETCHED))
        self.assertEqual(push.read_whole(listing, ["a"], {"a": refused}.get), (None, patch.TREE_UNREAD))
        limited = sent(Answering(403, {"retry-after": "60"}), blob)
        self.assertEqual(push.read_whole(listing, ["a"], {"a": limited}.get), (None, guard.RATE_LIMITED))
        self.assertEqual((push.WHOSE[patch.TREE_UNREAD], push.WHOSE[push.TREE_UNFETCHED]), (push.PERSON, push.PORT))

    def test_both_of_p71s_pushes_land_through_the_guard(self):
        # P-71's two pushes, as GitHub answered them, each request asked of `permits` and each answer given to `seen`,
        # a tree's through `listed`: the branch made at C1, then moved to C2; each ends landed.
        first = json.loads((ROOT / "trials" / "P-71.json").read_text())["exchanges"]
        moved = json.loads((ROOT / "trials" / "P-71.moved.json").read_text())["exchanges"]

        def replay(state, exchanges):
            for exchange in exchanges:
                method, path = exchange["request"]["call"].split(" ")[:2]
                body, answer = exchange["request"]["body"], {"status": str(exchange["response"]["status"]),
                                                             "body": exchange["response"]["body"]}
                if "/trees/" in path:
                    answer, code = push.listed(answer, path.split("/trees/")[1][:40])
                    self.assertIsNone(code, path)
                self.assertTrue(guard.permits(state, method, path, body), path)
                state, why = guard.seen(state, method, path, body, answer)
                self.assertIsNone(why, path)
            return state
        blob = [exchange["request"]["body"]["content"] for exchange in first[5:7]]
        made = {"repo": PUSHED, "branch": WORK, "parent": first[0]["response"]["body"]["sha"], "head": None,
                "message": first[9]["request"]["body"]["message"], "blobs": {"docs/written.md": blob[0], "bin/tool.sh": blob[1]},
                "changes": {"written": {"docs/written.md": (FILE_MODE, base64.b64decode(blob[0])),
                                        "bin/tool.sh": ("100755", base64.b64decode(blob[1]))}, "removed": ["gone.txt"], "read": []}}
        # The reads branch first, as the guard holds them (the trial read the commit first); the trial's blob reads, of a
        # file and of a link, were the trial's own, not the push's.
        state = replay(guard.began(made)[0], [first[i] for i in (4, 0, 1, 5, 6, 7, 8, 9, 10)])
        landed = replay(state, first[11:12] + first[13:])
        self.assertTrue(landed["landed"])
        # A branch made is not landed until it is read back; a second branch write never leaves once the first was made.
        call, written = first[12]["request"]["call"].split(" "), replay(state, first[11:12])
        self.assertFalse(written["landed"])
        self.assertFalse(guard.permits(written, call[0], call[1], first[12]["request"]["body"]))
        # The branch write answered instead with the trial's 422, and the branch read again at the commit made: moved.
        stale, read = replay(state, first[12:13]), first[13]["request"]["call"].split(" ")[1]
        self.assertTrue(guard.permits(stale, "GET", read, None))
        self.assertEqual(guard.seen(stale, "GET", read, None,
                                    {"status": "200", "body": first[13]["response"]["body"]}), (None, guard.BRANCH_MOVED))
        at = first[10]["response"]["body"]["sha"]
        content = moved[0]["request"]["body"]["content"]
        again = {"repo": PUSHED, "branch": WORK, "parent": at, "head": at, "message": moved[3]["request"]["body"]["message"],
                 "changes": {"written": {"docs/notes.md": (FILE_MODE, base64.b64decode(content))}, "removed": [], "read": []},
                 "blobs": {"docs/notes.md": content}}
        moving = replay(guard.began(again)[0], [first[13], first[10], first[8]] + moved[0:6])
        # The trial's two moves that were no fast-forward, and the commit they asked for, leave from no push of this one.
        for exchange in moved[6:9]:
            call = exchange["request"]["call"].split(" ")
            self.assertFalse(guard.permits(moving, call[0], call[1], exchange["request"]["body"]), call)
        self.assertFalse(moving["landed"])
        self.assertTrue(replay(moving, moved[9:10])["landed"])

    def test_every_code_of_the_patch_guard_and_the_port_names_whose_it_is(self):
        # Every code, of either module, is in the table, and nothing else: none is read with a default.
        coded = re.compile(r"(?:push|patch|bundle)_[a-z_]+")
        codes = {value for module in (patch, guard, push) for value in vars(module).values()
                 if type(value) is str and coded.fullmatch(value)}
        self.assertEqual(set(push.WHOSE), codes)
        # No code is written in place in either module, where the table would not see it.
        import ast
        for module in (patch, guard, push):
            tree = ast.parse(pathlib.Path(module.__file__).read_text())
            written = {node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and type(node.value) is str
                       and coded.fullmatch(node.value)}
            self.assertLessEqual(written, codes, module.__name__)
        # Each code's owner, by its letters: a read in no shape is a person's Hold, never the Role's attempt, nor the
        # environment's fault, which is a read with no answer alone.
        self.assertEqual(push.WHOSE, {"bundle_unreadable": "role", "patch_does_not_apply": "role", "push_not_a_file": "role",
                                      "push_path_collision": "role", "push_reads_too_large": "role",
                                      "push_tree_unreadable": "person", "push_tree_unfetched": "port",
                                      "push_not_permitted": "person", "push_branch_moved": "superseded",
                                      "push_answer_refused": "person", "push_unanswered": "port",
                                      "push_rate_limited": "github_capacity"})
        # GitHub's limit is the outcome's own fault, which defers only the Runs that push (decision 1269).
        self.assertEqual(push.GITHUB, records.GITHUB_CAPACITY)
        self.assertEqual((push.READS_TOO_LARGE, push.TREE_UNFETCHED), ("push_reads_too_large", "push_tree_unfetched"))
        # A person's code is the Kernel's `person` fault, which holds the item for a person (decision 1224).
        self.assertEqual(push.PERSON, terms.ENDED_PERSON)


OPENED_IN = "combsmith/widgets"
OPENED_FROM = "factory-work/issue-12-1"
OPENER = "combsmith-sf-qa-lead[bot]"
LANDED = "a" * 40


class Opening(unittest.TestCase):
    """The opening port (issue 838, decision 0238): one draft opened from the work branch to the base, read back."""

    class Scripted:
        """A transport that answers each request by its method and path from a script, and keeps what was sent."""
        def __init__(self, script):
            self.script, self.sent = dict(script), []

        def send(self, req):
            self.sent.append(req)
            answer = self.script.get((req["method"], req["path"]))
            if isinstance(answer, Exception):
                raise answer
            return answer

    LIST = ("GET", "/repos/%s/pulls?head=combsmith:%s&state=all&per_page=100" % (OPENED_IN, OPENED_FROM))
    OPEN = ("POST", "/repos/%s/pulls" % OPENED_IN)
    READ = ("GET", "/repos/%s/pulls/7" % OPENED_IN)

    @staticmethod
    def pull(number=7, login=OPENER, ref=OPENED_FROM, repo=OPENED_IN, base="main", draft=True):
        return {"number": number, "state": "open", "user": {"login": login, "type": "Bot"},
                "head": {"ref": ref, "sha": LANDED, "repo": {"full_name": repo}}, "base": {"ref": base}, "draft": draft,
                "merged": False}

    def opened(self, script, title="docs: say it (#12)", body="Closes #12\n\nText.", base="main"):
        """What the port read back, through the Role's token narrowed to the opening, and what it sent."""
        scripted = self.Scripted(script)
        sender = effects.Allowed(scripted, *opening.allowed(OPENED_IN, OPENED_FROM, base, title, body))
        return opening.write(sender, OPENED_IN, OPENED_FROM, base, LANDED, title, body, OPENER), scripted.sent

    def test_a_drafts_text_is_held_to_githubs_bounds_in_bytes_of_utf_8(self):
        for title, body, code in (("t" * 256, "b", None), ("t" * 257, "b", opening.TITLE_BYTES),
                                  ("\U0001f600" * 64, "b", None), ("\U0001f600" * 64 + "t", "b", opening.TITLE_BYTES),
                                  ("é" * 128, "b", None), ("é" * 129, "b", opening.TITLE_BYTES),
                                  ("t", "b" * 65536, None), ("t", "b" * 65537, opening.BODY_BYTES),
                                  ("t", "€" * 21845 + "b", None), ("t", "€" * 21846, opening.BODY_BYTES),
                                  ("t" * 257, "b" * 65537, opening.TITLE_BYTES),
                                  ("t\ud800", "b", opening.UNREADABLE), ("t", "\udfffb", opening.UNREADABLE),
                                  (None, "b", opening.UNREADABLE), ("t", b"b", opening.UNREADABLE),
                                  (type("Text", (str,), {})("t"), "b", opening.UNREADABLE)):
            self.assertEqual(opening.refusal(title, body), code, (title[:3] if isinstance(title, str) else title, code))

    def test_a_roles_token_opens_one_draft_from_its_branch_to_its_base_and_reads_it_alone(self):
        permits, patterns = opening.allowed(OPENED_IN, OPENED_FROM, "main", "t", "b")
        allowed = effects.Allowed(self.Scripted({}), permits, patterns)
        good = {"title": "t", "body": "b", "head": OPENED_FROM, "base": "main", "draft": True}
        for req, sends in ((github.request(*self.LIST), True), (github.request(*self.READ), True),
                           (github.request("POST", self.OPEN[1], body=good), True),
                           (github.request("GET", "/repos/%s/pulls/07" % OPENED_IN), False),
                           (github.request("GET", "/repos/%s/pulls/7/files" % OPENED_IN), False),
                           (github.request("GET", "/repos/combsmith/other/pulls/7"), False),
                           (github.request("POST", "/repos/combsmith/other/pulls", body=good), False),
                           (github.request("PATCH", self.READ[1], body={"draft": False}), False),
                           (github.request("GET", self.LIST[1].replace("state=all", "state=open")), False)) + tuple(
                (github.request("POST", self.OPEN[1], body=dict(good, **{key: value})), False)
                for key, value in (("draft", False), ("draft", 1), ("head", "factory-work/issue-13-1"),
                                   ("base", "release"), ("title", "t" * 257), ("body", "b" * 65537),
                                   ("title", "u"), ("body", "Closes #13"),
                                   ("maintainer_can_modify", True))):
            try:
                allowed.send(req)
                sent = True
            except github.Unanswered:
                sent = False
            self.assertEqual(sent, sends, (req["method"], req["path"], req["body"]))
        for repo, branch, base in (("combsmith/..", OPENED_FROM, "main"), (OPENED_IN, "main", "main"),
                                   (OPENED_IN, OPENED_FROM + "x/y", "main"), (OPENED_IN, OPENED_FROM, "a..b"),
                                   (OPENED_IN, OPENED_FROM, "-main"), (OPENED_IN, OPENED_FROM, "main.lock"),
                                   (OPENED_IN, OPENED_FROM, "main/"), (OPENED_IN, OPENED_FROM, "a//b"),
                                   (OPENED_IN, OPENED_FROM, "ma in"), (OPENED_IN, OPENED_FROM, None)):
            self.assertEqual(opening.allowed(repo, branch, base, "t", "b"), ({}, []), (repo, branch, base))
        self.assertEqual(opening.allowed(OPENED_IN, OPENED_FROM, "main", "t" * 257, "b"), ({}, []))
        self.assertNotEqual(opening.allowed(OPENED_IN, OPENED_FROM, "release/v1.2", "t", "b"), ({}, []))

    def test_a_draft_is_opened_once_and_claimed_only_when_read_back_by_its_number(self):
        back, sent = self.opened({self.LIST: {"status": 200, "body": [self.pull(5, login="someone")]},
                                  self.OPEN: {"status": 201, "body": {"number": 7}},
                                  self.READ: {"status": 200, "body": self.pull()}})
        self.assertEqual(back, {"state": "applied", "number": 7, "head": OPENED_FROM, "reason": None})
        self.assertEqual([(r["method"], r["path"]) for r in sent], [self.LIST, self.OPEN, self.READ])
        self.assertEqual(sent[1]["body"], {"title": "docs: say it (#12)", "body": "Closes #12\n\nText.",
                                           "head": OPENED_FROM, "base": "main", "draft": True})
        # What `apply` records of it: keyed by the number read back, on the branch the Run was admitted to open.
        self.assertEqual(apply.opened("e1", 12, OPENED_FROM, back),
                         {"id": "e1", "type": "open_pull_request", "state": "applied", "key": "7", "reason": None})

    def test_a_draft_its_app_already_opened_from_the_branch_is_recovered_and_none_is_opened(self):
        for listed in ([self.pull()], [self.pull(5, login="someone"), self.pull(draft=False)],
                       [self.pull(5, ref="factory-work/issue-12-2"), self.pull()]):
            back, sent = self.opened({self.LIST: {"status": 200, "body": listed},
                                      self.READ: {"status": 200, "body": dict(listed[-1], number=7)}})
            self.assertEqual(back, {"state": "already_applied", "number": 7, "head": OPENED_FROM, "reason": None})
            self.assertNotIn(self.OPEN, [(r["method"], r["path"]) for r in sent])
        # A recovered draft is claimed only as its read by number says: at another head, it is not this push's, and
        # no number is given for closing one this call did not open (issue 838).
        back, _ = self.opened({self.LIST: {"status": 200, "body": [self.pull()]},
                               self.READ: {"status": 200, "body": dict(self.pull(), head={
                                   "ref": OPENED_FROM, "sha": "b" * 40, "repo": {"full_name": OPENED_IN}})}})
        self.assertEqual((back["state"], back["number"]), ("sent", None))

    def test_an_opening_not_read_back_whole_claims_nothing_and_says_why(self):
        listed = {"status": 200, "body": []}
        made = {"status": 201, "body": {"number": 7}}
        for script, state, reason in (
                ({self.LIST: {"status": 200, "body": {"total": 0}}}, "failed", "pulls_unreadable"),
                ({self.LIST: {"status": 200, "body": [self.pull(n, login="x") for n in range(1, 101)]}}, "failed",
                 "pulls_unreadable"),
                ({self.LIST: {"status": 500, "body": None}}, "failed", "pulls_unreadable"),
                ({self.LIST: {"status": 200, "body": [], "headers": {"Link": '<x?page=2>; rel="next"'}}}, "failed",
                 "pulls_unreadable"),
                ({self.LIST: {"status": 200, "body": [dict(self.pull(), user=None)]}}, "failed", "pulls_unreadable"),
                ({self.LIST: {"status": 200, "body": ["#7"]}}, "failed", "pulls_unreadable"),
                ({self.LIST: github.Unanswered("no answer")}, "failed", "pulls_unreadable"),
                ({self.LIST: {"status": 200, "body": [self.pull(), self.pull(8)]}}, "failed", "opened_twice"),
                ({self.LIST: {"status": 200, "body": [dict(self.pull(), state="closed")]}}, "failed", "opened_closed"),
                ({self.LIST: listed, self.OPEN: {"status": 422, "body": {}}}, "failed", "write_refused"),
                ({self.LIST: listed, self.OPEN: {"status": 502, "body": None}}, "failed", "write_unanswered"),
                ({self.LIST: listed, self.OPEN: OSError("reset")}, "failed", "write_unanswered"),
                ({self.LIST: listed, self.OPEN: ValueError("odd")}, "failed", "write_unanswered"),
                ({self.LIST: listed, self.OPEN: {"status": "201", "body": {"number": 7}}}, "failed",
                 "write_unanswered"),
                ({self.LIST: {"status": 403, "body": {}}}, "refused", "token_refused"),
                ({self.LIST: listed, self.OPEN: {"status": 401, "body": {}}}, "refused", "token_refused"),
                ({self.LIST: listed, self.OPEN: made, self.READ: {"status": 403, "body": {}}}, "sent", None),
                ({self.LIST: listed, self.OPEN: {"status": 201, "body": None}}, "sent", None)) + tuple(
                ({self.LIST: listed, self.OPEN: made, self.READ: {"status": 200, "body": body}}, "sent", None)
                for body in (self.pull(login="someone"), self.pull(ref="factory-work/issue-12-2"),
                             self.pull(repo="someone/widgets"), self.pull(base="release"),
                             self.pull(draft=False), self.pull(draft=None), self.pull(number=8),
                             dict(self.pull(), state="closed"), dict(self.pull(), number=True),
                             dict(self.pull(), user={"login": OPENER, "type": "User"}),
                             dict(self.pull(), head={"ref": OPENED_FROM, "sha": "b" * 40,
                                                     "repo": {"full_name": OPENED_IN}}),
                             dict(self.pull(), base="main"), dict(self.pull(), head=None), None)) + (
                ({self.LIST: listed, self.OPEN: made, self.READ: {"status": 404, "body": {}}}, "sent", None),
                ({self.LIST: listed, self.OPEN: {"status": 201, "body": {"number": "7"}}}, "sent", None),
                ({self.LIST: listed, self.OPEN: {"status": 201, "body": {"number": 0}}}, "sent", None)):
            # A draft taken but not read back carries the number GitHub gave it, that it may be closed (issue 838).
            number = 7 if state == "sent" and script.get(self.OPEN) is made else None
            back, _ = self.opened(script)
            self.assertEqual((back["state"], back["number"], back["reason"]), (state, number, reason), (script, state))
            self.assertEqual(apply.opened("e1", 12, OPENED_FROM, back)["key"], None)

    def closed(self, script, number=7, branch=OPENED_FROM):
        """What closing draft `number` read back, through the Role's token narrowed to closing it, and what it sent."""
        scripted = self.Scripted(script)
        sender = effects.Allowed(scripted, *opening.closing(OPENED_IN, branch, number))
        return opening.close(sender, OPENED_IN, branch, number, OPENER), scripted.sent

    def test_a_roles_token_closes_one_pull_request_by_its_number_and_reads_it_alone(self):  # issue 838
        permits, patterns = opening.closing(OPENED_IN, OPENED_FROM, 7)
        allowed = effects.Allowed(self.Scripted({}), permits, patterns)
        for req, sends in ((github.request(*self.READ), True),
                           (github.request("PATCH", self.READ[1], body={"state": "closed"}), True),
                           (github.request("PATCH", self.READ[1], body={"state": "open"}), False),
                           (github.request("PATCH", self.READ[1], body={"state": "closed", "title": "t"}), False),
                           (github.request("PATCH", self.READ[1], body={"draft": False}), False),
                           (github.request("PATCH", self.READ[1]), False),
                           (github.request("GET", "/repos/%s/pulls/8" % OPENED_IN), False),
                           (github.request("PATCH", "/repos/%s/pulls/8" % OPENED_IN, body={"state": "closed"}), False),
                           (github.request("PATCH", "/repos/combsmith/other/pulls/7", body={"state": "closed"}), False),
                           (github.request("PATCH", "/repos/%s/issues/7" % OPENED_IN, body={"state": "closed"}), False),
                           (github.request("GET", self.READ[1], body={"state": "closed"}), False),
                           (github.request(*self.LIST), False)):
            try:
                allowed.send(req)
                sent = True
            except github.Unanswered:
                sent = False
            self.assertEqual(sent, sends, (req["method"], req["path"], req["body"]))
        # The token is bound to the number told: one for 8 reads and closes 8, never 7.
        eight = effects.Allowed(self.Scripted({}), *opening.closing(OPENED_IN, OPENED_FROM, 8))
        for path, sends in (("/repos/%s/pulls/8" % OPENED_IN, True), (self.READ[1], False)):
            for req in (github.request("GET", path), github.request("PATCH", path, body={"state": "closed"})):
                try:
                    eight.send(req)
                    sent = True
                except github.Unanswered:
                    sent = False
                self.assertEqual(sent, sends, (req["method"], path))
        for repo, branch, number in (("combsmith/..", OPENED_FROM, 7), (OPENED_IN, "main", 7), (OPENED_IN, None, 7),
                                     (OPENED_IN, OPENED_FROM, 10 ** 19), (OPENED_IN, OPENED_FROM, 7.0),
                                     (OPENED_IN, OPENED_FROM, 0), (OPENED_IN, OPENED_FROM, True),
                                     (OPENED_IN, OPENED_FROM, "7"), (OPENED_IN, OPENED_FROM, -7)):
            self.assertEqual(opening.closing(repo, branch, number), ({}, []), (repo, branch, number))
            self.assertEqual(opening.close(self.Scripted({}), repo, branch, number, OPENER),
                             {"state": "refused", "number": None, "reason": opening.TOLD_WRONGLY})
        for login in (None, "", 7):
            self.assertEqual(opening.close(self.Scripted({}), OPENED_IN, OPENED_FROM, 7, login)["reason"],
                             opening.TOLD_WRONGLY)

    def test_a_draft_left_sent_is_closed_only_when_its_own_and_claimed_only_when_read_back_closed(self):  # issue 838
        shut = dict(self.pull(), state="closed")
        edit = ("PATCH", self.READ[1])
        back, sent = self.closed({self.READ: {"status": 200, "body": self.pull()},
                                  edit: {"status": 200, "body": shut}})
        # The script answers the read open both times, so the edit is not read back as closed.
        self.assertEqual(back, {"state": "sent", "number": 7, "reason": None})
        self.assertEqual([(r["method"], r["path"]) for r in sent], [self.READ, edit, self.READ])
        self.assertEqual(sent[1]["body"], {"state": "closed"})

        class Shuts(self.Scripted):
            """A script whose read of the pull request answers `after` once the edit was sent."""
            def __init__(self, script, after):
                super().__init__(script)
                self.after = after

            def send(self, req):
                answer = super().send(req)
                if req["method"] == "PATCH":
                    self.script[("GET", req["path"])] = self.after
                return answer
        for after, state in (({"status": 200, "body": shut}, "closed"), ({"status": 403, "body": {}}, "sent"),
                             ({"status": 200, "body": dict(shut, state="open")}, "sent"),
                             ({"status": 200, "body": dict(shut, number=8)}, "sent"),
                             ({"status": 200, "body": dict(shut, number=7.0)}, "sent"),
                             ({"status": 200, "body": dict(shut, head=dict(shut["head"], repo={"full_name": "someone/widgets"}))},
                              "sent"),
                             ({"status": 200, "body": dict(shut, head=dict(shut["head"], ref="factory-work/issue-12-2"))},
                              "sent"),
                             ({"status": 200, "body": dict(shut, user={"login": "someone", "type": "Bot"})}, "sent"),
                             ({"status": 404, "body": {}}, "sent")):
            shuts = Shuts({self.READ: {"status": 200, "body": self.pull()}, edit: {"status": 200, "body": shut}}, after)
            sender = effects.Allowed(shuts, *opening.closing(OPENED_IN, OPENED_FROM, 7))
            self.assertEqual(opening.close(sender, OPENED_IN, OPENED_FROM, 7, OPENER),
                             {"state": state, "number": 7, "reason": None}, after)
        # An edit answered 200 with no body was taken: it is read back, and claimed as that read says.
        shuts = Shuts({self.READ: {"status": 200, "body": self.pull()}, edit: {"status": 200, "body": None}},
                      {"status": 200, "body": shut})
        sender = effects.Allowed(shuts, *opening.closing(OPENED_IN, OPENED_FROM, 7))
        self.assertEqual(opening.close(sender, OPENED_IN, OPENED_FROM, 7, OPENER), {"state": "closed", "number": 7, "reason": None})
        self.assertEqual(len(shuts.sent), 3)
        # One not its own, or not read, is not closed, and nothing is sent to close it.
        for read in ({"status": 200, "body": self.pull(login="someone")}, {"status": 200, "body": self.pull(ref="x")},
                     {"status": 200, "body": self.pull(repo="someone/widgets")},
                     {"status": 200, "body": self.pull(number=8)},
                     {"status": 200, "body": dict(self.pull(), user={"login": OPENER, "type": "User"})},
                     {"status": 200, "body": dict(self.pull(), state="merged")},
                     # One marked ready, or merged, or numbered as no int, is no draft left to close.
                     {"status": 200, "body": self.pull(draft=False)},
                     {"status": 200, "body": {k: v for k, v in self.pull().items() if k != "draft"}},
                     {"status": 200, "body": dict(self.pull(), state="closed", merged=True)},
                     {"status": 200, "body": {k: v for k, v in self.pull().items() if k != "merged"}},
                     {"status": 200, "body": dict(self.pull(), number=7.0)},
                     {"status": 404, "body": {}}, {"status": 200, "body": None}, github.Unanswered("no answer")):
            back, sent = self.closed({self.READ: read, edit: {"status": 200, "body": shut}})
            self.assertEqual(back, {"state": "failed", "number": 7, "reason": "pull_not_ours"}, read)
            self.assertEqual([(r["method"], r["path"]) for r in sent], [self.READ], read)
        back, sent = self.closed({self.READ: {"status": 200, "body": shut}})
        self.assertEqual((back, len(sent)), ({"state": "already_closed", "number": 7, "reason": None}, 1))
        for answer, state, reason in (({"status": 422, "body": {}}, "failed", "write_refused"),
                                      ({"status": 502, "body": None}, "failed", "write_unanswered"),
                                      (OSError("reset"), "failed", "write_unanswered"),
                                      ({"status": "200", "body": shut}, "failed", "write_unanswered"),
                                      ({"status": 403, "body": {}}, "refused", "token_refused"),
                                      ({"status": 401, "body": {}}, "refused", "token_refused")):
            back, _ = self.closed({self.READ: {"status": 200, "body": self.pull()}, edit: answer})
            self.assertEqual(back, {"state": state, "number": 7, "reason": reason}, answer)
        back, _ = self.closed({self.READ: {"status": 403, "body": {}}})
        self.assertEqual(back, {"state": "refused", "number": 7, "reason": "token_refused"})

    def test_a_listed_pull_request_that_says_not_whether_a_person_or_an_app_opened_it_posts_nothing(self):
        # One that does not say it is a person's or an App's may be the App's own draft: none is opened (issue 1346).
        for listed in ([dict(self.pull(5), user=user)] for user in (
                {"login": OPENER}, {"login": OPENER, "type": None}, {"login": OPENER, "type": "Organization"},
                {"login": OPENER, "type": ["Bot"]}, {"login": "someone", "type": "bot"})):
            back, sent = self.opened({self.LIST: {"status": 200, "body": listed},
                                      self.OPEN: {"status": 201, "body": {"number": 7}},
                                      self.READ: {"status": 200, "body": self.pull()}})
            self.assertEqual((back["state"], back["reason"]), ("failed", "pulls_unreadable"), listed)
            self.assertEqual([(r["method"], r["path"]) for r in sent], [self.LIST], listed)
        # Nor is the App's own draft beside it recovered: the list is not read whole.
        listed = [self.pull(), dict(self.pull(6), user={"login": OPENER})]
        back, sent = self.opened({self.LIST: {"status": 200, "body": listed},
                                  self.READ: {"status": 200, "body": self.pull()}})
        self.assertEqual((back["state"], back["number"], back["reason"]), ("failed", None, "pulls_unreadable"))
        self.assertEqual([(r["method"], r["path"]) for r in sent], [self.LIST])
        # One a person opened says so, and the draft is opened beside it.
        back, sent = self.opened({self.LIST: {"status": 200, "body": [
                                      dict(self.pull(5), user={"login": "someone", "type": "User"})]},
                                  self.OPEN: {"status": 201, "body": {"number": 7}},
                                  self.READ: {"status": 200, "body": self.pull()}})
        self.assertEqual((back["state"], back["number"]), ("applied", 7))
        self.assertEqual([(r["method"], r["path"]) for r in sent], [self.LIST, self.OPEN, self.READ])

    def test_an_opening_told_wrongly_sends_nothing(self):
        for repo, branch, base, title, body, login, *commit in (
                ("combsmith/..", OPENED_FROM, "main", "t", "b", OPENER), (OPENED_IN, "main", "main", "t", "b", OPENER),
                (OPENED_IN, OPENED_FROM, "a..b", "t", "b", OPENER),
                (OPENED_IN, OPENED_FROM, "main", "t" * 257, "b", OPENER),
                (OPENED_IN, OPENED_FROM, "main", "t", "b" * 65537, OPENER),
                (OPENED_IN, OPENED_FROM, "main", "t", "b", ""), (OPENED_IN, OPENED_FROM, "main", "t", "b", None),
                (OPENED_IN, OPENED_FROM, "main", "t", "b", OPENER, "A" * 40)):
            scripted = self.Scripted({})
            back = opening.write(scripted, repo, branch, base, (commit or [LANDED])[0], title, body, login)
            self.assertEqual((back, scripted.sent), ({"state": "refused", "number": None, "head": None,
                                                      "reason": opening.TOLD_WRONGLY}, []), (repo, branch, base))


class Base(unittest.TestCase):
    """Where the commit an opening admission carries stands on the default branch at the push (decision 0242)."""
    ADMITTED, HEAD = "a" * 40, "b" * 40
    COMPARE = "/repos/o/r/compare/%s...%s?per_page=1" % ("a" * 40, "b" * 40)

    class Kept:
        """A transport that keeps what was asked, and answers it from `through`, or not at all."""
        def __init__(self, through=None):
            self.sent, self.through = [], through

        def send(self, req):
            self.sent.append(req)
            if self.through is None:
                raise github.Unanswered("nothing is answered here")
            return self.through.send(req)

    def on(self, head=None, compare=None, status=200, admitted=None):
        """What the port tells of `admitted` on o/r's default branch, `main` at `head`, compared as `compare` says."""
        ref = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": head or self.HEAD}}
        exchanges = [rest_answer("/repos/o/r", {"default_branch": "main"}), rest_answer("/repos/o/r/git/ref/heads/main", ref)]
        if compare is not None:
            exchanges.append(rest_answer(self.COMPARE, compare))
            exchanges[-1]["response"]["status"] = status
        return base.on_default(github.Replay(exchanges), "o/r", admitted or self.ADMITTED)

    @staticmethod
    def compared(status, merge_base="a" * 40, counts=None):
        """GitHub's comparison: by default with the counts its status says, ahead, behind or both."""
        ahead, behind = counts or {"ahead": (1, 0), "behind": (0, 1), "diverged": (1, 1)}.get(status, (0, 0))
        return {"status": status, "merge_base_commit": {"sha": merge_base}, "ahead_by": ahead, "behind_by": behind}

    def test_the_admitted_sha_is_the_head_an_ancestor_of_it_or_neither(self):
        # The head itself asks nothing more than its two reads.
        ref = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.ADMITTED}}
        kept = self.Kept(github.Replay([rest_answer("/repos/o/r", {"default_branch": "main"}),
                                        rest_answer("/repos/o/r/git/ref/heads/main", ref)]))
        self.assertEqual(base.on_default(kept, "o/r", self.ADMITTED), (base.HEAD, self.ADMITTED))
        self.assertEqual([req["path"] for req in kept.sent], ["/repos/o/r", "/repos/o/r/git/ref/heads/main"])
        # A head that shares only a prefix with the admitted sha is another commit, and is compared.
        near, near_compare = "a" * 7 + "b" * 33, "/repos/o/r/compare/%s...%s?per_page=1" % ("a" * 40, "a" * 7 + "b" * 33)
        kept = self.Kept(github.Replay([rest_answer("/repos/o/r", {"default_branch": "main"}),
                                        rest_answer("/repos/o/r/git/ref/heads/main", dict(ref, object={"type": "commit", "sha": near})),
                                        rest_answer(near_compare, self.compared("ahead"))]))
        self.assertEqual(base.on_default(kept, "o/r", self.ADMITTED), (base.ANCESTOR, near))
        # The three cases are three, and none is untold.
        self.assertEqual(len({base.HEAD, base.ANCESTOR, base.NEITHER} - {None, ""}), 3)
        # A head ahead of the admitted sha, whose merge base is that sha, holds it: an ancestor.
        self.assertEqual(self.on(compare=self.compared("ahead")), (base.ANCESTOR, self.HEAD))
        # Behind it, their merge base the head, or apart from it, their merge base a third commit, the admitted sha
        # was rewritten away: neither.
        self.assertEqual(self.on(compare=self.compared("behind", self.HEAD)), (base.NEITHER, self.HEAD))
        self.assertEqual(self.on(compare=self.compared("diverged", "c" * 40)), (base.NEITHER, self.HEAD))
        self.assertEqual(base.GOES_ON, (base.HEAD, base.ANCESTOR))

    def test_a_comparison_that_cannot_be_read_is_none_of_the_three(self):
        # What no history holds is untold, never a case: ahead of another merge base, or identical though the heads
        # differ; and so is a comparison of another status, shape or word, or one GitHub does not answer.
        for compare, status in ((self.compared("ahead", "c" * 40), 200), (self.compared("ahead", None), 200),
                                (dict(self.compared("ahead"), merge_base_commit="a" * 40), 200),
                                (self.compared("identical"), 200), (self.compared("Ahead"), 200),
                                (self.compared("ahead"), 206), (self.compared("behind"), 404),
                                ({"message": "No common ancestor"}, 404), ([self.compared("ahead")], 200),
                                ({"merge_base_commit": {"sha": "a" * 40}}, 200),
                                (self.compared("behind"), 200), (self.compared("behind", "c" * 40), 200),
                                (self.compared("diverged"), 200), (self.compared("diverged", "b" * 40), 200),
                                (self.compared("diverged", None), 200), (self.compared("diverged", "C" * 40), 200),
                                (self.compared("ahead", counts=(0, 1)), 200), (self.compared("ahead", counts=(1, 1)), 200),
                                (self.compared("ahead", counts=(0, 0)), 200), (self.compared("ahead", counts=(True, 0)), 200),
                                (self.compared("ahead", counts=(1, None)), 200), (self.compared("ahead", counts=(-1, 0)), 200),
                                (self.compared("behind", "b" * 40, (-1, 1)), 200),
                                (self.compared("behind", "b" * 40, (1, 1)), 200), (self.compared("behind", "b" * 40, (0, 0)), 200),
                                (self.compared("diverged", "c" * 40, (1, 0)), 200), (self.compared("diverged", "c" * 40, (0, 1)), 200)):
            self.assertEqual(self.on(compare=compare, status=status), (None, self.HEAD), (compare, status))
        self.assertEqual(self.on(), (None, self.HEAD))      # the comparison is asked, and not answered

    def test_a_head_or_a_sha_that_cannot_be_read_is_none_of_the_three_and_nothing_is_compared(self):
        # The default branch's head is read as the issues port reads it; unread, nothing is compared.
        for ref in ({"ref": "refs/heads/main", "object": {"type": "commit", "sha": "b" * 39}}, {}):
            exchanges = [rest_answer("/repos/o/r", {"default_branch": "main"}),
                         rest_answer("/repos/o/r/git/ref/heads/main", ref)]
            kept = self.Kept(github.Replay(exchanges))
            self.assertEqual(base.on_default(kept, "o/r", self.ADMITTED), (None, None), ref)
            self.assertEqual([req["path"] for req in kept.sent], ["/repos/o/r", "/repos/o/r/git/ref/heads/main"], ref)
        self.assertEqual(base.on_default(github.Replay([]), "o/r", self.ADMITTED), (None, None))
        # A sha or a repo told wrongly asks nothing at all.
        for repo, admitted in (("o/r", "a" * 39), ("o/r", "A" * 40), ("o/r", None), ("o/r", Lying("a" * 40)),
                               ("o/r", "a" * 40 + "\n"), ("o/r", "g" * 40), ("o", "a" * 40), ("o/..", "a" * 40),
                               ("o/.", "a" * 40), (None, "a" * 40),
                               (Lying("o/r"), "a" * 40)):
            kept = self.Kept()
            self.assertEqual(base.on_default(kept, repo, admitted), (None, None), (repo, admitted))
            self.assertEqual(kept.sent, [], (repo, admitted))


class Beyond(unittest.TestCase):
    """What an opening that pushes nothing opens from: the work's commit, one commit beyond the default branch, and the
    files it changes from its parent (decision 0239)."""
    DEFAULT, COMMIT, PARENT = "d" * 40, "a" * 40, "c" * 40
    COMPARE = "/repos/o/r/compare/%s...%s" % ("d" * 40, "a" * 40)
    FILES = [{"filename": "docs/x.md", "status": "modified"},
             {"filename": "docs/y.md", "status": "renamed", "previous_filename": "docs/old.md"}]

    def compared(self, **over) -> dict:
        """GitHub's comparison of the default head with a commit one beyond it, as default and three behind it."""
        return dict({"status": "diverged", "ahead_by": 1, "behind_by": 3, "merge_base_commit": {"sha": self.PARENT},
                     "commits": [{"sha": self.COMMIT, "parents": [{"sha": self.PARENT}]}], "files": self.FILES}, **over)

    def beyond(self, body, status=200):
        exchange = rest_answer(self.COMPARE, body)
        exchange["response"]["status"] = status
        return base.beyond(github.Replay([exchange]), "o/r", self.DEFAULT, self.COMMIT)

    def test_a_commit_one_beyond_the_default_head_gives_the_files_it_changed(self):
        changed = (["docs/x.md", "docs/y.md"], ["docs/old.md"])
        self.assertEqual(self.beyond(self.compared()), (changed, None))
        # Whatever has landed on the default branch since its parent: none, as here, or any.
        direct = self.compared(status="ahead", behind_by=0, merge_base_commit={"sha": self.DEFAULT},
                               commits=[{"sha": self.COMMIT, "parents": [{"sha": self.DEFAULT}]}])
        self.assertEqual(self.beyond(direct), (changed, None))
        copied = [{"filename": "b.md", "status": "copied", "previous_filename": "a.md"}, {"filename": "c.md", "status": "added"},
                  {"filename": "d.md", "status": "renamed", "previous_filename": ".github/x.yml"},
                  {"filename": "e.md", "status": "removed"}]
        self.assertEqual(self.beyond(self.compared(files=copied)),
                         ((["b.md", "c.md", "d.md", "e.md"], ["a.md", ".github/x.yml"]), None))
        self.assertEqual(self.beyond(self.compared(files=self.FILES[:1])), ((["docs/x.md"], []), None))
        # A list one short of what a comparison may cut is read whole.
        many = [{"filename": "f%d" % n, "status": "added"} for n in range(299)]
        self.assertEqual(self.beyond(self.compared(files=many))[0], (["f%d" % n for n in range(299)], []))

    def test_a_commit_not_one_beyond_the_default_head_is_refused(self):
        one = self.compared()["commits"][0]
        for said in ({"ahead_by": 2}, {"ahead_by": 0}, {"ahead_by": True}, {"ahead_by": "1"}, {"status": "behind"},
                     {"status": "identical"}, {"status": "Ahead"}, {"commits": []}, {"commits": [one, one]},
                     {"commits": [dict(one, sha="b" * 40)]}, {"commits": [one["sha"]]},
                     {"commits": [dict(one, parents=[{"sha": self.PARENT}, {"sha": "e" * 40}])]},
                     {"commits": [dict(one, parents=[])]}, {"commits": [dict(one, parents=[self.PARENT])]},
                     {"commits": [dict(one, parents=[{"sha": "C" * 40}])], "merge_base_commit": {"sha": "C" * 40}},
                     {"commits": [dict(one, parents=[{}])], "merge_base_commit": {}}, {"merge_base_commit": {"sha": "e" * 40}},
                     {"merge_base_commit": self.PARENT}, {"status": "ahead", "behind_by": 0}, {"commits": None},
                     {"commits": [dict(one, parents=1)]}):
            self.assertEqual(self.beyond(self.compared(**said)), (None, base.NOT_ONE), said)

    def test_a_comparison_or_its_files_that_cannot_be_read_opens_nothing(self):
        for body, status in ((self.compared(), 404), (self.compared(), 206), ([self.compared()], 200)):
            self.assertEqual(self.beyond(body, status), (None, base.ONE_UNREAD), status)
        nothing = unittest.mock.Mock(send=lambda asked: None)
        self.assertEqual(base.beyond(nothing, "o/r", self.DEFAULT, self.COMMIT), (None, base.ONE_UNREAD))
        self.assertEqual(base.beyond(github.Replay([]), "o/r", self.DEFAULT, self.COMMIT), (None, base.ONE_UNREAD))
        moved = {"filename": "b.md", "status": "renamed", "previous_filename": "a.md"}
        for files in ([], None, {"docs/x.md": "modified"}, [{"filename": "f%d" % n, "status": "added"} for n in range(300)],
                      ["docs/x.md"], [{"status": "added"}], [{"filename": "", "status": "added"}],
                      [{"filename": "x", "status": "moved"}], [dict(moved, previous_filename=None)],
                      [{"filename": 7, "status": "added"}], [dict(moved, previous_filename=7)],
                      [{"filename": "x", "status": ["added"]}],
                      [dict(moved, previous_filename="")], [{"filename": "x", "status": "modified", "previous_filename": "w"}],
                      [{"filename": "x", "status": "added"}, {"filename": "x", "status": "modified"}]):
            self.assertEqual(self.beyond(self.compared(files=files)), (None, base.ONE_UNREAD), files)
        # A repo or a sha told wrongly asks nothing at all.
        for repo, default, commit in (("o", self.DEFAULT, self.COMMIT), ("o/r", "d" * 39, self.COMMIT),
                                      ("o/r", self.DEFAULT, "A" * 40), ("o/r", None, self.COMMIT)):
            kept = Base.Kept()
            self.assertEqual(base.beyond(kept, repo, default, commit), (None, base.ONE_UNREAD), (repo, default, commit))
            self.assertEqual(kept.sent, [])

    def test_the_work_branch_stands_at_the_commit_another_or_none(self):
        branch, path = "factory-work/issue-12-1", "/repos/o/r/git/ref/heads/factory-work/issue-12-1"

        def stands(body, status=200):
            exchange = rest_answer(path, body)
            exchange["response"]["status"] = status
            return base.stands_at(github.Replay([exchange]), "o/r", branch, self.COMMIT)
        ref = {"ref": "refs/heads/" + branch, "object": {"type": "commit", "sha": self.COMMIT}}
        self.assertIsNone(stands(ref))
        self.assertEqual(stands(dict(ref, object={"type": "commit", "sha": "b" * 40})), base.ELSEWHERE)
        self.assertEqual(stands({"message": "Not Found"}, 404), base.ELSEWHERE)
        for body, status in ((ref, 500), ([ref], 200), (dict(ref, ref="refs/heads/main"), 200),
                             (dict(ref, object={"type": "tag", "sha": self.COMMIT}), 200),
                             (dict(ref, object={"type": "commit", "sha": "A" * 40}), 200), (dict(ref, object=None), 200)):
            self.assertEqual(stands(body, status), base.ONE_UNREAD, (body, status))
        self.assertEqual(base.stands_at(github.Replay([]), "o/r", branch, self.COMMIT), base.ONE_UNREAD)
        nothing = unittest.mock.Mock(send=lambda asked: None)
        self.assertEqual(base.stands_at(nothing, "o/r", branch, self.COMMIT), base.ONE_UNREAD)
        for repo, named, commit in (("o", branch, self.COMMIT), ("o/r", "main", self.COMMIT), ("o/r", None, self.COMMIT),
                                    ("o/r", branch + "/x", self.COMMIT), ("o/r", branch, "a" * 39)):
            kept = Base.Kept()
            self.assertEqual(base.stands_at(kept, repo, named, commit), base.ONE_UNREAD, (repo, named, commit))
            self.assertEqual(kept.sent, [])


def places_answer(nodes: list, total=None, after=None, cursor=None, number: int = 26, more=None) -> dict:
    """An exchange of the outcome job's threads query: `nodes` as GitHub gives them, a page of `total`."""
    page = {"hasNextPage": cursor is not None, "endCursor": cursor}
    listed = {"totalCount": len(nodes) if total is None else total, "pageInfo": page, "nodes": nodes}
    asked = {"query": closed.QUERY, "variables": {"owner": "o", "name": "r", "number": number, "after": after}}
    body = {"data": {"repository": {"pullRequest": {"reviewThreads": listed}}}}
    body.update(more or {})
    return {"request": {"via": "graphql", "call": "POST /graphql", "headers": {}, "body": asked},
            "response": {"status": 200, "headers": {}, "body": body}}


def trial_threads(name: str, at: int) -> list:
    return body(name, at)["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]


class Closed(unittest.TestCase):
    """What the outcome job reads of a pull request that merged or closed (design section 8.7, issue 1676)."""
    A, B, C, D = "PRRT_kwDOVFD6787Apqxw", "PRRT_kwDOVFD6787Apqzw", "PRRT_kwDOVFD6787AqeTg", "PRRT_kwDOVFD6787AqeVx"
    RUN, LATER = "r_01JA6Z", "r_01JA7Z"
    MERGED = "2026-10-11T12:50:00Z"
    CLOSED = "2026-10-11T13:50:00Z"     # the window of passes about MERGED closes
    PAGE = "https://github.com/%s/pull/42" % HOME

    def places(self, *pages):
        return closed.places(github.Replay(list(pages)), "o/r", 26)

    def test_a_threads_line_changed_by_a_later_push_reads_outdated_as_the_trial_recorded(self):
        # trials/P-88.json: A's line changed by the first push, B's moved down by the third, a force push last.
        for at, a, b in ((4, (False, 3), (False, 8)), (6, (True, None), (False, 8)), (8, (True, None), (False, 8)),
                         (10, (True, None), (False, 9)), (12, (True, None), (False, 9))):
            got = self.places(places_answer(trial_threads("P-88", at)))
            self.assertEqual({t: (p["outdated"], p["path"], p["line"]) for t, p in got.items()},
                             {self.A: (a[0], "p88/thread.md", a[1]), self.B: (b[0], "p88/thread.md", b[1])}, at)
        # trials/P-88.existing.json: a file the base holds, so the line is the head's, never the diff's place.
        got = self.places(places_answer(trial_threads("P-88.existing", 8)))
        self.assertEqual((got[self.C]["outdated"], got[self.D]),
                         (True, {"outdated": False, "path": "p389/q.sh", "line": 6, "start": 6, "side": "RIGHT"}))
        # The query asks each field the trial read, so the fixture is no echo of the query alone.
        asked = exchanges("P-88")[6]["request"]["body"]["query"]
        for field in ("isOutdated", "path", "line", "startLine", "diffSide"):
            self.assertIn(" %s " % field, " %s " % closed.QUERY.replace("{", " ").replace("}", " "), field)
            self.assertIn(" %s " % field, " %s " % asked.replace("{", " ").replace("}", " "), field)

    def test_what_a_finding_is_given_of_a_thread_is_its_being_outdated_and_its_line_on_the_head(self):
        got = self.places(places_answer(trial_threads("P-88", 10)))
        self.assertEqual(closed.answers(got, self.A), {"lines_changed": True, "location": None})
        self.assertEqual(closed.answers(got, self.B), {"lines_changed": False, "location": {
            "path": "p88/thread.md", "start_line": 9, "end_line": 9}})
        # An outdated thread's line, should GitHub give one, a base line, a thread of several lines and none are no
        # line of the head.
        placed = got[self.B]
        for change, changed in (({"outdated": True}, True), ({"side": "LEFT"}, False), ({"start": 7}, False),
                                ({"line": None, "start": None}, False)):
            self.assertEqual(closed.answers({self.B: dict(placed, **change)}, self.B),
                             {"lines_changed": changed, "location": None}, change)
        self.assertEqual(closed.answers({self.B: dict(placed, start=None)}, self.B)["location"]["start_line"], 9)
        for read, thread in ((got, "PRRT_other"), (None, self.A)):
            self.assertEqual(closed.answers(read, thread), {"lines_changed": None, "location": None})

    def skips(self, *pages, msg=None):
        with self.assertRaises(github.Unanswered, msg=msg):
            self.places(*pages)

    def test_threads_places_that_may_yet_be_read_whole_skip_the_date(self):
        nodes = trial_threads("P-88", 6)
        two = self.places(places_answer(nodes[:1], total=2, cursor="c1"), places_answer(nodes[1:], total=2, after="c1"))
        self.assertEqual(sorted(two), [self.A, self.B])
        short = (places_answer(nodes[:1], total=2),
                 places_answer(nodes + nodes[:1], total=2),
                 places_answer(nodes, more={"errors": [{"type": "RATE_LIMITED"}]}),
                 places_answer(nodes, total=True))
        for answer in short:
            self.skips(answer)
        self.skips(places_answer(nodes[:1], total=2, cursor="c1"), places_answer(nodes[1:], total=3, after="c1"))
        third = [dict(nodes[0], id="PRRT_third")]
        self.skips(places_answer(nodes[:1], total=3, cursor="c1"), places_answer(nodes[1:], total=3, after="c1", cursor="c1"),
                   places_answer(third, total=3, after="c1"))
        self.skips(places_answer(nodes[:1], total=2, cursor=""), places_answer(nodes[1:], total=2, after=""))
        self.skips()     # GitHub did not answer
        for change in ({"isOutdated": "true"}, {"isOutdated": None}, {"line": 0}, {"line": True}, {"line": "3"},
                       {"startLine": 0}, {"path": ""}, {"path": None}, {"path": 7}, {"id": ""}, {"id": 7}):
            self.skips(places_answer([dict(nodes[0], **change)]), msg=change)
        for field in ("line", "startLine", "diffSide"):     # a field left out is not one GitHub said is null
            self.skips(places_answer([{k: v for k, v in nodes[1].items() if k != field}]), msg=field)
        answer = places_answer(nodes)
        answer["response"]["status"] = 502
        self.skips(answer)
        answer["response"].update(status=200, body={"data": {"repository": [1]}})
        self.skips(answer)
        pages = [places_answer([dict(nodes[0], id="PRRT_%d" % at)], total=closed.PAGES + 1, cursor="c%d" % (at + 1),
                               after="c%d" % at if at else None) for at in range(closed.PAGES + 1)]
        pages[-1] = places_answer([dict(nodes[0], id="PRRT_last")], total=closed.PAGES + 1, after="c%d" % closed.PAGES)
        self.skips(*pages)     # pages still to come, where the count says none are

    def test_threads_past_the_pages_read_are_none(self):
        node = trial_threads("P-88", 6)[0]
        def pages(total):
            return [places_answer([dict(node, id="PRRT_%d" % at)], total=total, cursor="c%d" % (at + 1),
                                  after="c%d" % at if at else None) for at in range(closed.PAGES)]
        self.assertIsNone(self.places(*pages(closed.PAGE * closed.PAGES + 1)))
        self.skips(*pages(closed.PAGE * closed.PAGES))
        self.skips(places_answer([dict(node, id="PRRT_%d" % at) for at in range(closed.PAGE + 1)]))     # over a page     # as many as the pages hold, yet more pages: the reads disagree

    def recorded(self, runs, *found, lenses=("pr-review", "astra")):
        return closed.recorded(github.Replay([e for f in found for e in f]), "o/r", runs, 26, lenses)

    def test_each_lens_runs_record_is_read_by_its_start_and_one_that_cannot_be_read_is_none(self):
        early = dict(lens_run(self.LATER), started_at="2026-10-21T15:00:00Z")
        ruled = dict(lens_applied(self.LATER, finding_on("PRRT_7")),
                     rulings=[{"finding": "f_" + "a" * 16, "thread": "PRRT_7", "result": "accepted"}])
        got = self.recorded(listed_runs(lens_run(self.RUN), early),
                            applied_stored("o/r", 39100000001, ruled), applied_stored("o/r", 39100000000, None))
        self.assertEqual([(r["run"], r["lens"], r["content_id"]) for r in got],
                         [(self.LATER, "pr-review", "sha256:5d0c"), (self.RUN, "pr-review", "sha256:5d0c")])
        self.assertEqual((got[0]["applied"], got[1]["applied"]), (ruled, None))     # one that succeeded lists one
        self.assertEqual(closed.rulings(got, "pr-review"), [(self.LATER, ruled["rulings"]), (self.RUN, None)])
        # A Run that did not succeed and listed none recorded nothing; a record of an earlier Release ruled on nothing.
        got = self.recorded(listed_runs(lens_run(self.RUN, conclusion="failure")), applied_stored("o/r", 39100000000, None))
        self.assertEqual(closed.rulings(got, "pr-review"), [(self.RUN, [])])
        bare = {k: v for k, v in lens_applied(self.RUN).items() if k != "rulings"}
        got = self.recorded(listed_runs(lens_run(self.RUN)), applied_stored("o/r", 39100000000, bare))
        self.assertEqual(closed.rulings(got, "pr-review"), [(self.RUN, [])])
        got = self.recorded(listed_runs(lens_run(self.RUN), dict(lens_run(self.RUN), started_at="2026-10-21T17:00:00Z")),
                            applied_stored("o/r", 39100000001, lens_applied(self.RUN)))
        self.assertEqual([r["applied"] for r in got], [None, None])     # one Run listed twice
        # Only the item's Runs of the Lenses asked are read.
        for run in (lens_run(self.RUN, role="dev-lead"), lens_run(self.RUN, number=27), lens_run(self.RUN, repo="o/x")):
            self.assertEqual(self.recorded(listed_runs(run)), [], run)
        got = self.recorded(listed_runs(lens_run(self.RUN, role="astra")), applied_stored("o/r", 39100000000, None))
        self.assertEqual(([r["lens"] for r in got], closed.rulings(got, "pr-review")), (["astra"], []))

    def test_the_runs_are_none_where_the_list_is_not_whole(self):
        for runs in (None, listed_runs(lens_run(self.RUN), complete=False), {"complete": True, "runs": []},
                     {"complete": True, "github_ids": {}, "runs": {}}):
            self.assertIsNone(self.recorded(runs), runs)
        self.assertIsNone(closed.rulings(None, "pr-review"))

    def test_runs_whose_order_cannot_be_told_are_each_unreadable_in_the_order_of_their_names(self):
        tied = lens_run(self.LATER)
        for runs in (listed_runs(tied, lens_run(self.RUN)), listed_runs(dict(lens_run(self.RUN), started_at=None), tied),
                     listed_runs(dict(lens_run(self.RUN), started_at="2026-10-21T25:00:00Z"), tied),
                     listed_runs(dict(lens_run(self.RUN), started_at="2026-02-30T10:00:00Z"), tied)):
            got = self.recorded(runs)
            self.assertEqual([(r["run"], r["applied"]) for r in got], [(self.RUN, None), (self.LATER, None)], runs)
            self.assertEqual(closed.rulings(got, "pr-review"), [(self.RUN, None), (self.LATER, None)])

    def test_a_runs_record_that_will_never_be_read_is_unreadable(self):
        # Each of these lasts, so the Run is written unreadable.
        other = lens_applied(self.RUN, finding_on("PRRT_7", lens="astra"))
        gone = applied_stored("o/r", 39100000000, lens_applied(self.RUN))[:1]
        gone[0]["response"]["status"] = 404
        bad = applied_stored("o/r", 39100000000, lens_applied(self.RUN))
        bad[2]["response"]["body"] = "not a zip"
        bad[0]["response"]["body"]["artifacts"][0].update(size_in_bytes=9, digest=None)
        for runs, found in ((listed_runs(lens_run(self.RUN)), applied_stored("o/r", 39100000000, other, expired=True)[:1]),
                            (listed_runs(lens_run(self.RUN)), gone),
                            (listed_runs(lens_run(self.RUN)), applied_stored("o/r", 39100000000, other)),
                            (listed_runs(lens_run(self.RUN), ids={self.RUN: [1, 2]}),
                             applied_stored("o/r", 1, lens_applied(self.RUN))),
                            (listed_runs(lens_run(self.RUN, conclusion=None)), applied_stored("o/r", 39100000000, None)),
                            (listed_runs(lens_run(self.RUN), lens_run(self.RUN, number=27)),
                             applied_stored("o/r", 39100000001, lens_applied(self.RUN))),
                            (listed_runs(lens_run(self.RUN)), bad)):
            got = self.recorded(runs, found)
            self.assertEqual([r["applied"] for r in got if r["run"] == self.RUN], [None], runs)

    def test_a_runs_record_that_may_yet_be_read_skips_the_date(self):
        # Each of these may pass, so the date is skipped.
        def answered(status, at=0):
            found = applied_stored("o/r", 39100000000, lens_applied(self.RUN))
            found[at]["response"]["status"] = status
            return found[:at + 1] if at < 2 else found
        short = applied_stored("o/r", 39100000000, lens_applied(self.RUN))
        short[0]["response"]["body"]["total_count"] = 2
        loose = applied_stored("o/r", 39100000000, lens_applied(self.RUN))[:1]
        loose[0]["response"]["body"]["artifacts"].append(dict(loose[0]["response"]["body"]["artifacts"][0], name="other"))
        loose[0]["response"]["body"]["total_count"] = 2
        bare = applied_stored("o/r", 39100000000, lens_applied(self.RUN))[:1]
        bare[0]["response"]["body"] = []
        cases = [(listed_runs(lens_run(self.RUN)), [])]
        cases += [(listed_runs(lens_run(self.RUN)), answered(status)) for status in (401, 403, 408, 429, 500, 502)]
        cases += [(listed_runs(lens_run(self.RUN)), answered(404, at=2)), (listed_runs(lens_run(self.RUN)), short)]
        cases += [(listed_runs(lens_run(self.RUN)), loose), (listed_runs(lens_run(self.RUN)), bare)]
        cases += [(listed_runs(lens_run(self.RUN)), applied_stored("o/r", 39100000000, lens_applied(self.RUN), **change))
                  for change in ({"size_in_bytes": 9}, {"digest": "sha256:" + "0" * 64})]
        for change in ({"expired": None}, {"id": True}, {"size_in_bytes": "9"}, {"digest": "md5:0"}):
            entry = applied_stored("o/r", 39100000000, lens_applied(self.RUN))[:1]
            entry[0]["response"]["body"]["artifacts"][0].update(change)
            cases.append((listed_runs(lens_run(self.RUN)), entry))
        cases += [(listed_runs(lens_run(self.RUN, status="in_progress")),
                   applied_stored("o/r", 39100000000, lens_applied(self.RUN))),
                  (listed_runs(lens_run(self.RUN), ids={}), []), (listed_runs(lens_run(self.RUN), ids={self.RUN: []}), []),
                  (listed_runs(lens_run(self.LATER), lens_run(self.RUN, status="in_progress")), [])]
        for runs, found in cases:
            with self.assertRaises(github.Unanswered, msg=(runs, found[:1])):
                self.recorded(runs, found)
        for size in (0, -1):     # an entry of no bytes is malformed, and nothing is downloaded
            passing = []
            found = applied_stored("o/r", 39100000000, lens_applied(self.RUN), size_in_bytes=size)[:1]
            self.assertEqual(artifacts.read(github.Replay(found), "o/r", 39100000000, name=artifacts.APPLIED,
                                            passing=passing), (None, False))
            self.assertEqual(passing, [39100000000], size)

    def window(self, rows, total=None):
        found = passes_listed(rows, total)
        found["request"]["call"] = ("GET /repos/%s/actions/workflows/%s/runs?branch=main"
                                    "&created=2026-10-11T11:50:00Z..2026-10-11T13:50:00Z&per_page=100" % (HOME, POLLER))
        return found

    def record(self, now, entries=(), alerts=(), listed=None, since="2026-10-11T12:00:00Z", **change):
        """A pass record read at `now`, listing the item open where it read before the merge, unless `listed` says."""
        found = a_record(now)
        found["pull_requests"] = found["pull_requests"] if (now < self.MERGED if listed is None else listed) else []
        found.update(reconciliation=[{"alert": e, "by": None, "write": "merge", "item": self.PAGE, "key": None}
                                     for e in entries], alerts=list(alerts))
        found["context"] = dict(found["context"], passes_since=since)
        found.update(change)
        return found

    def override(self, rows, *found, total=None, merged=MERGED, now=CLOSED):
        exchanges_ = [self.window(rows, total)] + [e for f in found for e in f]
        return closed.override(github.Replay(exchanges_), HOME, "main", POLLER, 42, merged, now)

    def unknown(self, rows, *found, msg=None, **given):
        with self.assertRaises(github.Unanswered, msg=msg):
            self.override(rows, *found, **given)

    def around(self, last, first, *more):
        """Two passes either side of the merge, the last before made at 12:47 and the first after at 12:53."""
        rows = [a_pass(30, created_at="2026-10-11T12:53:00Z"), a_pass(20, created_at="2026-10-11T12:47:00Z")]
        return self.override(rows, pass_stored(20, pass_zip(last)), pass_stored(30, pass_zip(first)), *more)

    def test_a_merge_is_an_override_where_a_pass_record_beside_it_names_one(self):
        before, after = self.record("2026-10-11T12:47:10Z"), self.record("2026-10-11T12:53:10Z")
        self.assertIs(self.around(before, self.record("2026-10-11T12:53:10Z", ["merged_by_override"])), True)
        rows = [a_pass(30, created_at="2026-10-11T12:53:00Z"), a_pass(20, created_at="2026-10-11T12:47:00Z")]
        self.assertIs(self.override(rows, pass_stored(20, pass_zip(before)), pass_stored(30, pass_zip(after)),
                                    now="2026-10-12T00:30:00Z"), False)     # a job a day on
        # The last pass before judges a merge it saw against older passes: only the first after judges it against the
        # last Decision before it.
        self.assertIs(self.around(self.record("2026-10-11T12:47:10Z", ["merged_by_override"]), after), False)
        other = self.record("2026-10-11T12:53:10Z", ["merged_by_override"])
        other["reconciliation"][0]["item"] = "https://github.com/%s/pull/43" % HOME
        self.assertIs(self.around(before, other), False)
        self.assertIs(self.around(before, self.record("2026-10-11T12:53:10Z", ["hand_unmatched"])), False)

    def test_a_merge_is_not_an_override_only_where_the_pass_after_it_reconciled_it_whole(self):
        before, after = self.record("2026-10-11T12:47:10Z"), self.record("2026-10-11T12:53:10Z")
        self.assertIs(self.around(before, after), False)
        for last, first in ((self.record("2026-10-11T12:47:10Z", listed=False), after),
                            (before, self.record("2026-10-11T12:53:10Z", listed=True)),     # it still read the item open
                            (before, self.record("2026-10-11T12:53:10Z", alerts=["reconciliation_unreadable"])),
                            (before, self.record("2026-10-11T12:53:10Z", since=None)),
                            (before, {k: v for k, v in after.items() if k != "alerts"}),
                            (before, {k: v for k, v in after.items() if k != "reconciliation"})):
            self.assertIsNone(self.around(last, first))

    def test_the_passes_either_side_are_found_by_when_they_read(self):
        # A pass made before the merge that read after it is the first after; the one before it is the last before.
        rows = [a_pass(30, created_at="2026-10-11T12:53:00Z"), a_pass(25, created_at="2026-10-11T12:49:00Z"),
                a_pass(20, created_at="2026-10-11T12:44:00Z"), a_pass(10, created_at="2026-10-11T12:40:00Z")]
        self.assertIs(self.override(rows, pass_stored(25, pass_zip(self.record("2026-10-11T12:50:30Z"))),
                                    pass_stored(20, pass_zip(self.record("2026-10-11T12:44:10Z")))), False)
        named = self.record("2026-10-11T12:53:10Z", ["merged_by_override"])
        # One that ran no step is passed over; one failed, past retention or unreadable leaves it unread.
        cancelled = a_pass(25, created_at="2026-10-11T12:49:00Z", conclusion="cancelled", run_attempt=1)
        last = pass_stored(20, pass_zip(self.record("2026-10-11T12:44:10Z")))
        gone = pass_stored(25, pass_zip(named))[:1]
        gone[0]["response"]["status"] = 404
        self.assertIs(self.override([rows[0], cancelled, rows[2]], pass_stored(25, None), last,
                                    pass_stored(30, pass_zip(named))), True)
        for row, found in ((dict(cancelled, conclusion="failure"), pass_stored(25, None)),
                           (dict(cancelled, run_attempt=2), pass_stored(25, None)),
                           (dict(cancelled, run_attempt=2), pass_stored(25, pass_zip(self.record("2026-10-11T12:49:10Z")))),
                           (cancelled, pass_stored(25, pass_zip(None))),
                           (cancelled, pass_stored(25, pass_zip(named), expired=True)[:1]),
                           (rows[1], pass_stored(25, b"{", expired=False)),
                           (rows[1], pass_stored(25, pass_zip(b"{"))),
                           (rows[1], pass_stored(25, pass_zip(b"\xff"))),
                           (rows[1], pass_stored(25, pass_zip({"schema": "pass/1"}))),
                           (rows[1], pass_stored(25, pass_zip(named), expired=True)[:1]),
                           (rows[1], gone),
                           (rows[1], pass_stored(25, pass_zip(named), size_in_bytes=closed.PASSED + 1)[:1])):
            self.assertIsNone(self.override([rows[0], row, rows[2]], found, last, pass_stored(30, pass_zip(named))), row)
        # A pass whose record was read before it was made has a clock that cannot be compared with GitHub's.
        self.assertIsNone(self.override(rows, pass_stored(25, pass_zip(self.record("2026-10-11T12:48:59Z"))),
                                        pass_stored(30, pass_zip(named))))
        # A pass that read in the merge's own second may or may not have seen it.
        self.assertIsNone(self.override(rows, pass_stored(25, pass_zip(self.record(self.MERGED))),
                                        pass_stored(20, pass_zip(self.record("2026-10-11T12:44:10Z"))),
                                        pass_stored(30, pass_zip(named))))
        # No pass after the merge, or none before it, in the window.
        self.assertIsNone(self.override(rows[2:], pass_stored(20, pass_zip(self.record("2026-10-11T12:44:10Z")))))
        self.assertIsNone(self.override(rows[:1], pass_stored(30, pass_zip(named))))

    def test_a_pass_record_that_may_yet_be_read_skips_the_date(self):
        rows = [a_pass(30, created_at="2026-10-11T12:53:00Z"), a_pass(20, created_at="2026-10-11T12:47:00Z")]
        last, first = self.record("2026-10-11T12:47:10Z"), self.record("2026-10-11T12:53:10Z")
        def answered(status, at=0):
            found = pass_stored(30, pass_zip(first))
            found[at]["response"]["status"] = status
            return found[:at + 1]
        either = (pass_stored(20, pass_zip(last)), pass_stored(30, pass_zip(first)))
        short = pass_stored(30, pass_zip(first))
        short[0]["response"]["body"]["total_count"] = 2
        cases = [[], answered(404, at=1), short, pass_stored(30, pass_zip(first), size_in_bytes=9)]
        cases += [answered(status) for status in (401, 403, 429, 500, 502)]
        for found in cases:
            self.unknown(rows, pass_stored(20, pass_zip(last)), found, msg=found[:1])
        # A pass made in the window that has not completed may yet be the first after the merge.
        for status in ("queued", "in_progress"):
            self.unknown(rows + [a_pass(25, created_at="2026-10-11T12:49:00Z", status=status)], *either, msg=status)
        # The window of passes listed not whole, or not answered.
        self.unknown(rows, *either, total=3)
        self.unknown(rows + rows[1:], *either)
        self.unknown(rows, *either, total=passes.PAGE + 1)     # a page short of a count over a page
        self.unknown([dict(rows[0], created_at=None)] + rows[1:], *either)
        listing = self.window(rows)
        listing["response"]["status"] = 502
        with self.assertRaises(github.Answered) as refused:
            closed.override(github.Replay([listing] + [e for f in either for e in f]), HOME, "main", POLLER, 42,
                            self.MERGED, self.CLOSED)
        self.assertEqual(refused.exception.status, 502)
        self.unknown([dict(rows[0], run_attempt=None)] + rows[1:], *either)     # an attempt not known is no re-run
        # More rows than a page holds, of another branch, so none is read: the listing alone decides.
        self.unknown([a_pass(100 + at, created_at="2026-10-11T12:%02d:00Z" % (59 - at // 2), head_branch="trial")
                      for at in range(passes.PAGE + 1)])
        with self.assertRaises(github.Unanswered):
            closed.override(github.Replay([]), HOME, "main", POLLER, 42, self.MERGED, self.CLOSED)
        # A time not known, and a window still open even where both sides are found.
        for given in ({"merged": "2026-10-11 12:50"}, {"now": None}, {"merged": "9999-12-31T23:30:00Z"},
                      {"now": "2026-10-11T13:49:59Z"}):
            self.unknown(rows, *either, msg=given, **given)

    def test_a_window_of_more_passes_than_one_page_lists_is_none(self):
        rows = [a_pass(100 + at, created_at="2026-10-11T12:%02d:00Z" % (59 - at // 2)) for at in range(passes.PAGE)]
        self.assertIsNone(self.override(rows, total=passes.PAGE + 1))
        # Exactly a page is read whole: here, a pass of it not completed skips the date.
        self.unknown(rows[1:] + [dict(rows[0], status="in_progress")])

    def test_the_passes_of_another_run_or_past_the_records_read_are_none(self):
        rows = [a_pass(30, created_at="2026-10-11T12:53:00Z"), a_pass(20, created_at="2026-10-11T12:47:00Z")]
        either = (pass_stored(20, pass_zip(self.record("2026-10-11T12:47:10Z"))),
                  pass_stored(30, pass_zip(self.record("2026-10-11T12:53:10Z"))))
        # A run of another workflow, branch or this repo's fork is no pass, and is not read.
        for foreign in ({"head_branch": "trial"}, {"path": ".github/workflows/other.yml"},
                        {"head_repository": {"full_name": "fork/software-factory"}}):
            self.assertIsNone(self.override([dict(rows[0], **foreign), rows[1]], either[0]), foreign)
            self.assertIsNone(self.override([rows[0], dict(rows[1], **foreign)], either[1]), foreign)
        # Past the records one merge may read, it is unread.
        many = [a_pass(10 + at, created_at="2026-10-11T12:%02d:00Z" % (49 - at), conclusion="cancelled", run_attempt=1)
                for at in range(closed.RECORDS - 1)] + [a_pass(9, created_at="2026-10-11T12:40:00Z"), rows[0]]
        self.assertIsNone(self.override(many, *[pass_stored(10 + at, None) for at in range(closed.RECORDS - 1)],
                                        pass_stored(9, pass_zip(self.record("2026-10-11T12:40:10Z"))), either[1]))


class Silent:
    """A transport that fails the test it is given on any request."""
    def __init__(self, test):
        self.test = test

    def send(self, request):
        self.test.fail("asked GitHub %r" % (request,))


class PushedLines(unittest.TestCase):
    """An annotation's lines mapped past each push by a compare, and its Lens's next Run read over them (issue 1710)."""
    REPO = json.loads((ROOT / "trials" / "P-89.json").read_text())["repo"]
    FIRST, SECOND, THIRD, FORCED = ("5cc31a1b0a527e530f8d569a04db0fa4576d96c8", "8cb0087e401bebc78c011c45954c26ef453cb80a",
                                    "c5327dc3ce904444ed06c396f648f58722440b5a", "000981951beb32a32e9dede7c95a34bc55150ff8")
    RUN, LATER = "r_01JA6Z", "r_01JA7Z"

    def pushed(self, earlier, later, *at, json_body=None, diff=None, status=None):
        found = exchanges("P-89")
        asked = [copy.deepcopy(found[i]) for i in at]
        if status is not None:
            asked[0]["response"]["status"] = status
        if json_body is not None:
            json_body(asked[0]["response"]["body"])
        if diff is not None:
            diff(asked[1]["response"])
        return closed.pushed(github.Replay(asked), self.REPO, earlier, later)

    def test_a_compare_maps_lines_past_a_push_as_the_trial_recorded(self):
        # trials/P-89.json: a line put after line 2 of a.md and its line 7 changed; then b.md alone; then a force push.
        once = self.pushed(self.FIRST, self.SECOND, 4, 5)
        self.assertEqual(sorted(once), ["p89/a.md", "p89/b.md"])
        self.assertEqual(closed.mapped(once["p89/a.md"], 5, 5), ((6, 6), False))
        self.assertEqual(closed.mapped(once["p89/a.md"], 7, 7), ((8, 8), True))
        # Line 5 of the first head reads as line 6 of the second, by the contents API at each.
        texts = [base64.b64decode(body("P-89", at)["content"]).decode().split("\n") for at in (6, 7)]
        self.assertEqual(texts[0][4], texts[1][5])
        twice = self.pushed(self.FIRST, self.THIRD, 8, 9)
        self.assertEqual(closed.mapped(twice["p89/a.md"], 5, 7), ((6, 8), True))
        self.assertEqual(closed.mapped(twice["p89/b.md"], 2, 2), ((2, 2), False))
        self.assertEqual(sorted(self.pushed(self.SECOND, self.THIRD, 10, 11)), ["p89/b.md"])
        self.assertEqual(self.pushed(self.SECOND, self.SECOND, 12, 13), {})
        # After the force push the later head descends from neither: diverged, so nothing is mapped.
        self.assertIsNone(self.pushed(self.THIRD, self.FORCED, 14, 15))
        self.assertIsNone(self.pushed(self.FIRST, self.FORCED, 16))

    def test_a_compare_whose_later_head_never_descends_or_that_renames_maps_nothing(self):
        for status in ("diverged", "behind"):
            self.assertIsNone(self.pushed(self.FIRST, self.SECOND, 4, json_body=lambda b: b.update(status=status, behind_by=1)))
            # A head behind itself, or behind by nothing, is GitHub at odds with itself: it may pass.
            for earlier, behind in ((self.FIRST, 0), (self.SECOND, 1)):
                found = copy.deepcopy(exchanges("P-89")[4])
                found["request"]["call"] = found["request"]["call"].replace(self.FIRST, earlier)
                found["response"]["body"].update(status=status, behind_by=behind)
                with self.assertRaises(github.Unanswered, msg=(status, earlier, behind)) as raised:
                    closed.pushed(github.Replay([found]), self.REPO, earlier, self.SECOND)
                self.assertNotIsInstance(raised.exception, github.Answered)
        renamed = lambda r: r.update(body=r["body"].replace("b/p89/a.md", "b/p89/z.md", 1))
        said = lambda b: b["files"][0].update(status="renamed", previous_filename="p89/z.md")
        self.assertIsNone(self.pushed(self.FIRST, self.SECOND, 4, 5, json_body=said, diff=renamed))
        with self.assertRaises(github.Unanswered):     # a rename the compare does not say
            self.pushed(self.FIRST, self.SECOND, 4, 5, diff=renamed)
        quoted = lambda r: r.update(body=r["body"].replace("a/p89/a.md b/p89/a.md", '"a/p89/a\\303.md" "b/p89/a\\303.md"', 1))
        spaced = lambda r: r.update(body=r["body"].replace("a/p89/a.md b/p89/a.md", "a/p89/a b.md b/p89/a b.md", 1))
        for diff in (quoted, spaced, lambda r: r.update(status=406, body={"message": "too large"})):
            self.assertIsNone(self.pushed(self.FIRST, self.SECOND, 4, 5, diff=diff))
        self.assertIsNone(self.pushed(self.FIRST, self.SECOND, 4, json_body=lambda b: b.update(files=b["files"] * 150)))

    def test_a_compare_is_read_only_where_the_later_head_descends_and_both_reads_agree(self):
        self.assertIsNotNone(self.pushed(self.FIRST, self.SECOND, 4, 5))
        for change in (lambda b: b.update(status="unknown"), lambda b: b.update(behind_by=1),
                       lambda b: b.update(behind_by=None), lambda b: b.update(behind_by=False), lambda b: b.update(status="identical"),
                       lambda b: [f.update(additions=f["additions"] + d, deletions=f["deletions"] + d)
                                  for f, d in zip(b["files"], (1, -1))], lambda b: b.update(merge_base_commit={"sha": "0" * 40}),
                       lambda b: b.update(merge_base_commit=None), lambda b: b.update(files=None),
                       lambda b: b.update(files=b["files"] * 149 + b["files"][:1]), lambda b: b["files"][1].update(additions=True),
                       lambda b: b["files"][0].update(deletions=-1), lambda b: b["files"][0].update(filename=None),
                       lambda b: b["files"].pop(), lambda b: b["files"][0].update(additions=3),
                       lambda b: b["files"][1].update(filename="p89/c.md"), lambda b: b.clear()):
            with self.assertRaises(github.Unanswered, msg=change) as raised:
                self.pushed(self.FIRST, self.SECOND, 4, 5, json_body=change)
            self.assertNotIsInstance(raised.exception, github.Answered)
        # Each of these may pass, so the date is skipped; a diff refused, but for 406, is never a head gone.
        for change in (lambda r: r.update(status=502), lambda r: r.update(status=404),
                       lambda r: r.update(body={"message": "Not Acceptable"}),
                       lambda r: r.update(body=r["body"].replace("@@ -1,3 +1,3 @@", "@@ -1,4 +1,3 @@"))):
            with self.assertRaises(github.Unanswered, msg=change) as raised:
                self.pushed(self.FIRST, self.SECOND, 4, 5, diff=change)
            self.assertNotIsInstance(raised.exception, github.Answered)
        for earlier, later in ((self.FIRST, None), ("5cc31a1", self.SECOND), (self.FIRST.upper(), self.SECOND), (self.FIRST + "\n", self.SECOND)):
            with self.assertRaises(github.Unanswered, msg=(earlier, later)):
                closed.pushed(Silent(self), self.REPO, earlier, later)
        for status in (401, 403, 404, 429, 500):
            with self.assertRaises(github.Answered, msg=status) as raised:
                self.pushed(self.FIRST, self.SECOND, 4, json_body=None, diff=None, status=status)
            self.assertEqual(raised.exception.status, status)
        for at in ((), (4,)):     # the compare or the diff unanswered
            with self.assertRaises(github.Unanswered, msg=at):
                self.pushed(self.FIRST, self.SECOND, *at)
        short = [copy.deepcopy(exchanges("P-89")[at]) for at in (4, 5)]
        for e in short:
            e["request"]["call"] = e["request"]["call"].replace(self.FIRST, self.FIRST[:8])
        short[0]["response"]["body"]["merge_base_commit"]["sha"] = self.FIRST[:8]
        with self.assertRaises(github.Unanswered):
            closed.pushed(github.Replay(short), self.REPO, self.FIRST[:8], self.SECOND)

    def test_a_diff_maps_only_the_files_it_can_and_lines_a_push_changed(self):
        modified = "diff --git a/x b/x\nindex 1..2 100644\n--- a/x\n+++ b/x\n"
        diff = modified + "@@ -2,0 +3,1 @@\n+put\n@@ -5,2 +5,0 @@\n-gone\n-gone\n@@ -20 +19 @@\n-was\n+is\n"
        hunks = closed.changes(diff)["x"]
        self.assertEqual(closed.mapped(hunks, 1, 2), ((1, 2), False))      # a line put after line 2 is past them
        self.assertEqual(closed.mapped(hunks, 2, 3), ((2, 4), True))       # but between 2 and 3 it is among them
        self.assertEqual(closed.mapped(hunks, 3, 4), ((4, 5), False))
        self.assertEqual(closed.mapped(hunks, 5, 6), (None, True))         # every line removed
        self.assertEqual(closed.mapped(hunks, 4, 8), ((5, 7), True))
        self.assertEqual(closed.mapped(hunks, 10, 12), ((9, 11), False))   # between hunks, moved by the counts before
        self.assertEqual(closed.mapped(hunks, 20, 20), ((19, 19), True))
        self.assertEqual(closed.mapped(hunks, 30, 31), ((29, 30), False))  # after the last hunk
        self.assertEqual(closed.mapped([(1, 1, ["-", "+"])], 2, 2), ((2, 2), False))
        self.assertEqual(closed.mapped([(1, 1, [" ", "+", " "])], 1, 1), ((1, 1), False))   # a kept line in a hunk
        self.assertEqual(closed.mapped([(1, 1, ["-", "+", " ", "+", " "])], 1, 1), ((1, 1), True))
        self.assertEqual(closed.mapped([], 4, 6), ((4, 6), False))
        self.assertIsNone(closed.mapped(None, 4, 6))
        for other in ("new file mode 100644\n", "deleted file mode 100644\n", "old mode 100644\nnew mode 100755\n"):
            self.assertEqual(closed.changes("diff --git a/x b/x\n" + other + "index 0..1\n--- a/x\n+++ b/x\n"
                                            "@@ -1 +1 @@\n-a\n+b\n"), {"x": None}, other)
        self.assertEqual(closed.changes("diff --git a/x b/x\nindex 1..2\nBinary files a/x and b/x differ\n"), {"x": None})
        for unread in ("diff --git a/x b/y\nrename from x\nrename to y\n", modified + "@@ -1,2 +1,2 @@\n a\n",
                       modified + "@@ -1 +1 @@\n*a\n+b\n", "junk\n" + modified, modified + modified,
                       'diff --git "a/x y" "b/x y"\n',
                       modified + "@@ -1 +1,2 @@\n-a\n-x\n+b\n+c\n", modified + "@@ -1,2 +1,2 @@\n a",
                       modified + "@@ -2 +9 @@\n-a\n+b\n", modified + "@@ -3 +3 @@\n-a\n+b\n@@ -2 +2 @@\n-a\n+b\n"):
            self.assertIsNone(closed.changes(unread), unread)
        self.assertEqual(closed.changes(modified + "@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+b\n"),
                         {"x": [(1, 1, ["-", "+"])]})
        self.assertEqual(closed.changes(""), {})
        self.assertEqual(closed.changes("diff --git a/x b/x\n"), {"x": None})     # named, with no hunk
        self.assertEqual(closed.changes(modified + "@@ -1 +1 @@\n-a\n+b\n\\ No newline at end of file\n"),
                         {"x": [(1, 1, ["-", "+"])]})
        self.assertEqual(closed.changes(modified + "@@ -1 +1 @@\n-a\n+b\n+c\n"), {"x": None})   # a line past its hunk

    def annotation(self, ident, path, start, end=None):
        return dict(finding_on("CR_kwDOA7:n1", lens="astra", surface="annotation"), id=ident,
                    location={"path": path, "start_line": start, "end_line": start if end is None else end})

    def outcome(self, github_id, run, said=None, **listed):
        record = {"schema": "outcome/1", "run": run, "release": "factory/v0.3.1", "outcome": said,
                  "reason": None if said is None else "result_invalid"}
        return stored(self.REPO, github_id, outcome_zip(record), **listed)

    def later(self, *found, later=(), heads=None, effect="applied", between=(),
              contents=("sha256:5d0c", "sha256:5d0c", "sha256:5d0d"), complete=True):
        first = dict(lens_run(self.RUN, role="astra"), started_at="2026-10-21T15:00:00Z")
        runs = listed_runs(first, *between, lens_run(self.LATER, role="astra"), complete=complete)
        read = [{"lens": "astra", "run": self.RUN, "content_id": contents[0], "applied": lens_applied(
                    self.RUN, self.annotation("f_5", "p89/a.md", 5), self.annotation("f_7", "p89/a.md", 7),
                    self.annotation("f_b", "p89/b.md", 2, 3), self.annotation("f_c", "p89/c.md", 4),
                    dict(finding_on("PRRT_7", lens="astra"), id="f_t"))}]
        read += [{"lens": r["role"], "run": r["run"], "content_id": contents[1], "applied": None} for r in between]
        shown = lens_applied(self.LATER, *(later or ()))
        shown["effects"][1]["state"] = effect
        shown = {"findings": [], "rulings": []} if later == "bare" else shown     # a Run that uploaded none
        read.append({"lens": "astra", "run": self.LATER, "content_id": contents[2],
                     "applied": None if later is None else shown})
        heads = dict({r["run"]: self.THIRD for r in between}, **{self.RUN: self.FIRST, self.LATER: self.SECOND}) \
            if heads is None else heads
        return closed.later(github.Replay([e for f in found for e in f]), self.REPO, runs, read, heads)

    def test_an_annotation_is_reported_later_where_its_lenss_next_run_reports_over_its_lines_mapped(self):
        compare = [exchanges("P-89")[4], exchanges("P-89")[5]]
        again = [self.annotation("f_6", "p89/a.md", 4, 7), self.annotation("f_x", "p89/b.md", 3, 9),
                 self.annotation("f_y", "p89/c.md", 5)]
        got = self.later(compare, self.outcome(39100000002, self.LATER), later=again,
                         between=[lens_run("r_01JA6Z5", role="pr-review")],
                         contents=("sha256:5d0c", "sha256:5d0e", "sha256:5d0d"))
        none = {"reported_later": None, "lines_changed": None}
        self.assertEqual(got, {"f_5": {"reported_later": True, "lines_changed": False},
                               "f_7": {"reported_later": False, "lines_changed": True},
                               "f_b": {"reported_later": True, "lines_changed": False},
                               "f_c": {"reported_later": False, "lines_changed": False},
                               "f_6": none, "f_x": none, "f_y": none})
        # A Run that ended otherwise, recorded nothing, or whose Effect did not land, shows nothing it found.
        for found, kwargs in (((compare, self.outcome(39100000001, self.LATER, said="item")), {}),
                              ((compare, stored(self.REPO, 39100000001, None)), {}),
                              ((compare,), {"later": None}),
                              ((compare, self.outcome(39100000001, self.LATER)), {"later": "bare"}),
                              ((compare, self.outcome(39100000001, self.LATER)), {"effect": "failed"})):
            got = self.later(*found, **kwargs)
            self.assertEqual((got["f_5"], got["f_7"]), ({"reported_later": None, "lines_changed": False},
                                                       {"reported_later": None, "lines_changed": True}), kwargs)
        # A later head forced past the earlier, or gone from a list of runs read whole: neither answer.
        gone = copy.deepcopy(exchanges("P-89")[4])
        gone["response"].update(status=404, body={"message": "Not Found"})
        for heads, found in (({self.RUN: self.THIRD, self.LATER: self.FORCED}, [exchanges("P-89")[14]]),
                             ({self.RUN: self.FIRST, self.LATER: self.SECOND}, [gone])):
            got = self.later(found, later=again, heads=heads)
            self.assertEqual([got[f] for f in ("f_5", "f_7", "f_b", "f_c")], [none] * 4, heads)
        self.assertIsNone(closed.later(github.Replay([]), self.REPO, {}, None, {}))
        # A Finding with no lines, or lines that run backwards, is no place: neither answer, and never reported again.
        found = closed.pushed(replay("P-89", 4, 5), self.REPO, self.FIRST, self.SECOND)
        for where in ({}, {"path": "p89/a.md"}, {"path": "p89/a.md", "start_line": 6, "end_line": 4}):
            self.assertEqual(closed._answers(where, found, {"findings": []}), none, where)
        shown = {"findings": [{"location": {"path": "p89/a.md", "start_line": 9, "end_line": 4}}, {}]}
        self.assertEqual(closed._answers({"path": "p89/a.md", "start_line": 5}, found, shown),
                         {"reported_later": False, "lines_changed": False})
        # Lines all removed are not reported again; a later Finding with no location is on no path.
        self.assertEqual(closed._answers({"path": "x", "start_line": 1, "end_line": 1}, {"x": [(1, 1, ["-"])]},
                                         {"findings": [{"location": None},
                                                       {"location": {"path": "x", "start_line": 1, "end_line": 1}}]}),
                         {"reported_later": False, "lines_changed": True})
        self.assertEqual(closed._answers({"path": "x", "start_line": 1}, {"x": None}, {"findings": []}), none)
        self.assertEqual(closed._answers({"path": "x", "start_line": 2, "end_line": 2}, {"x": [(1, 1, ["-"])]},
                                         {"findings": [{"location": None}]}),
                         {"reported_later": False, "lines_changed": False})
        self.assertEqual(closed._answers({"path": "x", "start_line": 5}, {}, {"findings": [
            {"location": {"path": "x", "start_line": 3, "end_line": 5}}]}), {"reported_later": True, "lines_changed": False})
        # Two GitHub runs named by one Run, or an outcome of another Run, is no outcome.
        for runs, found in ((listed_runs(lens_run(self.LATER), ids={self.LATER: [1, 2]}), self.outcome(1, self.LATER)),
                            (listed_runs(lens_run(self.LATER)), self.outcome(39100000000, self.RUN))):
            self.assertFalse(closed._reviewed(github.Replay(list(found)), self.REPO, runs, self.LATER))
        self.assertTrue(closed._reviewed(github.Replay(self.outcome(39100000000, self.LATER)), self.REPO,
                                         listed_runs(lens_run(self.LATER)), self.LATER))

    def reviewed(self, found, complete=True):
        return closed._reviewed(github.Replay(found), self.REPO, listed_runs(lens_run(self.LATER), complete=complete),
                                self.LATER)

    def test_a_later_runs_outcome_that_may_yet_be_read_skips_the_date(self):
        def answered(status, at=0):
            found = self.outcome(39100000000, self.LATER)
            found[at]["response"]["status"] = status
            return found[:at + 1] if at < 2 else found
        short, loose = self.outcome(39100000000, self.LATER), self.outcome(39100000000, self.LATER)[:1]
        short[0]["response"]["body"]["total_count"] = 2
        loose[0]["response"]["body"]["artifacts"].append(dict(loose[0]["response"]["body"]["artifacts"][0], name="x"))
        loose[0]["response"]["body"]["total_count"] = 2
        cases = [[], answered(404, at=2), short, loose, self.outcome(39100000000, self.LATER, size_in_bytes=9)]
        cases += [answered(status) for status in (401, 403, 429, 500, 502)]
        for found in cases:
            with self.assertRaises(github.Unanswered, msg=found[:1]):
                self.reviewed(found)
        with self.assertRaises(github.Unanswered):     # a run gone, where the runs were not read whole
            self.reviewed(answered(404), complete=False)
        for ids in ({}, {self.LATER: []}):     # a Run no GitHub run names
            with self.assertRaises(github.Unanswered, msg=ids):
                closed._reviewed(github.Replay([]), self.REPO, listed_runs(lens_run(self.LATER), ids=ids), self.LATER)

    def test_a_later_runs_outcome_that_will_never_be_read_shows_nothing(self):
        gone = self.outcome(39100000000, self.LATER)[:1]
        gone[0]["response"]["status"] = 404
        bad = self.outcome(39100000000, self.LATER)
        bad[2]["response"]["body"] = "not a zip"
        bad[0]["response"]["body"]["artifacts"][0].update(size_in_bytes=9, digest=None)
        for found in (gone, bad, stored(self.REPO, 39100000000, None), stored(self.REPO, 39100000000, outcome_zip("{")),
                      self.outcome(39100000000, self.RUN),
                      self.outcome(39100000000, self.LATER, said="item"),
                      self.outcome(39100000000, self.LATER, expired=True)[:1]):
            self.assertFalse(self.reviewed(found), found[:1])
        self.assertTrue(self.reviewed(self.outcome(39100000000, self.LATER)))

    def test_a_later_head_that_may_yet_be_read_skips_the_date(self):
        gone = copy.deepcopy(exchanges("P-89")[4])
        gone["response"].update(status=404, body={"message": "Not Found"})
        refused = dict(copy.deepcopy(gone), response={"status": 503, "headers": {}, "body": None})
        for found, kwargs in (((), {"heads": {self.RUN: self.FIRST}}), (([gone],), {"complete": False}),
                              (([refused],), {}), (([exchanges("P-89")[4], exchanges("P-89")[5]],), {}),
                              (([exchanges("P-89")[4], exchanges("P-89")[5]], self.outcome(39100000001, self.LATER)[:1]),
                               {"later": [self.annotation("f_6", "p89/a.md", 4, 7)]})):
            with self.assertRaises(github.Unanswered, msg=kwargs):
                self.later(*found, **kwargs)
        for earlier, later in ((self.FIRST, None), (self.FIRST[:7], self.SECOND)):     # a head not known
            with self.assertRaises(github.Unanswered, msg=(earlier, later)):
                closed.pushed(Silent(self), self.REPO, earlier, later)

    def test_an_annotation_is_answered_against_its_lenss_next_content_and_none_where_a_content_is_unread(self):
        compare = [exchanges("P-89")[4], exchanges("P-89")[5]]
        again = [self.annotation("f_6", "p89/a.md", 4, 7)]
        rerun = [lens_run("r_01JA6Z6", role="astra")]
        got = self.later(compare, self.outcome(39100000002, self.LATER), later=again, between=rerun)
        self.assertEqual((got["f_5"], got["f_7"]), ({"reported_later": True, "lines_changed": False},
                                                   {"reported_later": False, "lines_changed": True}))
        none = {"reported_later": None, "lines_changed": None}
        for contents in ((None, "sha256:5d0c", "sha256:5d0d"), ("sha256:5d0c", None, "sha256:5d0d"),
                         ("sha256:5d0c", "sha256:5d0c", None)):
            got = self.later(compare, self.outcome(39100000002, self.LATER), later=again, between=rerun,
                             contents=contents, heads={self.RUN: self.FIRST, "r_01JA6Z6": self.SECOND,
                                                       self.LATER: self.SECOND})
            self.assertEqual((got["f_5"], got["f_7"]), (none, none), contents)

    def test_a_compared_run_given_no_head_skips_the_date(self):
        read = [{"lens": "astra", "run": self.RUN, "content_id": "sha256:5d0c", "applied": lens_applied(
            self.RUN, self.annotation("f_5", "p89/a.md", 5))}]
        runs = listed_runs(lens_run(self.RUN, role="astra"))
        none = {"f_5": {"reported_later": None, "lines_changed": None}}
        for heads in ({}, {self.RUN: None}, {self.RUN: self.FIRST}):     # a Run no compare reads needs no head
            self.assertEqual(closed.later(Silent(self), self.REPO, runs, read, heads), none, msg=heads)
        self.assertIsNone(closed.later(Silent(self), self.REPO, runs, None, {}))     # a list never read is settled
        with self.assertRaises(github.Unanswered):
            closed.later(Silent(self), self.REPO, runs, read, [self.FIRST])
        for heads in ({self.RUN: self.FIRST}, {self.RUN: self.FIRST[:7], self.LATER: self.SECOND},
                      {self.RUN: self.FIRST.upper(), self.LATER: self.SECOND}):
            with self.assertRaises(github.Unanswered, msg=heads):
                self.later(heads=heads)


class ClosedItem(unittest.TestCase):
    """One pull request's reads for the outcome job, its Runs listed in the same call (issue 1676, decision 1994)."""
    CREATED, NOW = "2026-12-01T00:00:00Z", "2026-12-08T00:00:00Z"     # so the list's floor is now less 45 days
    HEAD = "5cc31a1b0a527e530f8d569a04db0fa4576d96c8"
    RUN, SECOND = "r_0000001A", "r_0000004A"

    def exchanges(self, merged=None, window=None, created=CREATED, age=None, lens=None, asked=True):
        """The item's reads; `lens` lists a Run of that Lens, started before the owner's and read first if `asked`."""
        repo = canary()
        mine = nth_run(1, second=age, status="completed", conclusion="success",
                       name="sf %s#36 review-change pr-review sha256:5d0c %s" % (repo, self.RUN))
        theirs = [] if lens is None else [nth_run(4, second=2, status="completed", conclusion="success",
                                                  name="sf %s#36 review-change %s sha256:5d0c %s" % (repo, lens, self.SECOND))]
        other = nth_run(2, second=120 * 24 * 60 * 60, status="completed", conclusion="success",
                        name="sf %s#37 review-change pr-review sha256:5d0c r_0000002A" % repo)
        failed = nth_run(3, status="completed", conclusion="failure",     # its outcome is never asked for
                         name="sf %s#37 review-change pr-review sha256:5d0c r_0000003A" % repo)
        floor = records.floor([created], self.NOW)
        threads = places_answer(trial_threads("P-88", 6), number=36)
        threads["request"]["body"]["variables"].update(owner=repo.partition("/")[0], name=repo.partition("/")[2])
        found = slice_of([mine] + theirs + [failed, other], 3 + len(theirs)) + [older_than(floor, 1, row=other)]
        for row in theirs if asked else ():
            found += applied_stored(repo, row["id"], lens_applied(self.SECOND))
        found += applied_stored(repo, mine["id"], lens_applied(self.RUN)) + [threads]
        if window is not None:
            listed = passes_listed(window)
            listed["request"]["call"] = "GET /repos/%s/actions/workflows/%s/runs?branch=main&created=%s..%s&per_page=100" % (
                repo, POLLER, closed._shifted(merged, -closed.SPAN), closed._shifted(merged, closed.SPAN))
            found.append(listed)
        return found

    def item(self, found, merged=None, created=CREATED, heads=None, lenses=("pr-review",)):
        return closed.item(github.Replay(found), canary(), "main", [WORKFLOW], DISPATCHER, POLLER, 36, created, merged,
                           self.NOW, lenses, "pr-review", {self.RUN: self.HEAD} if heads is None else heads,
                           sleep=lambda s: None)

    def test_an_items_runs_are_listed_to_the_floor_whole_in_the_same_call_as_its_reads(self):
        got = self.item(self.exchanges())
        self.assertEqual([(r["run"], r["applied"]) for r in got["runs"]], [(self.RUN, lens_applied(self.RUN))])
        self.assertEqual((got["rulings"], got["later"], sorted(got["places"]), got["overridden"]),
                         ([(self.RUN, lens_applied(self.RUN)["rulings"])], {}, [Closed.A, Closed.B], None))

    def test_each_lens_asked_has_its_runs_read_but_only_the_owners_rulings_are_given(self):
        got = self.item(self.exchanges(lens="pr-security"), lenses=("pr-security", "pr-review"))
        self.assertEqual([(r["lens"], r["run"], r["applied"]) for r in got["runs"]],
                         [("pr-security", self.SECOND, lens_applied(self.SECOND)),
                          ("pr-review", self.RUN, lens_applied(self.RUN))])
        self.assertEqual(got["rulings"], [(self.RUN, lens_applied(self.RUN)["rulings"])])
        got = self.item(self.exchanges(lens="pr-security", asked=False))     # a Lens not asked: its Run is not read
        self.assertEqual([r["run"] for r in got["runs"]], [self.RUN])

    def test_a_merged_items_settled_override_is_given(self):
        merged, repo = "2026-12-07T12:00:00Z", canary()
        rows = [a_pass(30, created_at="2026-12-07T12:03:00Z"), a_pass(20, created_at="2026-12-07T11:57:00Z")]
        for row in rows:
            row.update(repository=dict(row["repository"], full_name=repo),
                       head_repository=dict(row["head_repository"], full_name=repo))
        named = {"alert": "merged_by_override", "by": None, "write": "merge", "key": None,
                 "item": "https://github.com/%s/pull/36" % repo}
        before = a_record("2026-12-07T11:57:10Z")     # it read the item open
        before["pull_requests"] = [dict(p, facts=dict(p["facts"], item={"repo": repo, "type": "pull_request",
                                                                          "number": 36})) for p in before["pull_requests"]]
        for entries, overridden in (([named], True), ([], False)):
            after = dict(a_record("2026-12-07T12:03:10Z"), pull_requests=[], reconciliation=entries, alerts=[])
            found = self.exchanges(merged, window=rows)
            for ident, record in ((20, before), (30, after)):
                found += [dict(e, request=dict(e["request"], call=e["request"]["call"].replace(HOME, repo)))
                          for e in pass_stored(ident, pass_zip(record))]
            self.assertIs(self.item(found, merged)["overridden"], overridden)

    def test_an_old_items_runs_are_listed_back_to_its_creation(self):
        created = "2026-10-01T00:00:00Z"     # its floor 35 days before it, past the job's 45
        got = self.item(self.exchanges(created=created, age=60 * 24 * 60 * 60), created=created)
        self.assertEqual([r["run"] for r in got["runs"]], [self.RUN])

    def test_a_merged_items_override_is_read_at_the_jobs_time(self):
        merged = "2026-12-07T12:00:00Z"
        self.assertIsNone(self.item(self.exchanges(merged, window=[]), merged)["overridden"])
        merged = "2026-12-07T23:30:00Z"     # its window of passes closes after the job's time
        with self.assertRaises(github.Unanswered):
            self.item(self.exchanges(merged, window=[]), merged)

    def test_an_item_whose_runs_were_not_listed_whole_skips_the_date(self):
        found = self.exchanges()
        moved = older_than(records.floor([self.CREATED], self.NOW), 2, row=found[0]["response"]["body"][
            "workflow_runs"][2])     # a Run dispatched during the read: the counts no longer add up
        with self.assertRaises(github.Unanswered):
            self.item([found[0], moved, found[-1]])     # its Run's applied/1 unread, no settled none is written
        with self.assertRaises(github.Unanswered):
            self.item([found[0], found[-1]])     # the count past the floor not answered

    def test_an_item_whose_runs_cannot_be_floored_or_given_heads_skips_the_date(self):
        for created, now in (("2026-12-01", self.NOW), (None, self.NOW), (self.CREATED, "2026-12-08")):
            with self.assertRaises(github.Unanswered, msg=(created, now)):
                closed.item(Silent(self), canary(), "main", [WORKFLOW], DISPATCHER, POLLER, 36, created, None,
                            now, ("pr-review",), "pr-review", {})
        with self.assertRaises(github.Unanswered):
            self.item(self.exchanges(), heads=[self.HEAD])


class ClosedList(unittest.TestCase):
    """The pull requests that merged or closed, newest updated first, back to a time (issue 2001, trials/P-102.json and
    its second page, trials/P-102.page-2.json, read in pages of 50)."""
    SINCE = "2026-10-01T00:00:00Z"     # before the canary's oldest closed pull request, so every page is read

    def pages(self):
        """The walk's two pages, as the trial read them, and a re-read of the walk's head that finds it unmoved."""
        first, second = exchanges("P-102")[19], exchanges("P-102.page-2")[0]
        head = first["response"]["body"]["data"]["repository"]["pullRequests"]["nodes"][:2]
        return [copy.deepcopy(first), copy.deepcopy(second), self.reread(head)]

    @staticmethod
    def reread(nodes):
        """The trial's re-read of the list's top, asked for as many nodes as `nodes`, which it answers."""
        again = copy.deepcopy(exchanges("P-102")[21])
        again["request"]["body"]["variables"]["first"] = len(nodes)
        again["response"]["body"]["data"]["repository"]["pullRequests"]["nodes"] = copy.deepcopy(nodes)
        return again

    def moved(self):
        """trials/P-102.json's re-read, #151 moved to the top by a comment, with #150 below it."""
        return self.reread(self.nodes([exchanges("P-102")[21]], 0) + self.nodes([exchanges("P-102")[19]], 0)[:1])

    @staticmethod
    def nodes(found, at):
        return found[at]["response"]["body"]["data"]["repository"]["pullRequests"]["nodes"]

    def listed(self, found, since=SINCE):
        with mock.patch.object(closed, "LISTED", 50):
            return closed.listed(github.Replay(found), canary(), since)

    def test_the_closed_list_is_read_page_by_page_back_to_its_time_as_the_trial_recorded(self):
        found = self.pages()
        got = self.listed(found)
        self.assertEqual(got, self.nodes(found, 0) + self.nodes(found, 1))
        self.assertEqual((len(got), got[0]["number"], got[0]["mergeCommit"]["oid"][:8]), (95, 150, "315b945f"))
        # Unpatched, a page is asked for 100: here the trial's second page, as if the list were its 45 alone.
        alone = copy.deepcopy(found[1])
        alone["request"]["body"]["variables"].update(first=100, after=None)
        alone["response"]["body"]["data"]["repository"]["pullRequests"]["totalCount"] = 45
        again = self.reread(self.nodes([alone], 0)[:2])
        again["response"]["body"]["data"]["repository"]["pullRequests"]["totalCount"] = 45
        self.assertEqual(len(closed.listed(github.Replay([alone, again]), canary(), self.SINCE)), 45)
        # Back to the first second of 12-14: the walk stops on page 1 at the first node updated before it.
        got = self.listed([found[0], found[2]], "2026-12-14T00:00:00Z")
        self.assertEqual([n["number"] for n in got], [150, 151, 149, 147, 148, 145, 144])
        self.assertEqual(self.listed([found[0], found[2]], "2026-12-15T19:00:55Z")[-1]["number"], 150)
        # The query asks each field the trial read.
        self.assertEqual(closed.CLOSED, exchanges("P-102")[19]["request"]["body"]["query"])

    def test_a_closed_list_updated_while_it_was_walked_skips_the_date(self):
        # trials/P-102.json: a comment on #151 after the walk moved it to the top of the re-read, its count the same.
        found = self.pages()
        with self.assertRaises(github.Unanswered):
            self.listed(found[:2] + [self.moved()])
        listed = found[2]["response"]["body"]["data"]["repository"]["pullRequests"]
        listed["totalCount"] = 96     # one more closed during the walk, its top the same
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        found = self.pages()
        self.nodes(found, 2)[0]["number"] = 150.0     # its top no pull request's number, though equal to one
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        found = self.pages()
        self.nodes(found, 2)[0]["updatedAt"] = "2026-12-15T19:00:56Z"     # #150 again, updated since
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        with self.assertRaises(github.Unanswered):     # not re-read at all
            self.listed(found[:2])
        with self.assertRaises(github.Unanswered):     # stopped on page 1 at its time, then moved
            self.listed([found[0], self.moved()], "2026-12-14T00:00:00Z")

    def test_a_closed_list_whose_head_tied_with_its_top_moved_skips_the_date(self):
        found = self.pages()
        self.nodes(found, 0)[1]["updatedAt"] = "2026-12-15T19:00:55Z"     # #151 tied with #150, so #149 is re-read too
        tied = self.nodes(found, 0)[:3]
        self.assertEqual(len(self.listed(found[:2] + [self.reread(tied)])), 95)
        passed = copy.deepcopy(self.nodes(found, 0)[3])
        passed["updatedAt"] = "2026-12-15T19:00:55Z"     # #147 updated in the top's second, below it
        with self.assertRaises(github.Unanswered):
            self.listed(found[:2] + [self.reread(tied[:2] + [passed])])
        for node in self.nodes(found, 0):     # a whole page tied with its top: its head is past a page
            node.update(updatedAt="2026-12-15T19:00:55Z")
        with self.assertRaises(github.Unanswered):
            self.listed(found[:2] + [self.reread(self.nodes(found, 0) + self.nodes(found, 1)[:1])])

    def test_a_closed_list_page_not_of_this_repo_or_with_errors_skips_the_date(self):
        for break_it in (lambda body: body["data"]["repository"].update(nameWithOwner="o/r"),
                         lambda body: body.update(errors=[{"type": "RATE_LIMITED"}]),
                         lambda body: body["data"]["repository"]["pullRequests"]["pageInfo"].pop("hasNextPage")):
            found = self.pages()
            break_it(found[1]["response"]["body"])
            with self.assertRaises(github.Unanswered):
                self.listed(found)
        found = self.pages()
        found[1]["response"]["status"] = 502
        with self.assertRaises(github.Answered) as caught:
            self.listed(found)
        self.assertEqual(caught.exception.status, 502)

    def test_a_closed_list_counted_apart_or_naming_one_twice_skips_the_date(self):
        found = self.pages()
        found[1]["response"]["body"]["data"]["repository"]["pullRequests"]["totalCount"] = 96
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        found = self.pages()
        self.nodes(found, 0)[2]["number"] = 150     # on the page the walk stops on, so before any count is held
        with self.assertRaises(github.Unanswered):
            self.listed([found[0], found[2]], "2026-12-14T00:00:00Z")
        found = self.pages()     # more on the page the walk stops on than the list counts, and its re-read agreeing
        for at in (0, 2):
            found[at]["response"]["body"]["data"]["repository"]["pullRequests"]["totalCount"] = 49
        with self.assertRaises(github.Unanswered):
            self.listed([found[0], found[2]], "2026-12-14T00:00:00Z")

    def test_a_closed_list_read_to_its_end_short_of_its_count_skips_the_date(self):
        found = self.pages()
        self.nodes(found, 1).pop()
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        found = self.pages()     # a page holding more than were asked for
        self.nodes(found, 0).append(copy.deepcopy(self.nodes(found, 1)[0]))
        self.nodes(found, 1).pop(0)
        with self.assertRaises(github.Unanswered):
            self.listed(found)

    def test_a_closed_list_out_of_order_or_updated_before_its_close_skips_the_date(self):
        found = self.pages()     # out of order after the node the walk stops at, on the same page
        self.nodes(found, 0)[8]["updatedAt"] = "2026-12-14T00:00:01Z"
        with self.assertRaises(github.Unanswered):
            self.listed([found[0], found[2]], "2026-12-14T00:00:00Z")
        found = self.pages()
        self.nodes(found, 0)[1].pop("mergedAt")     # #151's merge time not given, rather than given as none
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        found = self.pages()
        for at in (0, 2):
            self.nodes(found, at)[0]["updatedAt"] = "not-a-time"
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        found = self.pages()
        self.nodes(found, 1)[0]["updatedAt"] = "2026-12-01T00:00:00Z"     # later than page 1's last
        with self.assertRaises(github.Unanswered):
            self.listed(found)
        for field in ("closedAt", "mergedAt"):
            found = self.pages()
            self.nodes(found, 0)[0][field] = "2026-12-15T19:00:56Z"     # after #150's update
            with self.assertRaises(github.Unanswered, msg=field):
                self.listed(found)
        for state, merged in (("CLOSED", "2026-12-15T19:00:51Z"), ("MERGED", None), ("OPEN", None)):
            found = self.pages()
            self.nodes(found, 0)[0].update(state=state, mergedAt=merged)
            with self.assertRaises(github.Unanswered, msg=state):
                self.listed(found)

    def test_a_closed_list_past_its_pages_or_naming_no_next_page_skips_the_date(self):
        found = self.pages()
        with mock.patch.object(closed, "LISTED_PAGES", 1), self.assertRaises(github.Unanswered):
            self.listed([found[0], found[2]])     # one page read, a next one named
        with self.assertRaises(github.Unanswered):
            self.listed(found, "2026-10-01")     # the time read back to is no time
        found = self.pages()
        found[0]["response"]["body"]["data"]["repository"]["pullRequests"]["pageInfo"]["endCursor"] = ""
        found[1]["request"]["body"]["variables"]["after"] = ""     # so only the port's own check refuses it
        with self.assertRaises(github.Unanswered):
            self.listed(found)


class EndedOn(unittest.TestCase):
    """The pull requests merged or closed on a date, each with its final content (issue 2001, trials/P-102.json: #150
    merged by a merge commit, #151 closed unmerged and #149 squashed, all on 2026-12-15)."""
    DATE = "2026-12-15"
    FINALS = {150: 23, 151: 24, 149: 22}     # each one's compare after it ended, in trials/P-102.json

    @staticmethod
    def walk(change=None):
        """Page 1 of the trial's walk, which ends on 12-14, and a re-read of its head, after `change(nodes by number)`."""
        page = copy.deepcopy(exchanges("P-102")[19])
        nodes = page["response"]["body"]["data"]["repository"]["pullRequests"]["nodes"]
        if change:
            change({n["number"]: n for n in nodes})
        head = []
        for node in nodes:
            if not head or head[-1]["updatedAt"] == head[0]["updatedAt"]:
                head.append(node)
        return [page, ClosedList.reread(head)]

    def read(self, found, numbers=(150, 151, 149), date=DATE):
        finals = [copy.deepcopy(exchanges("P-102")[self.FINALS[n]]) for n in numbers]
        with mock.patch.object(closed, "LISTED", 50):
            return closed.ended_on(github.Replay(found + finals), canary(), date)

    def test_the_pull_requests_ended_on_a_date_are_read_with_their_final_content_as_the_trial_recorded(self):
        got = self.read(self.walk())
        base = "trial/p-102-base"
        self.assertEqual([{k: v for k, v in item.items() if k != "final"} for item in got], [
            {"number": 150, "created": "2026-12-15T19:00:35Z", "ended": "merged", "merged_at": "2026-12-15T19:00:51Z",
             "head": "03148e5762b383564f847e871b71433ced3245a0", "base": base},
            {"number": 151, "created": "2026-12-15T19:00:37Z", "ended": "closed", "merged_at": None,
             "head": "ea737660af9fef96e986e58d401a0875fd2b8f52", "base": base},
            {"number": 149, "created": "2026-12-15T19:00:33Z", "ended": "merged", "merged_at": "2026-12-15T19:00:48Z",
             "head": "707ba4015912084a4391025c3adf67a32a828872", "base": base}])
        # Each merged one's final is the content its diff against the base's head gave while it was open.
        for item, at in ((got[0], 15), (got[2], 14)):
            shaped = {"head": {"sha": item["head"]}, "base": {"repo": {"full_name": canary()}}, "changed_files": 1,
                      "additions": 1, "deletions": 0}
            self.assertEqual(item["final"], pull.diff(github.Replay([exchanges("P-102")[at]]), shaped,
                                                      "88cba1082463f015c5d911541d18350790316735")["content_id"])
        self.assertEqual([item["final"][:15] for item in got], ["sha256:0c321d72", "sha256:47d0957d", "sha256:16177d0f"])

    def test_a_pull_request_is_dated_by_its_merge_or_unmerged_by_its_close_in_its_utc_day(self):
        def moved(number, **times):
            return lambda nodes: nodes[number].update(times)
        late = "2026-12-16T00:00:00Z"     # the next day's first second
        self.assertEqual([n["number"] for n in self.read(self.walk(moved(150, updatedAt=late, closedAt=late, mergedAt=late)),
                                                         (151, 149))], [151, 149])
        early = "2026-12-15T00:00:00Z"     # the day's first second
        self.assertEqual([n["number"] for n in self.read(self.walk(moved(149, closedAt=early, mergedAt=early)))],
                         [150, 151, 149])
        self.assertEqual([n["number"] for n in self.read(self.walk(moved(150, closedAt="2026-12-14T23:59:59Z")))],
                         [150, 151, 149])     # merged on the day, whatever its close says
        self.assertEqual([n["number"] for n in self.read(self.walk(moved(151, closedAt="2026-12-14T23:59:59Z")),
                                                         (150, 149))], [150, 149])
        self.assertEqual(self.read(self.walk(), (), "2026-12-16"), [])     # read back to 12-16: the walk's top alone
        for date in ("2026-02-30", "2026-12-15T00:00:00Z", 20261215, "9999-12-31"):
            with self.assertRaises(github.Unanswered, msg=date):
                self.read(self.walk(), (), date)

    def test_a_closed_pull_request_is_read_against_its_base_and_a_merged_one_against_its_first_parent(self):
        parent = "e6d83dc2116b430b160d510fa12348cd357e82f3"     # #150's first parent, not its baseRefOid
        found = self.walk(lambda nodes: nodes[151].update(baseRefOid=parent))
        asked = copy.deepcopy(exchanges("P-102")[24])
        asked["request"]["call"] = asked["request"]["call"].replace("88cba1082463f015c5d911541d18350790316735", parent)
        with mock.patch.object(closed, "LISTED", 50):
            got = closed.ended_on(github.Replay(found + [copy.deepcopy(exchanges("P-102")[23]), asked,
                                                         copy.deepcopy(exchanges("P-102")[22])]), canary(), self.DATE)
        self.assertEqual([n["final"][:15] for n in got], ["sha256:0c321d72", "sha256:47d0957d", "sha256:16177d0f"])

    def test_a_merge_with_no_first_parent_or_that_is_its_own_head_has_no_final(self):
        def change(commit):
            return lambda nodes: commit(nodes[150])
        for commit in (lambda node: node.update(mergeCommit=None),
                       lambda node: node["mergeCommit"]["parents"].update(nodes=[]),
                       lambda node: node["mergeCommit"].update(oid=node["headRefOid"])):
            got = self.read(self.walk(change(commit)), (151, 149))
            self.assertEqual([(n["number"], n["final"] is None) for n in got], [(150, True), (151, False), (149, False)])

    def test_a_diff_too_large_to_serve_is_its_heads_content(self):
        found = self.walk() + [copy.deepcopy(exchanges("P-102")[23])]
        found[2]["response"].update(status=406, body={"errors": [{"code": "too_large"}]})
        with mock.patch.object(closed, "LISTED", 50):
            got = closed.ended_on(github.Replay(found + [copy.deepcopy(exchanges("P-102")[n]) for n in (24, 22)]),
                                  canary(), self.DATE)
        self.assertEqual(got[0]["final"], "sha256:" + hashlib.sha256(got[0]["head"].encode()).hexdigest())

    def test_a_final_that_may_yet_be_read_skips_the_date(self):
        sha = "a" * 40
        for change in (lambda node: node.pop("mergeCommit"),
                       lambda node: node.update(mergeCommit="315b945f"),
                       lambda node: node["mergeCommit"].update(parents=[]),
                       lambda node: node["mergeCommit"]["parents"]["nodes"].append({"oid": sha}),
                       lambda node: node["mergeCommit"]["parents"].update(nodes=["e6d83dc2"]),
                       lambda node: node["mergeCommit"].pop("oid"),
                       lambda node: node.update(mergeCommit=None, headRefOid=None),     # though it has no final
                       lambda node: node.update(createdAt="2026-12-15"),
                       lambda node: node.update(baseRefName=""),
                       lambda node: node.update(additions=2)):
            with self.assertRaises(github.Unanswered):
                self.read(self.walk(lambda nodes: change(nodes[150])))
        with self.assertRaises(github.Unanswered):     # closed against a base no commit
            self.read(self.walk(lambda nodes: nodes[151].update(baseRefOid=None)))
        diff = exchanges("P-102")[23]["response"]

        class Compares:     # the walk as the trial read it, and any compare answered as #150's was
            def __init__(self, found):
                self.walk = github.Replay(found)

            def send(self, req):
                return copy.deepcopy(diff) if "/compare/" in req["path"] else self.walk.send(req)
        for change in (lambda node: node.update(headRefOid=node["headRefOid"] + "\n"),
                       lambda node: node["mergeCommit"]["parents"]["nodes"][0].update(oid=sha + "\n")):
            with mock.patch.object(closed, "LISTED", 50), self.assertRaises(github.Unanswered):
                closed.ended_on(Compares(self.walk(lambda nodes: change(nodes[150]))), canary(), self.DATE)
        with mock.patch.object(closed, "LISTED", 50):
            self.assertEqual(len(closed.ended_on(Compares(self.walk()), canary(), self.DATE)), 3)
        for status, body in ((404, None), (502, None), (406, {"errors": [{"code": "not_available"}]})):
            found = self.walk() + [copy.deepcopy(exchanges("P-102")[23])]
            found[2]["response"].update(status=status, body=body)
            with mock.patch.object(closed, "LISTED", 50), self.assertRaises(github.Unanswered, msg=status):
                closed.ended_on(github.Replay(found), canary(), self.DATE)


if __name__ == "__main__":
    unittest.main()
