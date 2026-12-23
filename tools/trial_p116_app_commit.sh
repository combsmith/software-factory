#!/bin/sh
# Trial P-116, issue 2397: what GitHub records on a commit an App's installation token makes through the git data API,
# POST /repos/{repo}/git/commits with only message, tree and parents in the body, as adapters/push.py's make_commit sends
# it, and what it records when the commit is read back; and the pull request that App then opens from a branch at it,
# for the Maintainer to put through the canary's merge queue (decisions 0041, 0087, 0102).
#
#   tools/trial_p116_app_commit.sh [--keep-raw] OUT TRIAL_AUTHOR_KEY REPO BRANCH FILE
#   --keep-raw, given first, keeps the raw answers in a private scratch directory and says where; delete it once read.
#
# The Maintainer runs it at his own terminal, from anywhere; no session runs it, since it mints a credential.
# OUT is a directory that does not exist yet, outside this repo. TRIAL_AUTHOR_KEY is the path of the trial-author App's
# private key file, which only openssl reads: what an installation token records on a commit is the same for any App,
# so this App answers for every Role's, and no other App is granted anything for it. REPO is the canary, owner/name, the
# one repo beyond the Factory's own that config/apps.json installs an App on; BRANCH is a new branch's name in it, and
# FILE a new file's path, which the commit adds. Needs curl, git, openssl and python3, and no other login.
#
# The pass condition, written before the run (trials/P-116.md):
#   pass: the commit, as POST git/commits answers it and as GET git/commits/{sha} reads it back, names the trial-author
#   App's bot as both author and committer: name exactly the pull request's user.login, combsmith-sf-trial-author[bot],
#   and email exactly <id>+combsmith-sf-trial-author[bot]@users.noreply.github.com, <id> being that pull request's
#   user.id, whose user.type is Bot; its verification is recorded as GitHub gives it. A committer of GitHub
#   <noreply@github.com> fails it, and the shape ruled for issue 2397 goes back to the Solution Architect.
#   fail otherwise. The qa-lead App's own login and id are not asked here: the check reads them live, from the opener.
#   The queue's half, who the merge queue's head and squash commits name, is the Maintainer's to run after, through the queue.
#
# Once: sign a JWT with the key; mint a token for the trial-author App's installation that P-39 found
# (trials/P-39.grants.json), on REPO alone, narrowed to contents: write, metadata: read and pull_requests: write; read main's head and
# its tree; make a blob, a tree, and the commit; read the commit back; make BRANCH at it; open a pull request from
# BRANCH to main; and revoke the token, recording the revocation's status. A token or a JWT is held in a shell variable
# only, reaches curl on its standard input, and is never printed, logged or written to a file. Each response is
# captured in a scratch directory outside the repo, redacted there by tools/redact_trial.py, and deleted; OUT receives
# only the redacted response (clean-N), what was asked (requests.json) and when the run started (ran_at). A call GitHub
# answers with any status but the one it was asked for stops the run, kept with its status. A session then builds the
# fixture from OUT alone.
# FILE is not checked against main's tree, by ruling: a path that exists there, a file or a folder, is replaced.
# OUT may also hold finish.log, the script's own words alone on a token that may be live (issue 1338).
#
# A mint that curl fails or GitHub refuses, or a revocation that does not return 204, stops the script with a
# non-zero exit; a refused mint shows its status and GitHub's answer, redacted, and a token that may be live is told
# to the Maintainer.
set -eu
# Nothing of the shell's environment steers it: no assignment is exported unasked, and no cd looks along CDPATH
# (issue 1215).
set +a
unset CDPATH
set +x

keep=""  # --keep-raw, first, keeps the raw answers for a person to read (issue 1215)
[ "${1:-}" != --keep-raw ] || { keep=1; shift; }
if [ "$#" -ne 5 ]; then
    echo "usage: tools/trial_p116_app_commit.sh [--keep-raw] OUT TRIAL_AUTHOR_KEY REPO BRANCH FILE" >&2
    exit 2
