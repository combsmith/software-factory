"""The fixtures of the platform trials, and the fake GitHub's grounding in them (design, sections 4.5 and 6).

A fixture in `trials/` is what one trial sent to GitHub in the canary repo, or of the org itself for a
trial about the org and its Apps (decision 0035), or in the Factory's own repo for a trial named in
TRIALS_OF_THE_FACTORY, and what came back, with every credential removed.
`repo` is the org exactly when every call is of the org or its Apps. It validates against
`schemas/trial.schema.json`, and nothing else is kept there. A credential is refused here and not by
the schema, which cannot express it: `tools/redact_trial.py` applies the same rules to a raw capture
before anyone reads it.

Each rule the fake GitHub applies is listed in `sim/grounding.py` and marked where a world under
`sim/` applies it. A trial a rule names has a page in `docs/architecture/trials/` whose question asks
it, in the words the rule quotes (issue 265); section 6 of the design holds no row for a trial. A
fixture named there must exist and be valid. A rule with no fixture is unverified, and `verify`
prints it.

Nothing in this repo reads the canary at run time: a fixture arrives by pull request. So nothing
names the canary but a document, a fixture and the fixture's schema, and the declaration of where
the Apps are installed (`config/apps.json`, its schema and its counter-examples), which is data the
Maintainer registers from and which nothing runs.

`python3 -m tools.check_trials` runs this check alone, before a fixture is added to git.
"""
from __future__ import annotations

import ast
import base64
import json
import os
import pathlib
import re
import sys

