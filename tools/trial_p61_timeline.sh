#!/bin/sh
# Trial P-61 (issue 551): whether an issue's timeline gives each change of its type, and each link of a pull request by
# hand and its unlinking, as an event of its own with its time to the second and who made it; and whether the merge of
# a pull request linked by hand closes the issue, naming it the closer; and whether the pull request's own timeline gives
# each close and reopening of it, and its merge, as an event of its own with its time and who made it (issue 672).
#
#   tools/trial_p61_timeline.sh OUT REPO ISSUE PULL_REQUEST
#
# The Maintainer runs it at his own terminal, through his own gh login; it mints nothing. OUT is a directory that does
# not exist yet, outside this repo. REPO is the canary, owner/name. ISSUE is an open issue in it with no type;
# PULL_REQUEST is an open pull request in it, to the default branch, ready, whose description names no issue. The
# script reads the issue's timeline and the pull request's, then asks the Maintainer to make one change by hand in
# GitHub's page, waits for Enter, and reads them again, step by step:
#   1. as it is;            2. a type set;          3. the type changed;     4. the type removed;
#   5. the pull request linked by hand, in the issue's Development box;      6. unlinked;
#   7. linked again;        8. the pull request closed, unmerged;            9. reopened;
#   10. the pull request merged;   11. a minute later, closed or not.
# Needs gh, logged in as the Maintainer, and python3.
#
# The pass condition, written before the run:
#   pass: each change of steps 2 to 7 appears on the issue's timeline, at the read after it, as one event of its own:
#   IssueTypeAddedEvent, IssueTypeChangedEvent, IssueTypeRemovedEvent, ConnectedEvent, DisconnectedEvent and
#   ConnectedEvent, each with a createdAt to the second, no earlier than the read before it and no later than the read
#   after, its actor's login and type, and the type or the pull request it names; each of steps 8 to 10 appears on the
#   pull request's own timeline, at the read after it, as ClosedEvent, ReopenedEvent and MergedEvent, each with a
#   createdAt to the second, between the reads, and its actor's login and type, and whether a ClosedEvent stands beside
#   the MergedEvent is recorded; both timelines are read whole at each step; and by step 11 the issue is closed, its ClosedEvent's closer the pull request.
#   fail otherwise, and row 1 does not read a type, a link by hand or a rival's close at the merge until a trial shows
#   what does.
#
# Each answer is captured in a scratch directory outside the repo, redacted there by tools/redact_trial.py, and deleted;
# OUT receives only the redacted answers (clean-N), where the redaction removed something (redacted-N), what was asked
# (query.json, with its variables, and steps), and when the run started (ran_at). A read that is not GitHub's 200 with
# data and no errors, with both timelines, the issue's and the pull request's, whole on their one page, is said, with
# gh's complaint redacted, and offered again before anything changes, until the Maintainer types q: a bad query is found
# at step 1, and so is an issue or a pull request with more than a hundred of these events, which is neither new one. A session builds trials/P-61.json from OUT alone.
set -euf
# Nothing of the shell's environment steers it: no assignment is exported unasked, and no cd looks along CDPATH
# (issue 1215).
set +a
unset CDPATH
set +x
# Nor does gh, which reads with the Maintainer's own login, go through a proxy or trust a certificate authority that
# the shell names; the same line as the token trials' (issue 1300).
unset http_proxy HTTP_PROXY https_proxy HTTPS_PROXY all_proxy ALL_PROXY no_proxy NO_PROXY CURL_CA_BUNDLE SSL_CERT_FILE SSL_CERT_DIR CURL_SSL_BACKEND OPENSSL_CONF OPENSSL_CONF_INCLUDE OPENSSL_ENGINES OPENSSL_MODULES
# Nor does it log each header it sends, or hand its output, and his login with it, to a pager the shell names, or read
# a configuration the shell points it at: it reads his own, in ~/.config/gh, where his login is, and asks github.com
# alone, with his login and no token the shell holds. A login kept anywhere else is not found, and the first read says
# so (issue 1300).
unset GH_DEBUG DEBUG CURL_HOME GODEBUG
unset GH_CONFIG_DIR XDG_CONFIG_HOME GH_FORCE_TTY GH_PAGER PAGER
unset GH_TOKEN GITHUB_TOKEN GH_ENTERPRISE_TOKEN GITHUB_ENTERPRISE_TOKEN
export GH_HOST=github.com GH_NO_UPDATE_NOTIFIER=1 GH_PROMPT_DISABLED=1

