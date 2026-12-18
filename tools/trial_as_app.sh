#!/usr/bin/env bash
# What the trial-author App writes for a platform trial (design, section 6: P-1, P-7, P-24, P-28),
# at the Maintainer's own terminal and nowhere else. No session and no workflow runs this.
#
#   bash tools/trial_as_app.sh open KEY REPO BRANCH FILE   # a branch from the default branch, one commit, a pull request
#   bash tools/trial_as_app.sh push KEY REPO PR FILE       # one commit to the head of an open pull request
#   bash tools/trial_as_app.sh threads KEY REPO BRANCH FILE  # as open, then two review threads on FILE (issue 282):
#       the App opens one and resolves it, reading it as itself after; it opens a second, replies to it, deletes the
#       second's first comment, and reads the thread before and after. The Maintainer's own reads follow, in a session.
#
# REPO is the canary, owner/name; any other is refused before the key is used.
# KEY is the path of the App's private key. Only openssl opens it, to sign; this script never
# reads, prints or copies what it holds. FILE is a new file's path in REPO; the commit adds it.
# The script mints one installation token, which no command line ever holds, revokes it before it
# exits, on a failure or a signal too, and keeps in a new scratch directory outside this repo only what
# tools/redact_trial.py let through, with its own words on what it left in finish.log. A closed terminal can signal twice,
# so the first signal stops the run and no later one stops the clean-up (issue 481). It prints that directory first, then the pull request and its head.
# Run it from anywhere in a checkout of this repo, with bash 3.2 or later, curl, openssl, gh, python3.
set -euo pipefail
# Nothing of the shell's environment steers it: no assignment is exported unasked, and no cd looks along CDPATH
# (issue 1215).
set +a
unset CDPATH
set +x
unset GH_DEBUG DEBUG CURL_HOME GODEBUG
# Nor does gh hand its output, GH_TOKEN with it, to a pager the shell names, or read a configuration it points at
# (issue 1300): GH_CONFIG_DIR is set below, to a directory that does not exist.
unset GH_CONFIG_DIR XDG_CONFIG_HOME GH_FORCE_TTY GH_PAGER PAGER
# No credential's name is taken from the environment, where one exported would reach every child, and curl is
# told of no file to write its TLS keys to (issue 1215).
unset SSLKEYLOGFILE token jwt signature minted minting
# REPO could hold a credential too: a repo exported to this shell would carry it to each child (issue 1991), as would
# each of the other arguments (issue 2098).
unset repo action key target file
# Nor does curl go through a proxy, or trust a certificate authority or TLS library, that the shell names, nor does
# openssl, which signs with the App's key, load a configuration or a module the shell names (issue 1288).
unset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY CURL_CA_BUNDLE SSL_CERT_FILE SSL_CERT_DIR CURL_SSL_BACKEND OPENSSL_CONF OPENSSL_CONF_INCLUDE OPENSSL_ENGINES OPENSSL_MODULES
# gh sends GH_TOKEN to the host GH_HOST names, or its configured default: pin it to the host the curl calls use.
export GH_HOST=github.com GH_NO_UPDATE_NOTIFIER=1 GH_PROMPT_DISABLED=1

APP_ID=5363178
APP=combsmith-sf-trial-author
API=https://api.github.com
VERSION=2022-11-28
ACCEPT=application/vnd.github+json