from adapters import github
from tools import walk
from tools.check_examples import _load
from tools.jsonschema_lite import validate

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Named in data and in documents. Anything else that names it could read it.
CANARY = "software-factory-" + "canary"
# A trial about the org and its Apps records the org as its repo, and only such a trial: one whose every call is a
# REST call of an App, of the org, or of an installation, with no segment that climbs out of it (decision 0035).
ORG = "combsmith"
ORG_CALL = re.compile(r"^[A-Z]+ /(apps/|orgs/%s/|installation/|users/%s-sf-[a-z-]+\[bot\]$)" % (ORG, ORG))
CLIMBS = re.compile(r"(^|/)\.{1,2}(/|$)|%2e", re.I)
FIXTURE = re.compile(r"^(P-[1-9][0-9]*)(\.[a-z0-9-]+)?\.json$")
# A fixture of the canary reads the org's repos alone, answered with them alone (decision 0035, issue 226): a
# REST read names a repo of the org, the org, an App or an installation in its path; a query's root fields are
# repository, organization, rateLimit and node (READ_BY_NODE), each owner a literal or declared variable; a
# command-line read names no other owner's repo; an answer names a repo by nameWithOwner, full_name, a name beside
# its owner's login, or a URL or resource path under these keys; and an App's read names, and is answered with, only
# repos its installation reaches.
REST_READ = re.compile(r"^[A-Z]+ /(?:repos/([^/?\s]+)/([^/?\s]+)|orgs/([^/?\s]+)(?:[/?]|$)|app/|apps/|installation/)")
ANY_REPO = re.compile(r"\brepos/([^/?\s]+)/([^/?\s]+)")
# A read of the artifact storage follows the redirect of an artifact's download, the exchange just before it, and asks the
# address that redirect gave, with no query (issue 920): its signature is a credential, and kept it would be the asked.
DOWNLOAD = re.compile(r"^GET (%s)(?:\s|$)" % github.ARTIFACT.pattern)      # the port's own rule for the path
# A workflow's call is a REST call its token made, by its method and path, or a report of what a run wrote of itself,
# which names no address (issue 920).
METHOD_PATH = re.compile(r"^[A-Z]+ /")
LINK = re.compile(r"https?://[^\s'\"<>]+", re.I)
# A report is words: nothing in it can be read as an address, a path, a repo or a host. It fails closed: a slash, a
# backslash, an @, a percent sign, a dotted name or a colon before a digit or another colon (a port, an IPv6 address)
# is refused, whatever it would name.
ADDRESS = re.compile(r"[/\\@%]|\w\.\w|:[0-9:]")
# A star of a repo, by the account that asks, names that repo in its path (P-20).
STARRED = re.compile(r"^[A-Z]+ /user/starred/([^/?,\s]+)/([^/?,\s]+)(?:[?,\s]|$)")
# Decision 0035: a trial whose question is a read beyond the org's repos the App reaches is named here with what it may
# read beyond. A trial of forks reads the forks of the canary, which keep its name, and their owners; a trial of reach
# has its App read repos of the org its installation does not reach. Neither reads any other owner's repo.
TRIALS_OF_FORKS = {"P-27"}
TRIALS_OF_REACH = {"P-4"}
# A trial that can only run in the Factory's own repo, and records it: P-30 cuts a Release under the tag ruleset of the
# repo that holds the Releases, which the canary is not, and P-63 runs the eval job from its environment, which the
# canary has not either. Each is held to every rule of a fixture of the canary, with this repo in the canary's place, and
# no other trial records this repo.
FACTORY = ORG + "/software-factory"
TRIALS_OF_THE_FACTORY = {"P-30", "P-63"}
# A command-line read names a repo by --repo, -R or GH_REPO, with or without a space, an equals sign, quotes or the
# site's address; by `gh repo <verb> owner/name`; or by a path or an address in its words.
CLI_REPO = re.compile(r"(?:--repo|-R|GH_REPO)[ =]?[\"']?(?:https://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)"
                      r"|\bgh repo \w+ ([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
GH_API = re.compile(r"\bgh api (?:-X \w+ )?([^\s'\"]+)")
ROOT_FIELD = re.compile(r"^(?:\w+\s*:\s*)?(\w+)\s*(?:\(([^)]*)\))?$")
ALIAS = re.compile(r"^(\w+)\s*:")
ARGUMENT = re.compile(r"\b(owner|name|login|id)\s*:\s*(?:\"([^\"]*)\"|\$(\w+))")
# A repo's address, wherever a string holds one: the site, its API, or a git remote, with or without .git.
URL_REPO = re.compile(r"(?:https?://(?:www\.|api\.)?github\.com/(?:repos/)?|git(?:@|://)github\.com[:/])"
                      r"([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?(?=$|[/?#\s\"'])")
# A repo's address counts under these keys, which GitHub fills with a repo's own; a log or a comment may quote any.
URL_KEYS = {"url", "html_url", "repository_url", "clone_url", "ssh_url", "git_url", "svn_url", "mirror_url"}
# A resource path names a repo under these keys alone: elsewhere a string that starts with a slash is a path of its own.
PATH_KEYS = {"resourcePath"}
PATH_REPO = re.compile(r"^/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)(?:[/?#].*)?$")
# The first segment of a URL that is not an owner: GitHub's own paths for Apps, users, orgs and the rest.
NOT_AN_OWNER = {"apps", "app", "orgs", "organizations", "users", "user", "installation", "installations", "search",
                "repositories", "repos", "login", "settings", "marketplace", "sponsors", "notifications", "gists",
                "codes_of_conduct", "licenses", "emojis", "rate_limit", "meta", "events", "feeds"}
TRIAL = re.compile(r"^P-[1-9][0-9]*$")
CODE = re.compile(r"^[a-z_]+$")
# What a rule no trial can ask says, before its reason (issue 190).
ASSUMED = "assumed, no trial can ask it: "
# Section 6 of the design, which holds the batches of 6.1 and no trial's row: each trial has a page (decision 0249).
DESIGN = "docs/architecture/software-factory-design.md"
WORD = re.compile(r"[A-Za-z]{2,}")
SECOND = re.compile(r"[.!?]\s+\S")       # a sentence that ends before the reason does
# A trial's row in section 6, written any way a renderer shows one: indented three blanks at most, with or without its
# outer pipe, its number padded with blanks or tabs, led by zeros, set in bold, italics or code (the readers of #1104,
# part 7), or a link's text of any form, the rest of its cell read as the link (the readers of part 8). A row in a
# block quote is read once its quote's markers go. The rest of a link's cell takes the blanks before its pipe, and no
# other part may, so a line with no pipe is read in time linear in its length (issue 1504).
ROW = re.compile(r"^ {0,3}(?:\|[ \t]*)?(?:[*_`]{1,3})?\[?(P-0*[1-9][0-9]*)(?:\][^|\n]*|(?:[*_`]{1,3})?[ \t]*)\|", re.M)
# A block quote's markers, each line's run of them. Nothing follows the run, so it is read once, never backtracked.
QUOTED = re.compile(r"^(?: {0,3}>[ \t]?)+", re.M)
# A rule a page asks quotes the words of its question that ask it (issue 265): at least this many, so that a quote
# names a question and not a word every page has.
QUOTED_WORDS = 4
# A fenced block holds no row, nor does a block fenced with tildes or an HTML comment (the review of #265). They are
# read in one pass from the top, as a renderer reads them, so that a fence inside a comment, or a comment's close inside
# a block, ends nothing (the second-family read of #357). A fence is three marks or more, indented three spaces at
# most, and only a line of the same mark, at least as long, closes it. A line that opens with backticks and holds
# another is no fence but code inline (the readers of issue 1462). A fence's marks are all its own, so a tilde fence
# gives none to its info string, and a shorter line never closes it (issue 1514).
HIDDEN = re.compile(r"(?:^ {0,3}(`{3,})[^`\n]*\n.*?^ {0,3}\1`*[ \t]*$)|(?:^ {0,3}(~{3,})(?!~)[^\n]*\n.*?^ {0,3}\2~*[ \t]*$)"
                    r"|(?:<!--.*?-->)", re.M | re.S)
# An opener with no close hides the rest, as a renderer reads it: no row after it is read.
OPENED = re.compile(r"(?:^ {0,3}(?:`{3,}[^`\n]*$|~~~))|(?:<!--)", re.M)
# A code span shows what it holds as it is written, so a comment's opener or a fence's marks in one hide nothing (issue
# 1462): a run of backticks to the next run of as many, in its paragraph. It is read where it starts before a comment or
# a fence does, as a renderer reads it. It never runs past a line that starts a block: a blank line, a fence, a heading,
# a quote's marker, an item of a list that a renderer starts there (the readers of issue 1462, and issue 1514), a
# thematic break, a heading's underline, or an item numbered 1 led by zeros (issue 1531). Else
# it could take a fence's opener, and leave its close to be read as an opener that hides the rest. A character escaped
# by a backslash is read first, as itself, so an escaped backtick opens no span and an escaped opener opens no comment;
# a run of backticks that opens no span is read whole, as text. `%d` is the number of the span's group; the escape's is
# the one before it, the run's the one after.
SPAN = r"|(\\[^\n])|(`+)(?!`)(?:[^\n]|\n(?![ \t]*\n| {0,3}(?:[-*+]|1[.)])[ \t]+[^ \t\n]| {0,3}(?:=+[ \t]*$|-+[ \t]*$|(?:-[ \t]*){3,}$|(?:\*[ \t]*){3,}$|(?:_[ \t]*){3,}$|0{1,8}1[.)][ \t]+[^ \t\n])| {0,3}(?:`{3,}[^`\n]*$|~{3,}|>|#{1,6}(?:[ \t]|\n))))*?(?<!`)\%d(?!`)|(`+)"
# The fenced blocks and comments a renderer hides, and the code spans it shows, read in one pass from the top.
SEEN = re.compile(HIDDEN.pattern + SPAN % 4, re.M | re.S)
# An opener with no close, outside a code span.
UNCLOSED = re.compile(OPENED.pattern + SPAN % 2, re.M)
# A page's question holds no HTML, no autolink and no inline link: a reader sees no tag, nor a link's address or title,
# and a quote could read words there that the page does not show (issue 1462). A title may be written in double or single
# quotes or in parentheses, and an address is not shown either, so a link of any kind is refused; no question needs one.
LINKED = re.compile(r"<|\]\(")
# A heading of rank two outside a fenced block, a comment and a code span, where section 6 ends.
HEADED = re.compile(HIDDEN.pattern + SPAN % 4 + r"|(\n## )", re.M | re.S)
# The line that heads section 6, indented three blanks at most, with any blanks a renderer allows. Exactly one line of the design holds it, wherever it is,
# so a heading in a block or a comment is refused, never read as the start (the readers of issue 1462).
SIXTH = re.compile(r"\n {0,3}##[ \t]+6\.[ \t]")
# What section 6 may not hold, since the check cannot read it as a renderer does (issue 1514); it refuses each rather
# than guess. A line's containers are the markers of quotes and of the items of lists that open it.
CONTAINER = r"[ \t]*(?:>|(?:[-*+]|[0-9]{1,9}[.)])(?=[ \t\n]))"
CONTAINERS = r"(?:%s)*" % CONTAINER
# A line that opens an HTML block, whose lines a renderer shows as HTML, a heading's too: any tag, but a comment's,
# which the check reads, and an autolink's, which starts with a letter, at the start of a line, a quote or a list's item.
HTML = re.compile(r"^" + CONTAINERS + r"[ \t]*<(?:[/?]|!(?!--)|(?![A-Za-z][A-Za-z0-9.+-]{1,31}:[^ \t\n<>]*>"
                  r"|[A-Za-z][^ \t\n<>@]*@[^ \t\n<>@]+>)[A-Za-z])", re.M)
# A comment's opener, closed or not, outside a fenced block and a code span: group 6 holds one left open.
COMMENTED = re.compile(HIDDEN.pattern + SPAN % 4 + r"|(<!--)", re.M | re.S)
# A line's containers and the blanks after them, before the text of the line.
LEAD = re.compile(CONTAINERS + r"[ \t]*")
# A list's item among a line's containers, which LEAD reads.
LISTED = re.compile(r"[-*+]|[0-9][.)]")
# A line indented four blanks or more, where a comment's opener may be code a renderer shows: five after a quote's
# marker or a list's, which take a blank of their own.
INDENTED = re.compile(r"(?:%s)+(?: {5}|[ \t]*\t)| {4}|[ \t]*\t" % CONTAINER)
# A line out of a quote. A comment opened in a quote may end with it, so one left open there, or that holds such a
# line, is refused.
OUTSIDE = re.compile(r"\n(?! {0,3}>)")
# A comment's opener, a fence's marks or a heading's, made where a comment taken out joins the text either side: one at
# each place the text could hold one.
REJOINED = re.compile(r"(?=(<!--|``|~~|#[# \t\n]))")
# What a renderer shows as text after a comment that opens a line, but reads as a block's start, or as code, where the
# comment is taken out and the text starts the line.
STARTS = re.compile(r"[ \t`~#>*+=_-]|[0-9]")
# A run of backticks or tildes longer than any the design needs. A code span or a fence is read in time that grows
# with the text times the number of lengths of runs left open, so a bound on the length bounds that number, though
# not the time a run of many lines left open takes (issue 1514).
LONG = re.compile(r"`{33,}|~{33,}")
# A fence's opener, and a line that could close one: the marks alone. The regular expressions above search to the end
# for the close of each opener that has none, so more than 32 such openers of a kind are refused (issue 1531). An
# opener in a code span or a block is counted too, so a design may name a comment's opener in code a few times.
FENCED = re.compile(r"^ {0,3}(`{3,}(?=[^`\n]*$)|~{3,})", re.M)
CLOSING = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$", re.M)
# A heading underlined with = or -, under a line of text, which ends 6.1 where the check does not (issue 1531). Under a
# heading written with #, a line of them is a thematic break, or text, and no underline (the readers of issue 1531).
UNDERLINED = re.compile(r"^(?! {0,3}#{1,6}(?:[ \t]|$))[^\n]*[^ \t\n][ \t]*\n {0,3}(?:=+|-+)[ \t]*$", re.M)
# A line that opens with a link's label and a colon is a link reference definition, which a renderer shows as nothing,
# in a block quote or a list item too (issue 1179). The line is indented three blanks at most, and each marker takes
# the blanks after it, up to four, one of its own and three of indent, so no blank is read two ways; a list's marker
# takes one at least, or it is text. A label holds more than blanks, and only a space or a tab is a blank in it. One
# with no link after its colon is shown, and is refused too: a page has no use for either.
DEFINED = re.compile(r"^[ \t]{0,3}(?:>[ \t]{0,4}|(?:[-*+]|[0-9]{1,9}[.)])[ \t]{1,4})*\[[ \t]*(?:\\.|[^\\\[\] \t\n])"
                     r"(?:\\.|[^\\\[\]\n])*\]:", re.M)
# A trial's page, never a row in section 6, so that two pull requests that each add a trial touch no line in common
# (decision 0249). PAGES holds nothing else: no index, and no file not named for its trial. A page holds the trial as
# its heading, its batch of section 6.1, and its question and its pass, each a table's cell, on one line, a pipe
# escaped, so that the table writes its row from it byte for byte.
PAGES = "docs/architecture/trials"
PAGE_NAME = re.compile(r"^(P-[1-9][0-9]*)\.md$")
CELL = r"(?:\\[^\n]|[^\\|\n])+"
PAGE = re.compile(r"# (P-[1-9][0-9]*)\n\nBatch: ([1-4]|none)\n\n## Question\n\n(%s)\n\n## Pass\n\n(%s)\n" % (CELL, CELL))
# A batch of section 6.1 and the trials its row names, until each has a page that names its batch.
BATCH = re.compile(r"^\| \*\*([1-4])\. [^|\n]*\| ([^|\n]*) \|", re.M)
MARK = re.compile(r"^\s*# GitHub: (\S+)\s*$", re.M)

# A key that names a credential, however it is spelt: compared after strip(), lower() and - to _.
KEY_PARTS = ("token", "secret", "password", "credential", "jit_config", "otp", "cookie", "authorization",
             "api_key", "apikey", "private_key", "privatekey", "passphrase",
             "authentication", "passwd", "passcode", "bearer", "access_key", "accesskey", "encryption_key", "signing_key",
             "master_key", "auth_key", "authkey", "pwd", "encryptionkey", "signingkey", "masterkey")
KEY_WHOLE = {"auth", "jwt"}
KEY_HARMLESS = {"token_type"}
# What a model's usage counts: the Azure Responses and Chat Completions APIs' cap a request asked for and its answer's
# usage (issue 1156), the totals they share with the vendor's CLI, and the CLI's own counts (issue 1450). Harmless only
# as a whole number, or as null for a cap no one set: such a name elsewhere may hold a credential.
KEY_COUNTS = {"max_output_tokens", "max_completion_tokens", "prompt_tokens", "completion_tokens", "audio_prompt_tokens",
              "cached_tokens", "reasoning_tokens", "audio_tokens", "accepted_prediction_tokens",
              "rejected_prediction_tokens", "text_tokens", "image_tokens", "input_tokens", "output_tokens",
              "total_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
              # The vendor's CLI counts tokens in camelCase under modelUsage, and in nested fields under usage
              # (issue 178); compared after lower(), so inputTokens is inputtokens here.
              "inputtokens", "outputtokens", "cachereadinputtokens", "cachecreationinputtokens", "maxoutputtokens",
              "thinkingtokens", "thinking_tokens", "ephemeral_1h_input_tokens", "ephemeral_5m_input_tokens"}
KEY_CAPS = {"max_output_tokens", "max_completion_tokens"}
# The details under such a usage: harmless only as an object, whose own fields are read in their turn.
KEY_DETAILS = {"input_tokens_details", "output_tokens_details", "prompt_tokens_details", "completion_tokens_details"}
# The value of a name read where none is known, as in a line of text.
UNREAD = object()
# The headers a fixture may keep, compared in lower case. Any other is left out: allow what is named.
# age and if-none-match: the records port keeps a read's age, and may ask by its etag (decision 0036, ruling 4).
# x-oauth-scopes is not among them: it names what the token that asked may do, the Maintainer's admin scopes among
# them, which no rule needs and a public repo should not advertise (the orchestrator's ruling, 2026-10-28).
HEADERS = {"accept", "age", "cache-control", "content-length", "if-none-match", "content-type", "date", "etag", "last-modified", "link",
           "location", "retry-after", "server", "user-agent", "vary", "x-accepted-github-permissions",
           "x-accepted-oauth-scopes", "x-github-api-version", "x-github-media-type", "x-github-request-id",
           "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset",
           "x-ratelimit-resource", "x-ratelimit-used"}
# What a credential looks like inside any string, at any length and in any case.
SHAPES = re.compile("|".join((
    r"gh[opsur]_[a-z0-9]",                          # a token GitHub issues, wherever it starts
    # Any other prefix of that form, whatever issues it. Not after a letter, where right_now and height_px are ordinary
    # words, unless a long run follows, as after a percent escape's letter or a word run into it.
    r"(?<![a-z])gh[a-z]_[a-z0-9]", r"gh[a-z]_[a-z0-9]{20,}",
    r"github_pat_", r"ghsat[0-9a-z]", r"sk-ant-",
    r"\b(token|basic|bearer)\s+\S{8,}", r"\bbearer\s+\S",
    # A signed token, eyJ and on to a dot. A run that holds eyJ is read once, from its start: trying each eyJ in it
    # again to the run's end took time in the square of a run of them with no dot (issue 370).
    r"(?<![a-z0-9_-])(?=[a-z0-9_-]*?eyJ)[a-z0-9_-]*\.",
    r"//[^/\s:@]+:[^/\s@]+@",                       # a user and password in a URL
    # A signed URL's secret, by its parameter: Azure's sig; any Signature, Credential or security token, bare or under
    # a provider's prefix (AWS's, Google's, Alibaba's, Tencent's, Huawei's); Backblaze's Authorization; Akamai's edge
    # token. After a query's ? or &, and before its =, as each is written raw, escaped in JSON, JavaScript or HTML, or
    # percent-encoded once or more inside another URL (issue 534).
    r"(?:[?&]|&amp;|&#0*38;|&#x0*26;|&#0*63;|&#x0*3f;|%(?:25)*3f|%(?:25)*26|\\u0026|\\u003f|\\x26|\\x3f)"
    r"(sig|token|access_token|authorization|hdnts|__token__|(?:[a-z0-9]+-)*(?:signature|credential|security-token))"
    r"(?:=|%(?:25)*3d|&#0*61;|&#x0*3d;|\\u003d|\\x3d)",
    r"\.oraclecloud\.com/p/[a-z0-9_+=-]{8,}/",          # an Oracle pre-authenticated request: its secret is the path
    r"\b(set-cookie|cookie|authorization|proxy-authorization)\s*:",
    r"(token|bearer|secret|password)\W{0,3}[0-9a-f]{40}",
    # auth and any letters after it, then a hex secret. Only the first auth of a run of letters is tried, and is not
    # tried again, since a later one finds less; trying each took time in the square of the run (issue 370).
    r"(?<![a-z])(?=(?P<auth>[a-z]*?auth))(?P=auth)[a-z]*\W{0,3}[0-9a-f]{40}",
    r"encoded_jit_config", r"-----BEGIN [a-z ]*PRIVATE KEY",
    r"\bMII[a-z0-9+/]{20,}", r"b3BlbnNzaC1rZXktdjE",  # the body of a private key
)), re.I)
# A runner's registration token: the whole string, 29 of base32's capitals and digits.
REGISTRATION = re.compile(r"^[A-Z2-7]{29}$")
ENCODED = re.compile(r"[A-Za-z0-9+/_-]{20,}={0,2}")


# How a place is named when its key is shaped like a credential: by this, never by the key.
KEY_SHAPED = "<a key shaped like a credential>"
# What a repr writes for a character it does not print: each is read as a separator when a message is hidden.
ESCAPED = re.compile(r"\\(?:x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[ntrfvab0])")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\xa0]")


