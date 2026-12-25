"""GitHub's one transport: every read and write the Factory makes on GitHub goes through `send`, and nothing else in this
repo reaches the network but `adapters/azure.py`, an advisory reader's (tools/check_repo.py). A request is `request(method, path, accept, body)`; an answer is
`{status, headers, body}`, a trial fixture's exchange as `trials/` records one, so the same port code runs on a live
answer and on a recorded one.

`Live` sends HTTPS to api.github.com alone: it follows no redirect, uses no proxy, takes its token from its caller and
never from the environment, sets a timeout on every request, bounds every answer, and keeps no body anywhere but in the
answer it returns. Two redirects are followed, each from one endpoint alone, once, over HTTPS, with no token sent on:
an artifact's download, `download(path)`, to GitHub's artifact storage alone (decision 0045, the Maintainer's ruling on
#192, and its accounts, decision 0151), its body bounded far tighter, 64 KiB, or 1 MiB for a pass record, the one
artifact its reader asks the wider bound for (decision 0045's row of #196); and a commit's tarball, `tarball(path)`, to codeload.github.com alone, at the
archive of that repo and that commit (decision 0138, the Maintainer's "Tarball, allow codeload", 2026-11-04; P-60),
bounded at 32 MiB. A redirect from either is refused: there is no second hop. The address it is sent to can carry a
signature, and is never put in an error or kept. `Live.anonymous()` sends no token, and a commit's tarball alone. A body
that is not JSON is text decoded without loss, so its bytes are what any hash is taken over. `Replay`
answers from a fixture's exchanges in the order they were recorded, each once, matched by method, path, Accept and the
whole body, a GraphQL query's variables among it, and refuses anything else: it never answers with an empty default
(L-51). It refuses a redirect as `Live` does, and follows an artifact's download or a tarball as `Live` does, to the
exchange recorded next: the storage's, or codeload's, which a trial records as its command line (P-60). A body a trial
kept as `{"base64": ...}`, since a fixture is JSON and an archive is not text, is answered as `Live` answers those bytes.
A redirect GitHub answers to a request that follows none raises `RedirectRefused`, alike from both: its status alone,
never the address (issue 1095). A redirect off the storage or codeload, a second hop, is refused as plain `Unanswered`.
"""
from __future__ import annotations

import base64
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

HOST = "api.github.com"
JSON = "application/vnd.github+json"
DIFF = "application/vnd.github.diff"
RAW = "application/vnd.github.raw"      # a file's bytes whole in one answer, past 1 MiB too (P-62), never parsed
VERSION = "2022-11-28"
TIMEOUT = 20      # seconds, for each request
LARGEST = 64 * 1024 * 1024      # bytes an answer may hold; one larger is refused, never cut short silently
CHUNK = 1024 * 1024             # bytes read at a time, so the bound costs no more memory than the answer
# The one redirect followed: an artifact's download, to the storage GitHub keeps Actions' artifacts in, its v4 store.
ARTIFACT = re.compile(r"/repos/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}/actions/artifacts/[1-9][0-9]{0,18}/zip")
# Its accounts are productionresultssa and a number of one to three digits, written without a leading zero: GitHub
# serves from sa32, past the twenty it once named, and now names only *.blob.core.windows.net (decision 0151).
STORAGE = re.compile(r"productionresultssa(?:[0-9]|[1-9][0-9]{1,2})\.blob\.core\.windows\.net")
# The path an artifact's storage serves it under (the Maintainer's answer of 2026-10-21 on #192).
STORED_UNDER = "/actions-results/"
STORED = 64 * 1024              # bytes an artifact's download may hold: an outcome is a few bytes, zipped
PASSED = 1024 * 1024            # bytes a pass record's download may hold, zipped: its facts for every open item
BOUNDS = (STORED, PASSED)       # the only bounds a download is asked under
# The other redirect followed: a commit's tarball, by its whole sha, to codeload alone (decision 0138, P-60).
# An owner or a repo is never `.` or `..`, which a URL would read as a step up the API's own paths.
TARBALL = re.compile(r"/repos/((?!\.{1,2}/)[A-Za-z0-9_.-]{1,100})/((?!\.{1,2}/)[A-Za-z0-9_.-]{1,100})/tarball/([0-9a-f]{40})")
# A commit's tree, every level of it, by its whole sha, of a repo named as the tarball's is (issue 543).
TREE = re.compile(r"/repos/((?!\.{1,2}/)[A-Za-z0-9_.-]{1,100})/((?!\.{1,2}/)[A-Za-z0-9_.-]{1,100})/git/trees/([0-9a-f]{40})\?recursive=1")
CODELOAD = "codeload.github.com"
TARRED = 32 * 1024 * 1024       # bytes a tarball may hold, gzipped: this repo's head is under 5 MiB
REDIRECTS = {301, 302, 303, 307, 308}