if [ "$#" -ne 4 ]; then
    echo "usage: tools/trial_p61_timeline.sh OUT REPO ISSUE PULL_REQUEST" >&2
    exit 2
fi
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/.." && pwd -P)
# A repo and each number are one word of the shapes GitHub allows, so none reaches the query as anything else.
case "$2" in
    */*/*|/*|*/|-*|*[!A-Za-z0-9._/-]*) echo "trial_p61_timeline: $2 is not owner/name" >&2; exit 2 ;;
    */*) ;;
    *) echo "trial_p61_timeline: $2 is not owner/name" >&2; exit 2 ;;
esac
# GitHub reads a name in any case, so the Factory's own repo is refused in any.
case "$(printf '%s' "$2" | tr 'A-Z' 'a-z')" in
    combsmith/software-factory) echo "trial_p61_timeline: a trial runs in the canary, never in the Factory's own repo" >&2; exit 2 ;;
esac
for number in "$3" "$4"; do
    case "$number" in
        ""|0*|*[!0-9]*) echo "trial_p61_timeline: $number is not an issue's or a pull request's number" >&2; exit 2 ;;
    esac
done
if [ -e "$1" ] || [ -L "$1" ]; then
    echo "trial_p61_timeline: $1 exists; name a new directory" >&2
    exit 2
fi
# OUT is read as the file system resolves it, every link and .. followed, before it is held to be outside the repo.
if ! parent=$(near=$(dirname -- "$1") && CDPATH= cd -P -- "$near/." 2>/dev/null && pwd -P); then
    echo "trial_p61_timeline: the directory that would hold $1 does not exist; make it first" >&2
    exit 2
fi
out=$parent/$(basename -- "$1")
case "$out/" in "$root"/*)
    echo "trial_p61_timeline: $out is inside the repo; name a directory outside it" >&2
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
        echo "trial_p61_timeline: $above is another user's, or can be written by other users and is not sticky, or an ACL may let them; name a directory" \
            "under one only you can write to" >&2
        exit 2
    fi
    [ "$above" = / ] && break
    above=$(dirname -- "$above")
done
dir=$(mktemp -d "${TMPDIR:-/tmp}/trial-p61.XXXXXX")     # bare, macOS ignores TMPDIR
trap 'rm -rf "$dir"' EXIT
trap 'exit 1' HUP INT TERM
real=$(cd "$dir" && pwd -P)
case "$real/" in "$root"/*) echo "trial_p61_timeline: the scratch directory $real is inside the repo; set TMPDIR elsewhere" >&2; exit 2;; esac
umask 077
mkdir "$out"
owner=${2%%/*}
name=${2#*/}
date -u +%Y-%m-%dT%H:%M:%SZ > "$out/ran_at"
QUERY='query($owner:String!,$name:String!,$issue:Int!,$pr:Int!){repository(owner:$owner,name:$name){issue(number:$issue){state issueType{name} timelineItems(first:100,itemTypes:[ISSUE_TYPE_ADDED_EVENT,ISSUE_TYPE_CHANGED_EVENT,ISSUE_TYPE_REMOVED_EVENT,CONNECTED_EVENT,DISCONNECTED_EVENT,CLOSED_EVENT]){totalCount pageInfo{hasNextPage endCursor} nodes{__typename ... on IssueTypeAddedEvent{createdAt actor{__typename login} issueType{name}} ... on IssueTypeChangedEvent{createdAt actor{__typename login} issueType{name} prevIssueType{name}} ... on IssueTypeRemovedEvent{createdAt actor{__typename login} issueType{name}} ... on ConnectedEvent{createdAt actor{__typename login} source{__typename ... on Issue{number} ... on PullRequest{number}} subject{__typename ... on Issue{number} ... on PullRequest{number}}} ... on DisconnectedEvent{createdAt actor{__typename login} source{__typename ... on Issue{number} ... on PullRequest{number}} subject{__typename ... on Issue{number} ... on PullRequest{number}}} ... on ClosedEvent{createdAt actor{__typename login} closer{__typename ... on PullRequest{number}}}}}} pullRequest(number:$pr){state mergedAt closedAt closingIssuesReferences(first:10){totalCount nodes{number}} timelineItems(first:100,itemTypes:[CLOSED_EVENT,REOPENED_EVENT,MERGED_EVENT]){totalCount pageInfo{hasNextPage endCursor} nodes{__typename ... on ClosedEvent{createdAt actor{__typename login}} ... on ReopenedEvent{createdAt actor{__typename login}} ... on MergedEvent{createdAt actor{__typename login}}}}}}}'
# What is asked, word for word, with its variables, as the fixture's request keeps it.
python3 -I -c 'import json, sys; print(json.dumps({"query": sys.argv[1], "variables": {"owner": sys.argv[2], "name": sys.argv[3], "issue": int(sys.argv[4]), "pr": int(sys.argv[5])}}))' \
    "$QUERY" "$owner" "$name" "$3" "$4" > "$out/query.json"