def hidden(text: str) -> str:
    """`text` with each word shaped like a credential replaced by KEY_SHAPED, and hidden whole when a shape spans
    words: a message never carries one. An escaped character, as a repr writes a newline, a vertical tab or a
    non-breaking space, is read as a separator."""
    plain = ESCAPED.sub(" ", text)
    text = re.sub(r"\S+", lambda m: KEY_SHAPED if shaped(ESCAPED.sub(" ", m.group())) else m.group(), text)
    return text if not shaped(plain) else "a message that holds something shaped like a credential, hidden whole"


def refused_key(key: str, value=UNREAD) -> bool:
    """Whether `key`, holding `value`, names a credential. A name of KEY_COUNTS or KEY_DETAILS is let through only by
    its value, so one read where no value is known, as in a line of text, is refused."""
    name = key.strip().lower().replace("-", "_")
    if name in KEY_DETAILS:
        return not isinstance(value, dict)
    if name in KEY_COUNTS:
        return not ((type(value) is int and value >= 0) or (value is None and name in KEY_CAPS))
    return name not in KEY_HARMLESS and (name in KEY_WHOLE or any(part in name for part in KEY_PARTS))


def _decoded(text: str) -> list:
    """Each run of base64 in `text` that decodes to text, however little of it prints."""
    out = []
    for run in ENCODED.findall(text):
        padded = run + "=" * (-len(run) % 4)
        for decode in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                plain = decode(padded.encode()).decode("utf-8")
            except ValueError:     # not base64, or not text
                continue
            out.append(plain)
            break
    return out


def shaped(text: str, depth: int = 0) -> bool:
    """Whether `text` holds something shaped like a credential, plainly or in base64. A control character is read as a
    separator, so a shape split by one is still seen."""
    text = CONTROL.sub(" ", text)
    if SHAPES.search(text) or REGISTRATION.match(text.strip()):    # the whole string, a newline after it or not
        return True
    if depth:
        return False
    for plain in _decoded(text):
        try:
            if _credentials(json.loads(plain), ""):
                return True
        except ValueError:
            pass
        if shaped(plain, depth + 1):
            return True
    return False


def _credentials(value, where: str) -> list:
    """(path, what is wrong) for each credential's field and each credential-shaped string in `value`."""
    out = []
    if isinstance(value, dict):
        for key, item in value.items():
            # Read once: shaped reads what it decodes through this function, so a second reading doubled the work at each
            # level of base64 inside a key, and a capture of a few kilobytes held up the redactor for a minute.
            key_is_shaped = shaped(key)
            shown = KEY_SHAPED if key_is_shaped else key     # a place is never named by a credential
            here = "%s.%s" % (where, shown) if where else shown
            if refused_key(key, item):
                out.append((here, "is a field for a credential; leave it out, and list where in removed"))
            elif key_is_shaped:
                out.append((here, "is a key shaped like a credential; leave it out, and list where in removed"))
            out += _credentials(item, here)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            out += _credentials(item, "%s[%d]" % (where, i))
    elif isinstance(value, str) and shaped(value):
        out.append((where or "$", "holds something shaped like a credential"))
    return out


def _askers(data) -> list:
    """(path, what is wrong) for who asked, and of what, beyond what the schema can say (decisions 0033, 0035).

    A trial of a vendor's CLI or API ran in no repo: `repo` is null exactly when every request is made as
    `subscription`. A trial about the org and its Apps records the org: `repo` is `combsmith` exactly
    when every call is of an App, the org or an installation. And an asker is named in words, never by
    an address, which could tie the fixture to an account at a vendor.
    """
    out = []
    exchanges = data.get("exchanges") if isinstance(data, dict) else None
    exchanges = exchanges if isinstance(exchanges, list) else []
    kinds = []
    for i, exchange in enumerate(exchanges):
        request = exchange.get("request") if isinstance(exchange, dict) else None
        asker = request.get("as") if isinstance(request, dict) else None
        asker = asker if isinstance(asker, dict) else {}
        kinds.append(asker.get("kind"))
        if "@" in str(asker.get("name", "")):
            out.append(("exchanges[%d].request.as.name" % i, "looks like an address; name the account in words, "
                        "never by its address"))
    if isinstance(data, dict) and "repo" in data:
        if data["repo"] is None:
            for i, kind in enumerate(kinds):
                if kind != "subscription":
                    out.append(("exchanges[%d].request.as.kind" % i, "is %s, and repo is null; only a trial of a "
                                "vendor's CLI or API, every request of it made as subscription, records no repo" % kind))
        else:
            for i, kind in enumerate(kinds):
                if kind == "subscription":
                    out.append(("exchanges[%d].request.as.kind" % i, "is subscription, and repo is %s; a trial of a "
                                "vendor's CLI or API ran in no repo, so its repo is null" % data["repo"]))
            out += _org(data["repo"], exchanges)
    return out


def _roots(query: str, keyed: bool = False):
    """([(root field, its arguments)] of the one operation in `query`, what is wrong or None). A string is read whole,
    an escaped quote inside it included, a block string to its closing three quotes, and a comment to the end of its
    line; a fragment on another type is skipped, since its fields hang off a root field of the operation; a fragment
    on Query, or a second operation, is refused."""
    depth, found, text, quoted, escaped, skipping, operations, at = 0, [], "", False, False, False, 0, 0
    while at < len(query):
        ch = query[at]
        at += 1
        if quoted == "block":
            if query.startswith('""', at) and ch == '"':
                quoted, at = False, at + 2
            text += ch
            continue
        if quoted:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                quoted = False
            text += ch
            continue
        if ch == '"':
            if query.startswith('""', at):
                quoted, at = "block", at + 2
            else:
                quoted = True
            text += ch
            continue
        if ch == "#":
            # A comment runs to the end of its line, and holds no field and no brace that counts.
            end = query.find("\n", at)
            at = len(query) if end < 0 else end
            continue
        if ch == "{":
            if depth == 0:
                opening = text.strip()
                skipping = opening.startswith("fragment ")
                if skipping and re.search(r"\bon\s+Query\b", opening):
                    return [], "holds a fragment on Query, whose fields are root fields; write them in the operation"
                if not skipping:
                    operations += 1
                text = ""
            elif depth == 1 and not skipping:
                found.append(text.strip())
                text = ""
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth <= 1:
                text = ""
        elif depth == 0 or (depth == 1 and not skipping):
            text += ch
    if operations != 1 or depth != 0:
        return [], "holds %d operations, or a brace left open; a read is one operation" % operations
    out = []
    for item in found:
        field = ROOT_FIELD.match(item.strip())
        if not field:
            return [], "has a root field that cannot be read: %r" % item[:60]
        # Keyed, each root also names the key its answer comes under: its alias, or else its name.
        alias = ALIAS.match(item.strip())
        key = (alias.group(1) if alias else field.group(1),) if keyed else ()
        out.append((field.group(1), field.group(2) or "") + key)
    return out, None


def _bound(args: str, key: str, variables: dict):
    """The one value of `key` among `args`, a literal or a declared variable's; None if not exactly one."""
    found = [m for m in ARGUMENT.finditer(args) if m.group(1) == key]
    if len(found) != 1:
        return None
    literal, var = found[0].group(2), found[0].group(3)
    return literal if literal is not None else variables.get(var)


# The writes a trial of the canary may record, each on one node by its input's one key: a pull request or a review
# thread. Its scope is the node's, so a fixture holds a write only on a node a read of the canary alone in it answered.
WRITES = {"enqueuePullRequest": "pullRequestId", "dequeuePullRequest": "id", "enablePullRequestAutoMerge": "pullRequestId",
          "convertPullRequestToDraft": "pullRequestId", "resolveReviewThread": "threadId"}