class Unanswered(Exception):
    """A request the transport will not answer: one off GitHub's API, or one a fixture does not hold."""


class Redirected(Unanswered):
    """A redirect GitHub answered, raised by the opener and caught at once by `Live._open`, which keeps only the
    address and the status: no error the transport raises holds the address, or is chained to one that does."""

    def __init__(self, code: int, location):
        super().__init__("GitHub answered %d, a redirect; the transport follows none" % code)
        self.code = code
        self.location = location


class RedirectRefused(Unanswered):
    """A redirect GitHub answered to a request that follows none, raised alike by `Live` and `Replay`: its status
    alone. It never holds the address: a transfer's 301 names none. A 301 alone does not tell a transfer from a repo
    renamed; the seen port asks for more (issue 1670)."""

    def __init__(self, status: int):
        super().__init__("GitHub answered %d, a redirect; the transport follows none" % status)
        self.status = status


class Answered(Unanswered):
    """A status the caller does not read, kept so that one that lasts is told from one that passes (decision 1994)."""

    def __init__(self, status: int, what: str, listing: bool = False):
        super().__init__("%s answered %d" % (what, status))
        self.status, self.listing = status, listing


LIMITED = "RATE_LIMITED"     # GraphQL's code of a rate limit, in the errors of a 200


def limited(answer: dict, what: str) -> None:
    """`Answered` for a GraphQL 200 whose errors hold a rate limit's code, so the job stops as at a 429: a stand-in
    status, not GitHub's (decision 2495). The code is compared whole; no error's text is read."""
    body = answer.get("body")
    errors = body.get("errors") if isinstance(body, dict) else None
    if isinstance(errors, list) and any(isinstance(e, dict) and e.get("type") == LIMITED for e in errors):
        raise Answered(429, what)


# The only headers a caller may add: a read of the run records keeps no cache (decision 0036, ruling 4).
EXTRA = {"Cache-Control", "If-None-Match"}


def request(method: str, path: str, accept: str = JSON, body=None, headers=None, follow: bool = False,
            bound=None) -> dict:
    """A request by its method and its path from the API's root, with its query, its Accept, a JSON body or none, and
    at most the headers `EXTRA` names, each one line. `follow` is an artifact's download or a commit's tarball alone, and
    `bound` the bytes it may hold: one of `BOUNDS`, `STORED` unless asked, for a download, and `TARRED` for a tarball.
    See `download` and `tarball`."""
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise Unanswered("a request needs an HTTP method, not %r" % (method,))
    try:
        parts = urllib.parse.urlsplit(path)
    except ValueError:      # a bracket where a host would be
        raise Unanswered("a path cannot be read as one: %r" % (path,)) from None
    if parts.scheme or parts.netloc or not path.startswith("/") or path.startswith("//") or "\\" in path:
        raise Unanswered("a path is from the API's root, on %s alone: %r" % (HOST, path))
    extra = dict(headers or {})
    for name, value in extra.items():
        if name not in EXTRA or not isinstance(value, str) or any(c in value for c in "\r\n\0"):
            raise Unanswered("a request may add %s alone, each one line" % ", ".join(sorted(EXTRA)))
    built = {"method": method, "path": path, "accept": accept, "body": body, "headers": extra}
    if follow is not False:
        tarred = TARBALL.fullmatch(path) is not None
        if follow is not True or method != "GET" or body is not None or extra or not (tarred or ARTIFACT.fullmatch(path)):
            raise Unanswered("only an artifact's download or a commit's tarball follows its redirect, a GET of %s or %s "
                             "alone" % (ARTIFACT.pattern, TARBALL.pattern))
        if tarred:
            bound = TARRED if bound is None else bound
            if type(bound) is not int or bound != TARRED:
                raise Unanswered("a tarball is bounded at %d bytes alone" % TARRED)
        else:
            bound = STORED if bound is None else bound
            if type(bound) is not int or bound not in BOUNDS:
                raise Unanswered("an artifact's download is bounded at %s bytes alone" % " or ".join(map(str, BOUNDS)))
        built["follow"], built["bound"] = True, bound
    elif bound is not None:
        raise Unanswered("only an artifact's download or a tarball is asked under a bound of its own")
    return built


