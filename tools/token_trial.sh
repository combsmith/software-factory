# The shell the token trials share, written once so that a fix reaches each of them (issue 1494). A trial sources it
# right after it finds its root. It only defines functions, and runs nothing.

# What curl -i wrote, with each carriage return dropped. tr reads bytes alone under the C locale; under UTF-8, a byte
# that is no character can stop it.
crlf_off() { LC_ALL=C tr -d '\r'; }