WRITE = re.compile(r"^\s*mutation\s*\(\s*\$id\s*:\s*ID!\s*(?:,\s*\$h\s*:\s*GitObjectID!\s*)?\)\s*\{\s*(\w+)\s*\(\s*input\s*:\s*"
                   r"\{\s*(\w+)\s*:\s*\$id(\s*,\s*mergeMethod\s*:\s*[A-Z]+)?(\s*,\s*expectedHeadOid\s*:\s*\$h)?\s*\}\s*\)\s*\{")
# An enqueue may name the head it expects, as the queue step asks it (trials/P-57.json): a commit's id, in the one more
# variable `h`, declared as GitHub types it.
HEAD = re.compile(r"[0-9a-f]{40}")
# The canary's repository id, as its reads answer it (trials/P-49.json, trials/P-2.least.json). A node id GitHub issues
# today is a prefix and base64url of msgpack [0, the repository's id, ...]: a write is held to a node of the canary by it.
CANARY_ID = 1414593263
# The same of the Factory's own repo, as GitHub answers it.
FACTORY_ID = 1414556245
# The node types a fixture may read by id: a check run, whose id leads with its repo's; an account's id leads with the
# account's (issue 1718).
READ_BY_NODE = {"CR"}


def node_repo(node: str):
    """The repository id a node id of GitHub's current form names, or None when it cannot be read as one."""
    prefix, _, encoded = node.partition("_") if isinstance(node, str) else ("", "", "")
    if not prefix.isalpha() or not encoded or not re.fullmatch(r"[A-Za-z0-9_-]+", encoded):
        return None
    try:
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    except (ValueError, TypeError):
        return None
    if len(raw) < 3 or not 0x92 <= raw[0] <= 0x9f or raw[1] != 0:
        return None
    tag, rest = raw[2], raw[3:]
    if tag <= 0x7f:
        return tag
    width = {0xcc: 1, 0xcd: 2, 0xce: 4, 0xcf: 8}.get(tag)
    return int.from_bytes(rest[:width], "big") if width and len(rest) >= width else None


def written(request: dict):
    """(the write, the node id it writes) of a GraphQL mutation a fixture may record, or None: one root field among
    WRITES, its input's key bound to the variable `id`, a node id, and nothing after its selection. An enqueue alone may
    also name the head it expects, `expectedHeadOid` bound to one more variable `h`, declared GitObjectID!, a commit's
    id whole."""
    body = request.get("body") if isinstance(request, dict) and isinstance(request.get("body"), dict) else {}
    query, variables = body.get("query"), body.get("variables")
    if request.get("via") != "graphql" or not isinstance(query, str) or '"' in query or "#" in query \
            or set(body) != {"query", "variables"} \
            or not isinstance(variables, dict) or set(variables) not in ({"id"}, {"id", "h"}) \
            or not isinstance(variables["id"], str):
        return None
    found = WRITE.match(query)
    if not found or WRITES.get(found.group(1)) != found.group(2) \
            or (found.group(3) and found.group(1) != "enablePullRequestAutoMerge"):
        return None
    expects = "$h" in query[:found.start(1)]
    if bool(found.group(4)) != expects or set(variables) != ({"id", "h"} if expects else {"id"}) \
            or (expects and (found.group(1) != "enqueuePullRequest"
                             or not (isinstance(variables["h"], str) and HEAD.fullmatch(variables["h"])))):
        return None
    depth, at = 1, found.end()
    while at < len(query) and depth:
        depth += {"{": 1, "}": -1}.get(query[at], 0)
        at += 1
    return (found.group(1), variables["id"]) if depth == 0 and query[at:].strip() == "}" else None


# Anything but a brace between the word and its brace, a GraphQL comment among it, in one repeated class, so the match
# is linear in the text (Sonar's S8786).
MUTATION = re.compile(r"\bmutation\b[^{}]*\{")


def _sent_writes(value) -> list:
    """Each GraphQL write an exchange carries anywhere but as its own request, as a dict of `query` and `variables`
    (a script's record of what it sent), at any depth; and each other string that reads as a mutation, as None."""
    out = []
    if isinstance(value, dict):
        query = value.get("query")
        if isinstance(query, str) and MUTATION.search(query):
            out.append(value if set(value) <= {"query", "variables"} else None)
        out += [w for k, v in value.items() if k != "query" for w in _sent_writes(v)]
    elif isinstance(value, list):
        out += [w for v in value for w in _sent_writes(v)]
    elif isinstance(value, str) and MUTATION.search(value):
        out.append(None)
    return out


def _a_read(request: dict) -> bool:
    """Whether a request reads: a GraphQL query, or a REST GET. Only a read's answer ties a node to a repo."""
    if request.get("via") == "graphql":
        body = request.get("body") if isinstance(request.get("body"), dict) else {}
        return isinstance(body.get("query"), str) and body["query"].lstrip().startswith(("query", "{"))
    return request.get("via") == "rest" and isinstance(request.get("call"), str) and request["call"].startswith("GET ")


# A REST read of one check run, workflow run, its attempt, or job by its id; its answer is that one's (issue 1722).
BY_ID = re.compile(r"/repos/[^/\s]+/[^/\s]+/(?:check-runs|actions/runs|actions/jobs)/([0-9]{1,20})"
                   r"(?:/attempts/([0-9]{1,20}))?(?!/?[\w-])")
ANSWER = "; keep each read with its own answer"


def _by_id(request: dict):
    """The id a GET of one check run, workflow run or job asks, by REST or a workflow's token, else None. Its path
    is its first word, ended by anything but a further segment."""
    words = request.get("call").split() if request.get("via") in ("rest", "workflow") else []
    path = words[1] if len(words) > 1 and words[0] == "GET" else ""
    asked = BY_ID.match(re.sub(r"^(?:https://api\.github\.com)?/*", "/", path, flags=re.I))
    return (int(asked.group(1)), None if asked.group(2) is None else int(asked.group(2))) if asked else None


def _answered(data) -> list:
    """(path, what is wrong) for each read answered with another node than it asked for: a `node` root by its id, a
    REST read by its path's id. Else one read's answer could stand for another's, and ground a write."""
    out, held = [], isinstance(data, dict) and data.get("repo") in ("%s/%s" % (ORG, CANARY), FACTORY)
    exchanges = data.get("exchanges") if isinstance(data, dict) else None
    for i, exchange in enumerate(exchanges if isinstance(exchanges, list) else []):
        request = exchange.get("request") if isinstance(exchange, dict) else None
        response = exchange.get("response") if isinstance(exchange, dict) else None
        if not (isinstance(request, dict) and isinstance(response, dict) and response.get("status") == 200
                and isinstance(request.get("call"), str) and (_a_read(request) or request.get("via") == "workflow")):
            continue
        body, where = response.get("body"), "exchanges[%d].response.body" % i
        if request.get("via") == "graphql":
            variables = request["body"].get("variables") if isinstance(request["body"].get("variables"), dict) else {}
            roots, unread = _roots(request["body"]["query"], keyed=True)
            answers = body.get("data") if isinstance(body, dict) else None
            if unread:
                # A fixture of the canary or the Factory's repo has it refused by _repos already.
                out += [] if held else [(where, "answers a query the check cannot read, so is held to nothing" + ANSWER)]
                continue
            if (not isinstance(body, dict) or set(body) - {"data", "errors", "extensions"}
                    or not isinstance(answers, (dict, type(None)))
                    or _nodes([body.get("errors"), body.get("extensions")])):
                out.append((where, "is not a GraphQL answer of data, errors and extensions alone" + ANSWER))
                continue
            # Only an answer under a key its read asked for counts; a node GitHub did not find is null.
            if set(answers or {}) - {key for _, _, key in roots}:
                out.append((where + ".data", "holds a key no root field of its read asked for" + ANSWER))
            for field, args, key in roots if answers is not None else []:
                node, asked = answers.get(key, ""), _bound(args, "id", variables)
                if field == "node" and node is not None and (not isinstance(node, dict) or not isinstance(asked, str)
                                                             or node.get("id") != asked):
                    out.append(("%s.data.%s.id" % (where, key), "is not the node its read asked for" + ANSWER))
            continue
        asked = _by_id(request)
        if asked:
            # A run's attempt is answered with that run at that attempt; ids are held to their type, so true is not 1.
            body = body if isinstance(body, dict) else {}
            found = (body.get("id"), None if asked[1] is None else body.get("run_attempt"))
            for field, n, a in zip(("id", "run_attempt"), found, asked):
                if type(n) is not type(a) or n != a:
                    out.append(("%s.%s" % (where, field), "is not the one its read asked for" + ANSWER))
    return out


def _nodes(value) -> set:
    """Every node id an answer holds: a `node_id`, or an `id` that is a string, at any depth."""
    out = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("node_id", "id") and isinstance(item, str):
                out.add(item)
            out |= _nodes(item)
    elif isinstance(value, list):
        for item in value:
            out |= _nodes(item)
    return out


