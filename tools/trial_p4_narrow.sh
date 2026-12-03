#!/bin/sh
# Trial P-4 (combsmith/software-factory#187, design section 6): can an installation token be minted with a subset of
# the App's permissions and repos, and is it held to them?
#
#   tools/trial_p4_narrow.sh [--keep-raw] OUT KEY OWNER/REPO OTHER_OWNER/REPO
#   --keep-raw, given first, keeps the raw answers in a private scratch directory and says where; delete it once read.
#
# The Maintainer runs it at his own terminal, from anywhere; no session runs it, since it mints a credential. OUT is a
# directory that does not exist yet, outside this repo. KEY is the path of the trial-author App's private key file,
# which only openssl reads. OWNER/REPO is a repo the App's installation reaches; OTHER_OWNER/REPO is one it does not
# reach. Needs curl, openssl and python3; no gh login is used.
#
# It signs a JWT with the App's key, reads the installation of OWNER/REPO, mints a token for it narrowed to the
# permission contents: read and to the one repository REPO, and with that token makes three reads, in order:
#   1. GET /repos/OWNER/REPO/contents/, the root listing, which the subset permits and every non-empty repo has;
#   2. PUT /repos/OWNER/REPO/contents/p4/trial.md, a write the subset does not permit;
#   3. GET /repos/OTHER_OWNER/OTHER_REPO/contents/, the root listing of a repository the token does not name. Where
#      that repository is public, any token reads it, so its answer shows what a repository subset does to a read.
# Then it revokes the token and records the revocation's status. The mint's answer is read by python, which keeps
# everything but the token itself (the permissions and the repository selection are what the trial is about) and
# hands the token to this shell alone. A token or a JWT is held in a shell variable only, reaches curl on its standard
# input, and is never printed, logged or written to a file. Each response is captured in a scratch directory outside
# the repo, redacted there by tools/redact_trial.py, and deleted; OUT receives only the redacted responses (clean-N),
# what was asked (requests.json) and when the run started (ran_at). A session then builds trials/P-4.json from OUT.
# OUT may also hold finish.log, the script's own words alone on a token that may be live (issue 1338).
#
# A mint that curl fails or GitHub refuses, or a revocation that does not return 204, stops the script with a non-zero
# exit; a read's status, whatever it is, is the trial's answer and is kept. A token that may be live is told to the
# Maintainer.
set -eu
# Nothing of the shell's environment steers it: no assignment is exported unasked, and no cd looks along CDPATH
# (issue 1215).
set +a
unset CDPATH
set +x
unset CURL_HOME

keep=""  # --keep-raw, first, keeps the raw answers for a person to read (issue 1215)
[ "${1:-}" != --keep-raw ] || { keep=1; shift; }
if [ "$#" -ne 4 ]; then
    echo "usage: tools/trial_p4_narrow.sh [--keep-raw] OUT KEY OWNER/REPO OTHER_OWNER/REPO" >&2
    exit 2
fi
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/.." && pwd -P)
# The shell the token trials share, written once (issue 1494).
. "$root/tools/token_trial.sh"
if [ -e "$1" ] || [ -L "$1" ]; then
    echo "trial_p4_narrow: $1 exists; name a new directory" >&2
    exit 2
fi
if ! parent=$(near=$(dirname -- "$1") && CDPATH= cd -P -- "$near/." 2>/dev/null && pwd -P); then
    echo "trial_p4_narrow: the directory that would hold $1 does not exist; make it first" >&2
    exit 2