def download(path: str, bound: int = STORED) -> dict:
    """The request for an artifact's zip, whose one redirect the transport follows to `storage`, its answers bounded at
    `bound` bytes: `STORED`, or `PASSED` for a pass record's alone."""
    return request("GET", path, follow=True, bound=bound)


def tarball(path: str) -> dict:
    """The request for a commit's tarball, `/repos/{owner}/{repo}/tarball/{sha}` with the whole sha, whose one redirect
    the transport follows to `codeload`, its answer bounded at `TARRED` bytes (decision 0138)."""
    return request("GET", path, follow=True)


def codeload(url, path: str) -> str:
    """The address a tarball's request redirects to, if it is codeload over HTTPS on its own port, at the archive of the
    repo and the commit `path` asked for, as P-60 recorded it; refused otherwise. The address is never named in the
    refusal: for a private repo it can carry a token in its query."""
    asked, parts = TARBALL.fullmatch(path), None
    if asked and isinstance(url, str) and url.isascii():
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError:
            pass    # refused below, outside the handler, so no error names it
    if parts is None or parts.scheme != "https" or parts.netloc != CODELOAD or parts.fragment \
            or any(c in url for c in " \t\r\n\0\\"):
        raise Unanswered("a tarball redirects off %s, or not over HTTPS" % CODELOAD)
    if parts.path != "/%s/%s/legacy.tar.gz/%s" % asked.groups():
        raise Unanswered("a tarball redirects to another repo's archive, or another commit's")
    return url


def onward(path: str, url) -> str:
    """Where a followed request's one redirect may go: codeload for a tarball, the artifact storage for a download."""
    return codeload(url, path) if TARBALL.fullmatch(path) else storage(url)


def storage(url) -> str:
    """The address an artifact's download redirects to, if it is GitHub's artifact storage over HTTPS on its own port,
    under `/actions-results/`, with no segment that climbs out of it, plain or percent-encoded; refused otherwise. The
    address is never named in the refusal: it carries a signature."""
    parts = None
    if isinstance(url, str) and url.isascii():
        try:
            parts = urllib.parse.urlsplit(url)
        except ValueError:
            pass    # a host GitHub would not give; refused below, outside the handler, so no error names it
    # The whole netloc is the host, so a port, a user or a host's case GitHub would not give is refused with it.
    if parts is None or parts.scheme != "https" or not STORAGE.fullmatch(parts.netloc) or any(c in url for c in " \t\r\n\0\\"):
        raise Unanswered("an artifact's download redirects off GitHub's artifact storage, or not over HTTPS")
    # Nor one with a fragment: the path read here ends at the first "#", and all but what follows the last is sent.
    if "#" in url:
        raise Unanswered("an artifact's download redirects to an address with a fragment")
    segments = parts.path.split("/")
    if not parts.path.startswith(STORED_UNDER) or "%" in parts.path or any(segment in (".", "..") for segment in segments):
        raise Unanswered("an artifact's download redirects outside %s" % STORED_UNDER)
    return url


def _answer(status: int, headers, raw: bytes, accept=None) -> dict:
    # A header GitHub sends on two lines, a notice's Link beside the one that pages a list, is read as both, joined
    # in the order sent as RFC 9110 joins a list's lines: never the last alone, which would drop a list's next page
    # (issue 1218). A header that is no list and comes twice is then read as neither line: a type sent twice is no
    # JSON's, so its body is text, which a port refuses where it asks for JSON (Astra).
    kept = {}
    for name, value in headers.items():
        kept[name.lower()] = kept[name.lower()] + ", " + value if name.lower() in kept else value
    # Counted by its lines, so that a comma in one type's quoted parameter is no second type, and one line that names
    # two types before its parameters is neither (Kimi, cubic).
    kinds = [value.split(";")[0].strip() for name, value in headers.items() if name.lower() == "content-type"]
    # A file asked for raw is pinned by its bytes, so it is text whatever type answers it (issue 2510).
    if accept != RAW and len(kinds) == 1 and "," not in kinds[0] and kinds[0].endswith("json"):
        try:
            text = raw.decode("utf-8")
            return {"status": status, "headers": kept, "body": json.loads(text) if text else None}
        except ValueError:
            pass
    # surrogateescape is lossless: text.encode("utf-8", "surrogateescape") gives back the bytes GitHub sent.
    return {"status": status, "headers": kept, "body": raw.decode("utf-8", errors="surrogateescape")}


