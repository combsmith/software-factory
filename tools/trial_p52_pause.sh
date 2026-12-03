#!/bin/sh
# Trial P-52: can the controller's installation token, with the Variables permission at repository read alone, read
# FACTORY_PAUSED on a repo it acts in, and the org's FACTORY_PAUSED shared with that repo, and by which route? (#193's
# PR 2 ruling, section 3, read:pass.pause; L-58: the pass reads the repo's pause and the org's.)
#
# The pass condition, written before the run:
#   pass: the token's permissions name the Variables permission at read and nothing at the org; the repo read answers
#   200 with the repo's FACTORY_PAUSED; and the org's FACTORY_PAUSED is read with that token by at least one route, the
#   org endpoint or the repo's list of org variables, answering 200 with its name and value.
#   fail otherwise; then the fixture says which read was refused and with what status, and the controller needs the
#   organization's Variables permission at read, or the pass reads the org's pause another way, before
#   read:pass.pause is written in config/apps.json.
#
#   tools/trial_p52_pause.sh [--keep-raw] OUT CONTROLLER_KEY
#   --keep-raw, given first, keeps the raw answers in a private scratch directory and says where; delete it once read.
#
# The Maintainer runs it at his own terminal, as tools/trial_p39_reach.sh, after granting the controller Variables at
# repository read; no session runs it, since it mints a credential. OUT is a directory that does not exist yet,
# outside this repo; CONTROLLER_KEY is the path of the controller's private key file, which only openssl reads. Needs
# curl, openssl and python3; no gh login is used. FACTORY_PAUSED is set beforehand, to false, on the repo the
# controller is installed on besides this one, and on the org, shared with that repo alone.
#
# It signs a JWT with the key, mints a token for the controller's installation (P-39 found it, trials/P-39.grants.json),
# makes the three reads with it once each, and revokes it. A token or a JWT is held in a shell variable only, reaches
# curl on its standard input, and is never printed, logged or written to a file. Of the mint's answer it keeps the
# token's permissions and repository selection alone. Each read is captured in a scratch directory outside the repo,
# redacted there by tools/redact_trial.py, and deleted; OUT receives only the redacted answers (clean-N), the token's
# permissions (token.json), what was asked (requests.json) and when the run started (ran_at). A read GitHub refuses is
# kept as it was answered: the refusal is the record. A mint that fails, or a revocation that does not return 204,
# stops the script with a non-zero exit, and a token that may be live is told to the Maintainer. A mint GitHub answered
# 201 whose token cannot be read is written nowhere: its token is revoked if it can be found in the answer, and the
# Maintainer is told it may be live if not.
# OUT may also hold finish.log, the script's own words alone on a token that may be live (issue 1338).
set -eu
# Nothing of the shell's environment steers it: no assignment is exported unasked, and no cd looks along CDPATH
# (issue 1215).
set +a
unset CDPATH
set +x

keep=""  # --keep-raw, first, keeps the raw answers for a person to read (issue 1215)
[ "${1:-}" != --keep-raw ] || { keep=1; shift; }
if [ "$#" -ne 2 ]; then
    echo "usage: tools/trial_p52_pause.sh [--keep-raw] OUT CONTROLLER_KEY" >&2
    exit 2
fi
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/.." && pwd -P)
# The shell the token trials share, written once (issue 1494).
. "$root/tools/token_trial.sh"
if [ -e "$1" ] || [ -L "$1" ]; then
    echo "trial_p52_pause: $1 exists; name a new directory" >&2
    exit 2
fi
if ! parent=$(near=$(dirname -- "$1") && CDPATH= cd -P -- "$near/." 2>/dev/null && pwd -P); then
    echo "trial_p52_pause: the directory that would hold $1 does not exist; make it first" >&2
    exit 2