usage() {
    echo "usage: bash tools/trial_as_app.sh open KEY OWNER/REPO BRANCH FILE" >&2
    echo "       bash tools/trial_as_app.sh push KEY OWNER/REPO PR FILE" >&2
    echo "       bash tools/trial_as_app.sh threads KEY OWNER/REPO BRANCH FILE" >&2
    exit 2
}
[ "$#" -eq 5 ] || usage
action=$1 key=$2 repo=$3 target=$4 file=$5
case "$action" in open|push|threads) ;; *) usage ;; esac
case "$repo" in */*/*|/*|*/) usage ;; */*) ;; *) usage ;; esac
case "$file" in ""|/*|*..*|*" "*) echo "FILE is a new path inside REPO, such as trial-notes/p-1.md" >&2; exit 2 ;; esac
if [ "$action" = push ]; then
    case "$target" in ""|*[!0-9]*) usage ;; esac
else
    case "$target" in ""|-*|*" "*|*..*) usage ;; esac
fi
[ -f "$key" ] && [ -r "$key" ] || { echo "no readable file at the key's path" >&2; exit 2; }
for tool in curl openssl gh python3; do
    command -v "$tool" >/dev/null || { echo "$tool is needed" >&2; exit 2; }
done

root=$(CDPATH= cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
[ -f "$root/tools/redact_trial.py" ] || { echo "run the copy of this script in a checkout of software-factory" >&2; exit 2; }
# The shell the token trials share, written once (issue 1494).
. "$root/tools/token_trial.sh"
# A trial runs in the canary (decision 0113): the one repo beyond the Factory's own that config/apps.json installs an
# App on (decision 2066), read under the root this script found, never by the working directory. More than one, or none,
# refuses every REPO. The trial-author App is not in config/apps.json, so its grant alone would let a mistyped REPO
# through. REPO is neither echoed nor handed to another command: a wrong variable could hold a credential.
canary=$(python3 -I -S -c '
import json, sys
apps = json.load(open(sys.argv[1] + "/config/apps.json"))["apps"].values()
repos = {repo for app in apps for repo in app["installed_on"]} - {"combsmith/software-factory"}
if len(repos) != 1:
    sys.exit("trial_as_app: the Apps are installed on %d repos beyond the Factory, not one" % len(repos))
print(repos.pop())
' "$root") || exit 2
if [ "$repo" != "$canary" ]; then
    echo "trial_as_app: REPO is not the canary; a trial runs in the canary alone" >&2
    exit 2
fi
# Its own line: inside the cd, a failed mktemp would be read as the directory this stands in, which the clean-up removes.
made=$(mktemp -d)
out=$(cd "$made" && pwd -P)
case "$out/" in "$root"/*) echo "the scratch directory is inside the repo" >&2; exit 2 ;; esac
# gh reads no configuration: GH_CONFIG_DIR, XDG_CONFIG_HOME or ~/.config/gh could hold an http_unix_socket that sends
# each request, GH_TOKEN with it, to whatever listens there. It is pointed at a directory that does not exist, in this
# run's own, so it reads nothing there and, with GH_TOKEN given, writes nothing there (issue 1300).
export GH_CONFIG_DIR="$out/gh-reads-no-config"

jwt="" token="" n=0 id="" raw="" pushed="" read_head="" minting=""
echo "trial_as_app: OUT is $out"

# The value at a dotted path of the JSON body of a redacted capture.
value() {
    python3 -I -S -c '
import json, sys
text = open(sys.argv[1]).read()
head, gap, body = text.partition("\n\n")
data = json.loads(body if gap else text)
for key in sys.argv[2].split("."):
    data = data[int(key)] if isinstance(data, list) else data[key]
print(data)' "$1" "$2"
}

# A JSON object of the string arguments given as name=value.
object() {
    python3 -I -S -c '
import json, sys
print(json.dumps(dict(arg.split("=", 1) for arg in sys.argv[1:])))' "$@"
}

# The next exchange: what was asked, written down here, never the credential that asked it.
record() {   # CALL WHO BODY [VIA]
    n=$((n + 1))
    id=$(printf '%02d' "$n")
    raw="$out/$id.raw"
    python3 -I -S -c '
import json, sys
call, who, body, version, accept, path, via = sys.argv[1:8]
json.dump({"as": {"kind": "app", "name": who}, "via": via, "call": call,
           "headers": {"accept": accept, "x-github-api-version": version, "authorization": "not recorded"},
           "body": json.loads(body) if body else None}, open(path, "w"), indent=2)' \
        "$1" "$2" "$3" "$VERSION" "$ACCEPT" "$out/$id.request.json" "${4:-rest}"
}

# A raw capture, redacted beside it and then deleted. Only the redaction's report is printed. A capture whose redaction
# fails is deleted unread all the same, since it lies in OUT, which a session reads; its partial clean file goes with it,
# and the failure is said and returned.
redact() {   # RAW
    local failed=0
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$1" 2>&1 > "${1%.raw}.clean") | sed "s|^|$(basename "${1%.raw}"): |" ||
        failed=1
    rm -f "$1"
    if [[ "$failed" -ne 0 ]]; then
        rm -f "${1%.raw}.clean"
        echo "trial_as_app: the redaction of $(basename "${1%.raw}") failed; its capture is deleted unread" >&2
        return 1
    fi
}

# As the App itself, by its JWT: the header goes to curl on its standard input, never as an argument.
as_app() {   # METHOD PATH
    record "$1 /$2" "$APP, by its JWT" ""
    printf 'Authorization: Bearer %s\n' "$jwt" |
        curl -q -sS -i --suppress-connect-headers --max-time 30 --fail-with-body -X "$1" -H @- -H "Accept: $ACCEPT" \
            -H "X-GitHub-Api-Version: $VERSION" "$API/$2" | crlf_off > "$raw"
    redact "$raw"
}

# gh has no deadline of its own, so each gh call runs under this one: a call that runs past 30 seconds is killed and
# fails the run, whose exit trap then revokes the token (issue 1501). Its standard input and output are gh's own.
bounded() {   # COMMAND...
    python3 -I -S -c '
import subprocess, sys
try:
    sys.exit(subprocess.run(sys.argv[1:], timeout=30).returncode)
except subprocess.TimeoutExpired:
    sys.exit("trial_as_app: %s ran past its deadline of 30 seconds" % sys.argv[1])' "$@"
}

# As the App's installation: gh reads the token from its environment, never from an argument.
as_installation() {   # METHOD PATH [BODY]
    record "$1 /$2" "${APP}[bot], by an installation token" "${3:-}"
    if [ -n "${3:-}" ]; then
        printf '%s' "$3" | GH_TOKEN="$token" bounded gh api --include -X "$1" -H "Accept: $ACCEPT" \
            -H "X-GitHub-Api-Version: $VERSION" "$2" --input - | crlf_off > "$raw"
    else
        GH_TOKEN="$token" bounded gh api --include -X "$1" -H "Accept: $ACCEPT" \
            -H "X-GitHub-Api-Version: $VERSION" "$2" | crlf_off > "$raw"
    fi
    redact "$raw"
}

# The review threads of pull request PR, read by GraphQL as the installation: one query naming the repo, so the check
# of the fixture reads which repo it asks of.
THREADS='query($owner: String!, $name: String!, $pr: Int!) { repository(owner: $owner, name: $name) { pullRequest(number: $pr) { reviewThreads(first: 10) { totalCount nodes { id isResolved resolvedBy { login __typename } comments(first: 10) { totalCount nodes { databaseId author { login __typename } body replyTo { databaseId } } } } } } } }'
read_threads() {   # PR
    local owner=${repo%%/*} name=${repo#*/}
    record "POST /graphql (gh api graphql): the review threads of $repo's pull request $1" "${APP}[bot], by an installation token" \
        "$(python3 -I -S -c 'import json, sys; print(json.dumps({"query": sys.argv[1], "variables": {"owner": sys.argv[2], "name": sys.argv[3], "pr": int(sys.argv[4])}}))' "$THREADS" "$owner" "$name" "$1")" graphql
    GH_TOKEN="$token" bounded gh api graphql --include -f query="$THREADS" -f owner="$owner" -f name="$name" -F pr="$1" \
        | crlf_off > "$raw"
    redact "$raw"
}
# Resolve one review thread by its node id: a GraphQL write, recorded as what it was. A fixture holds a GraphQL read
# alone, so the session that builds one from OUT says what this write sent and was answered, in its own analysis.
RESOLVE='mutation($id: ID!) { resolveReviewThread(input: {threadId: $id}) { thread { id isResolved resolvedBy { login __typename } } } }'
resolve_thread() {   # THREAD_ID PR
    record "POST /graphql (gh api graphql): resolveReviewThread, the App's write, on a thread of $repo's pull request $2" \
        "${APP}[bot], by an installation token" \
        "$(python3 -I -S -c 'import json, sys; print(json.dumps({"query": sys.argv[1], "variables": {"id": sys.argv[2]}}))' "$RESOLVE" "$1")" graphql
    GH_TOKEN="$token" bounded gh api graphql --include -f query="$RESOLVE" -f id="$1" | crlf_off > "$raw"
    redact "$raw"
}
# The node id of the one thread, or the database id of its first comment, whose first comment is the App's own, no
# reply, and starts with PREFIX, in the redacted read FILE; it fails unless exactly one thread is so, and unless the id
# has the shape GitHub gives one, so that nothing read from an answer is sent but an id of this App's own thread.
thread_of() {   # FILE PREFIX FIELD
    python3 -I -S -c '
import json, re, sys
text = open(sys.argv[1]).read()
head, gap, body = text.partition("\n\n")
data = json.loads(body if gap else text)
found = []
for node in data["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]:
    first = node["comments"]["nodes"][0] if node["comments"]["nodes"] else {}
    author = first.get("author") or {}
    if (str(first.get("body", "")).startswith(sys.argv[2]) and first.get("replyTo") is None
            and author.get("login") == sys.argv[4] and author.get("__typename") == "Bot"):
        found.append(node["id"] if sys.argv[3] == "thread" else first["databaseId"])
if len(found) != 1:
    sys.exit("%d threads of the App start with %s; one was looked for" % (len(found), sys.argv[2]))
said = str(found[0])
shape = r"PRRT_[A-Za-z0-9_-]{1,100}" if sys.argv[3] == "thread" else r"[1-9][0-9]{0,18}"
if not re.fullmatch(shape, said):
    sys.exit("the id read does not have the shape of one")
print(said)' "$1" "$2" "$3" "$APP"
}

# Revoke the token first, whatever happened; then redact what is left and gather the exchanges.
say() { echo "$*" >> "$out/finish.log"; }

finish() {   # [STATUS]
    status=${1:-$?}
    trap '' HUP INT TERM QUIT PIPE
    # Nothing past here stops at a signal: this shell and curl ignore them, curl is what revokes since gh stops at a TERM
    # whatever it inherits, and a bound keeps a hung revocation from holding a shell nothing can interrupt. The terminal
    # may be gone, so nothing here writes to it until the end: gh and sed are sent nowhere, and the script's own words,
    # which hold no answer of GitHub's, go to finish.log first, so that a token left live is said where OUT is.
    set +e
    exec 3>&1 4>&2 > /dev/null 2>&1
    # bash 3.2 keeps what it could not write to a dead terminal, and hands it to the next command substitution, a capture's
    # name or the revocation's status among them. This writes it away.
    echo
    # A mint GitHub refused issued nothing. Any other that did not end may have: no answer yet, one cut short, or a gateway's.
    if [ -z "$token" ] && [ -n "$minting" ]; then
        case "$(sed -n '1s/^[^ ]* \([0-9]*\).*/\1/p' "$raw" 2>/dev/null)" in
            4*) ;;
            *) say "A TOKEN MAY BE LIVE: the run stopped during its mint, so none was read to revoke; it lapses within the hour" ;;
        esac
    fi
    if [ -n "$token" ]; then
        record "DELETE /installation/token" "${APP}[bot], by an installation token" ""
        printf 'Authorization: Bearer %s\n' "$token" | curl -q -sS -i --suppress-connect-headers --max-time 30 -X DELETE -H @- \
            -H "Accept: $ACCEPT" -H "X-GitHub-Api-Version: $VERSION" "$API/installation/token" | crlf_off > "$raw"
        redact "$raw"
        [ "$(sed -n 1p "$out/$id.clean" 2>/dev/null | cut -d' ' -f2)" = 204 ] ||
            { say "THE TOKEN WAS NOT REVOKED: it lapses within the hour; say so to the session"; status=1; }
    fi
    token="" jwt=""
    unset token jwt
    for left in "$out"/*.raw; do
        [[ -e "$left" ]] && { redact "$left" || { say "trial_as_app: the redaction of $(basename "$left") failed; it is deleted unread"; status=1; }; }
    done
    python3 -I -S -c '
import json, pathlib, sys
out, exchanges = pathlib.Path(sys.argv[1]), []
for asked in sorted(p for p in out.iterdir() if p.name.endswith(".request.json")):
    clean = out / asked.name.replace(".request.json", ".clean")
    text = clean.read_text() if clean.exists() else ""
    head, gap, body = text.partition("\n\n")
    lines = head.splitlines() if gap else []
    body = body if gap else text
    status = lines[0].split()[1] if lines and len(lines[0].split()) > 1 else None
    headers = {}
    for line in lines[1:]:
        name, _, said = line.partition(":")
        headers[name.strip().lower()] = said.strip()
    try:
        body = json.loads(body) if body.strip() else None
    except ValueError:
        pass
    exchanges.append({"request": json.load(open(str(asked))),
                      "response": {"status": int(status) if status and status.isdigit() else status,
                                   "headers": headers, "body": body}})
json.dump({"exchanges": exchanges}, open(str(out / "exchanges.unchecked.json"), "w"), indent=2)' "$out"
    redact_json="$out/exchanges.unchecked.json"
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$redact_json" > "$out/exchanges.json") 2> /dev/null ||
        { say "trial_as_app: the redaction of the exchanges failed"; status=1; }
    rm -f "$redact_json"
    cat "$out/finish.log" >&4
    exec 1>&3 2>&4 3>&- 4>&-
    echo "Done, status $status. Give the session this directory; it reads only finish.log, exchanges.json and the .clean files:"
    echo "  $out"
    exit "$status"
}
# The second line is unlike the other scripts' (issue 481). A closed terminal's second hangup must find this one's clean-up
# already deaf to it, and bash left to die by one dies at the second before the exit trap is under way. It runs the clean-up
# itself, for an `exit` here on a signal as the exit trap starts would end the shell with nothing revoked. What runs in the
# foreground has these at their defaults, so it stops at the same signal and this trap is not kept waiting.
trap finish EXIT
trap "trap '' HUP INT TERM QUIT PIPE; trap - EXIT; finish 130" HUP INT TERM QUIT PIPE

# The App's JWT, ten minutes at most, signed by openssl from the key's path.
if ! jwt=$(app_jwt "$APP_ID" "$key"); then
    echo "trial_as_app: openssl could not sign a JWT with the key given; no token was asked for with it" >&2
    exit 1
fi

as_app GET "repos/$repo/installation"
installation=$(value "$out/$id.clean" id)

# The token, minted for the canary alone and the grant the trial uses, never the installation's every repo (issue 2098):
# python keeps it apart from what is written, and hands it to this shell alone.
GRANT='{"contents":"write","metadata":"read","pull_requests":"write"}'
mint=$(python3 -I -S -c '
import json, sys
print(json.dumps({"repositories": [sys.argv[1]], "permissions": json.loads(sys.argv[2])}))' "${canary#*/}" "$GRANT")
record "POST /app/installations/$installation/access_tokens" "$APP, by its JWT" "$mint"
minting=1
token=$(printf 'Authorization: Bearer %s\n' "$jwt" |
    curl -q -sS -i --suppress-connect-headers --max-time 30 --fail-with-body -X POST -H @- -H "Accept: $ACCEPT" -H "X-GitHub-Api-Version: $VERSION" \
        -H "Content-Type: application/json" --data-binary "$mint" "$API/app/installations/$installation/access_tokens" |
    python3 -I -S -c '
import json, re, sys

def once(pairs):
    # A member named twice says two things, and what is written keeps the last alone for the grant check (issue 2098).
    if len({name for name, _ in pairs}) != len(pairs):
        raise ValueError("a member named twice")
    return dict(pairs)

text = sys.stdin.read().replace("\r\n", "\n")
# The headers are the block of the last status line: a proxy prints its own "Connection established" block before
# the one from GitHub, and GitHub prints an empty list in its JSON across a blank line, so neither the first blank
# line nor the last ends the headers.
starts = [m.start(1) for m in re.finditer(r"(?:\A|\n\n)(HTTP/[0-9.]+ [0-9]{3})", text)]
cut = text.find("\n\n", starts[-1]) if starts else -1
head, body = (text[starts[-1]:cut], text[cut + 2:]) if cut >= 0 else (text, "")
data = None
if not starts:
    head = "(no status line)"   # what came back cannot be told from a head, so none of it is kept as one
elif cut < 0:
    head = text[starts[-1]:].split("\n", 1)[0]     # no blank line ends the head: its status line alone is kept
else:
    try:
        data = json.loads(body, object_pairs_hook=once)
    except ValueError:
        pass
# Only an object whose token is a string is read as the answer GitHub gives; anything else is kept as nothing.
if not isinstance(data, dict) or not isinstance(data.get("token", ""), str):
    data = None
token = data.pop("token", "") if data is not None else ""
if data is None:
    # An answer that is not JSON, one cut short or with no status line among them, is never written, since a token
    # may be in it. A token is found by its field alone and handed on, so the exit trap revokes it; the run stops.
    found = re.search(r"\"token\"\s*:\s*\"([^\"]+)\"", text)
    token = found.group(1) if found else ""
with open(sys.argv[1], "w") as kept:
    kept.write(head + "\n\n" + (json.dumps(data) if data is not None else "(an answer that is not JSON, not kept)"))
sys.stdout.write(token)
if data is None:
    sys.stderr.write("trial_as_app: the mint was answered with what is not its JSON; " + (
        "the token found in it is revoked as the script stops\n" if token else
        "if a token was minted it was not revoked, and expires within an hour\n"))
    sys.exit(3)' "$raw")
# A token not exactly as asked writes nothing: the exit trap revokes it. The answer is read before its redaction, which
# drops a permission whose name reads as a credential's, such as secrets.
as_asked=1
sed '1,/^$/d' "$raw" | granted_as_asked /dev/null "$GRANT" "$canary" || as_asked=0
minting=""
redact "$raw"
jwt=""
[ -n "$token" ] || { echo "no installation token was read: if one was minted it was not revoked, and expires within an hour" >&2; exit 1; }
[ "$as_asked" = 1 ] ||
    { echo "trial_as_app: the token minted is not for the canary alone with the grant asked; it is revoked as the script stops" >&2; exit 1; }

as_installation GET installation/repositories

content=$(printf 'A platform trial: this file was added by the trial-author App, through %s.\n' "$action" | openssl base64 -A)
if [ "$action" = open ] || [ "$action" = threads ]; then
    branch=$target
    as_installation GET "repos/$repo"
    base=$(value "$out/$id.clean" default_branch)
    as_installation GET "repos/$repo/git/ref/heads/$base"
    sha=$(value "$out/$id.clean" object.sha)
    as_installation POST "repos/$repo/git/refs" "$(object "ref=refs/heads/$branch" "sha=$sha")"
    as_installation PUT "repos/$repo/contents/$file" \
        "$(object "message=Trial: $file, added by the trial-author App" "content=$content" "branch=$branch")"
    pushed=$(value "$out/$id.clean" commit.sha)
    as_installation POST "repos/$repo/pulls" "$(object "title=Trial: $branch, opened by the trial-author App" \
        "head=$branch" "base=$base" "body=A platform trial. It is approved by the machine user alone, and read.")"
    pr=$(value "$out/$id.clean" number)
else
    pr=$target
    as_installation GET "repos/$repo/pulls/$pr"
    [ "$(value "$out/$id.clean" head.repo.full_name)" = "$repo" ] || { echo "the pull request's head is not in $repo" >&2; exit 1; }
    [ "$(value "$out/$id.clean" state)" = open ] || { echo "pull request $pr is not open" >&2; exit 1; }
    branch=$(value "$out/$id.clean" head.ref)
    as_installation PUT "repos/$repo/contents/$file" \
        "$(object "message=Trial: $file, pushed by the trial-author App" "content=$content" "branch=$branch")"
    pushed=$(value "$out/$id.clean" commit.sha)
fi
# GitHub moves a pull request's head after the push that moves it, so the head is read until it is the commit the
# push made, a few times, and said as it was last read.
for attempt in 1 2 3 4 5; do
    as_installation GET "repos/$repo/pulls/$pr"
    read_head=$(value "$out/$id.clean" head.sha)
    [[ "$read_head" = "$pushed" ]] && break
    if [[ "$attempt" -lt 5 ]]; then sleep 2; fi
done
echo "Pull request $pr, branch $branch, head $read_head"
[[ "$read_head" = "$pushed" ]] || echo "trial_as_app: the push made $pushed, and the pull request still read $read_head" >&2

if [ "$action" = threads ]; then
    # The first thread: the App opens it, resolves it, and reads it as itself.
    as_installation POST "repos/$repo/pulls/$pr/reviews" "$(python3 -I -S -c 'import json, sys; print(json.dumps({"event": "COMMENT", "body": "A platform trial (issue 282): the first review thread, which the App resolves.", "comments": [{"path": sys.argv[1], "line": 1, "side": "RIGHT", "body": "Trial thread 1: the App resolves it."}]}))' "$file")"
    read_threads "$pr"
    thread=$(thread_of "$out/$id.clean" "Trial thread 1" thread)
    resolve_thread "$thread" "$pr"
    read_threads "$pr"
    # The second thread: the App opens it and replies to it, then deletes its first comment, reading it before and after.
    as_installation POST "repos/$repo/pulls/$pr/reviews" "$(python3 -I -S -c 'import json, sys; print(json.dumps({"event": "COMMENT", "body": "A platform trial (issue 282): the second review thread, whose first comment is deleted.", "comments": [{"path": sys.argv[1], "line": 1, "side": "RIGHT", "body": "Trial thread 2: its first comment is deleted."}]}))' "$file")"
    read_threads "$pr"
    first=$(thread_of "$out/$id.clean" "Trial thread 2" comment)
    as_installation POST "repos/$repo/pulls/$pr/comments/$first/replies" "$(object "body=Trial thread 2: a reply, which should stay.")"
    read_threads "$pr"
    as_installation DELETE "repos/$repo/pulls/comments/$first"
    read_threads "$pr"
    echo "Two review threads on pull request $pr; the session reads them as the Maintainer, then closes it."
fi

# The exit trap revokes the token, the one revocation there is, on a run that ends well too.