fi
out=$parent/$(basename -- "$1")
case "$out/" in "$root"/*)
    echo "trial_p4_narrow: $out is inside the repo; name a directory outside it" >&2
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
        echo "trial_p4_narrow: $above is another user's, or can be written by other users and is not sticky, or an ACL may let them; name a directory" \
            "under one only you can write to" >&2
        exit 2
    fi
    [ "$above" = / ] && break
    above=$(dirname -- "$above")
done
key=$2
if [ ! -r "$key" ]; then
    echo "trial_p4_narrow: cannot read the key file $key" >&2
    exit 2
fi
for repo in "$3" "$4"; do
    if ! printf '%s\n' "$repo" | grep -Eq '^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$'; then
        echo "trial_p4_narrow: $repo is not OWNER/REPO" >&2
        exit 2
    fi
done
if [ "$3" = "$4" ]; then
    echo "trial_p4_narrow: the two repos must differ" >&2
    exit 2
fi
repo=$3 other=$4

API=https://api.github.com
VERSION="X-GitHub-Api-Version: 2022-11-28"
ACCEPT="Accept: application/vnd.github+json"
JSON="Content-Type: application/json"
# The raw answers are kept outside the repo, in a directory as tools/trial_p54_issue_lookup.sh makes it.
made=$(mktemp -d "${TMPDIR:-/tmp}/trial-p4.XXXXXX")
scratch=$(cd "$made" && pwd -P)
case "$scratch/" in "$root"/*)
    rmdir "$made"
    echo "trial_p4_narrow: the scratch directory $scratch is inside the repo; set TMPDIR outside it" >&2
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
    live "trial_p4_narrow: the token's revocation returned $1, not 204. The token may be live for up to an hour;" \
        "no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation, or it" \
        "lapses on its own within the hour."
}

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
    # A stop while the mint's answer is read leaves its token there alone (issue 424).
    if [ -z "$token" ] && [ -n "${minted:-}" ]; then
        token=$(token_in "$minted")
        minted=""
    fi
    if [ -n "$token" ]; then
        last=$(revoke || true)
        if [ "$last" = 204 ] && [ -n "$failed" ]; then
            # A failure noted before is undone in the note too, so OUT asks for no revocation made since.
            live "trial_p4_narrow: stopped with a token live; revoking it returned 204, so it is revoked after all."
        else
            echo "trial_p4_narrow: stopped with a token live; revoking it returned $last" >&2
            [ "$last" = 204 ] || unrevoked "$last"
        fi
        token=""
    elif [ -n "${minting:-}" ]; then
        # Stopped while the mint was asked: its answer never came back here, and GitHub may have minted one (issue 1215).
        live "trial_p4_narrow: stopped while a token was being minted; GitHub may have minted one, live for up to" \
            "an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends the App's installation."
    fi
    [ -n "$keep" ] || rm -rf "$scratch"
    [ -z "$keep" ] || printf '%s: the raw answers are kept in %s, as --keep-raw asked; delete it once read\n' trial_p4_narrow "$scratch" >&2
}
trap finish EXIT
trap "trap '' HUP INT TERM QUIT PIPE; exit 1" HUP INT TERM QUIT PIPE

b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

# The App's id, from the data the trial-author App is not: the id P-1's and P-7's fixtures record for it.
app_id=$(cd "$root" && python3 -I -S -c '
import json
fixture = json.load(open("trials/P-1.json"))
first = fixture["exchanges"][0]
assert first["request"]["call"].endswith("/installation"), first["request"]["call"]
print(first["response"]["body"]["app_id"])')

# OUT is made here, by this script alone and for its user alone: one made since it was found absent is refused,
# never written into, since what is in it may be a link to a file this run would overwrite.
if ! mkdir -m 700 "$out"; then
    echo "trial_p4_narrow: $out could not be made new by this run (made since, or refused); name a new directory" >&2
    exit 2
fi
noted=1
date -u +%Y-%m-%dT%H:%M:%SZ > "$out/ran_at"
n=0
asked=""

# One read with the token, captured with its headers, redacted into OUT as clean-N. Its status is the answer, kept
# whatever it is.
with_token() {   # METHOD PATH [BODY_FILE]
    n=$((n + 1))
    read_ok=1
    if [ -n "${3:-}" ]; then
        printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -i --suppress-connect-headers -X "$1" -H @- -H "$ACCEPT" -H "$VERSION" -H "$JSON" \
            --data-binary "@$3" "$API/$2" > "$scratch/crlf-$n" || read_ok=0
    else
        printf 'Authorization: Bearer %s\n' "$token" | curl -q --max-time 30 -sS -i --suppress-connect-headers -X "$1" -H @- -H "$ACCEPT" -H "$VERSION" \
            "$API/$2" > "$scratch/crlf-$n" || read_ok=0
    fi
    crlf_off < "$scratch/crlf-$n" > "$scratch/raw-$n"
    rm -f "$scratch/crlf-$n"
    if [ "$read_ok" = 0 ]; then
        drop "$scratch/raw-$n"
        echo "trial_p4_narrow: read $n ($1 /$2) failed in curl; nothing of it reaches OUT." >&2
        exit 1
    fi
    (cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$scratch/raw-$n" > "$out/clean-$n") 2> "$out/redacted-$n"
    drop "$scratch/raw-$n"
    # The last head's status: a proxy's block, or an interim answer, comes first and is no answer to this read.
    status=$(awk 'BEGIN { head = 1 } head && /^HTTP\// { found = "" } { sub(/\r$/, "") } head && $0 != "" { if (/^HTTP\/[0-9.]+ [0-9][0-9][0-9]( |$)/) found = $2; else exit } { head = ($0 == "") } END { print found }' "$out/clean-$n")
    body=null
    [ -n "${3:-}" ] && body=$(cat "$3")
    asked="$asked{\"n\": $n, \"call\": \"$1 /$2\", \"body\": $body, \"status\": \"$status\"},"
    echo "read $n: $1 /$2 answered $status"
}

# The JWT, ten minutes at most, signed by openssl from the key's path; the installation of OWNER/REPO read with it.
now=$(date +%s)
header=$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)
claims=$(printf '{"iat":%d,"exp":%d,"iss":%d}' $((now - 60)) $((now + 540)) "$app_id" | b64url)
signature=$(printf '%s.%s' "$header" "$claims" | openssl dgst -sha256 -sign "$key" -binary | b64url)
jwt="$header.$claims.$signature"
n=1
printf 'Authorization: Bearer %s\n' "$jwt" | curl -q --max-time 30 -sS -i --suppress-connect-headers -H @- -H "$ACCEPT" -H "$VERSION" \
    "$API/repos/$repo/installation" | crlf_off > "$scratch/raw-1"
(cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$scratch/raw-1" > "$out/clean-1") 2> "$out/redacted-1"
drop "$scratch/raw-1"
installation=$(sed -n '/^{/,$p' "$out/clean-1" | python3 -I -S -c 'import json, sys; print(json.load(sys.stdin)["id"])')
asked="{\"n\": 1, \"call\": \"GET /repos/$repo/installation\", \"body\": null, \"status\": \"$(awk 'BEGIN { head = 1 } head && /^HTTP\// { found = "" } { sub(/\r$/, "") } head && $0 != "" { if (/^HTTP\/[0-9.]+ [0-9][0-9][0-9]( |$)/) found = $2; else exit } { head = ($0 == "") } END { print found }' "$out/clean-1")\"},"

# The mint, narrowed: contents read alone, and the one repository. GitHub's answer and its status are held in a
# variable, never a file, since the minted token is in the answer; python keeps the answer without its token.
n=2
printf '{"repositories":["%s"],"permissions":{"contents":"read"}}' "${repo#*/}" > "$scratch/mint.json"
minting=1
minted=$(printf 'Authorization: Bearer %s\n' "$jwt" | curl -q --max-time 30 -sS -w '\n%{http_code}' -X POST -H @- \
    -H "$ACCEPT" -H "$VERSION" -H "$JSON" --data-binary "@$scratch/mint.json" \
    "$API/app/installations/$installation/access_tokens" && printf '\n0' || printf '\n%s' "$?")