fi
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/.." && pwd -P)
# The shell the token trials share, written once (issue 1494).
. "$root/tools/token_trial.sh"
if [ -e "$1" ] || [ -L "$1" ]; then
    echo "trial_p116_app_commit: $1 exists; name a new directory" >&2
    exit 2
fi
# OUT is read as the file system resolves it, every link and .. followed, before it is held to be outside the repo.
if ! parent=$(near=$(dirname -- "$1") && CDPATH= cd -P -- "$near/." 2>/dev/null && pwd -P); then
    echo "trial_p116_app_commit: the directory that would hold $1 does not exist; make it first" >&2
    exit 2
fi
out=$parent/$(basename -- "$1")
case "$out/" in "$root"/*)
    echo "trial_p116_app_commit: $out is inside the repo; name a directory outside it" >&2
    exit 2 ;;
esac
# OUT's parent, and each directory above it, is root's or this user's, and no other user can write to it unless it is
# sticky: in any other, another user could rename OUT once it is made and put a link where it was (issue 367). A find
# that fails says nothing, and is refused as such.
uid=$(id -u)
above=$parent
while :; do
    found=$(find "$above" -maxdepth 0 \( ! -user 0 ! -user "$uid" -o \( -perm -0020 -o -perm -0002 \) ! -perm -1000 \) -print) ||
        found="find failed"
    # find -perm does not see an ACL: ls -e on macOS says what one allows; elsewhere ls's + says one is there, unread.
    if listed=$(ls -lde "$above" 2>/dev/null); then
        if printf '%s\n' "$listed" | sed 1d | grep -Eq ' allow .*(add_file|add_subdirectory|delete|write|chown)'; then found="an ACL"; fi
    elif listed=$(ls -ld "$above"); then
        case "$listed" in ??????????+*) found="an ACL" ;; esac
    else
        found="ls failed"
    fi
    if [ -n "$found" ]; then
        echo "trial_p116_app_commit: $above is another user's, or can be written by other users and is not sticky, or an ACL may let them; name a directory" \
            "under one only you can write to" >&2
        exit 2
    fi
    [ "$above" = / ] && break
    above=$(dirname -- "$above")
done
key=$2
if [ ! -r "$key" ]; then
    echo "trial_p116_app_commit: cannot read the key file $key" >&2
    exit 2
fi
repo=$3 branch=$4 file=$5
# A repo, a branch and a file are each one word of the shapes GitHub allows, so none reaches a URL or a body as anything
# else, and none names what is there already: a branch under refs/heads alone, a file inside the repo.
case "$repo" in
    */*/*|/*|*/|-*|*[!A-Za-z0-9._/-]*) echo "trial_p116_app_commit: $repo is not owner/name" >&2; exit 2 ;;
    */*) ;;
    *) echo "trial_p116_app_commit: $repo is not owner/name" >&2; exit 2 ;;
esac
# Nor a name like the merge queue's own branches, which the trial reads after, nor one any part of which starts with a dot.
case "$branch" in
    ""|-*|/*|*/|*..*|*//*|*.lock|*[!A-Za-z0-9._/-]*|main|HEAD|refs/*|gh-readonly-queue/*|.*|*/.*) echo "trial_p116_app_commit: $branch is not a new branch's name" >&2; exit 2 ;;
esac
# And git's own rule for a branch's name, asked locally, so a name GitHub would refuse stops the run before any write.
if ! git check-ref-format --branch "$branch" > /dev/null 2>&1; then
    echo "trial_p116_app_commit: $branch is not a new branch's name" >&2
    exit 2
fi
# No part of FILE starts with a dot, so it names nothing under .git or .github, nor ./ itself.
case "$file" in
    ""|-*|/*|*/|*..*|*//*|.*|*/.*|*[!A-Za-z0-9._/-]*) echo "trial_p116_app_commit: $file is not a new file's path inside REPO" >&2; exit 2 ;;