# One read, kept redacted, with what the redaction removed beside it; good only if GitHub answered 200 with data and no
# errors. gh's own complaint, redacted, is shown where it is not.
read_step() {
    status=0
    gh api graphql --include -f query="$QUERY" -f owner="$owner" -f name="$name" -F issue="$3" -F pr="$4" \
        > "$dir/raw" 2> "$dir/err" || status=$?
    # An answer the redaction refuses, cut off or in another form, keeps nothing and is offered again like any other.
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$dir/raw" > "$out/clean-$step") 2> "$out/redacted-$step" ||
        { echo "trial_p61_timeline: the redaction of step $step failed; nothing of it is kept" >&2
          rm -f "$dir/raw" "$dir/err"; return 1; }
    rm -f "$dir/raw"
    if [ "$status" -eq 0 ] && python3 -I -c '
import json, sys
text = open(sys.argv[1]).read().replace("\r\n", "\n")
# The redaction keeps every head, an interim one or a proxy head among them, and writes the body with no blank line in
# it: the body is what follows the last blank line, and the status is that of the last head.
parts = text.split("\n\n")
head, body = parts[-2], parts[-1]
answer = json.loads(body)
repository = (answer.get("data") or {}).get("repository") or {}
# Each timeline, of the issue and of the pull request, on its one page.
whole = all((((repository.get(kind) or {}).get("timelineItems") or {}).get("pageInfo") or {}).get("hasNextPage") is False
            for kind in ("issue", "pullRequest"))
# Every head before the last is an interim one, a 1xx, so no refusal hides behind a later head.
interim = all(h.split("\n", 1)[0].split()[1:2][0:1] and h.split("\n", 1)[0].split()[1].startswith("1") for h in parts[:-2])
sys.exit(0 if interim and head.split("\n", 1)[0].split()[1:2] == ["200"] and not answer.get("errors") and whole else 1)
' "$out/clean-$step" 2>/dev/null; then
        rm -f "$dir/err"
        return 0
    fi
    echo "trial_p61_timeline: step $step was not read whole; what gh said, redacted:" >&2
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$dir/err") >&2 2>/dev/null || true
    rm -f "$dir/err"
    return 1
}
: > "$out/steps"
step=0
for asked in "as it is" \
             "set a type on the issue, any type the canary offers" \
             "change the issue's type to another" \
             "remove the issue's type" \
             "link the pull request to the issue by hand, in the issue's Development box" \
             "unlink it there" \
             "link it there again" \
             "close the pull request without merging it" \
             "reopen the pull request" \
             "merge the pull request" \
             "wait a minute, changing nothing, whether or not the issue shows closed"; do
    step=$((step + 1))
    if [ "$step" -gt 1 ]; then
        printf 'Step %d: %s, in GitHub'"'"'s page; then press Enter here. ' "$step" "$asked" >&2
        read -r _ || { echo "trial_p61_timeline: no answer; stopped before step $step" >&2; exit 1; }
    fi
    printf '%d %s\n' "$step" "$asked" >> "$out/steps"
    # A read that fails is offered again, changing nothing: a bad query at step 1 stops the run before any change.
    until read_step "$@"; do
        printf 'Press Enter to read step %d again, or type q and Enter to stop. ' "$step" >&2
        read -r again || again=q
        [ "$again" = q ] && { echo "trial_p61_timeline: stopped at step $step" >&2; exit 1; }
    done
    echo "trial_p61_timeline: step $step read" >&2
done
echo "trial_p61_timeline: done; $out holds the redacted answers" >&2