def _asked(request: dict, home=None) -> tuple:
    """({owners}, {repos}, [what is wrong]) a request names, by its query's root fields, its REST path or its
    command line."""
    owners, repos, wrong = set(), set(), []
    via, call = request.get("via"), request.get("call")
    if via == "graphql":
        body = request.get("body") if isinstance(request.get("body"), dict) else {}
        query = body.get("query")
        variables = body.get("variables") if isinstance(body.get("variables"), dict) else {}
        if written(request):
            return owners, repos, []      # held to the node a read of the org's repos answered (_repos)
        if not isinstance(query, str) or not query.lstrip().startswith(("query", "{")):
            return owners, repos, ["is not a query; a read is one query, and a write one of WRITES on one node by `id`"]
        roots, problem = _roots(query)
        if problem:
            return owners, repos, [problem]
        for field, args in roots:
            if field == "repository":
                owner, name = _bound(args, "owner", variables), _bound(args, "name", variables)
                if not (isinstance(owner, str) and isinstance(name, str)):
                    wrong.append("has a repository call whose owner or name cannot be read: %s" % args[:60])
                    continue
                owners.add(owner)
                repos.add(owner + "/" + name)
            elif field == "organization":
                login = _bound(args, "login", variables)
                if not isinstance(login, str):
                    wrong.append("has an organization call whose login cannot be read: %s" % args[:60])
                    continue
                owners.add(login)
            elif field == "node":
                node = _bound(args, "id", variables)
                repo = {CANARY_ID: ORG + "/" + CANARY, FACTORY_ID: FACTORY}.get(node_repo(node))
                if repo is None or repo != home or node.partition("_")[0] not in READ_BY_NODE:
                    wrong.append("has a node call whose id is not a node of this fixture's repo: %s" % args[:60])
                    continue
                owners.add(ORG)
                repos.add(repo)
            elif field != "rateLimit":
                wrong.append("has a root field the check does not read: %s" % field)
        if not owners and not wrong:
            wrong.append("is a query that names no repo and no org")
    elif via == "rest":
        found = REST_READ.match(call) if isinstance(call, str) else None
        starred = STARRED.match(call) if isinstance(call, str) else None
        if starred:
            owners.add(starred.group(1))
            repos.add(starred.group(1) + "/" + starred.group(2))
        if not found and not starred:
            wrong.append("names no repo of the org, nor the org, an App or an installation, in its path; a read of a "
                         "fixture of a repo is of one of those")
        elif CLIMBS.search(call.split(" ", 1)[1].split("?", 1)[0]):
            wrong.append("climbs out of its repo with a .. segment; write the path it reads")
        else:
            for owner, name in ANY_REPO.findall(call):
                owners.add(owner)
                repos.add(owner + "/" + name)
            if found and found.group(3):
                owners.add(found.group(3))
    elif via == "workflow" and isinstance(call, str):
        if METHOD_PATH.match(call):
            if not re.fullmatch(r"[A-Z]+ /\S*", call):
                return owners, repos, ["is a workflow's call with words after its path; it is written as its method and "
                                       "path alone, so that nothing after them names what the check does not read"]
            return _asked(dict(request, via="rest"))
        if ADDRESS.search(call):
            wrong.append("is a workflow's report that may name an address, by a slash, a backslash, an @, a percent sign, "
                         "a dotted name or a port; a call a workflow's token made is written as its method and path, and is "
                         "held as a REST call")
    elif via in ("cli", "git") and isinstance(call, str):
        for m in CLI_REPO.finditer(call):
            owner, name = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            owners.add(owner)
            repos.add(owner + "/" + name)
        for owner, name in ANY_REPO.findall(call) + URL_REPO.findall(call):
            owners.add(owner)
            repos.add(owner + "/" + name)
        for path in GH_API.findall(call):
            # gh api takes an API path: the same rule as a REST read, or graphql, whose query the fixture would carry.
            if path != "graphql" and not REST_READ.match("GET /" + path.lstrip("/")):
                wrong.append("asks gh api for %s, which names no repo of the org, nor the org, an App or an installation"
                             % path[:60])
    return owners, repos, wrong


def _orgs_named(request: dict) -> set:
    """The owners a request names at an org's level: an organization call of its query, or an /orgs/ path."""
    out, via, call = set(), request.get("via"), request.get("call")
    if via == "graphql":
        body = request.get("body") if isinstance(request.get("body"), dict) else {}
        variables = body.get("variables") if isinstance(body.get("variables"), dict) else {}
        query = body.get("query")
        roots, problem = _roots(query) if isinstance(query, str) else ([], None)
        for field, args in roots:
            login = _bound(args, "login", variables) if field == "organization" else None
            if isinstance(login, str):
                out.add(login)
    elif via == "rest" and isinstance(call, str):
        found = REST_READ.match(call)
        if found and found.group(3):
            out.add(found.group(3))
    return out