def raw(text: str) -> bytes:
    """The bytes a text body was sent as, the same for a live answer and for a fixture's."""
    return text.encode("utf-8", errors="surrogateescape")


def _moved(asked: str, location):
    """The address a redirect names, read against the address asked, as the live transport and the replay both read
    it; None where it cannot be read. urllib's own reading, which quotes and joins it first, is never used."""
    try:
        return urllib.parse.urljoin(asked, location) if isinstance(location, str) else None
    except ValueError:
        return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if fp is not None:
            fp.close()
        raise Redirected(code, newurl)

    def http_error_302(self, req, fp, code, msg, headers):
        if fp is not None:
            fp.close()
        raise Redirected(code, _moved(req.full_url, headers.get("Location")))

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


def sendable(path: str) -> None:
    """Refuses a path the live transport will not send, whoever built it (decision 0209). One with a "#", a space or a
    control character: what follows the last "#" is dropped as the request is made, so a segment after an earlier one
    would be sent unread, and a tab or a newline is stripped before a path is read. And one a segment of which is "."
    or "..", plain, percent-encoded or behind an encoded slash or backslash: GitHub resolves them in a contents path,
    so a part its caller did not hold would name another file than the one asked. The query is split off before the
    path is decoded, and is no path. Held here and not in `request`, so that each port's own refusal of its parts is
    still told from this one by its tests."""
    if "#" in path or any(not c.isprintable() or c == " " for c in path):
        raise Unanswered("a path holds no #, space or control character: %r" % (path,))
    if any(part in (".", "..") for part in re.split(r"[/\\]", urllib.parse.unquote(urllib.parse.urlsplit(path).path))):
        raise Unanswered("a path holds no segment that is . or ..: %r" % (path,))


class Live:
    """HTTPS to api.github.com, with the token its caller gives it, or none at all for a commit's tarball alone."""

    def __init__(self, token: str, timeout: int = TIMEOUT, anonymous: bool = False):
        if anonymous is not True and (not isinstance(token, str) or not token or any(c.isspace() for c in token)):
            raise Unanswered("a token is one word, given by the caller")
        self._token = None if anonymous is True else token
        self._timeout = timeout
        # No proxy from the environment, and no redirect: the request goes to the host named, or nowhere.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect,
                                                  urllib.request.HTTPSHandler)

    @classmethod
    def anonymous(cls, timeout: int = TIMEOUT):
        """A transport that sends no token, and sends a commit's tarball alone: a public repo's head, read with no
        credential (decision 0138)."""
        return cls(None, timeout, anonymous=True)

    def send(self, req: dict) -> dict:
        req = request(req["method"], req["path"], req["accept"], req["body"], req.get("headers"),
                      req.get("follow", False), req.get("bound"))
        if self._token is None and not (req.get("follow") and TARBALL.fullmatch(req["path"])):
            raise Unanswered("a transport with no token sends a commit's tarball alone")
        sendable(req["path"])
        url = "https://%s%s" % (HOST, req["path"])
        if urllib.parse.urlsplit(url).netloc != HOST:
            raise Unanswered("a request goes to %s alone" % HOST)
        data = None if req["body"] is None else json.dumps(req["body"]).encode()
        headers = {"Accept": req["accept"], "X-GitHub-Api-Version": VERSION, "User-Agent": "software-factory"}
        if self._token is not None:
            headers["Authorization"] = "Bearer " + self._token
        headers.update(req["headers"])
        if data is not None:
            headers["Content-Type"] = "application/json"
        sent = urllib.request.Request(url, data=data, headers=headers, method=req["method"])
        answer, moved, code = self._open(sent, req["bound"] if req.get("follow") else LARGEST, req["accept"])
        if answer is not None:
            return answer
        if not req.get("follow"):
            raise RedirectRefused(code)
        # The artifact at the storage address, or the tarball at codeload's: no token, no header of the API's, no
        # second redirect, its bound at most.
        fetched = urllib.request.Request(onward(req["path"], moved), headers={"User-Agent": "software-factory"}, method="GET")
        answer, moved, code = self._open(fetched, req["bound"])
        if answer is None:
            raise Unanswered("the address redirected to answered a redirect; the transport follows no second")
        return answer

    def _open(self, sent, largest: int, accept=None) -> tuple:
        """`(answer, None, None)`, or `(None, the address redirected to, its status)`; a connection that fails, or an
        answer cut short while it is read, a body or an error's, is refused. A 308, which Python before 3.11 hands on
        as an error, is a redirect too, and its address is never kept in an answer. A refusal is raised only once
        every handler has ended, so that it is chained to no error of urllib's, whose `filename` is the address asked."""
        try:
            try:
                with self.opener.open(sent, timeout=self._timeout) as got:
                    return _answer(got.status, got.headers, _bounded(got, largest), accept), None, None
            except urllib.error.HTTPError as err:
                with err:
                    if err.code in REDIRECTS:
                        return None, _moved(sent.full_url, err.headers.get("Location")), err.code
                    return _answer(err.code, err.headers, _bounded(err, largest), accept), None, None
            except Redirected as err:
                return None, err.location, err.code
        except Unanswered as err:
            refused = str(err)
        except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as err:
            refused = "GitHub could not be reached, or its answer was cut short: %s" % type(err).__name__
        raise Unanswered(refused)