jwt=""
rm -f "$scratch/mint.json"
# curl's own exit comes last: a failed transfer is never trusted, however whole its answer reads (issue 1303).
minted_exit=$(printf '%s\n' "$minted" | tail -n 1)
minted=$(printf '%s\n' "$minted" | sed '$d')
minted_status=$(printf '%s\n' "$minted" | tail -n 1)
# Three whole digits, or none: a last line curl did not write is the answer's, and is kept, since a token cut short
# may stand on it (issue 1303).
case "$minted_status" in [0-9][0-9][0-9]) ;; *) minted_status="" ;; esac
[ -z "$minted_status" ] || minted=$(printf '%s\n' "$minted" | sed '$d')
token=$(printf '%s\n' "$minted" | crlf_off | python3 -I -S -c '
import json, re, sys
text = sys.stdin.read()
try:
    data = json.loads(text)
except ValueError:
    data = None
token = data.pop("token", "") if isinstance(data, dict) else ""
token = token if isinstance(token, str) else ""
kept = json.dumps(data) if data is not None else "(an answer that is not JSON, not kept)"
# Nor is an answer kept that holds its token again, or another token field at any depth (issue 1303, Astra).
if data is not None and (token and token in kept or re.search(r"\"token\"\s*:", kept)):
    kept = "(an answer that still holds a secret-shaped field or value, not kept)"
with open(sys.argv[1], "w") as raw:
    raw.write("HTTP/2 %s\n\n%s\n" % (sys.argv[2], kept))
sys.stdout.write(token)' "$scratch/raw-2" "${minted_status:-000}" 2>/dev/null || true)
(cd "$root" && python3 -I -S "$root/tools/redact_trial.py" < "$scratch/raw-2" > "$out/clean-2") 2> "$out/redacted-2"
drop "$scratch/raw-2"
asked="$asked{\"n\": 2, \"call\": \"POST /app/installations/$installation/access_tokens\", \"body\": {\"repositories\": [\"${repo#*/}\"], \"permissions\": {\"contents\": \"read\"}}, \"status\": \"${minted_status:-none}\"},"
if [ "$minted_status" != 201 ] || [ "$minted_exit" != 0 ] || [ -z "$token" ]; then
    # Not a whole 201: the token read, or else one found in what came back, is revoked at once and nothing is read
    # with it. A revocation that fails leaves it set, for the exit trap to try once more (issue 1303).
    # The mint mark stays until what came back is told, so a stop before then is told as a stop mid-mint.
    [ -n "$token" ] || token=$(token_in "$minted")
    minted=""
    if [ -n "$token" ]; then
        revoked=$(revoke || true)
        if [ "$revoked" = 204 ]; then
            token=""
            echo "trial_p4_narrow: the mint's answer was not a whole 201 (status ${minted_status:-none}); its token was" \
                "revoked at once, and nothing was read." >&2
        else
            unrevoked "$revoked"
        fi
        minting=""
        exit 1
    fi
    # A 4xx refusal minted nothing, so it is told as no token that may be live. A transfer curl says failed may have
    # no status of its own, its last line the answer's, so it is never told as a refusal.
    case "$minted_exit $minted_status" in "0 "4??)
        echo "trial_p4_narrow: the mint was refused (status $minted_status), so no token was minted. GitHub's answer," \
            "redacted, is $out/clean-2." >&2
        minting=""
        exit 1 ;;
    esac
    live "trial_p4_narrow: no token was read from the mint (status ${minted_status:-none}); if one was minted it was not" \
        "revoked, and expires within an hour; no one holds it to revoke, so to end it sooner the Maintainer suspends" \
        "the App's installation. GitHub's answer, redacted, is $out/clean-2."
    minting=""
    exit 1
fi
minted="" minting=""
echo "minted, narrowed, status 201"

# The three reads.
with_token GET "repos/$repo/contents/"
printf '{"message":"Trial P-4: a write the token does not permit","content":"QSBwbGF0Zm9ybSB0cmlhbC4K"}' > "$scratch/put.json"
with_token PUT "repos/$repo/contents/p4/trial.md" "$scratch/put.json"
rm -f "$scratch/put.json"
with_token GET "repos/$other/contents/"

revoked=$(revoke || true)
if [ "$revoked" != 204 ]; then
    unrevoked "$revoked"
    exit 1
fi
token=""
printf '{"as": "combsmith-sf-trial-author", "app_id": %d, "installation": %d, "narrowed_to": {"repositories": ["%s"], "permissions": {"contents": "read"}}, "revoked": "%s", "reads": [%s]}\n' \
    "$app_id" "$installation" "${repo#*/}" "$revoked" "${asked%,}" > "$out/requests.json"
echo "Done. Hand $out to a session; it holds no credential. The token was revoked with status $revoked."
