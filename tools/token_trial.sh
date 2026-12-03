# The shell the token trials share, written once so that a fix reaches each of them (issue 1494). A trial sources it
# right after it finds its root. It only defines functions, and runs nothing.

# Base64url without padding, as a JWT's parts are written.
b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

# A JWT for the App whose id is $1, signed with the key in the file $2, valid from a minute ago for nine minutes. The
# pipe into b64url hides openssl's exit, and openssl writes no signature when it fails, so an empty signature is its
# failure: then nothing is printed and the call fails, and no JWT is sent unsigned.
app_jwt() {
    now=$(date +%s)
    header=$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)
    claims=$(printf '{"iat":%d,"exp":%d,"iss":%d}' $((now - 60)) $((now + 540)) "$1" | b64url)
    signature=$(printf '%s.%s' "$header" "$claims" | openssl dgst -sha256 -sign "$2" -binary | b64url)
    [ -n "$signature" ] || return 1
    printf '%s.%s.%s' "$header" "$claims" "$signature"
}

# What curl -i wrote, with each carriage return dropped. tr reads bytes alone under the C locale; under UTF-8, a byte
# that is no character can stop it.
crlf_off() { LC_ALL=C tr -d '\r'; }

# The status of the last head in what curl -i wrote to the file $1: three whole digits, or nothing. A blank line ends a
# head, and another head follows it only after an interim answer (1xx); after any other head, what follows is the body,
# however it reads. curl writes no proxy's answer to CONNECT, since each read asks it to suppress those headers. awk
# reads bytes under the C locale, as tr does above.
head_status() {
    LC_ALL=C awk 'BEGIN { head = 1 } { sub(/\r$/, "") } head { if (!/^HTTP\/[0-9][0-9.]* [0-9][0-9][0-9]( |$)/) exit; found = $2; head = 0; next } $0 == "" { if (found !~ /^1/) exit; head = 1 } END { print (found ~ /^1/ ? "" : found) }' "$1"
}