def _bounded(stream, largest=None) -> bytes:
    largest = LARGEST if largest is None else largest
    parts, size = [], 0
    while True:
        part = stream.read(min(CHUNK, largest + 1))
        if not part:
            return b"".join(parts)
        size += len(part)
        if size > largest:
            raise Unanswered("an answer over %d bytes; it is refused, not cut short" % largest)
        parts.append(part)


def _body(body) -> str:
    return json.dumps(body, sort_keys=True)


def _recorded(exchange: dict):
    """The method, path, Accept and body a fixture's exchange was asked with, or None for one no transport sends. A
    trial's GET of codeload, which it records as its command line, `curl --max-redirs 0 URL ...` (P-60), is the GET a
    tarball's redirect sends there."""
    asked = exchange.get("request") or {}
    words = str(asked.get("call", "")).split()
    if asked.get("via") == "cli" and words[:3] == ["curl", "--max-redirs", "0"] and len(words) > 3 \
            and words[3].startswith("https://%s/" % CODELOAD):
        return "GET", words[3], None, _body(None)
    if asked.get("via") not in ("rest", "graphql", "storage"):
        return None
    if len(words) < 2:
        return None
    path = words[1].rstrip(",")
    if asked["via"] == "storage":
        return words[0], path, None, _body(None)
    headers = {str(k).lower(): v for k, v in (asked.get("headers") or {}).items()}
    return words[0], path, headers.get("accept", JSON), _body(asked.get("body"))


class Replay:
    """Answers from a fixture's exchanges, each once, in the order they were recorded: a request asked out of that
    order, or one the next exchange does not hold, is refused. A redirect is refused, as `Live` refuses it, but for an
    artifact's download or a tarball: that is answered by the exchange recorded next, the storage's or codeload's, if it
    is of the address redirected to."""

    def __init__(self, exchanges: list):
        self._left = [(_recorded(e), e["response"]) for e in exchanges if _recorded(e) is not None]

    def send(self, req: dict) -> dict:
        req = request(req["method"], req["path"], req["accept"], req["body"], req.get("headers"),
                      req.get("follow", False), req.get("bound"))
        want = (req["method"], req["path"], req["accept"], _body(req["body"]))
        if self._left and self._left[0][0] == want:
            asked, answer = self._left.pop(0)
            if answer["status"] in REDIRECTS:
                given = answer.get("headers") or {}
                location = ({str(k).lower(): v for k, v in given.items()}.get("location")
                            if isinstance(given, dict) else None)
                if not req.get("follow"):
                    raise RedirectRefused(answer["status"])
                stored = ("GET", onward(req["path"], _moved("https://%s%s" % (HOST, req["path"]), location)), None,
                          _body(None))
                if not self._left or self._left[0][0] != stored:
                    raise Unanswered("the fixture holds no answer, next, from the address redirected to")
                asked, answer = self._left.pop(0)
                if answer["status"] in REDIRECTS:
                    raise Unanswered("the address redirected to answered a redirect; the transport follows no second")
            body = answer.get("body")
            # An archive a trial kept as base64, where a followed redirect led: the bytes, as `Live` would hand them.
            if asked[2] is None and isinstance(body, dict) and list(body) == ["base64"]:
                try:
                    body = base64.b64decode(body["base64"], validate=True).decode("utf-8", errors="surrogateescape")
                except (TypeError, ValueError):
                    raise Unanswered("the fixture's archive is not base64") from None
            if req.get("follow") and isinstance(body, str) and len(raw(body)) > req["bound"]:
                raise Unanswered("an answer over %d bytes; it is refused, not cut short" % req["bound"])
            return {"status": answer["status"], "headers": dict(answer.get("headers") or {}), "body": body}
        raise Unanswered("the fixture holds no answer, next, to %s %s (%s)" % want[:3])
