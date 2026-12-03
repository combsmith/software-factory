#!/bin/sh
# Trial P-8, the cost of a pass: what one pass over every open item costs in GraphQL points (issue 13, design
# section 6, the pages of P-8 and P-32; the Maintainer's working ruling of 2026-10-19 on issue 13).
#
#   tools/trial_p8_cost.sh [--keep-raw] OUT READER_KEY OWNER/REPO [OWNER/REPO ...]
#   --keep-raw, given first, keeps the raw answers in a private scratch directory and says where; delete it once read.
#
# The Maintainer runs it at his own terminal, from anywhere; no session runs it, since it mints a credential.
# OUT is a directory that does not exist yet, outside this repo. READER_KEY is the path of the reader App's private
# key file, which only openssl reads. Each OWNER/REPO is a repo the reader App's installation reaches
# (trials/P-39.reach.json). Needs curl, openssl and python3; no gh login is used.
#
# It signs a JWT with the reader App's key, mints a token for the installation P-39 found (trials/P-39.grants.json),
# narrowed to metadata, pull_requests, issues and checks, each read, and makes these GraphQL reads with it, in order:
#   1. the counts of open pull requests and open issues in every repo given, in one query (what a pass reads first,
#      so that it can size the next read);
#   2. for each repo, the pass's read shaped as the design has it (section 4.1, "What a pass reads", and section
#      3.3): the full facts of each open pull request, and the two-depth listing of each open issue, with P-32's
#      question answered in the same read, its top-level pages sized to the counts of step 1;
#   3. for each repo, the same read with both top-level pages a hundred wide, the design's "a hundred to a request",
#      whatever the counts, so that the two sizings can be compared.
# Then it revokes the token and records the revocation's status. GitHub reports each read's cost in `rateLimit` of
# the same response, which is where the fixture takes it from, with the response's `date`. A token or a JWT is held
# in a shell variable only, reaches curl on its standard input, and is never printed, logged or written to a file.
# Each response is captured in a scratch directory outside the repo, redacted there by tools/redact_trial.py, and
# deleted; OUT receives only the redacted responses (clean-N), what was asked (requests.json: each read's call and
# its variables, never the credential) and when the run started (ran_at). A session then builds the fixtures from
# OUT alone.
# OUT may also hold finish.log, the script's own words alone on a token that may be live (issue 1338).
#
# A mint, or a read, that curl fails or GitHub refuses, or a revocation that does not return 204, stops the script
# with a non-zero exit: what was read is not kept, a refused mint shows its status and GitHub's answer, redacted,
# and a token that may be live is told to the Maintainer. A mint GitHub answered 201 whose token cannot be read is
# written nowhere, not even to scratch: its token is revoked if it can be found in the answer, and the Maintainer is
# told it may be live if not.
set -eu
# Nothing of the shell's environment steers it: no assignment is exported unasked, and no cd looks along CDPATH
# (issue 1215).
set +a
unset CDPATH
set +x
unset CURL_HOME

keep=""  # --keep-raw, first, keeps the raw answers for a person to read (issue 1215)
[ "${1:-}" != --keep-raw ] || { keep=1; shift; }
if [ "$#" -lt 3 ]; then
    echo "usage: tools/trial_p8_cost.sh [--keep-raw] OUT READER_KEY OWNER/REPO [OWNER/REPO ...]" >&2
    exit 2
fi
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/.." && pwd -P)
# The shell the token trials share, written once (issue 1494).
. "$root/tools/token_trial.sh"
if [ -e "$1" ] || [ -L "$1" ]; then
    echo "trial_p8_cost: $1 exists; name a new directory" >&2
    exit 2
fi
# OUT is read as the file system resolves it, every link and .. followed, before it is held to be outside the repo.
if ! parent=$(near=$(dirname -- "$1") && CDPATH= cd -P -- "$near/." 2>/dev/null && pwd -P); then
    echo "trial_p8_cost: the directory that would hold $1 does not exist; make it first" >&2
    exit 2
