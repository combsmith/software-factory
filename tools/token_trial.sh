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