def _named(value, under=None):
    """Each repo an answer names: nameWithOwner, full_name, a name beside its owner's login (which an App, under the
    key app or with a slug, has as well and is not one), a repo's address under a key that carries one (a log or a
    comment may quote any address, which names no repo the read was of), or a resource path under a key that carries
    one."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("nameWithOwner", "full_name") and isinstance(item, str):
                yield item
            elif key in URL_KEYS and isinstance(item, str):
                for owner, name in URL_REPO.findall(item):
                    if owner not in NOT_AN_OWNER:
                        yield owner + "/" + name
            elif key in PATH_KEYS and isinstance(item, str):
                found = PATH_REPO.match(item)
                if found and found.group(1) not in NOT_AN_OWNER:
                    yield found.group(1) + "/" + found.group(2)
            yield from _named(item, key)
        owner = value.get("owner")
        if isinstance(value.get("name"), str) and isinstance(owner, dict) and isinstance(owner.get("login"), str) \
                and under != "app" and "slug" not in value:
            yield owner["login"] + "/" + value["name"]
    elif isinstance(value, list):
        for item in value:
            yield from _named(item, under)


def _installed(root: pathlib.Path):
    """{App name: the repos its installation reaches}, from config/apps.json; None when it cannot be read."""
    try:
        apps = _load(root / "config" / "apps.json")["apps"]
        return {app["name"]: set(app["installed_on"]) for app in apps.values()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _repos(data: dict, installed) -> list:
    """(path, what is wrong) for each read of a fixture of the canary that names another owner's repo, is answered with
    one, or, made by an App, names or is answered with a repo its installation does not reach; and for a command-line
    read that is not the Maintainer's own. An App the data does not know reaches the canary alone; a data file that
    cannot be read is one problem, and every App is then held to the canary. A fixture of the Factory's own repo is
    held to the same, with that repo in the canary's place, but for the App the data does not know, which reaches
    nothing there, since this repo is no sandbox."""
    out, home = [], data.get("repo")
    home_id, place = (FACTORY_ID, "the Factory's repo") if home == FACTORY else (CANARY_ID, "the canary")
    if installed is None:
        out.append(("config/apps.json", "cannot be read, so no App's reach can be told"))
        installed = {}
    trial = data.get("trial")
    fork = lambda repo: trial in TRIALS_OF_FORKS and repo.count("/") == 1 and repo.split("/")[1] == CANARY
    allowed = lambda repo: repo.startswith(ORG + "/") or fork(repo)
    # The nodes a read of the canary itself answered, naming no other repo, which alone a recorded write may name: a read
    # of another repo of the org ties its nodes to that repo.
    nodes = set()
    for exchange in data.get("exchanges") or []:
        request = exchange.get("request") if isinstance(exchange, dict) else None
        response = exchange.get("response") if isinstance(exchange, dict) and isinstance(exchange.get("response"), dict) else {}
        if isinstance(request, dict) and _a_read(request) and response.get("status") == 200:
            owners, repos, wrong = _asked(request, home)
            if not wrong and repos == {home} and set(_named(response.get("body"))) <= {home}:
                nodes |= _nodes(response.get("body"))
    for i, exchange in enumerate(data.get("exchanges") or []):
        request = exchange.get("request") if isinstance(exchange, dict) else None
        if not isinstance(request, dict):
            continue
        where = "exchanges[%d].request" % i
        write = written(request)
        if write and write[1] not in nodes:
            out.append((where + ".body", "writes %s on a node no read of %s alone in this fixture answered"
                        % (write[0], place)))
        elif write and node_repo(write[1]) != home_id:
            out.append((where + ".body", "writes %s on a node that is not %s's by its id: %s"
                        % (write[0], place, node_repo(write[1]) or "an id that cannot be read")))
        # A write carried any other way, by a command line, a workflow, or inside an answer, is held as one sent: one of
        # WRITES, on a node of the canary a read here answered; a mutation in any other text is refused.
        response = exchange.get("response") if isinstance(exchange.get("response"), dict) else {}
        # A GraphQL request's own query and variables are its read or its write, held above; any other field of its body
        # is scanned as the rest of the exchange is.
        body = request.get("body") if isinstance(request.get("body"), dict) else {}
        own = request.get("via") == "graphql"
        carried = _sent_writes({k: v for k, v in request.items() if not (own and k == "body")}) \
            + _sent_writes({k: v for k, v in body.items() if k not in ("query", "variables")} if own else {}) \
            + _sent_writes(response)
        for sent in carried:
            held = written({"via": "graphql", "body": sent}) if sent is not None else None
            if held is None:
                out.append((where, "carries a GraphQL write that is not one of WRITES, sent as a request of its own"))
            elif held[1] not in nodes or node_repo(held[1]) != home_id:
                out.append((where, "carries a write of %s on a node no read of %s alone answered" % (held[0], place)))
        owners, repos, wrong = _asked(request, home)
        out += [(where + ".call", what) for what in wrong]
        forks_named = {r.split("/")[0] for r in repos if fork(r)} - _orgs_named(request)
        for owner in sorted(owners - {ORG} - forks_named):
            out.append((where + ".call", "names the owner %s; a read of a fixture of a repo names the org alone, or in a "
                        "trial of forks the owner of a fork of the canary" % owner))
        response = exchange.get("response") if isinstance(exchange.get("response"), dict) else {}
        answered = set(_named(response.get("body")))
        for repo in sorted(r for r in answered if not allowed(r)):
            out.append(("exchanges[%d].response.body" % i, "names the repo %s; an answer names the org's repos alone, or "
                        "in a trial of forks a fork of the canary" % repo))
        asker = request.get("as") if isinstance(request.get("as"), dict) else {}
        if request.get("via") == "cli" and asker.get("kind") != "person":
            out.append((where + ".as", "is %s; a command-line read is the Maintainer's own, a person's" % asker.get("kind")))
        if asker.get("kind") == "app":
            name = str(asker.get("name", "")).split(",")[0].replace("[bot]", "")
            # A trial of reach reads beyond the App's install by its question; the owner's check above still holds it to
            # the org's repos.
            unknown = set() if home == FACTORY else {home}
            reach = installed.get(name, unknown) if trial not in TRIALS_OF_REACH else repos | answered
            if request.get("via") == "graphql" and ORG in owners and not repos:
                out.append((where + ".call", "asks of the org by an App, whose installation reaches repos alone"))
            for repo in sorted(repos - reach):
                out.append((where + ".call", "asks of %s, which the App's installation does not reach" % repo))
            for repo in sorted(answered - reach):
                out.append(("exchanges[%d].response.body" % i, "names %s, which the App's installation does not reach" % repo))
    return out


def _of_the_factory(data: dict) -> list:
    """(path, what is wrong) when a fixture records the Factory's own repo and its trial is not named for it, or its
    trial is and it records anywhere else."""
    repo, trial = data.get("repo"), data.get("trial")
    if not isinstance(trial, str):
        return []       # the schema refuses it
    if repo == FACTORY and trial not in TRIALS_OF_THE_FACTORY:
        return [("repo", "is %s, and %s is no trial of TRIALS_OF_THE_FACTORY; a trial runs in the canary" % (FACTORY, trial))]
    if trial in TRIALS_OF_THE_FACTORY and repo != FACTORY:
        return [("repo", "is %s, and %s runs in %s; record where it ran" % (repo, trial, FACTORY))]
    return []


def fixture_problems(data: dict, root: pathlib.Path = ROOT) -> list:
    """Every problem with one fixture beyond its schema, as the check finds them: who asked, the repos it reads and is
    answered with, credentials and headers. A counter-example under examples/invalid is held to this."""
    out = ["%s %s" % (where, what) for where, what in _askers(data) + _of_the_factory(data) + _stored(data)]
    if not out and data.get("repo") in ("%s/%s" % (ORG, CANARY), FACTORY):
        out += ["%s %s" % (where, what) for where, what in _repos(data, _installed(root))]
    out += ["%s %s" % (where, what) for where, what in _answered(data)]
    out += ["%s %s" % (where, what) for where, what in _credentials(data, "") + _headers(data)]
    # A message names what the data holds, a repo or a kind among them, so none carries a credential (issue 247).
    return [hidden(message) for message in out]


def _stored(data: dict) -> list:
    """(path, what is wrong) for each read of the artifact storage that is not a GET of exactly the address the artifact
    download just before it was redirected to, with no query (issue 920). Nothing else in a fixture names the storage's
    host, so this is what holds where such a read went."""
    out, exchanges = [], data.get("exchanges") if isinstance(data.get("exchanges"), list) else []
    for i, exchange in enumerate(exchanges):
        request = exchange.get("request") if isinstance(exchange, dict) else None
        if isinstance(request, dict) and request.get("via") != "storage" and isinstance(request.get("call"), str):
            for url in LINK.findall(request["call"]):
                try:        # an address of the storage, asked any other way, is held to none of the rules below
                    github.storage(url.rstrip(".,;:)'\""))
                except github.Unanswered:
                    continue
                out.append(("exchanges[%d].request.call" % i, "reads the artifact storage other than as a read `via: "
                                                              "storage`, which alone is held to the download's redirect"))
                break
        if not isinstance(request, dict) or request.get("via") != "storage":
            continue
        where = "exchanges[%d].request.call" % i
        call = request.get("call") if isinstance(request.get("call"), str) else ""
        method, _, rest = call.partition(" ")
        address = rest.split(" ", 1)[0]
        if method != "GET":
            out.append((where, "is no GET; a read of the artifact storage is a GET of the address a download was "
                               "redirected to"))
        # Anywhere in the call, not in the address alone: a query, a fragment or a parameter kept in the words after
        # it would keep the signature as well.
        if any(c in call for c in "?#=") or ";" in address:
            out.append((where, "keeps a query, a fragment or a parameter; the storage's address is kept without them, "
                               "since its signature is a credential"))
        before = exchanges[i - 1] if i > 0 and isinstance(exchanges[i - 1], dict) else {}
        asked = before.get("request") if isinstance(before.get("request"), dict) else {}
        answer = before.get("response") if isinstance(before.get("response"), dict) else {}
        headers = answer.get("headers") if isinstance(answer.get("headers"), dict) else {}
        # The replay keeps the last of headers that differ in case alone, and this would read the first: two are refused.
        locations = [value for key, value in headers.items() if str(key).lower() == "location"]
        location = locations[0] if len(locations) == 1 else None
        stored = exchange.get("response") if isinstance(exchange.get("response"), dict) else {}
        if type(stored.get("status")) is not int or 300 <= stored["status"] < 400:
            out.append((where, "is answered with a redirect, or with no HTTP status, which the port's replay does not "
                               "follow; a read of the storage is answered with a status that is a number"))
        # By REST alone: the port's replay follows a download recorded so, and no other (cubic's read).
        if not (asked.get("via") == "rest" and DOWNLOAD.match(str(asked.get("call", "")))
                and answer.get("status") == 302
                and isinstance(location, str)):
            out.append((where, "follows no artifact download's redirect with one address; a read of the artifact storage "
                               "is asked right after one"))
        elif address != location:
            out.append((where, "is not of the address the download just before it was redirected to"))
        else:
            try:        # where the replay would go: the port's own rule for the storage, which names its host alone
                github.storage(location)
            except github.Unanswered:
                out.append((where, "is of an address off GitHub's artifact storage, which the port would refuse"))
    return out


def _of_org(request) -> bool:
    """Whether a request is a REST call of an App, of the org or of an installation, whose path climbs nowhere."""
    request = request if isinstance(request, dict) else {}
    call = request.get("call")
    if request.get("via") != "rest" or not isinstance(call, str) or not ORG_CALL.match(call):
        return False
    path = call.split(" ", 1)[1].split("?", 1)[0]
    return not CLIMBS.search(path)


def _org(repo, exchanges: list) -> list:
    """(path, what is wrong) when `repo` is the org and a call is not of the org or its Apps, or the other way round."""
    requests = [exchange.get("request") if isinstance(exchange, dict) else None for exchange in exchanges]
    calls = [_of_org(request) for request in requests]
    if repo == ORG:
        return [("exchanges[%d].request.call" % i, "is not a REST call of the org or its Apps, and repo is %s; only a "
                 "trial whose every call is a REST call of an App, the org or an installation, with no segment that "
                 "climbs out of it, records the org" % ORG)
                for i, of_org in enumerate(calls) if not of_org]
    if calls and all(calls):
        return [("repo", "is %s, and every call is of the org or its Apps; such a trial records the org, %s"
                 % (repo, ORG))]
    return []


def _headers(data) -> list:
    """(path, what is wrong) for each header of an exchange that a fixture may not keep."""
    out = []
    exchanges = data.get("exchanges") if isinstance(data, dict) else None
    for i, exchange in enumerate(exchanges if isinstance(exchanges, list) else []):
        for side in ("request", "response"):
            part = exchange.get(side) if isinstance(exchange, dict) else None
            headers = part.get("headers") if isinstance(part, dict) else None
            for name in headers if isinstance(headers, dict) else []:
                if name.strip().lower() not in HEADERS:
                    shown = KEY_SHAPED if shaped(name) else name     # a place is never named by a credential
                    out.append(("exchanges[%d].%s.headers.%s" % (i, side, shown),
                                "is not a header a fixture may keep; leave it out, or add it to HEADERS in "
                                "tools/check_trials.py if it can never carry a credential"))
    return out


WORLDS = ("world.py", "issues.py")


def _literal(root: pathlib.Path, name: str):
    """The literal `sim/grounding.py` assigns to `name`; a ValueError says why it cannot be read."""
    path = root / "sim" / "grounding.py"
    try:
        tree = walk.parse(path.read_text(), str(path))
    except (OSError, SyntaxError) as err:
        raise ValueError("cannot be read: %s" % err)
    for node in tree.body:
        if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == [name]:
            try:
                return ast.literal_eval(node.value)
            except (ValueError, TypeError, OverflowError):     # {[1]: 2}, a key no dict holds; 10**309 + 1j, no float
                raise ValueError("%s must be a literal, so that a check can read it" % name)
    raise ValueError("holds no %s" % name)


def rules(root: pathlib.Path = ROOT) -> list:
    """The rules in `sim/grounding.py`, read as a literal; a ValueError says why they cannot be."""
    found = _literal(root, "RULES")
    if not isinstance(found, (tuple, list)) or not all(isinstance(r, tuple) and len(r) == 5 for r in found):
        raise ValueError("RULES must be a tuple of (code, rule, trials, fixture, note)")
    return list(found)


def asks(root: pathlib.Path = ROOT) -> dict:
    """What each trial a rule names asks of it, `{code: {trial: quote}}`, the words of the trial's question in section
    6 that ask it, read as a literal from `sim/grounding.py`; a ValueError says why they cannot be (issue 265)."""
    found = _literal(root, "ASKS")
    if not isinstance(found, dict) or not all(isinstance(v, dict) for v in found.values()):
        raise ValueError("ASKS must be a dict of {code: {trial: the words of its question that ask it}}")
    return found


# What each fixture was found to hold, by all that finding reads: its name, its text, the schema and the Apps' reach. It is
# most of a run, and a test that runs the check many times on copies of the tree changes one file in each (issue 438).
_FOUND = {}


def _apps_text(root: pathlib.Path):
    try:
        return (root / "config" / "apps.json").read_text()
    except (OSError, ValueError):       # `_installed` says so, for each fixture that reads it
        return None


def _fixtures(root: pathlib.Path, schema: dict, problems: list) -> dict:
    """{path: the fixture} for each valid fixture in trials/; each problem found is recorded."""
    folder, valid = root / "trials", {}
    told, apps = json.dumps(schema, sort_keys=True), _apps_text(root)
    for path in sorted(folder.iterdir()) if folder.is_dir() else []:
        rel, name = "trials/%s" % path.name, FIXTURE.match(path.name)
        if path.name == "AGENTS.md":
            if shaped(path.read_text(errors="replace")):
                problems.append("%s: holds something shaped like a credential" % rel)
            continue
        if not path.is_file() or not name:
            problems.append("%s: trials/ holds fixtures only, named <trial>.json or <trial>.<what>.json" % rel)
            continue
        try:
            key = (rel, path.read_text(), told, apps)
            data = _load(path) if key not in _FOUND else _FOUND[key][0]
        except (OSError, ValueError) as err:
            problems.append("%s cannot be read: %s" % (rel, hidden(str(err))))
            continue
        if key not in _FOUND:
            wrong = ["%s: %s" % (rel, hidden(err)) for err in validate(data, schema)]
            if not wrong and data["trial"] != name.group(1):
                wrong.append("%s: records trial %s; a fixture is named for its trial" % (rel, data["trial"]))
            if not wrong:
                wrong += ["%s: %s" % (rel, problem) for problem in fixture_problems(data, root)]
            else:
                wrong += ["%s: %s %s" % (rel, where, what) for where, what in _credentials(data, "") + _headers(data)]
            _FOUND[key] = (data, wrong)
        else:
            wrong = _FOUND[key][1]
        problems += wrong
        if not wrong:
            valid[rel] = data
    return valid


def _examples(root: pathlib.Path) -> list:
    """The examples of a fixture, counter-examples too, hold no credential and no header a fixture may not keep; a
    valid example is held to every rule a fixture is."""
    problems = []
    for path in walk.files(root, "examples"):
        if not (path.name.startswith("trial") and path.suffix == ".json"):
            continue
        rel = path.relative_to(root).as_posix()
        try:
            data = _load(path)
        except (OSError, ValueError):
            continue        # check_examples reports it
        if "invalid" in path.relative_to(root).parts:
            problems += ["%s: %s %s" % (rel, where, what) for where, what in _credentials(data, "") + _headers(data)]
        else:
            problems += ["%s: %s" % (rel, problem) for problem in fixture_problems(data, root)]
    return problems


def _read(root: pathlib.Path) -> tuple:
    """(section 6 as `_section_6` reads it, or None when the design cannot be read; the pages as `pages` reads them;
    6.1's rows as `_batch_rows` reads them; how many lines head section 6; what in section 6 `_unread` refuses). The
    design and each page are read once, so that what one run finds is of one reading of them, though a file change
    while it runs (issue 1462)."""
    try:
        text = (root / DESIGN).read_text(encoding="utf-8")
    except (OSError, ValueError):
        return None, ({}, []), ([], set()), 0, []
    heads, first = len(SIXTH.findall(text)), SIXTH.search(text)
    if first and LONG.search(text, first.start()):
        return "", pages(root), ([], set()), heads, ["holds a run of more than 32 backticks or tildes from section 6 on, "
                                                     "which the check cannot read in time; write it shorter"]
    if first and _left_open(text[first.start():]) > 32:
        return "", pages(root), ([], set()), heads, ["holds more than 32 comments or fences of a kind left open from "
                                                     "section 6 on, which the check cannot read in time; close them"]
    return _section_6(text), pages(root), _batch_rows(text), heads, _unread(_part(text))


def _left_open(text: str) -> int:
    """The most openers of one kind in `text`, the comment's or a fence's of backticks or of tildes, with no close
    anywhere after them, read as if no other block held them (issue 1531). Each such opener is searched to the end."""
    comments = text.count("<!--", text.rfind("-->") + 1)
    closes = [found for found in CLOSING.finditer(text)][::-1]
    longest, opened, read = {"`": 0, "~": 0}, {"`": 0, "~": 0}, 0  # the longest line of each mark alone after an opener
    for found in [found for found in FENCED.finditer(text)][::-1]:
        while read < len(closes) and closes[read].start() > found.start():
            marks, read = closes[read].group(1), read + 1
            longest[marks[0]] = max(longest[marks[0]], len(marks))
        opened[found.group(1)[0]] += longest[found.group(1)[0]] < len(found.group(1))
    return max(comments, opened["`"], opened["~"])


def _part(text: str) -> str:
    """The part of the design `text` from the one line that heads section 6 to the next heading of rank two a renderer
    shows, never one in a fenced block, a comment or a code span (issue 1462); "" unless one line heads it."""
    starts = [found.start() for found in SIXTH.finditer(text)]
    if len(starts) != 1:
        return ""
    end = next((found.start(6) for found in HEADED.finditer(text, starts[0] + 1) if found.group(6)), len(text))
    return text[starts[0]:end]


def _section_6(text: str) -> str:
    """Section 6 of the design `text`, with its fenced blocks and comments taken out. A row there is refused; one
    anywhere else in the design, or in a fenced block, is not read."""
    # Section 6 is read two ways, and a row either shows is refused: with the quotes' markers taken off first, so that
    # a fence in a quote is code; and with its fences and comments taken out first, so that a fence a quote ends early,
    # or a quote's marker inside a fence, hides nothing after it. The check reads no container's end: where the two
    # disagree it refuses, and a row written as a fenced example in a quote is refused too (the readers of part 8).
    section = _part(text)
    return "\n".join((_shown(_unhidden(QUOTED.sub("", section))), QUOTED.sub("", _shown(_unhidden(section)))))


def _unread(part: str) -> list:
    """What section 6, `part`, holds that the check cannot read as a renderer does, each a sentence (issue 1514)."""
    problems = set()
    if HTML.search(_unhidden(part)):
        problems.add("section 6 holds a line of HTML, which a renderer reads in ways the check does not; take it out")
    if _rejoined(part):
        problems.add("section 6 holds a comment that, taken out, leaves a mark a renderer does not read there; write "
                     "the comment on a line of its own")
    if UNDERLINED.search(_unhidden(part)):
        problems.add("section 6 holds a heading underlined with = or -, where the check does not end 6.1; write it "
                     "with #")
    if "--!>" in part:
        problems.add("section 6 holds --!>, which a renderer reads as a comment's close; write it another way")
    start, read = None, 0
    for found in (found for found in COMMENTED.finditer(part) if found.group().startswith("<!--")):
        # Each comment's line is read once, from where the last comment's search for a line's end stopped.
        newline, read = part.rfind("\n", read, found.start()), found.start()
        if newline >= 0 or start is None:
            start = newline + 1
            lead = LEAD.match(part, start, found.start()).end()
            indented, listed = INDENTED.match(part, start, lead), LISTED.search(part, start, lead)
            quoted = part.find(">", start, lead) >= 0
        opened, spans = found.group(6), "\n" in found.group()
        if part.startswith(("<!-->", "<!--->"), found.start()):
            problems.add("section 6 holds a comment written as <!--> or <!--->, which a renderer closes where it "
                         "opens; write it as <!-- -->")
        if indented:
            problems.add("section 6 holds a comment's opener indented four blanks, which a renderer may show as "
                         "code; take it out")
        elif found.start() > lead and (opened or spans):
            problems.add("section 6 holds a comment that opens inside a line and runs past it, which a renderer may "
                         "show as text; close it on its line")
        elif quoted and (opened or OUTSIDE.search(found.group())):
            problems.add("section 6 holds a comment that opens in a quote and runs past it, which renderers read "
                         "in more than one way; close it in the quote")
        elif listed and found.start() == lead and (opened or spans):
            problems.add("section 6 holds a comment that opens an item of a list and runs past its line, which "
                         "renderers read in more than one way; close it on its line")
    return sorted(problems)


def _rejoined(part: str) -> bool:
    """Whether a comment `_unhidden` takes out of `part` joins the text either side into a mark, the opener of a comment
    or of a code span, a fence's marks or a heading's, that a renderer does not read there; or leaves text that starts a
    line, in a renderer's eyes text shown after a comment, where it may start a block (issue 1514)."""
    kept, joins, size, at = [], [], 0, 0
    for found in SEEN.finditer(part):
        if found.group(3, 4, 5) == (None, None, None):
            kept.append(part[at:found.start()])
            size, at = size + found.start() - at, found.end()
            joins.append(size)
    text = "".join(kept) + part[at:]
    return any(found.start() < join < found.end(1) for join in joins
               for found in REJOINED.finditer(text, max(join - 3, 0), join + 3)) or any(
        STARTS.match(text, join) and _opens_line(text, join) for join in joins)


def _opens_line(text: str, at: int) -> bool:
    """Whether only a line's containers and blanks, 16 characters at most, come before `at` in `text`. The newline
    before 16 of them is 17 back (issue 1531)."""
    newline = text.rfind("\n", max(at - 17, 0), at)
    return (newline >= 0 or at <= 16) and LEAD.fullmatch(text, newline + 1, at) is not None


def _unhidden(text: str) -> str:
    """`text` without the fenced blocks and comments a renderer hides, its code spans kept as they are written. What is
    either side of one joins, as a renderer shows it; `_rejoined` refuses a join that makes a mark (issue 1514)."""
    return SEEN.sub(lambda found: found.group() if found.group(3, 4, 5) != (None, None, None) else "", text)


def _shown(text: str) -> str:
    """`text` up to an opener with no close outside a code span, which hides the rest as a renderer reads it."""
    opened = next((found for found in UNCLOSED.finditer(text) if found.group(1, 2, 3) == (None, None, None)), None)
    return text[:opened.start()] if opened else text


def pages(root: pathlib.Path) -> tuple:
    """({trial: (its batch, its question, its pass)} of each page in PAGES, [what is wrong with any file there])."""
    found, problems = {}, []
    for path in walk.files(root, PAGES):
        rel = path.relative_to(root).as_posix()
        named = PAGE_NAME.fullmatch(path.name)
        if not named or path.parent != root / PAGES or path.is_symlink():
            problems.append("%s: only a trial's page, named for the trial as P-12.md, is kept in %s" % (rel, PAGES))
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError):
            text = ""
        page = PAGE.fullmatch(text)
        if page and (HIDDEN.search(text) or OPENED.search(text)):
            # What a renderer hides, or a fence it opens, is no text of a row's either: a quote reads what is seen.
            problems.append("%s: holds a fence or an HTML comment, which hides what a quote would read; take it out" % rel)
        elif page and DEFINED.search(text):
            problems.append("%s: holds a link reference definition, which a renderer shows as nothing; take it out" % rel)
        elif not page:
            problems.append("%s: is not a trial's page: '# %s', a 'Batch:' of 1 to 4 or none, then '## Question' and "
                            "'## Pass', each with its text on one line, a blank line between each" % (rel, named.group(1)))
        elif not (page.group(3).strip() and page.group(4).strip()):
            problems.append("%s: its question or its pass is blank; write each" % rel)
        elif LINKED.search(page.group(3)):
            problems.append("%s: its question holds HTML or a link, whose words a reader does not all see; write it as "
                            "plain text" % rel)
        elif page.group(1) != named.group(1):
            problems.append("%s: is headed %s; a page is headed with the trial it is named for" % (rel, page.group(1)))
        else:
            found[named.group(1)] = page.group(2, 3, 4)
    return found, problems