esac

API=https://api.github.com
VERSION="X-GitHub-Api-Version: 2022-11-28"
ACCEPT="Accept: application/vnd.github+json"
# The raw answers are kept outside the repo, as OUT is: a TMPDIR inside it, or a link into it, is refused.
# The template names TMPDIR itself: macOS's mktemp -d alone does not always read it.
# Its own line: inside the cd, a failed mktemp would be read as the directory this stands in, which the clean-up removes.
made=$(mktemp -d "${TMPDIR:-/tmp}/trial-p116.XXXXXX")
scratch=$(cd "$made" && pwd -P)
case "$scratch/" in "$root"/*)
    rmdir "$made"
    echo "trial_p116_app_commit: the scratch directory $scratch is inside the repo; set TMPDIR outside it" >&2
    exit 2 ;;
esac
# The exit trap deletes it however the run ends, and drop each raw answer once redacted; --keep-raw keeps both.
drop() { [ -n "$keep" ] || rm -f -- "$@"; }
# No credential's name is taken from the environment, where one exported would reach every child, and curl is
# told of no file to write its TLS keys to (issue 1215).
unset SSLKEYLOGFILE token jwt signature minted minting
# Nor does curl go through a proxy, or trust a certificate authority or TLS library, that the shell names, nor does
# openssl, which signs with the App's key, load a configuration or a module the shell names (issue 1288).
unset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY CURL_CA_BUNDLE SSL_CERT_FILE SSL_CERT_DIR CURL_SSL_BACKEND OPENSSL_CONF OPENSSL_CONF_INCLUDE OPENSSL_ENGINES OPENSSL_MODULES
token=""
# A token that may be live is noted in OUT's finish.log, for a terminal gone by then, and told on the terminal: the
# script's own words alone, no fixture's, noted first and only once this run has made OUT (issue 1245).
noted=""
note() { [ -z "$noted" ] || printf '%s\n' "$*" >> "$out/finish.log" || true; }
live() { note "$*"; echo "$*" >&2; }

revoke() {
    printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -o /dev/null -w '%{http_code}' -X DELETE -H @- \
        -H "$ACCEPT" -H "$VERSION" "$API/installation/token"
}

failed=""  # a revocation noted as failed, for a later one that succeeds to undo (issue 1338)
unrevoked() {
    failed=1
    live "trial_p116_app_commit: $1: its revocation returned $2, not 204. The token may be live for up to an hour;" \
        "no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation, or it" \
        "lapses on its own within the hour."
}

# A token in an answer that may be cut short: the first "token" field's value, found without parsing the whole.
# It is read as bytes, so an answer cut inside a character still gives up its token (issue 502).
token_in() {
    printf '%s\n' "$1" | python3 -I -S -c '
import re, sys
found = re.search(r"\"token\"\s*:\s*\"([^\"]+)\"", sys.stdin.buffer.read().decode("utf-8", "replace"))
print(found.group(1) if found else "")' 2>/dev/null || true
}

finish() {
    # Deaf from here on: a second signal, as a closed terminal sends, must not cut the revocation short, nor a reader
    # of its output gone, nor a write that fails stop what is left (issue 1215).
    trap '' HUP INT TERM QUIT PIPE
    set +e
    if [ -z "$token" ] && [ -n "${minted:-}" ]; then
        token=$(token_in "$minted")
        minted=""
    fi
    if [ -n "$token" ]; then
        last=$(revoke || true)
        if [ "$last" = 204 ] && [ -n "$failed" ]; then
            # A failure noted before is undone in the note too, so OUT asks for no revocation made since.
            live "trial_p116_app_commit: stopped with a token live; revoking it returned 204, so it is revoked after all."
        else
            echo "trial_p116_app_commit: stopped with a token live; revoking it returned $last" >&2
            [ "$last" = 204 ] || unrevoked "the token live when the script stopped" "$last"
        fi
        token=""
    elif [ -n "${minting:-}" ]; then
        # Stopped while the mint was asked: its answer never came back here, and GitHub may have minted one (issue 1215).
        live "trial_p116_app_commit: stopped while a token was being minted; GitHub may have minted one, live for up to" \
            "an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation."
    fi
    [ -n "$keep" ] || rm -rf "$scratch"
    [ -z "$keep" ] || printf '%s: the raw answers are kept in %s, as --keep-raw asked; delete it once read\n' trial_p116_app_commit "$scratch" >&2
}
trap finish EXIT
trap "trap '' HUP INT TERM QUIT PIPE; exit 1" HUP INT TERM QUIT PIPE

# The trial-author App's name, id and installation, as P-39's first reads give them. It is not in config/apps.json, so
# its grant alone would let a mistyped REPO through: REPO must be the canary, the one repo beyond the Factory's own that
# the data installs an App on (decision 0113); more than one, or none, refuses every REPO.
ids=$(cd "$root" && python3 -I -S -c '
import json, sys
apps = json.load(open("config/apps.json"))["apps"].values()
repos = {repo for app in apps for repo in app["installed_on"]} - {"combsmith/software-factory"}
if len(repos) != 1 or sys.argv[1] not in repos:
    sys.exit("trial_p116_app_commit: %s is not the canary; a trial runs in the canary alone" % sys.argv[1])
fixture = json.load(open("trials/P-39.grants.json"))
read = [e for e in fixture["exchanges"] if e["request"]["call"] == "GET /orgs/combsmith/installations"]
found = [i for i in read[0]["response"]["body"]["installations"] if i["app_slug"] == "combsmith-sf-trial-author"]
if len(found) != 1:
    sys.exit("trial_p116_app_commit: P-39 found %d installations of the trial-author App, not one" % len(found))
numbers = [found[0][key] for key in ("app_id", "id")]
if any(type(number) is not int or number < 1 for number in numbers):
    sys.exit("trial_p116_app_commit: P-39 gives the trial-author App an id or installation that is not a number")
print(found[0]["app_slug"], *numbers, sys.argv[1].split("/")[1])
' "$repo")
# shellcheck disable=SC2086  # the four words are split on purpose
set -f
set -- $ids
set +f
if [ "$#" != 4 ]; then
    echo "trial_p116_app_commit: P-39 gives the trial-author App other than one slug, id and installation" >&2
    exit 2
fi
slug=$1 app_id=$2 installation=$3 name=$4
# Each id reaches the JWT or the mint's URL: whole digits, or the run stops before it signs.
for id in "$app_id" "$installation"; do
    case "$id" in
        ""|0*|*[!0-9]*) echo "trial_p116_app_commit: P-39 gives the trial-author App an id or installation that is not a number" >&2; exit 2 ;;
    esac
done

# OUT is made here, by this script alone and for its user alone: one made since it was found absent is refused,
# never written into, since what is in it may be a link to a file this run would overwrite.
if ! mkdir -m 700 "$out"; then
    echo "trial_p116_app_commit: $out could not be made new by this run (made since, or refused); name a new directory" >&2
    exit 2
fi
noted=1
date -u +%Y-%m-%dT%H:%M:%SZ > "$out/ran_at"
asked=""
n=0

# One call with the live token: the redacted answer goes to OUT as clean-N, and what was asked to requests.json, which
# is written again after each call, so a run stopped part way says what it asked. A call answered with any status but
# WANTED stops the run, its answer kept: the exit trap revokes the token. A BODY is JSON this script made, never a value
# of the shell's, and reaches curl as an argument: it holds no credential.
call_one() {   # WANTED METHOD PATH [BODY]
    n=$((n + 1))
    read_ok=1
    # curl is the last command of the pipeline, so its exit is the pipeline's; nothing after it hides a failure.
    case "$2:${4:+body}" in GET:|POST:body) ;; *) echo "trial_p116_app_commit: $2 /$3 is not a call this script makes" >&2; exit 1 ;; esac
    if [ -n "${4:-}" ]; then
        printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -i --suppress-connect-headers -X "$2" -H @- -H "$ACCEPT" \
            -H "$VERSION" -H "Content-Type: application/json" --data-binary "$4" "$API/$3" > "$scratch/crlf-$n" || read_ok=0
    else
        printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -i --suppress-connect-headers -H @- -H "$ACCEPT" -H "$VERSION" \
            "$API/$3" > "$scratch/crlf-$n" || read_ok=0
    fi
    crlf_off < "$scratch/crlf-$n" > "$scratch/raw-$n"
    rm -f "$scratch/crlf-$n"
    # The last head's status: an interim answer comes first and is no answer to this read.
    status=$(head_status "$scratch/raw-$n")
    if [ "$read_ok" = 0 ] || [ -z "$status" ]; then
        drop "$scratch/raw-$n"
        # A curl that failed, or a whole answer whose status line cannot be read, as a proxy's odd answer may be.
        why="curl failed"
        [ "$read_ok" = 0 ] || why="curl answered, but its status line could not be read"
        echo "trial_p116_app_commit: $2 /$3: $why; nothing of it reaches OUT" >&2
        exit 1
    fi
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$scratch/raw-$n" > "$out/clean-$n") 2> "$out/redacted-$n"
    drop "$scratch/raw-$n"
    asked="$asked{\"n\": $n, \"as\": \"${slug}[bot]\", \"narrowed_to\": \"$GRANTED\", \"call\": \"$2 /$3\","
    asked="$asked \"body\": ${4:-null}, \"status\": $status},"
    printf '[%s]\n' "${asked%,}" > "$out/requests.json"
    echo "$2 /$3: $status"
    if [ "$status" != "$1" ]; then
        echo "trial_p116_app_commit: $2 /$3 answered $status, not $1; the run stops here, its answer kept in clean-$n" >&2
        exit 1
    fi
}

# The value at a dotted path of the JSON body of clean-N, held to SHAPE whole: nothing read from an answer is sent on
# but a value of the shape GitHub gives one, so no answer steers a later call. One that is not so stops the run.
field_of() {   # N PATH SHAPE
    (cd "$root" && python3 -I -S -c '
import json, re, sys
text = open(sys.argv[1]).read()
head, gap, body = text.partition("\n\n")
try:
    data = json.loads(body if gap else text)
    for name in sys.argv[2].split("."):
        data = data[int(name)] if isinstance(data, list) else data[name]
except (ValueError, KeyError, IndexError, TypeError):
    sys.exit("trial_p116_app_commit: clean-%s holds no %s" % (sys.argv[4], sys.argv[2]))
said = str(data)
if isinstance(data, bool) or not re.fullmatch(sys.argv[3], said):
    sys.exit("trial_p116_app_commit: the %s in clean-%s does not have the shape of one" % (sys.argv[2], sys.argv[4]))
print(said)' "$out/clean-$1" "$2" "$3" "$1")
}
SHA='[0-9a-f]{40}'

# A JSON object of what this script asks, made by python from its own words and values of a shape held above.
body_of() {   # KIND VALUE...
    python3 -I -S -c '
import json, sys
kind, values = sys.argv[1], sys.argv[2:]
if kind == "blob":
    made = {"content": "Trial P-116 (issue 2397): a file the trial-author App adds by the git data API.\n", "encoding": "utf-8"}
elif kind == "tree":
    made = {"base_tree": values[0], "tree": [{"path": values[1], "mode": "100644", "type": "blob", "sha": values[2]}]}
elif kind == "commit":
    # As adapters/push.py make_commit sends it: message, tree and parents alone, so GitHub writes the author.
    made = {"message": "trial P-116: a commit made by an App installation token, no author given", "tree": values[0],
            "parents": [values[1]]}
elif kind == "ref":
    made = {"ref": "refs/heads/" + values[0], "sha": values[1]}
else:
    made = {"title": "trial P-116: the merge queue half of issue 2397", "head": values[0], "base": "main",
            "body": "Trial P-116. Opened by the trial-author App from a commit it made by the git data API, for the"
                    " Maintainer to put through the merge queue and read who its head and squash commits name."}
print(json.dumps(made, sort_keys=True))' "$@"
}

# What the token is narrowed to: the git data writes and the pull request, nothing else of the installation's grant.
GRANTED="contents: write, metadata: read, pull_requests: write"
# metadata: read is asked too, since GitHub adds it to every installation token (adapters/identity.py).
PERMISSIONS='{"contents":"write","metadata":"read","pull_requests":"write"}'

# A token for the trial-author App's installation, narrowed to PERMISSIONS, each call made with it, then revoked.
with_token() {
    if ! jwt=$(app_jwt "$app_id" "$key"); then
        echo "trial_p116_app_commit: openssl could not sign a JWT with the key given; no token was asked for with it" >&2
        exit 1
    fi
    # GitHub's answer and its status are held in a variable, never a file, since a minted token is in the answer.
    # curl's own exit code comes last: a transfer that failed is never trusted, however whole its answer reads.
    minting=1
    minted=$(printf 'Authorization: Bearer %s\n' "$jwt" | curl -q --max-time 30 -sS -w '\n%{http_code}' -X POST -H @- -H "$ACCEPT" \
        -H "$VERSION" -d "{\"repositories\":[\"$name\"],\"permissions\":$PERMISSIONS}" \
        "$API/app/installations/$installation/access_tokens" && printf '\n0' || printf '\n%s' "$?")
    jwt=""
    minted_exit=$(printf '%s\n' "$minted" | tail -n 1)
    minted=$(printf '%s\n' "$minted" | sed '$d')
    minted_status=$(printf '%s\n' "$minted" | tail -n 1)
    # Three whole digits, or none: a last line curl did not write is the answer's (issue 1245).
    case "$minted_status" in [0-9][0-9][0-9]) ;; *) minted_status="" ;; esac
    token=$(printf '%s\n' "$minted" | sed '$d' | python3 -I -S -c '
import json, sys
answer = json.load(sys.stdin)
print(answer.get("token") or "" if isinstance(answer, dict) else "")' 2>/dev/null || true)
    if [ "$minted_status" = 201 ] && { [ -z "$token" ] || [ "$minted_exit" != 0 ]; }; then
        # GitHub minted a token and its answer could not be read whole, or curl said the transfer failed: the token
        # may be live. It is revoked if it
        # can be found in what came back, and the Maintainer is told either way; nothing of the answer is kept.
        token=$(token_in "$minted")
        minted=""
        if [ -n "$token" ]; then
            revoked=$(revoke || true)
            # A revocation that fails leaves the token set, for the exit trap to try once more (issue 1399).
            if [ "$revoked" = 204 ]; then token=""; else unrevoked "a token, narrowed to $GRANTED, whose answer was cut short" "$revoked"; fi
        else
            live "trial_p116_app_commit: $slug: GitHub minted a token, narrowed to $GRANTED, and its answer was cut short; the" \
                "token may be live for up to an hour; no one holds it to revoke, so to end it sooner the" \
                "Maintainer suspends the App's installation."
        fi
        minting=""
        echo "trial_p116_app_commit: $slug: nothing read, and nothing of the answer kept." >&2
        exit 1
    fi
    if [ "$minted_status" != 201 ] && [ -z "$token" ]; then
        token=$(token_in "$minted")    # a refusal cut short may hold one all the same; the trap revokes it
    fi
    if [ "$minted_status" != 201 ] && [ -n "$token" ]; then
        # A token the refusal carried all the same is left set, for the exit trap to revoke; its answer is not shown.
        minted=""
        echo "trial_p116_app_commit: $slug: the mint answered ${minted_status:-none} and held a token all the same;" \
            "nothing read, and the token is revoked as the script stops." >&2
        exit 1
    fi
    if [ "$minted_status" != 201 ]; then
        # No token came back, so the answer is GitHub's error: it is redacted before it is shown, and never written
        # to a file.
        # A 4xx refusal minted nothing; any other answer with no token (000, a 5xx) may have (issue 1245).
        case "$minted_status" in
            4??) minting="" refused="no token narrowed to $GRANTED was minted (status $minted_status)" ;;
            *) refused="the mint answered ${minted_status:-none} with no token, and GitHub may have minted one, live for up to an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation" ;;
        esac
        [ -z "$minting" ] || note "trial_p116_app_commit: $slug: $refused"
        echo "trial_p116_app_commit: $slug: $refused;" \
            "GitHub answered, redacted:" >&2
        if shown=$(printf '%s\n' "$minted" | sed '$d' | (cd "$root" && python3 -I -S "$root/tools/redact_trial.py") 2>/dev/null); then
            printf '%s\n' "$shown" >&2
        else
            echo "(an answer the redaction could not read, so it is not shown)" >&2
        fi
        minted="" minting=""
        exit 1
    fi
    # What GitHub granted, held to what was asked before any call: a token of other access makes no write, and is
    # revoked as the script stops (issue 1028).
    same=1
    printf '%s\n' "$minted" | sed '$d' | granted_as_asked "$out/token.json" "$PERMISSIONS" "$repo" || same=0
    minted="" minting=""
    if [ "$same" = 0 ]; then
        echo "trial_p116_app_commit: $slug: the mint answered other access than was asked, kept in $out/token.json;" \
            "nothing asked with it, the token is revoked as the script stops, and the trial fails." >&2
        exit 1
    fi
    call_one 200 GET "repos/$repo/git/ref/heads/main"
    base=$(field_of "$n" object.sha "$SHA")
    call_one 200 GET "repos/$repo/git/commits/$base"
    base_tree=$(field_of "$n" tree.sha "$SHA")
    # Each body on its own line: a body_of that failed inside an argument would be lost, and stop nothing.
    asks=$(body_of blob)
    call_one 201 POST "repos/$repo/git/blobs" "$asks"
    blob=$(field_of "$n" sha "$SHA")
    asks=$(body_of tree "$base_tree" "$file" "$blob")
    call_one 201 POST "repos/$repo/git/trees" "$asks"
    tree=$(field_of "$n" sha "$SHA")
    # The commit itself, fact 1 of the trial: what this answer and the read after it name as author and committer.
    asks=$(body_of commit "$tree" "$base")
    call_one 201 POST "repos/$repo/git/commits" "$asks"
    commit=$(field_of "$n" sha "$SHA")
    call_one 200 GET "repos/$repo/git/commits/$commit"
    field_of "$n" sha "$commit" > /dev/null    # the read names the commit just made, or the run stops
    asks=$(body_of ref "$branch" "$commit")
    call_one 201 POST "repos/$repo/git/refs" "$asks"
    asks=$(body_of pull "$branch")
    call_one 201 POST "repos/$repo/pulls" "$asks"
    pull=$(field_of "$n" number '[1-9][0-9]{0,9}')
    revoked=$(revoke || true)
    if [ "$revoked" != 204 ]; then
        # The token stays set, so the exit trap tries once more to revoke it.
        unrevoked "$slug, narrowed to $GRANTED" "$revoked"
        exit 1
    fi
    token=""
    asked="$asked{\"revoked\": \"$GRANTED\", \"status\": $revoked},"
    printf '[%s]\n' "${asked%,}" > "$out/requests.json"
    echo "$slug, narrowed to $GRANTED: its token revoked with status $revoked"
    echo "The commit is $commit; the pull request is $repo#$pull, for the Maintainer to put through the merge queue."
}

with_token
echo "Done. Hand $out to a session; it holds no credential. The token was revoked with status 204."