fi
out=$parent/$(basename -- "$1")
case "$out/" in "$root"/*)
    echo "trial_p52_pause: $out is inside the repo; name a directory outside it" >&2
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
        echo "trial_p52_pause: $above is another user's, or can be written by other users and is not sticky, or an ACL may let them; name a directory" \
            "under one only you can write to" >&2
        exit 2
    fi
    [ "$above" = / ] && break
    above=$(dirname -- "$above")
done
if [ ! -r "$2" ]; then
    echo "trial_p52_pause: cannot read the key file $2" >&2
    exit 2
fi
key=$2

API=https://api.github.com
VERSION="X-GitHub-Api-Version: 2022-11-28"
ACCEPT="Accept: application/vnd.github+json"
NAME=FACTORY_PAUSED
# The raw answers are kept outside the repo, in a directory as tools/trial_p54_issue_lookup.sh makes it.
made=$(mktemp -d "${TMPDIR:-/tmp}/trial-p52.XXXXXX")
scratch=$(cd "$made" && pwd -P)
case "$scratch/" in "$root"/*)
    rmdir "$made"
    echo "trial_p52_pause: the scratch directory $scratch is inside the repo; set TMPDIR outside it" >&2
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

failed=""  # a revocation noted as failed, for a later one that succeeds to undo (issue 1399, as 1338 in the others)
unrevoked() {
    failed=1
    live "trial_p52_pause: $1 returned $2, not 204. The token may be live for up to an hour;" \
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
            live "trial_p52_pause: stopped with a token live; revoking it returned 204, so it is revoked after all."
        else
            echo "trial_p52_pause: stopped with a token live; revoking it returned $last" >&2
            [ "$last" = 204 ] || unrevoked "revoking the token live when the script stopped" "$last"
        fi
        token=""
    elif [ -n "${minting:-}" ]; then
        # Stopped while the mint was asked: its answer never came back here, and GitHub may have minted one (issue 1215).
        live "trial_p52_pause: stopped while a token was being minted; GitHub may have minted one, live for up to" \
            "an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation."
    fi
    [ -n "$keep" ] || rm -rf "$scratch"
    [ -z "$keep" ] || printf '%s: the raw answers are kept in %s, as --keep-raw asked; delete it once read\n' trial_p52_pause "$scratch" >&2
}
trap finish EXIT
trap "trap '' HUP INT TERM QUIT PIPE; exit 1" HUP INT TERM QUIT PIPE

b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

# The controller's id and installation, from the data and P-39's first read; the repo it acts in besides this one, and
# the org, from where config/apps.json says it is installed.
said=$(cd "$root" && python3 -I -S -c '
import json
app = json.load(open("config/apps.json"))["apps"]["controller"]
fixture = json.load(open("trials/P-39.grants.json"))
read = [e for e in fixture["exchanges"] if e["request"]["call"] == "GET /orgs/combsmith/installations"]
found = {i["app_id"]: i["id"] for i in read[0]["response"]["body"]["installations"]}
others = [r for r in app["installed_on"] if r != "combsmith/software-factory"]
assert len(others) == 1, "the controller is installed on one repo besides this one"
print(app["name"], app["app_id"], found[app["app_id"]], others[0], others[0].split("/")[0])
')
# shellcheck disable=SC2086  # the five words are split on purpose
set -- $said
slug=$1 app_id=$2 installation=$3 repo=$4 org=$5

# OUT is made here, by this script alone and for its user alone: one made since it was found absent is refused,
# never written into, since what is in it may be a link to a file this run would overwrite.
if ! mkdir -m 700 "$out"; then
    echo "trial_p52_pause: $out could not be made new by this run (made since, or refused); name a new directory" >&2
    exit 2
fi
noted=1
date -u +%Y-%m-%dT%H:%M:%SZ > "$out/ran_at"

now=$(date +%s)
header=$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)
claims=$(printf '{"iat":%d,"exp":%d,"iss":%d}' $((now - 60)) $((now + 540)) "$app_id" | b64url)
signature=$(printf '%s.%s' "$header" "$claims" | openssl dgst -sha256 -sign "$key" -binary | b64url)
jwt="$header.$claims.$signature"
# The answer is held in a variable, never a file, since the token is in it. Nothing narrows the token, so its
# permissions are what the App was granted.
minting=1
minted=$(printf 'Authorization: Bearer %s\n' "$jwt" | curl -q --max-time 30 -sS -w '\n%{http_code}' -X POST -H @- -H "$ACCEPT" \
    -H "$VERSION" "$API/app/installations/$installation/access_tokens" && printf '\n0' || printf '\n%s' "$?")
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
        if [ "$revoked" = 204 ]; then token=""; else unrevoked "revoking the token found in the cut answer" "$revoked"; fi
    else
        live "trial_p52_pause: $slug: GitHub minted a token for installation $installation and its answer was cut" \
            "short; the token may be live for up to an hour; no one holds it to revoke, so to end it sooner" \
            "the Maintainer suspends the App's installation."
    fi
    minting=""
    echo "trial_p52_pause: $slug: nothing read, and nothing of the answer kept." >&2
    exit 1
fi
if [ "$minted_status" != 201 ] && [ -z "$token" ]; then
    token=$(token_in "$minted")    # a refusal cut short may hold one all the same; the trap revokes it
fi
if [ "$minted_status" != 201 ] && [ -n "$token" ]; then
    # A token the refusal carried all the same is left set, for the exit trap to revoke; its answer is not shown.
    minted=""
    echo "trial_p52_pause: $slug: the mint answered ${minted_status:-none} and held a token all the same;" \
        "nothing read, and the token is revoked as the script stops." >&2
    exit 1
fi
if [ "$minted_status" != 201 ]; then
    minted=""
    # A 4xx refusal minted nothing; any other answer with no token (000, a 5xx) may have (issue 1245).
    case "$minted_status" in
        4??) minting="" refused="the mint was refused for installation $installation (status $minted_status)" ;;
        *) refused="the mint answered ${minted_status:-none} with no token, and GitHub may have minted one, live for up to an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation" ;;
    esac
    [ -z "$minting" ] || note "trial_p52_pause: $slug: $refused"
    echo "trial_p52_pause: $slug: $refused;" \
        "nothing read" >&2
    minting=""
    exit 1
fi
printf '%s\n' "$minted" | python3 -I -S -c '
import json, sys
answer = json.load(sys.stdin)
json.dump({"permissions": answer.get("permissions"), "repository_selection": answer.get("repository_selection")},
          open(sys.argv[1], "w"), indent=2)' "$out/token.json"
minted="" minting=""

asked=""
n=0
for path in "repos/$repo/actions/variables/$NAME" "orgs/$org/actions/variables/$NAME" \
        "repos/$repo/actions/organization-variables?per_page=100"; do
    n=$((n + 1))
    read_ok=1
    printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -i --suppress-connect-headers -H @- -H "$ACCEPT" -H "$VERSION" "$API/$path" \
        > "$scratch/crlf-$n" || read_ok=0
    crlf_off < "$scratch/crlf-$n" > "$scratch/raw-$n"
    rm -f "$scratch/crlf-$n"
    # The last head's status: a proxy's block, or an interim answer, comes first and is no answer to this read.
    status=$(awk 'BEGIN { head = 1 } head && /^HTTP\// { found = "" } { sub(/\r$/, "") } head && $0 != "" { if (/^HTTP\/[0-9.]+ [0-9][0-9][0-9]( |$)/) found = $2; else exit } { head = ($0 == "") } END { print found }' "$scratch/raw-$n")
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$scratch/raw-$n" > "$out/clean-$n") 2> "$out/redacted-$n"
    drop "$scratch/raw-$n"
    asked="$asked{\"n\": $n, \"as\": \"$slug\", \"app_id\": $app_id, \"installation\": $installation,"
    asked="$asked \"call\": \"GET /$path\", \"curl_ok\": $read_ok, \"status\": \"${status:-none}\"},"
    echo "$slug: GET /$path answered ${status:-nothing}"
done

revoked=$(revoke || true)
if [ "$revoked" != 204 ]; then
    echo "trial_p52_pause: revoking the token returned $revoked, not 204" >&2
    exit 1
fi
token=""
printf '{"reads": [%s], "revoked": "%s"}\n' "${asked%,}" "$revoked" > "$out/requests.json"
echo "Done. Hand $out to a session; it holds no credential. The token was revoked with status 204."