def section_6(root: pathlib.Path) -> set:
    """The trials of section 6, each with a page in PAGES, or None when the design cannot be read."""
    section, (paged, _), _, _, _ = _read(root)
    return None if section is None else set(paged)


def _quoted(quote: str, question: str) -> bool:
    """Whether `quote` is in `question` as whole words: it starts and ends where a word does."""
    return re.search(r"(?<![\w`'])%s(?![\w`])" % re.escape(quote), question) is not None


def questions(root: pathlib.Path) -> dict:
    """What each trial's page asks, its question, or None when the design cannot be read."""
    section, (paged, _), _, _, _ = _read(root)
    return None if section is None else {t: p[1] for t, p in paged.items()}


def _batch_rows(text: str) -> tuple:
    """([(a batch, a trial it names)] as the rows of 6.1 in the design `text` name them, {each batch whose row is read,
    trials named or none}). 6.1 is read in section 6 as a reader sees it, from its heading to the next of its rank or
    above: an opener before it hides it (the readers of issue 1462), and a row under 6.2 is none of its (issue 1514)."""
    shown = _shown(_unhidden(_part(text)))
    batched = shown[shown.find("\n### 6.1 "):] if "\n### 6.1 " in shown else ""
    batched = re.split(r"\n {0,3}#{1,3}(?=[ \t\n])", batched[1:], maxsplit=1)[0]
    rows = BATCH.findall(batched)
    return [(b, t) for b, cell in rows for t in re.findall(r"\bP-[1-9][0-9]*\b", cell)], {b for b, _ in rows}