fi
out=$parent/$(basename -- "$1")
case "$out/" in "$root"/*)
    echo "trial_p8_cost: $out is inside the repo; name a directory outside it" >&2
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
        echo "trial_p8_cost: $above is another user's, or can be written by other users and is not sticky, or an ACL may let them; name a directory" \
            "under one only you can write to" >&2
        exit 2
    fi
    [ "$above" = / ] && break
    above=$(dirname -- "$above")
done
key=$2
if [ ! -r "$key" ]; then
    echo "trial_p8_cost: cannot read the key file $key" >&2
    exit 2
fi
shift 2
# A repo is OWNER/REPO in the characters GitHub allows, and nothing else: its words reach a query and a shell expansion.
for repo in "$@"; do
    if ! printf '%s\n' "$repo" | grep -Eq '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$'; then
        echo "trial_p8_cost: $repo is not OWNER/REPO" >&2
        exit 2
    fi
done

API=https://api.github.com
VERSION="X-GitHub-Api-Version: 2022-11-28"
ACCEPT="Accept: application/vnd.github+json"
JSON="Content-Type: application/json"
# The raw answers are kept outside the repo, in a directory as tools/trial_p54_issue_lookup.sh makes it.
made=$(mktemp -d "${TMPDIR:-/tmp}/trial-p8.XXXXXX")
scratch=$(cd "$made" && pwd -P)
case "$scratch/" in "$root"/*)
    rmdir "$made"
    echo "trial_p8_cost: the scratch directory $scratch is inside the repo; set TMPDIR outside it" >&2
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

# A token in an answer that may be cut short: the first "token" field's value, found without parsing the whole.
# It is read as bytes, so an answer cut inside a character still gives up its token (issue 502).
token_in() {
    printf '%s\n' "$1" | python3 -I -S -c '
import re, sys
found = re.search(r"\"token\"\s*:\s*\"([^\"]+)\"", sys.stdin.buffer.read().decode("utf-8", "replace"))
print(found.group(1) if found else "")' 2>/dev/null || true
}

failed=""  # a revocation noted as failed, for a later one that succeeds to undo (issue 1338)
unrevoked() {
    failed=1
    live "trial_p8_cost: the token's revocation returned $1, not 204. The token may be live for up to an hour;" \
        "no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation, or it" \
        "lapses on its own within the hour."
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
            live "trial_p8_cost: stopped with a token live; revoking it returned 204, so it is revoked after all."
        else
            echo "trial_p8_cost: stopped with a token live; revoking it returned $last" >&2
            [ "$last" = 204 ] || unrevoked "$last"
        fi
        token=""
    elif [ -n "${minting:-}" ]; then
        # Stopped while the mint was asked: its answer never came back here, and GitHub may have minted one (issue 1215).
        live "trial_p8_cost: stopped while a token was being minted; GitHub may have minted one, live for up to" \
            "an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation."
    fi
    [ -n "$keep" ] || rm -rf "$scratch"
    [ -z "$keep" ] || printf '%s: the raw answers are kept in %s, as --keep-raw asked; delete it once read\n' trial_p8_cost "$scratch" >&2
}
trap finish EXIT
trap "trap '' HUP INT TERM QUIT PIPE; exit 1" HUP INT TERM QUIT PIPE

b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

repos=$*

# The reader App's id and installation, as the data and P-39's first reads give them.
ids=$(cd "$root" && python3 -I -S -c '
import json
app = json.load(open("config/apps.json"))["apps"]["reader"]
fixture = json.load(open("trials/P-39.grants.json"))
read = [e for e in fixture["exchanges"] if e["request"]["call"] == "GET /orgs/combsmith/installations"]
found = {i["app_id"]: i["id"] for i in read[0]["response"]["body"]["installations"]}
print("%s %d %d" % (app["name"], app["app_id"], found[app["app_id"]]))
')
# shellcheck disable=SC2086  # the three words are split on purpose
set -- $ids
slug=$1 app_id=$2 installation=$3

# OUT is made here, by this script alone and for its user alone: one made since it was found absent is refused,
# never written into, since what is in it may be a link to a file this run would overwrite.
if ! mkdir -m 700 "$out"; then
    echo "trial_p8_cost: $out could not be made new by this run (made since, or refused); name a new directory" >&2
    exit 2
fi
noted=1
date -u +%Y-%m-%dT%H:%M:%SZ > "$out/ran_at"

# The pass's read, as the design shapes it. Its variables size each page; a connection's own count and whether a
# further page exists are read with it, so that a list read short is known to be short (section 3.3, `complete`).
PASS=$(cat <<'EOF'
query Pass($owner: String!, $name: String!, $prs: Int!, $issues: Int!, $files: Int!, $reviews: Int!, $threads: Int!, $checks: Int!, $events: Int!, $labels: Int!, $issueEvents: Int!) {
  repository(owner: $owner, name: $name) {
    nameWithOwner
    pullRequests(states: OPEN, first: $prs, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage }
      nodes {
        number
        state
        isDraft
        author { login __typename }
        authorAssociation
        isCrossRepository
        headRefOid
        baseRefOid
        baseRefName
        baseRef { branchProtectionRule { id } refUpdateRule { requiredApprovingReviewCount } }
        mergeable
        changedFiles
        additions
        deletions
        updatedAt
        files(first: $files) { totalCount pageInfo { hasNextPage } nodes { path changeType } }
        labels(first: $labels) { totalCount pageInfo { hasNextPage } nodes { name } }
        reviews(first: $reviews) {
          totalCount
          pageInfo { hasNextPage }
          nodes { databaseId author { login __typename } authorAssociation state commit { oid } submittedAt }
        }
        reviewThreads(first: $threads) {
          totalCount
          pageInfo { hasNextPage }
          nodes {
            id isResolved isOutdated path line
            resolvedBy { login }
            comments(first: 1) { nodes { author { login __typename } authorAssociation createdAt } }
          }
        }
        commits(last: 1) {
          nodes {
            commit {
              oid
              committedDate
              statusCheckRollup {
                state
                contexts(first: $checks) {
                  totalCount
                  pageInfo { hasNextPage }
                  nodes {
                    __typename
                    ... on CheckRun {
                      name conclusion status completedAt
                      checkSuite { app { databaseId } workflowRun { file { path } } }
                    }
                    ... on StatusContext { context state createdAt }
                  }
                }
              }
            }
          }
        }
        timelineItems(first: $events, itemTypes: [LABELED_EVENT, UNLABELED_EVENT, REVIEW_DISMISSED_EVENT, ADDED_TO_MERGE_QUEUE_EVENT, REMOVED_FROM_MERGE_QUEUE_EVENT, READY_FOR_REVIEW_EVENT, CONVERT_TO_DRAFT_EVENT]) {
          totalCount
          pageInfo { hasNextPage }
          nodes {
            __typename
            ... on LabeledEvent { actor { login __typename } label { name } createdAt }
            ... on UnlabeledEvent { actor { login __typename } label { name } createdAt }
            ... on ReviewDismissedEvent { actor { login __typename } previousReviewState createdAt review { databaseId } }
            ... on AddedToMergeQueueEvent { actor { login __typename } createdAt }
            ... on RemovedFromMergeQueueEvent { actor { login __typename } createdAt }
            ... on ReadyForReviewEvent { actor { login __typename } createdAt }
            ... on ConvertToDraftEvent { actor { login __typename } createdAt }
          }
        }
        mergeQueueEntry { state position }
        closingIssuesReferences(first: 10) { totalCount nodes { number } }
      }
    }
    issues(states: OPEN, first: $issues, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage }
      nodes {
        number
        author { login __typename }
        authorAssociation
        createdAt
        updatedAt
        labels(first: $labels) { totalCount pageInfo { hasNextPage } nodes { name } }
        timelineItems(first: $issueEvents, itemTypes: [LABELED_EVENT, UNLABELED_EVENT]) {
          totalCount
          pageInfo { hasNextPage }
          nodes {
            __typename
            ... on LabeledEvent { actor { login __typename } label { name } createdAt }
            ... on UnlabeledEvent { actor { login __typename } label { name } createdAt }
          }
        }
        closedByPullRequestsReferences(first: 10, includeClosedPrs: false) {
          totalCount
          nodes { number isDraft author { login __typename } }
        }
      }
    }
  }
  rateLimit { cost nodeCount used remaining limit resetAt }
}
EOF
)
# The pages below the top level, the same for every read, a hundred wide: a list longer than that says so in its
# pageInfo, and a pass reads the rest a page at a time. On 2026-10-20 some pull requests' timelines, reviews, files
# and checks, and some issues' timelines, ran past a hundred.
FILES=100 REVIEWS=100 THREADS=100 CHECKS=100 EVENTS=100 LABELS=20 ISSUE_EVENTS=100

n=0
asked=""

# One GraphQL read, with the token: the body is built by python from the query and its variables, written in the
# scratch directory (it holds no credential), sent with curl -i, and the response redacted into OUT as clean-N.
graphql() {   # QUERY VARIABLES_JSON CALL
    n=$((n + 1))
    printf '%s' "$1" | python3 -I -S -c '
import json, sys
json.dump({"query": sys.stdin.read(), "variables": json.loads(sys.argv[1])}, open(sys.argv[2], "w"))' \
        "$2" "$scratch/body-$n"
    read_ok=1
    printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -i --suppress-connect-headers -X POST -H @- -H "$ACCEPT" -H "$VERSION" -H "$JSON" \
        --data-binary "@$scratch/body-$n" "$API/graphql" > "$scratch/crlf-$n" || read_ok=0
    crlf_off < "$scratch/crlf-$n" > "$scratch/raw-$n"
    rm -f "$scratch/crlf-$n" "$scratch/body-$n"
    # The last head's status: a proxy's block, or an interim answer, comes first and is no answer to this read.
    status=$(awk 'BEGIN { head = 1 } head && /^HTTP\// { found = "" } { sub(/\r$/, "") } head && $0 != "" { if (/^HTTP\/[0-9.]+ [0-9][0-9][0-9]( |$)/) found = $2; else exit } { head = ($0 == "") } END { print found }' "$scratch/raw-$n")
    if [ "$read_ok" = 0 ] || [ "$status" != 200 ]; then
        drop "$scratch/raw-$n"
        echo "trial_p8_cost: read $n ($3) failed (curl ok: $read_ok, status: ${status:-none}); nothing of it reaches OUT." >&2
        exit 1
    fi
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$scratch/raw-$n" > "$out/clean-$n") 2> "$out/redacted-$n"
    drop "$scratch/raw-$n"
    # A 200 can carry errors beside partial data, as a read past GitHub's node limit does: that is not a pass's read.
    if ! sed -n '/^{/,$p' "$out/clean-$n" | python3 -I -S -c '
import json, sys
answer = json.load(sys.stdin)
sys.exit(1 if not isinstance(answer, dict) or "errors" in answer or not answer.get("data") else 0)'; then
        echo "trial_p8_cost: read $n ($3) answered 200 with errors or no data; it is kept, redacted, as clean-$n, and the" \
            "run stops." >&2
        exit 1
    fi
    asked="$asked{\"n\": $n, \"call\": \"$3\", \"variables\": $2},"
    echo "read $n: $3"
}

# The token, minted and held in a variable only.
now=$(date +%s)
header=$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)
claims=$(printf '{"iat":%d,"exp":%d,"iss":%d}' $((now - 60)) $((now + 540)) "$app_id" | b64url)
signature=$(printf '%s.%s' "$header" "$claims" | openssl dgst -sha256 -sign "$key" -binary | b64url)
jwt="$header.$claims.$signature"
minting=1
minted=$(printf 'Authorization: Bearer %s\n' "$jwt" | curl -q --max-time 30 -sS -w '\n%{http_code}' -X POST -H @- -H "$ACCEPT" \
    -H "$VERSION" -d '{"permissions":{"metadata":"read","pull_requests":"read","issues":"read","checks":"read"}}' \
    "$API/app/installations/$installation/access_tokens" && printf '\n0' || printf '\n%s' "$?")
jwt=""
# curl's own exit comes last: a failed transfer is never trusted, however whole its answer reads.
minted_exit=$(printf '%s\n' "$minted" | tail -n 1)
minted=$(printf '%s\n' "$minted" | sed '$d')
minted_status=$(printf '%s\n' "$minted" | tail -n 1)
# Three whole digits, or none: a last line curl did not write is the answer's (issue 1245), and is kept, since a
# token cut short may stand on it (issue 1303).
case "$minted_status" in [0-9][0-9][0-9]) ;; *) minted_status="" ;; esac
[ -z "$minted_status" ] || minted=$(printf '%s\n' "$minted" | sed '$d')
token=$(printf '%s\n' "$minted" | python3 -I -S -c '
import json, sys
answer = json.load(sys.stdin)
print(answer.get("token") or "" if isinstance(answer, dict) else "")' 2>/dev/null || true)
if [ "$minted_status" = 201 ] && { [ -z "$token" ] || [ "$minted_exit" != 0 ]; }; then
    # GitHub minted a token and its answer could not be read, or curl said the transfer failed: the token may be
    # live, and the answer is written nowhere. The token read, or else one found in the answer, is revoked, and the
    # Maintainer is told either way.
    [ -n "$token" ] || token=$(token_in "$minted")
    minted=""
    if [ -n "$token" ]; then
        revoked=$(revoke || true)
        # A revocation that fails leaves the token set, for the exit trap to try once more (issue 1399).
        if [ "$revoked" = 204 ]; then token=""; else unrevoked "$revoked"; fi
    else
        live "trial_p8_cost: $slug: GitHub minted a token for installation $installation and its answer was cut" \
            "short; the token may be live for up to an hour; no one holds it to revoke, so to end it sooner" \
            "the Maintainer suspends the App's installation."
    fi
    minting=""
    echo "trial_p8_cost: $slug: nothing read, and nothing of the answer kept." >&2
    exit 1
fi
if [ "$minted_status" != 201 ] && [ -z "$token" ]; then
    token=$(token_in "$minted")    # a refusal cut short may hold one all the same; the trap revokes it
fi
if [ "$minted_status" != 201 ] && [ -n "$token" ]; then
    # A token the refusal carried all the same is left set, for the exit trap to revoke; its answer is not shown.
    minted=""
    echo "trial_p8_cost: $slug: the mint answered ${minted_status:-none} and held a token all the same;" \
        "nothing read, and the token is revoked as the script stops." >&2
    exit 1
fi
if [ "$minted_status" != 201 ]; then
    # No token came back, so the answer is GitHub's error: it is redacted before it is shown, and never written to a
    # file.
    # A 4xx refusal minted nothing; any other answer with no token (000, a 5xx) may have (issue 1245).
    case "$minted_status" in
        4??) minting="" refused="no token was minted for installation $installation (status $minted_status)" ;;
        *) refused="the mint answered ${minted_status:-none} with no token, and GitHub may have minted one, live for up to an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation" ;;
    esac
    [ -z "$minting" ] || note "trial_p8_cost: $slug: $refused"
    echo "trial_p8_cost: $slug: $refused;" \
        "nothing read. GitHub answered, redacted:" >&2
    if shown=$(printf '%s\n' "$minted" | (cd "$root" && python3 -I -S "$root/tools/redact_trial.py") 2>/dev/null); then
        printf '%s\n' "$shown" >&2
    else
        echo "(an answer the redaction could not read, so it is not shown)" >&2
    fi
    minted="" minting=""
    exit 1
fi
minted="" minting=""

# 1. The counts, in one query: an alias r0, r1, ... for each repo given.
# shellcheck disable=SC2086  # one repo a line
counts=$(printf '%s\n' $repos | python3 -I -S -c '
import json, sys
repos = [line.split("/", 1) for line in sys.stdin.read().split()]
fields = " ".join("r%d: repository(owner: \"%s\", name: \"%s\") { nameWithOwner pullRequests(states: OPEN) { totalCount } "
                  "issues(states: OPEN) { totalCount } }" % (i, owner, name) for i, (owner, name) in enumerate(repos))
print("query Counts { %s rateLimit { cost nodeCount used remaining limit resetAt } }" % fields)')
graphql "$counts" '{}' "POST /graphql, Counts: the open pull requests and issues of each repo, one query"

# 2. For each repo, the pass's read with its top-level pages sized to the counts, a hundred at most.
# shellcheck disable=SC2086  # one repo a line
sizes=$(sed -n '/^{/,$p' "$out/clean-1" | python3 -I -S -c '
import json, sys
data = json.load(sys.stdin)["data"]
for i in range(len(sys.argv) - 1):
    repo = data["r%d" % i]
    print(sys.argv[i + 1], min(repo["pullRequests"]["totalCount"], 100), min(repo["issues"]["totalCount"], 100))' $repos)
below="\"files\": $FILES, \"reviews\": $REVIEWS, \"threads\": $THREADS, \"checks\": $CHECKS, \"events\": $EVENTS, \"labels\": $LABELS, \"issueEvents\": $ISSUE_EVENTS"
# shellcheck disable=SC2086  # one line a repo: its name, its open pull requests and its open issues
set -- $sizes
while [ "$#" -ge 3 ]; do
    repo=$1 prs=$2 issues=$3
    shift 3
    graphql "$PASS" "{\"owner\": \"${repo%/*}\", \"name\": \"${repo#*/}\", \"prs\": $prs, \"issues\": $issues, $below}" \
        "POST /graphql, Pass: $repo, the top-level pages sized to the counts ($prs pull requests, $issues issues)"
done

# 3. For each repo, the same read with both top-level pages a hundred wide.
for repo in $repos; do
    graphql "$PASS" "{\"owner\": \"${repo%/*}\", \"name\": \"${repo#*/}\", \"prs\": 100, \"issues\": 100, $below}" \
        "POST /graphql, Pass: $repo, both top-level pages a hundred wide"
done

revoked=$(revoke || true)
if [ "$revoked" != 204 ]; then
    unrevoked "$revoked"
    exit 1
fi
token=""
printf '{"as": "%s", "app_id": %d, "installation": %d, "revoked": "%s", "reads": [%s]}\n' \
    "$slug" "$app_id" "$installation" "$revoked" "${asked%,}" > "$out/requests.json"
echo "Done. Hand $out to a session; it holds no credential. The token was revoked with status $revoked."