def table(root: pathlib.Path = ROOT) -> str:
    """Every trial's page as a row of one table, in the order of the trials' numbers, and the batches the pages name.
    Committed nowhere: any shared list would be a line two pull requests each add to. Raises ValueError when the design
    cannot be read."""
    read = _read(root)
    if read[0] is None:
        raise ValueError("%s cannot be read" % DESIGN)
    if catalog(root, read):
        raise ValueError("the trials are refused as they stand; python3 -m tools.check_trials says why")
    paged = read[1][0]
    order = sorted(paged, key=lambda trial: int(trial[2:]))
    out = ["| # | Question | Pass |", "|---|---|---|"] + ["| %s | %s | %s |" % (t, paged[t][1], paged[t][2]) for t in order]
    out += ["", "| Batch | Trials |", "|---|---|"]
    for name in ("1", "2", "3", "4", "none"):
        out.append("| %s | %s |" % (name, ", ".join(t for t in order if paged[t][0] == name)))
    return "\n".join(out) + "\n"


def catalog(root: pathlib.Path, read: tuple = None) -> list:
    """What is wrong with section 6, the pages and 6.1's batches, as the check and the table both read them: a table is
    printed only for a catalog the check passes (decision 0249). `read` is what `_read` gave, else it is read here."""
    problems = []
    section, (paged, wrong), (pairs, batches), heads, unread = read or _read(root)
    if section is not None and heads != 1:
        problems.append("%s: %d lines head section 6 as '## 6. ', so no row in it can be read; head it on one line, and "
                        "write any example of the heading another way" % (DESIGN, heads))
    problems += ["%s: %s" % (DESIGN, problem) for problem in unread]
    if section is not None:
        problems += wrong
        # A trial has a page, never a row: a row would be a second question, which a reader could take for the page's.
        for trial in sorted(set(ROW.findall(section)), key=lambda t: (len(t), t)):
            problems.append("%s: %s has a row in section 6; a trial has a page in %s, never a row" % (DESIGN, trial, PAGES))
        # 6.1 names each trial in one batch at most, and all four batches can be read: else a trial in none could not
        # be told from one unread, and the table would mislead.
        for trial in sorted({t for _, t in pairs if len({b for b, u in pairs if u == t}) > 1}, key=lambda t: int(t[2:])):
            problems.append("%s: 6.1 names %s in more than one batch; name it in one" % (DESIGN, trial))
        if batches != {"1", "2", "3", "4"}:
            problems.append("%s: 6.1's four batches cannot all be read as '| **N. ...** | trials | ... |'" % DESIGN)
        # A page's batch is the one 6.1 names it in, where 6.1 still does.
        named = {t: b for b, t in pairs}
        for trial in sorted(t for t in paged if t in named and named[t] != paged[t][0]):
            problems.append("%s: %s's page says Batch: %s, and 6.1 names it in batch %s; make them one"
                            % (DESIGN, trial, paged[trial][0], named[trial]))
    return problems


def _grounding(root: pathlib.Path, valid: dict, problems: list) -> None:
    try:
        listed = rules(root)
    except ValueError as err:
        problems.append("sim/grounding.py: %s" % err)
        return
    read = _read(root)
    paged = None if read[0] is None else set(read[1][0])
    asked = None if read[0] is None else {t: p[1] for t, p in read[1][0].items()}
    if paged is None:
        problems.append("%s cannot be read, so no trial a rule names can be found" % DESIGN)
    else:
        problems += catalog(root, read)
    try:
        quoted = asks(root)
    except ValueError as err:
        problems.append("sim/grounding.py: %s" % err)
        quoted = None
    named = {}
    seen = set()
    for code, rule, trials, fixture, note in listed:
        if not isinstance(code, str) or not CODE.match(code):
            problems.append("sim/grounding.py: %r is not a code" % (code,))
            continue
        if code in seen:
            problems.append("sim/grounding.py: %s is listed twice" % code)
        seen.add(code)
        if not isinstance(rule, str) or not rule:
            problems.append("sim/grounding.py: %s states no rule" % code)
        if not isinstance(trials, tuple) or not all(isinstance(t, str) and TRIAL.match(t) for t in trials):
            problems.append("sim/grounding.py: %s: %r is not a tuple of trials" % (code, trials))
            continue
        named[code] = trials
        for trial in trials if paged is not None else ():
            if trial not in paged:
                problems.append("sim/grounding.py: %s: %s has no page in %s; add its page there first"
                                % (code, trial, PAGES))
                continue
            # A trial a rule names asks it on its page: the rule quotes the words of the page's question that do, so a
            # page that never asked it, or stops asking it, refuses the rule (issue 265).
            quote = (quoted.get(code) or {}).get(trial) if quoted is not None else None
            if quoted is not None and asked is not None and not (
                    isinstance(quote, str) and len(WORD.findall(quote)) >= QUOTED_WORDS and _quoted(quote, asked.get(trial, ""))):
                problems.append("sim/grounding.py: %s: %s's page does not ask it; quote in ASKS the words "
                                "of its question that do, at least %d, or name the trial whose page does"
                                % (code, trial, QUOTED_WORDS))
        # A rule no trial asks names the trial that will, or says in one sentence why none can (issue 190); a rule a
        # trial asks, or a fixture grounds, says nothing more.
        if not trials and fixture is None:
            if not (isinstance(note, str) and note.startswith(ASSUMED) and WORD.search(note[len(ASSUMED):])
                    and not SECOND.search(note[len(ASSUMED):])):
                problems.append("sim/grounding.py: %s: no trial asks this; name the trial whose page will, "
                                "or say in one sentence why none can, '%s...'" % (code, ASSUMED))
        elif note is not None:
            problems.append("sim/grounding.py: %s: a trial asks this, or a fixture grounds it, so it says nothing of "
                            "why none can" % code)
        if fixture is None:
            continue
        # One fixture grounds a rule, or a tuple of them when more than one trial's fixture shows it holds.
        fixtures = fixture if isinstance(fixture, tuple) else (fixture,)
        if not fixtures:
            problems.append("sim/grounding.py: %s: an empty tuple grounds nothing; write None" % code)
        for one in fixtures:
            if not isinstance(one, str) or not one.startswith("trials/"):
                problems.append("sim/grounding.py: %s: %s is not a fixture in trials/" % (code, one))
            elif not (root / one).is_file():
                problems.append("sim/grounding.py: %s: %s does not exist" % (code, one))
            elif one not in valid:
                problems.append("sim/grounding.py: %s: %s is not a valid fixture" % (code, one))
            elif not trials:
                problems.append("sim/grounding.py: %s: no trial asks this; add its page to %s first" % (code, PAGES))
            elif valid[one]["trial"] not in trials:
                problems.append("sim/grounding.py: %s: %s records %s, and %s asks this"
                                % (code, one, valid[one]["trial"], " or ".join(trials)))
    # A quote is of a trial its rule names, and of no other.
    for code, by_trial in sorted((quoted or {}).items(), key=lambda kv: str(kv[0])):
        for trial in sorted(set(by_trial) - set(named.get(code) or ()), key=str):
            problems.append("sim/grounding.py: ASKS quotes %s for %s, which %s; take it out"
                            % (trial, code, "names no such trial" if code in named else "is no rule"))
    # Each world marks the rules it applies: the pull request's in world.py, the issue's in issues.py. Only these two
    # are read, so a mark in any other file counts for nothing.
    marked = set()
    for world in (root / "sim" / name for name in WORLDS):
        applied = set(MARK.findall(world.read_text())) if world.is_file() else set()
        for code in sorted(applied - seen):
            problems.append("sim/%s applies %s, which sim/grounding.py does not list" % (world.name, code))
        marked |= applied
    for code in sorted(seen - marked):
        problems.append("%s is listed in sim/grounding.py and applied nowhere under sim/; mark it "
                        "'# GitHub: %s' where it is applied, or take it out" % (code, code))


def _canary(root: pathlib.Path) -> list:
    """Each file but a document, a fixture, the fixture's schema or the Apps' installation data that names
    the canary, and so could read it. `tools/walk.py` decides which files are this repo's."""
    found = []
    for path in walk.files(root):
        rel = path.relative_to(root)
        exempt = rel.parts[0] in ("docs", "trials") or path.suffix == ".md" or \
            rel.as_posix() in ("schemas/trial.schema.json", "config/apps.json", "schemas/apps.schema.json") or \
            (rel.parts[0] == "examples" and path.name.startswith(("trial", "apps.")))
        if exempt:
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            continue        # not text
        if CANARY in text:
            found.append("%s: names the canary repo; nothing here reads it, and a fixture arrives by pull request"
                         % rel.as_posix())
    return found


def run(root: pathlib.Path = ROOT) -> list:
    problems = []
    try:
        schema = _load(root / "schemas" / "trial.schema.json")
    except (OSError, ValueError) as err:
        return ["schemas/trial.schema.json cannot be read: %s" % err]
    valid = _fixtures(root, schema, problems)
    problems += _examples(root)
    _grounding(root, valid, problems)
    return problems + _canary(root)


def unverified(root: pathlib.Path = ROOT) -> list:
    """Each rule of the fake GitHub that no fixture grounds, as a line `verify` prints."""
    try:
        listed = rules(root)
    except ValueError:
        return []           # run() reports it
    return ["%s: %s (%s)" % (code, rule, "asked by %s, no fixture yet" % ", ".join(trials)
                             if isinstance(trials, tuple) and trials
                             else note if isinstance(note, str) else "no trial asks it")
            for code, rule, trials, fixture, note in listed if fixture is None]


def main(root: pathlib.Path = ROOT) -> int:
    problems = run(root)
    for problem in problems:
        print(problem)
    print("trials: %s" % ("ok" if not problems else "%d problems" % len(problems)))
    return 1 if problems else 0


def front(argv: list, root: pathlib.Path = ROOT) -> int:
    """`python3 -m tools.check_trials`: the check alone; with --table, the pages and their batches as `table` gives them."""
    if argv == ["--table"]:
        try:
            sys.stdout.write(table(root))
            sys.stdout.flush()
        except ValueError as err:
            print(err)
            return 1
        except BrokenPipeError:         # a reader that stopped early, as head does
            sys.stdout = open(os.devnull, "w")
        return 0
    if argv:
        print("usage: python3 -m tools.check_trials [--table]")
        return 1
    return main(root)


if __name__ == "__main__":
    sys.exit(front(sys.argv[1:]))
