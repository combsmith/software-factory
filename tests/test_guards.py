"""The guards on a Role's own writes (issue 838). `guards/patch.py`: a Role's patch, read as git writes it and applied
byte for byte, or not at all. `guards/push.py`: what a push is told, and the paths apply is asked about.
`guards/opening.py`: what the draft an opening Run opens may say, the Result's own title and body.
`guards/workflows.py`: whether a job takes its settings only from files on the base's protected list (issue 1177)."""
from __future__ import annotations

import json
import os
import pathlib
import random
import subprocess
import tempfile
import unicodedata
import unittest

from guards import contracted, grant, judged as judging, kept, opening, patch, push, workflows

FILE = "100644"
OLD = b"a\nb\nc\nd\ne\nf\ng\nh\n"
CHANGE = (b"diff --git a/docs/a.md b/docs/a.md\nindex 1111111..2222222 100644\n--- a/docs/a.md\n+++ b/docs/a.md\n"
          b"@@ -2,3 +2,3 @@\n b\n-c\n+C\n d\n")
NEW = (b"diff --git a/docs/n.md b/docs/n.md\nnew file mode 100644\nindex 0000000..2222222\n--- /dev/null\n"
       b"+++ b/docs/n.md\n@@ -0,0 +1,2 @@\n+x\n+y\n")
GONE = (b"diff --git a/tests/t.py b/tests/t.py\ndeleted file mode 100644\nindex 1111111..0000000\n"
        b"--- a/tests/t.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n")
RENAMED = (b"diff --git a/docs/a.md b/docs/b.md\nsimilarity index 87%\nrename from docs/a.md\nrename to docs/b.md\n"
           b"index 1111111..2222222 100644\n--- a/docs/a.md\n+++ b/docs/b.md\n@@ -1,2 +1,2 @@\n-a\n+A\n b\n")
COPIED = b"diff --git a/docs/a.md b/docs/c.md\nsimilarity index 100%\ncopy from docs/a.md\ncopy to docs/c.md\n"
MODE = b"diff --git a/docs/a.md b/docs/a.md\nold mode 100644\nnew mode 100755\n"
EMPTY = b"diff --git a/%s b/%s\nnew file mode 100644\nindex 0000000..e69de29\n"
TREE = {"docs/a.md": FILE, "run.sh": "100755", "link": "120000", "vendored": "160000", "tests/t.py": FILE}
HELD = {"docs/a.md": OLD, "run.sh": b"#!/bin/sh\n", "link": b"docs/a.md", "tests/t.py": b"x\n"}


def readable(data: bytes) -> list:
    """The sections of a patch `patch.read` reads: where it reads none an assertion fails, so a rule broken to refuse
    what git writes fails a test, and never raises in one."""
    said = patch.read(data)
    assert said is not None, data
    return said


def section(name: str, hunks: bytes, old: str = None, extended: bytes = b"index 1111111..2222222 100644\n") -> bytes:
    """One section that changes `name`, or `old` into `name`, as git writes it."""
    was = (old or name).encode()
    return b"diff --git a/%s b/%s\n%s--- a/%s\n+++ b/%s\n%s" % (was, name.encode(), extended, was, name.encode(), hunks)


def new_file(hunks: bytes) -> bytes:
    return b"diff --git a/n b/n\nnew file mode 100644\nindex 0000000..2222222\n--- /dev/null\n+++ b/n\n" + hunks


def gone_file(hunks: bytes) -> bytes:
    return b"diff --git a/f b/f\ndeleted file mode 100644\nindex 1111111..0000000\n--- a/f\n+++ /dev/null\n" + hunks


def after(old: bytes, hunks: bytes):
    """What a file of `old` holds once `hunks`, as a patch writes them, are applied; None where they are not its."""
    return patch.content(old, readable(section("docs/a.md", hunks))[0]["hunks"])


def landed(data, tree=None, held=None):
    return patch.applied(data, TREE if tree is None else tree, HELD if held is None else held)


class Patch(unittest.TestCase):
    def test_a_patch_is_read_section_by_section_as_git_writes_it(self):
        line = lambda sign, text: {"sign": sign, "text": text, "bare": False}
        hunk = {"old_start": 1, "old_count": 2, "new_start": 1, "new_count": 2, "lines": [line(b"-", b"a"), line(b"+", b"A"), line(b" ", b"b")]}
        self.assertEqual(patch.read(RENAMED), [{"kind": "rename", "old": "docs/a.md", "new": "docs/b.md", "hunks": [hunk],
                                                "index_mode": "100644", "old_mode": None, "new_mode": None}])
        # Each section in its order: a copy, a change of mode, a file moved, and an empty file made and one removed.
        empty = b"diff --git a/docs/e b/docs/e\nnew file mode 100755\nindex 0000000..e69de29\n"
        gone = b"diff --git a/docs/g b/docs/g\ndeleted file mode 100644\nindex e69de29..0000000\n"
        said = [(s["kind"], s["old"], s["new"], s["old_mode"], s["new_mode"], s["index_mode"])
                for s in readable(COPIED + MODE.replace(b"docs/a.md", b"docs/m.md") + RENAMED + empty + gone)]
        # A link's mode and a submodule's are modes git writes of a file made or removed, and are read: whether such a
        # file may be written is not asked in reading. An index line gives a mode only where the section has no line
        # of its own for one.
        other = (b"diff --git a/l b/l\nnew file mode 120000\nindex 0000000..2222222\n"
                 b"diff --git a/m b/m\ndeleted file mode 160000\nindex 1111111..0000000\n")
        self.assertEqual([(s["old_mode"], s["new_mode"]) for s in readable(other)], [(None, "120000"), ("160000", None)])
        self.assertIsNone(patch.read(MODE + b"index 1111111..2222222\n")[0]["index_mode"])
        self.assertEqual(readable(RENAMED.replace(b" 100644", b" 100755"))[0]["index_mode"], "100755")
        plain = readable(b"diff --git a/f b/f\nold mode 100755\nnew mode 100644\n")[0]       # a mode changed either way
        self.assertEqual((plain["old_mode"], plain["new_mode"]), ("100755", "100644"))
        self.assertEqual(said, [("copy", "docs/a.md", "docs/c.md", None, None, None),
                                ("change", "docs/m.md", "docs/m.md", "100644", "100755", None),
                                ("rename", "docs/a.md", "docs/b.md", None, None, "100644"),
                                ("new", "docs/e", "docs/e", None, "100755", None),
                                ("deleted", "docs/g", "docs/g", "100644", None, None)])
        # A rename that changes the mode is read with both modes, in the order git writes its lines.
        runnable = (b"diff --git a/docs/a.md b/docs/r\nold mode 100644\nnew mode 100755\nsimilarity index 100%\n"
                    b"rename from docs/a.md\nrename to docs/r\n")
        self.assertEqual([(s["kind"], s["old_mode"], s["new_mode"]) for s in readable(runnable)], [("rename", "100644", "100755")])
        # A hash is read from git's shortest abbreviation to a SHA-256 name in full, each side to its own length; a
        # name git abbreviates may be all zeros on a side a file has.
        for hashes in (b"a" * 64 + b".." + b"b" * 64, b"abcd..1234567", b"1234567..abcd", b"0000000..2222222", b"1111111..0000"):
            self.assertEqual(len(readable(RENAMED.replace(b"1111111..2222222", hashes))), 1, hashes)

    def test_a_name_is_read_one_way_or_not_at_all(self):
        good = MODE
        self.assertEqual(len(readable(good)), 1)
        self.assertEqual(landed(good)[1], None)
        names = (b'"docs/a\\303\\251.md"', b"docs/a b.md", b"docs/caf\xc3\xa9.md", b"docs/a\\b.md", b'docs/a"b.md',
                 b"docs/../x", b"./x", b"docs//x", b"/x", b"x/", b".git/config", b"docs/.GIT/x", b"docs/a\tb", b"",
                 b"docs/..", b"docs/.", b"..", b"docs/a\x7f.md", b"C:.git/note", b"C:/note", b"a:b")
        for name in names:
            with self.subTest(name=name):
                data = good.replace(b"docs/a.md", name)
                self.assertIsNone(patch.read(data))
                self.assertEqual(landed(data), (None, patch.UNREADABLE))
        # git's own directory in each form git knows it by on some file system, at any depth; and names that only
        # look like it, which are read.
        for name in (b"git~1/config", b"GIT~1/config", b"docs/git~2/x", b".git./config", b".GIT.../hooks/x", b"git~"):
            with self.subTest(name=name):
                self.assertIsNone(patch.read(good.replace(b"docs/a.md", name)))
        for name in (b".gitignore", b"docs/.gitkeep", b".github/x", b"x.git/y", b"legit~1", b"docs/.git-x", b"git/x"):
            with self.subTest(name=name):
                self.assertEqual(readable(good.replace(b"docs/a.md", name))[0]["new"], name.decode())
        # A name may hold capitals, as most do.
        self.assertEqual((readable(good.replace(b"docs/a.md", b"README.md"))[0]["new"], patch.named("docs/README.md")),
                         ("README.md", True))
        # A name is read alike as text, for a caller that holds a path and no patch; and what is no text is no name.
        self.assertIs(patch.named("docs/a.md"), True)
        # Nor is text of a subclass of str, whose own methods would be read in place of the built-in ones.

        class Said(str):
            def split(self, sep=None, maxsplit=-1):
                return ["docs"]
        self.assertEqual((patch.named(Said("docs")), patch.named(Said("docs/../x"))), (False, False))
        for name in ("", "docs/a b.md", "docs/../x", "docs//x", ".git/config", "docs/caf\u00e9.md", b"docs/a.md", None, ["docs/a.md"],
                     "docs/a.md\n", "docs/a\r", "a\x00b", "a\x7f"):
            self.assertIs(patch.named(name), False, name)
        # A name has no more parts than the bound, which git does not have and no path of this repo's is near.
        deep = "/".join(["d"] * len(patch.DEEPEST))
        self.assertEqual((len(patch.DEEPEST), patch.named(deep), patch.named(deep + "/x")), (32, True, False))
        self.assertEqual(readable(good.replace(b"docs/a.md", deep.encode()))[0]["new"], deep)
        self.assertIsNone(patch.read(good.replace(b"docs/a.md", deep.encode() + b"/x")))
        # Every line that names a file names what the header names: a rename's line, a copy's.
        moved = b"diff --git a/docs/a.md b/docs/b.md\nsimilarity index 100%\nrename from docs/a.md\nrename to docs/b.md\n"
        # A file copied and then moved, as `git diff -C` writes one: a copy's source alone is named again.
        self.assertEqual([said["kind"] for said in readable(COPIED + moved)], ["copy", "rename"])
        for data in (moved.replace(b"rename from docs/a.md", b"rename from run.sh"),
                     moved.replace(b"rename to docs/b.md", b"rename to run.sh"),
                     moved.replace(b"rename to docs/b.md\n", b""), moved.replace(b"similarity index 100%\n", b""),
                     moved.replace(b"rename from docs/a.md\n", b""), COPIED.replace(b"copy from docs/a.md\n", b""),
                     RENAMED.replace(b"similarity index 87%\n", b""),      # and one with hunks, as below 100% alike
                     moved.replace(b"rename", b"copy", 1), moved.replace(b"b/docs/b.md", b"b/docs/a.md"),
                     moved.replace(b"docs/b.md", b"docs/a.md"),      # a file renamed to itself
                     COPIED.replace(b"docs/c.md", b"docs/a.md"),     # and one copied to itself
                     # a rename and a copy are held name by name: a name that is none, on one side alone
                     moved.replace(b"docs/b.md", b".git/config"), moved.replace(b"docs/a.md", b".git/config"),
                     COPIED.replace(b"docs/c.md", b"docs/c d.md"), COPIED.replace(b"docs/a.md", b"docs/.."),
                     # a copy whose own lines name another file than its header does, on either side
                     COPIED.replace(b"copy from docs/a.md", b"copy from run.sh"), COPIED.replace(b"copy to docs/c.md", b"copy to run.sh"),
                     # one line of a rename or a copy, on a section that is otherwise a change of mode
                     b"diff --git a/docs/a.md b/docs/a.md\nold mode 100644\nnew mode 100755\nrename from run.sh\n",
                     b"diff --git a/docs/a.md b/docs/a.md\nold mode 100644\nnew mode 100755\ncopy to run.sh\n",
                     moved.replace(b"similarity index 100%", b"similarity index x%"), RENAMED.replace(b"index 87%", b"index x%"),
                     b"diff --git a/docs/a.md b/run.sh\nold mode 100644\nnew mode 100755\n",     # two names and no rename
                     moved + b"copy from docs/a.md\ncopy to docs/b.md\n"):
            with self.subTest(data=data):
                self.assertIsNone(patch.read(data))
                self.assertEqual(landed(data), (None, patch.UNREADABLE))

    def test_what_is_not_a_patch_as_git_writes_it_is_unreadable(self):
        cases = (
            b"", "", None, MODE.decode(), MODE[:-1], b"\n", b"From x\n" + MODE, MODE + b"\n", MODE + b"trailer\n", MODE + b" ",
            MODE.replace(b"diff --git a/docs/a.md b/docs/a.md\n", b""),
            # A section's first line is git's, with git's two sides before its two names.
            b"some words a/docs/a.md b/docs/a.md\nold mode 100644\nnew mode 100755\n",
            MODE.replace(b"diff --git a/", b"diff --git "), MODE.replace(b" b/docs/a.md\nold", b" docs/a.md\nold"),
            MODE.replace(b" b/docs/a.md\nold", b" x/docs/a.md\nold"), MODE.replace(b"diff --git a/", b"diff --git x/"),
            # The lines under it are git's, each once; an index line gives two hashes, and a mode git writes or none.
            RENAMED.replace(b"index 1111111..2222222 100644\n", b"something else\n"),
            RENAMED.replace(b"index 1111111..2222222 100644\n", b"index 1111111..2222222 100644\nindex 1111111..2222222 100644\n"),
            RENAMED.replace(b"1111111..2222222", b"1111111.2222222"),
            RENAMED.replace(b"2222222 100644", b"2222222 file"),
            b"diff --git a/x.bin b/x.bin\nindex 1111111..2222222 100644\nGIT binary patch\nliteral 2\nJcmZQ%0000\n\n",
            b"diff --git a/x.bin b/x.bin\nindex 1111111..2222222 100644\nBinary files a/x.bin and b/x.bin differ\n",
            b"diff --git a/docs/a.md b/docs/a.md\nindex 1111111..2222222 100644\n",           # a section that changes nothing
            b"diff --git a/docs/a.md b/docs/a.md\nold mode 100644\n",
            b"diff --git a/docs/a.md b/docs/a.md\nold mode 100644\nnew mode rwx\n",
            b"diff --git a/n b/n\ndeleted file mode 100644\nnew file mode 100644\nindex 0000000..0000000\n",
            b"diff --git a/n b/n\nold mode 100644\nnew mode 100755\nnew file mode 100644\nindex 0000000..2222222\n",
            # A mode git does not write; a change of mode to the same mode; a second mode on the index line.
            b"diff --git a/f b/f\nold mode 100644\nnew mode 999\n", b"diff --git a/f b/f\nold mode 1\nnew mode 100644\n",
            b"diff --git a/n b/n\nnew file mode 7\nindex 0000000..2222222\n",
            b"diff --git a/f b/f\ndeleted file mode 0100644\nindex 1111111..0000000\n",
            b"diff --git a/f b/f\nold mode 100644\nnew mode 100644\n",
            b"diff --git a/n b/n\nnew file mode 100644\nindex 0000000..2222222 100755\n",
            b"diff --git a/f b/f\ndeleted file mode 100644\nindex 1111111..0000000 100644\n",
            b"diff --git a/f b/f\nindex 1111111..2222222 120000\nold mode 100644\nnew mode 100755\n",
            MODE + b"index 1111111..2222222 100755\n",
            # What only a rename or a copy has, on a section that is neither.
            b"diff --git a/a b/b\nnew file mode 100644\nsimilarity index 100%\nrename from a\nrename to b\nindex 0000000..2222222\n",
            b"diff --git a/f b/f\nold mode 100644\nnew mode 100755\nsimilarity index 100%\n",
            b"diff --git a/a b/b\ndeleted file mode 100644\nsimilarity index 100%\nrename from a\nrename to b\nindex 1111111..0000000\n",
            b"diff --git a/f b/f\nold mode 100644\nnew mode 100755\ndeleted file mode 100644\nindex 1111111..0000000\n",
            # How alike two files are is a whole number of percent, of a digit at least and 100 at most.
            RENAMED.replace(b"index 87%", b"index 87"), RENAMED.replace(b"index 87%", b"index 101%"),
            RENAMED.replace(b"index 87%", b"index 1000%"), RENAMED.replace(b"index 87%", b"index 087%"),
            RENAMED.replace(b"index 87%", b"index 07%"), RENAMED.replace(b"index 87%", b"index %"),
            # One section git does not write, after one it does, leaves the patch unread, not read in part.
            MODE + b"diff --git a/x b/x\nold mode 100644\n",
            # A change of mode is a file's, between its two modes: git writes a change of type as a removal and a new file.
            b"diff --git a/f b/f\nold mode 100644\nnew mode 120000\n", b"diff --git a/f b/f\nold mode 120000\nnew mode 100644\n",
            b"diff --git a/f b/f\nold mode 100755\nnew mode 160000\n",
            b"diff --git a/a b/l\nold mode 100644\nnew mode 120000\nsimilarity index 100%\nrename from a\nrename to l\n",
            b"diff --git a/l b/c\nold mode 120000\nnew mode 100644\nsimilarity index 100%\ncopy from l\ncopy to c\n",
            # git writes a section's lines in one order: its modes, how alike, a rename's or a copy's lines, the index.
            b"diff --git a/f b/f\nnew mode 100755\nold mode 100644\n",
            b"diff --git a/a b/b\nsimilarity index 100%\nrename to b\nrename from a\n",
            b"diff --git a/a b/c\nsimilarity index 100%\ncopy to c\ncopy from a\n",
            b"diff --git a/a b/b\nrename from a\nrename to b\nsimilarity index 100%\n",
            b"diff --git a/a b/b\nsimilarity index 100%\nold mode 100644\nnew mode 100755\nrename from a\nrename to b\n",
            RENAMED.replace(b"similarity index 87%\n", b"index 1111111..2222222 100644\nsimilarity index 87%\n"),
            b"diff --git a/n b/n\nindex 0000000..2222222\nnew file mode 100644\n",
            # An index line's hashes are lower hex, of four characters to a SHA-256 name in full; a new file's first is
            # zeros and a removed one's second. A new file and a removed one have an index line, and a section with no
            # mode line of its own has its mode there.
            RENAMED.replace(b"1111111..2222222", b"1111111..222222F"), RENAMED.replace(b"1111111..2222222", b"111111F..2222222"),
            RENAMED.replace(b"1111111..2222222", b"a" * 65 + b"..2222222"), RENAMED.replace(b"1111111..2222222", b"1111111.." + b"b" * 65),
            RENAMED.replace(b"1111111..", b"1.."), RENAMED.replace(b"1111111..", b"11.."), RENAMED.replace(b"1111111..", b"111.."),
            RENAMED.replace(b"..2222222", b"..2"), RENAMED.replace(b"..2222222", b"..22"), RENAMED.replace(b"..2222222", b"..222"),
            b"diff --git a/n b/n\nnew file mode 100644\nindex 1111111..2222222\n",
            b"diff --git a/f b/f\ndeleted file mode 100644\nindex 1111111..2222222\n",
            b"diff --git a/n b/n\nnew file mode 100644\n", b"diff --git a/f b/f\ndeleted file mode 100644\n",
            RENAMED.replace(b" 100644", b""),
            # No path is in two sections: none written twice, and no file removed and one made at its path, which is
            # how git writes a change of a file's type.
            MODE + MODE, RENAMED + MODE.replace(b"docs/a.md", b"docs/b.md"), COPIED + COPIED.replace(b"docs/a.md", b"run.sh"),
            MODE + COPIED + MODE,
            # Nor is a path named again once a section renames or removes it, nor one a section made read again.
            RENAMED + RENAMED.replace(b"docs/b.md", b"docs/c.md"), RENAMED + MODE,
            RENAMED + b"diff --git a/run.sh b/docs/a.md\nsimilarity index 100%\nrename from run.sh\nrename to docs/a.md\n",
            b"diff --git a/docs/a.md b/docs/a.md\ndeleted file mode 100644\nindex 1111111..0000000\n" + RENAMED,
            RENAMED + b"diff --git a/docs/b.md b/docs/c.md\nsimilarity index 100%\nrename from docs/b.md\nrename to docs/c.md\n",
            # Nor is a path changed in place moved away after: git writes a copy of it after its change, never a rename.
            MODE + RENAMED,
            # No file made stands where another made needs a directory, whichever comes first, at any depth.
            EMPTY % ((b"d/e",) * 2) + EMPTY % ((b"d/e/x",) * 2), EMPTY % ((b"d/e/x",) * 2) + EMPTY % ((b"d/e",) * 2),
            b"diff --git a/f b/f\ndeleted file mode 100644\nindex 1111111..0000000\n"
            b"diff --git a/f b/f\nnew file mode 120000\nindex 0000000..2222222\n",
            b"diff --git a/f b/f\nnew file mode 100644\nindex 0000000..2222222\n"
            b"diff --git a/f b/f\ndeleted file mode 100644\nindex 1111111..0000000\n",
        )
        for data in cases:
            with self.subTest(data=data):
                self.assertIsNone(patch.read(data))
                self.assertIsNone(patch.sources(data))
                self.assertEqual(landed(data), (None, patch.UNREADABLE))
        # A file removed and a directory made in its place, as git writes it, is read.
        gone = EMPTY.replace(b"new", b"deleted").replace(b"0000000..e69de29", b"e69de29..0000000")
        self.assertEqual(len(readable(gone % ((b"e",) * 2) + EMPTY % ((b"e/x",) * 2))), 2)
        # A file changed in place and then copied, as git writes it, is read.
        self.assertEqual([said["kind"] for said in readable(MODE + COPIED)], ["change", "copy"])
        # How alike two files are is asked its length before its value, which is never built of a count too long.
        said, number = [], patch._number
        patch._number = lambda digits: said.append(digits) or number(digits)
        try:
            self.assertIsNone(patch.read(RENAMED.replace(b"87", b"9" * 4000)))
        finally:
            patch._number = number
        self.assertEqual(said, [])
        # Two files wholly alike and wholly unlike are read: the first with no hunk, the second with its hunks.
        self.assertEqual([len(readable(data)) for data in (COPIED, RENAMED.replace(b"index 87%", b"index 0%"))], [1, 1])
        # git says a rename is 100% alike where it only moved lines, and still writes the hunk that moves them.
        moved = (b"diff --git a/f b/g\nsimilarity index 100%\nrename from f\nrename to g\nindex 422c2b7..0e1677a 100644\n"
                 b"--- a/f\n+++ b/g\n@@ -1,2 +1,2 @@\n-a\n b\n+a\n")
        self.assertEqual([len(section["hunks"]) for section in readable(moved)], [1])
        # What is bytes of a subclass is not read: its own methods would be read in place of the built-in ones.

        class Said(bytes):
            def split(self, sep=None, maxsplit=-1):
                return MODE.split(b"\n")
        self.assertIsNone(patch.read(Said(b"x")))

    def test_a_sections_hunks_are_read_as_their_headers_count_them(self):
        line = lambda sign, text: {"sign": sign, "text": text, "bare": False}
        hunk = {"old_start": 2, "old_count": 3, "new_start": 2, "new_count": 3,
                "lines": [line(b" ", b"b"), line(b"-", b"c"), line(b"+", b"C"), line(b" ", b"d")]}
        self.assertEqual(patch.read(CHANGE), [{"kind": "change", "old": "docs/a.md", "new": "docs/a.md", "hunks": [hunk],
                                               "index_mode": "100644", "old_mode": None, "new_mode": None}])
        # A file changed and then copied, as git writes it; the file moved is another, as no file changed is moved.
        moved = RENAMED.replace(b"docs/a.md", b"run.sh")
        said = [(s["kind"], s["old"], s["new"], len(s["hunks"])) for s in readable(NEW + GONE + MODE + COPIED + moved)]
        self.assertEqual(said, [("new", "docs/n.md", "docs/n.md", 1), ("deleted", "tests/t.py", "tests/t.py", 1),
                                ("change", "docs/a.md", "docs/a.md", 0), ("copy", "docs/a.md", "docs/c.md", 0),
                                ("rename", "run.sh", "docs/b.md", 1)])
        # A copy with edits is read with its hunks, as a rename with edits is.
        edited = (COPIED.replace(b"100%", b"87%") + b"index 1111111..2222222 100644\n--- a/docs/a.md\n+++ b/docs/c.md\n"
                  b"@@ -1 +1 @@\n-a\n+A\n")
        self.assertEqual([(s["kind"], len(s["hunks"])) for s in readable(edited)], [("copy", 1)])
        # After a header's second `@@` git writes nothing, or a space and the line the hunk stands under. A line's
        # bytes are its own to the last: a space, a tab or a carriage return at its end is read.
        under = readable(section("docs/a.md", b"@@ -2,3 +2,3 @@ def f():\n b \t\r\n-c \r\n+C\t\r\n d\n"))[0]["hunks"][0]
        self.assertEqual([said["text"] for said in under["lines"]], [b"b \t\r", b"c \r", b"C\t\r", b"d"])
        # And from the first: a line put in with spaces before it, and an empty one, are each their own bytes.
        spaced = readable(section("docs/a.md", b"@@ -1 +1,3 @@\n a\n+    x\n+\n"))[0]["hunks"][0]
        self.assertEqual([(said["sign"], said["text"]) for said in spaced["lines"]], [(b" ", b"a"), (b"+", b"    x"), (b"+", b"")])
        # So is a line taken out, or one both sides hold, with spaces or a tab before it, and an empty one of each.
        kept = readable(section("docs/a.md", b"@@ -1,5 +1,2 @@\n  \tb\n \n-    c\n-\t d\n-\n"))[0]["hunks"][0]
        self.assertEqual([(said["sign"], said["text"]) for said in kept["lines"]],
                         [(b" ", b" \tb"), (b" ", b""), (b"-", b"    c"), (b"-", b"\t d"), (b"-", b"")])
        # Each hunk of a section is read, with each side's own place and count.
        two = readable(section("docs/a.md", b"@@ -2,2 +2,3 @@\n b\n+C\n d\n@@ -9,3 +10,2 @@\n x\n-y\n z\n"))[0]["hunks"]
        self.assertEqual([(h["old_start"], h["old_count"], h["new_start"], h["new_count"], len(h["lines"])) for h in two],
                         [(2, 2, 2, 3, 3), (9, 3, 10, 2, 3)])
        self.assertEqual(readable(section("docs/a.md", b"@@ -999999999 +999999999 @@\n-a\n+A\n"))[0]["hunks"][0]["old_start"],
                         999999999)
        # A count of 0 says where a hunk stands: after the line its start names, or at the top for 0. Lines taken out
        # leave the new side at the line before them, and each new side stands where the hunks before it put it.
        for hunks, places in ((b"@@ -0,0 +1 @@\n+x\n", [(0, 0, 1, 1)]), (b"@@ -2,0 +3 @@\n+x\n", [(2, 0, 3, 1)]),
                              (b"@@ -2,2 +1,0 @@\n-b\n-c\n", [(2, 2, 1, 0)]),
                              (b"@@ -1 +1,3 @@\n-a\n+x\n+y\n+z\n@@ -3,0 +6 @@\n+w\n", [(1, 1, 1, 3), (3, 0, 6, 1)]),
                              (b"@@ -1,3 +0,0 @@\n-a\n-b\n-c\n@@ -5 +2 @@\n-e\n+E\n", [(1, 3, 0, 0), (5, 1, 2, 1)])):
            with self.subTest(hunks=hunks):
                read = readable(section("docs/a.md", hunks))[0]["hunks"]
                self.assertEqual([(h["old_start"], h["old_count"], h["new_start"], h["new_count"]) for h in read], places)
        # A hunk changes a line, or only the newline at a last line's end; a line may move past one both sides hold.
        for hunks in (b"@@ -1 +1 @@\n-a\n\\ No newline at end of file\n+a\n", b"@@ -1,2 +1,2 @@\n-a\n b\n+a\n"):
            self.assertEqual(len(readable(section("docs/a.md", hunks))[0]["hunks"]), 1, hunks)
        # A count a header leaves out is one line; git's marker says the line before it has no newline at its end,
        # in a hunk or after its last line.
        marker = b"\\ No newline at end of file\n"
        for lines, bare in ((b"-a\n" + marker + b"+A\n", [True, False]), (b"-a\n+A\n" + marker, [False, True]),
                            (b"-a\n" + marker + b"+A\n" + marker, [True, True])):
            hunk = readable(section("docs/a.md", b"@@ -1 +1 @@\n" + lines))[0]["hunks"][0]
            self.assertEqual((hunk["old_count"], hunk["new_count"], [said["bare"] for said in hunk["lines"]]), (1, 1, bare))
            self.assertEqual([said["text"] for said in hunk["lines"]], [b"a", b"A"])      # a marked line's bytes are its own
        ends = readable(section("docs/a.md", b"@@ -1,2 +1,2 @@\n-a\n+A\n b\n" + marker))[0]["hunks"][0]
        self.assertEqual([(said["text"], said["bare"]) for said in ends["lines"]], [(b"a", False), (b"A", False), (b"b", True)])

    def test_a_hunk_or_a_side_git_does_not_write_is_unreadable(self):
        marker = b"\\ No newline at end of file\n"
        good = section("docs/a.md", b"@@ -1 +1 @@\n-a\n+A\n")
        self.assertEqual(len(readable(good)), 1)
        cases = (
            CHANGE.decode(), CHANGE[:-1], CHANGE + b"\n", CHANGE + b"trailer\n", CHANGE + b" ",
            # Each side names what the header names, the old side of a new file and the new side of a removed one nothing.
            good.replace(b"--- a/docs/a.md", b"--- a/run.sh"), good.replace(b"+++ b/docs/a.md", b"+++ b/run.sh"),
            good.replace(b"+++ b/docs/a.md", b"+++ /dev/null"), good.replace(b"--- a/docs/a.md", b"--- /dev/null"),
            good.replace(b"+++ b/docs/a.md", b"+++ b/docs/a.md\t"),
            NEW.replace(b"--- /dev/null", b"--- a/docs/n.md"), GONE.replace(b"+++ /dev/null", b"+++ b/tests/t.py"),
            # The sides with no hunk under them; one side alone; a side as a patch's last line.
            CHANGE.replace(b"+++ b/docs/a.md\n", b""), CHANGE.replace(b"@@ -2,3 +2,3 @@\n b\n-c\n+C\n d\n", b""),
            new_file(b""), b"diff --git a/f b/f\nold mode 100644\nnew mode 100755\n--- a/f\n+++ b/f\n",
            b"diff --git a/f b/f\nindex 1111111..2222222 100644\n--- a/f\n",
            # A hunk cut short, or longer than its header counts; a line with no sign; a header git does not write.
            CHANGE.replace(b" d\n", b""), CHANGE.replace(b" d\n", b" d\n e\n"), CHANGE.replace(b" b\n", b"b\n"),
            CHANGE.replace(b" b\n", b"\n"), CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 @@"),
            CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,3"), CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,03 +2,3 @@"),
            CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,x @@"), CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,3,1 @@"),
            CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,-3 @@"),
            CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -1000000000,3 +2,3 @@"), CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -1000000000,3 +1000000000,3 @@"),
            section("docs/a.md", b"@@ -0,x +1 @@\n+A\n"), section("docs/a.md", b"@@ -1 +0,x @@\n-a\n"),
            CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,3 @@def f():"), CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,3 @@@"),
            CHANGE.replace(b"@@ -2,3 +2,3 @@", b"@@ -2,3 +2,3 @@\r"),
            section("docs/a.md", b"@@ -1,0 +1,0 @@\n"), section("docs/a.md", b"@@ -1 +1 @@\n" + marker + b"-a\n+A\n"),
            section("docs/a.md", b"@@ -1 +1 @@\n-a\n" + marker + marker + b"+A\n"),
            section("docs/a.md", b"@@ -1 +1 @@\n-a\n\\ No newline\n+A\n"),
            # A hunk that changes nothing; a new file with an old line or two hunks; a removed one with a new line.
            section("docs/a.md", b"@@ -1,2 +1,2 @@\n a\n b\n"),
            new_file(b"@@ -1 +1,2 @@\n a\n+b\n"), new_file(b"@@ -0,0 +1 @@\n+x\n@@ -0,0 +2 @@\n+y\n"),
            gone_file(b"@@ -1,2 +1 @@\n a\n-b\n"), gone_file(b"@@ -1 +0,0 @@\n-a\n@@ -2 +0,0 @@\n-b\n"),
            new_file(b"@@ -0,0 +1 @@\n+x\n@@ -0,0 +1 @@\n+y\n"), gone_file(b"@@ -1 +0,0 @@\n-a\n@@ -1 +0,0 @@\n-b\n"),
            new_file(b"@@ -0,0 +1 @@\n+x\n@@ -1,0 +3 @@\n+y\n"), gone_file(b"@@ -1 +0,0 @@\n-a\n@@ -3 +1,0 @@\n-c\n"),
            # The one hunk of either stands at line 1 of the side that has lines, and at line 0 of the other.
            new_file(b"@@ -7,0 +8 @@\n+x\n"), new_file(b"@@ -0,0 +2 @@\n+x\n"), new_file(b"@@ -0,1 +1,2 @@\n a\n+b\n"),
            gone_file(b"@@ -2 +1,0 @@\n-a\n"), gone_file(b"@@ -2 +0,0 @@\n-a\n"), gone_file(b"@@ -1,2 +0,1 @@\n-a\n b\n"),
            # A hunk after one that holds git's marker: the file ended there, on one side or on both.
            section("f", b"@@ -1 +1 @@\n-a\n" + marker + b"+A\n" + marker + b"@@ -3 +3 @@\n-b\n+B\n"),
            section("f", b"@@ -1 +1 @@\n-a\n+A\n" + marker + b"@@ -3 +3 @@\n-c\n+C\n"),
            section("f", b"@@ -1 +1 @@\n-a\n" + marker + b"+A\n@@ -3,0 +4 @@\n+c\n"),
            # git's marker on a line that is not the last of its side, which git would join to the next.
            section("f", b"@@ -1 +1,2 @@\n-a\n+A\n" + marker + b"+B\n"), section("f", b"@@ -1,2 +1 @@\n-a\n" + marker + b"-b\n+A\n"),
            section("f", b"@@ -1,2 +1,2 @@\n a\n" + marker + b"-b\n+B\n"), section("f", b"@@ -1,2 +1,2 @@\n-a\n+A\n" + marker + b" b\n"),
            section("f", b"@@ -1 +1 @@\n-a\n+A\n" + marker + marker),
            # A line both sides hold after git's marker on an old line, or on a new one: that side had ended.
            section("f", b"@@ -1,2 +1 @@\n-a\n" + marker + b" b\n"), section("f", b"@@ -1 +1,2 @@\n+A\n" + marker + b" b\n"),
            # git's marker on an empty line, in a hunk or after its last: a line of no byte and no newline is no line.
            section("f", b"@@ -1 +1,2 @@\n a\n+\n" + marker), section("f", b"@@ -1 +1 @@\n-\n" + marker + b"+A\n"),
            section("f", b"@@ -1 +1 @@\n+\n" + marker + b"-a\n"), section("f", b"@@ -1,2 +1 @@\n a\n-\n" + marker),
            section("f", b"@@ -1,2 +1,2 @@\n-a\n+A\n \n" + marker),
            # A NUL in a line is a binary change written as text, and in the line a hunk stands under too.
            section("docs/a.md", b"@@ -1 +1 @@\n-a\n+A\x00\n"), section("docs/a.md", b"@@ -1 +1 @@\n-a\x00\n+A\n"),
            section("docs/a.md", b"@@ -1 +1 @@ f\x00g\n-a\n+A\n"),
            # Hunks out of their order, over each other, touching, or one again; a new side's start that is not where
            # the old side's and the hunks before put it; a start of 0 on a side that counts lines.
            section("f", b"@@ -5 +5 @@\n-b\n+B\n@@ -2 +2 @@\n-x\n+X\n"), section("f", b"@@ -5,2 +5 @@\n-b\n-c\n+B\n@@ -6 +5 @@\n-c\n+X\n"),
            section("f", b"@@ -5 +5 @@\n-b\n+B\n@@ -6 +6 @@\n-c\n+C\n"), section("f", b"@@ -5 +5 @@\n-b\n+B\n@@ -5,0 +6 @@\n+x\n"),
            section("f", b"@@ -1 +1 @@\n-a\n+A\n@@ -1 +1 @@\n-a\n+A\n"), section("f", b"@@ -0,0 +1 @@\n+x\n@@ -0,0 +2 @@\n+z\n"),
            section("f", b"@@ -5,2 +4,2 @@\n b\n-c\n+C\n"), section("f", b"@@ -5,2 +1,0 @@\n-b\n-c\n"),
            section("f", b"@@ -5,2 +5,0 @@\n-b\n-c\n"), section("f", b"@@ -8,0 +8 @@\n+x\n"),
            section("f", b"@@ -2,2 +2,3 @@\n b\n+C\n d\n@@ -9,3 +9,2 @@\n x\n-y\n z\n"),
            section("f", b"@@ -0,2 +0,2 @@\n a\n-b\n+B\n"), section("f", b"@@ -1 +0 @@\n-a\n+A\n"),
            # A count of one written out, which git leaves out; a space after the second `@@` and no line after it.
            section("f", b"@@ -1,1 +1 @@\n-a\n+A\n"), section("f", b"@@ -1 +1,1 @@\n-a\n+A\n"),
            section("f", b"@@ -1 +1 @@ \n-a\n+A\n"),
            # A line put in before one taken out, in a run of changes: git writes the old side's first.
            section("f", b"@@ -1 +1 @@\n+A\n-a\n"), section("f", b"@@ -1,3 +1,3 @@\n a\n+B\n-b\n c\n"),
            # A hunk whose two sides are the same lines, newline for newline: it changes nothing.
            section("f", b"@@ -1 +1 @@\n-a\n+a\n"), section("f", b"@@ -1,3 +1,3 @@\n a\n-b\n+b\n c\n"),
            section("f", b"@@ -1 +1 @@\n-a\n" + marker + b"+a\n" + marker),
            # Hunks with no index line, which git writes for every change of bytes.
            section("docs/a.md", b"@@ -1 +1 @@\n-a\n+A\n", extended=b""),
            # A rename or a copy below 100% alike with no hunk.
            RENAMED[:RENAMED.index(b"--- ")], COPIED.replace(b"100%", b"87%") + b"index 1111111..2222222 100644\n",
            # The old side's name, run on.
            good.replace(b"--- a/docs/a.md", b"--- a/docs/a.md.bak"),
        )
        for data in cases:
            with self.subTest(data=data):
                self.assertIsNone(patch.read(data))
                self.assertIsNone(patch.sources(data))
                self.assertEqual(landed(data), (None, patch.UNREADABLE))

    def test_sources_names_each_file_a_patch_reads_once_and_no_new_file(self):
        self.assertEqual(patch.sources(CHANGE), ["docs/a.md"])
        self.assertEqual(patch.sources(NEW), [])
        self.assertEqual(patch.sources(RENAMED), ["docs/a.md"])
        # A file read with no hunk is read all the same: a copy, a rename and a change of mode, each alone.
        whole = b"diff --git a/run.sh b/bin/run.sh\nsimilarity index 100%\nrename from run.sh\nrename to bin/run.sh\n"
        self.assertEqual([patch.sources(data) for data in (COPIED, whole, MODE)], [["docs/a.md"], ["run.sh"], ["docs/a.md"]])
        self.assertEqual(patch.sources(CHANGE + COPIED + GONE), ["docs/a.md", "tests/t.py"])
        self.assertEqual(patch.sources(COPIED + CHANGE), ["docs/a.md"])      # by the name it reads, not the one it writes
        # In the patch's order, not the names': and two files of one name in two directories are two files.
        self.assertEqual(patch.sources(GONE + CHANGE), ["tests/t.py", "docs/a.md"])
        self.assertEqual(patch.sources(CHANGE.replace(b"docs/a.md", b"tests/a.md") + CHANGE), ["tests/a.md", "docs/a.md"])
        # A new file reads none, and the files after it are named all the same.
        self.assertEqual(patch.sources(NEW + CHANGE + NEW.replace(b"n.md", b"m.md") + GONE), ["docs/a.md", "tests/t.py"])

    def test_a_hunk_stands_where_its_header_says_and_nowhere_else(self):
        # Two hunks of one file, each where its header says; a line added at the top, one taken from the end. Where
        # hunks stand to each other and where each new side begins `read` holds, from the patch alone.
        self.assertEqual(after(OLD, b"@@ -1,2 +1,3 @@\n+z\n a\n b\n@@ -7,2 +8 @@\n g\n-h\n"), b"z\na\nb\nc\nd\ne\nf\ng\n")
        # A hunk of no context: lines put in after line 3, and lines taken out with nothing put back.
        self.assertEqual(after(OLD, b"@@ -3,0 +4,2 @@\n+x\n+y\n"), b"a\nb\nc\nx\ny\nd\ne\nf\ng\nh\n")
        self.assertEqual(after(OLD, b"@@ -2,2 +1,0 @@\n-b\n-c\n"), b"a\nd\ne\nf\ng\nh\n")
        # Lines put in after a hunk that grew the file stand by the old side's count, not the new side's.
        self.assertEqual(after(b"a\nb\nc\n", b"@@ -0,0 +1 @@\n+x\n@@ -2,0 +4 @@\n+y\n"), b"x\na\nb\ny\nc\n")
        # A file's bytes are bytes, not text: a line no hunk names is kept as it is, whatever it holds.
        self.assertEqual(after(b"a\n\xff\xfe\n", b"@@ -1 +1 @@\n-a\n+A\n"), b"A\n\xff\xfe\n")
        # An empty line is a line like another: one the file does not hold there is not this file's.
        self.assertIsNone(after(b"keep\n", b"@@ -1 +0,0 @@\n-\n"))
        self.assertEqual(after(b"\nkeep\n", b"@@ -1 +0,0 @@\n-\n"), b"keep\n")
        # A carriage return is a byte of its line, and stays one: at a line's end, or in the middle of it.
        self.assertEqual(after(b"a\r\nb\r\n", b"@@ -1,2 +1,2 @@\n-a\r\n+A\r\n b\r\n"), b"A\r\nb\r\n")
        self.assertEqual(after(b"a\rb\nc\x0cd\n", b"@@ -1 +1 @@\n-a\rb\n+A\rb\n"), b"A\rb\nc\x0cd\n")
        self.assertIsNone(after(b"a\r\nb\r\n", b"@@ -1,2 +1,2 @@\n a\n-b\r\n+B\r\n"))      # and a line without it is another line
        # No hunk at all leaves the bytes as they were, whatever their last line ends in.
        self.assertEqual([patch.content(old, []) for old in (b"keep\n", b"keep", b"", b"\n", b"a\n\n")],
                         [b"keep\n", b"keep", b"", b"\n", b"a\n\n"])
        # Nothing is searched for: lines that are the file's two lines further down are not this hunk's.
        twice = b"a\nb\nc\nd\nb\nc\nd\n"
        self.assertEqual(after(twice, b"@@ -5,2 +5,2 @@\n b\n-c\n+C\n"), b"a\nb\nc\nd\nb\nC\nd\n")
        # Lines taken from further down with nothing put back; a line put in after the file's last.
        self.assertEqual(after(twice, b"@@ -5,2 +4,0 @@\n-b\n-c\n"), b"a\nb\nc\nd\nd\n")
        self.assertEqual(after(twice, b"@@ -7,0 +8 @@\n+x\n"), twice + b"x\n")
        self.assertEqual(after(twice, b"@@ -0,0 +1 @@\n+x\n"), b"x\n" + twice)      # and one before its first
        for wrong in (b"@@ -3,2 +3,2 @@\n b\n-c\n+C\n",          # the lines of line 2, said to stand at line 3
                      b"@@ -5,2 +5,2 @@\n b\n-x\n+C\n",          # a line the file does not hold there
                      b"@@ -5,2 +5,2 @@\n b \n-c\n+C\n",         # a line with a space more
                      b"@@ -7,2 +7,2 @@\n d\n-e\n+E\n",          # a hunk past the file's end
                      b"@@ -8,0 +9 @@\n+x\n",                   # a line put in a line past the file's end
                      b"@@ -1 +1 @@\n-a\n+A\n@@ -7,2 +7,2 @@\n d\n-e\n+E\n"):     # a second hunk past it
            with self.subTest(wrong=wrong):
                self.assertIsNone(after(twice, wrong))

        # Two hunks with a line between them each stand; the first hunk may stand at the file's first line.
        apart = b"@@ -1 +1 @@\n-a\n+A\n@@ -3 +3 @@\n-c\n+C\n@@ -5 +5 @@\n-b\n+B\n"
        self.assertEqual(after(twice, apart), b"A\nb\nC\nd\nB\nc\nd\n")

    def test_the_newline_at_a_files_end_is_as_the_patch_says(self):
        marker = b"\\ No newline at end of file\n"
        bare = b"a\nb"
        cases = (
            # the last line gains its newline; loses it; is changed and keeps none; a line is added after a bare one
            (bare, b"@@ -1,2 +1,2 @@\n a\n-b\n" + marker + b"+b\n", b"a\nb\n"),
            (b"a\nb\n", b"@@ -1,2 +1,2 @@\n a\n-b\n+b\n" + marker, b"a\nb"),
            (bare, b"@@ -1,2 +1,2 @@\n a\n-b\n" + marker + b"+B\n" + marker, b"a\nB"),
            (bare, b"@@ -1,2 +1,3 @@\n a\n-b\n" + marker + b"+b\n+c\n", b"a\nb\nc\n"),
            # a bare last line left as context; a bare last line removed, so the line before it ends the file
            (bare, b"@@ -1,2 +1,2 @@\n-a\n+A\n b\n" + marker, b"A\nb"),
            (bare, b"@@ -1,2 +1 @@\n a\n-b\n" + marker, b"a\n"),
            # a hunk that begins at a bare last line: the line before it keeps its newline
            (bare, b"@@ -2 +1,0 @@\n-b\n" + marker, b"a\n"), (bare, b"@@ -2 +2 @@\n-b\n" + marker + b"+B\n", b"a\nB\n"),
            # a hunk that stops short of a bare last line leaves it bare
            (b"a\nb\nc", b"@@ -1 +1 @@\n-a\n+A\n", b"A\nb\nc"),
            # an empty file gains lines; a file loses every line and stays
            (b"", b"@@ -0,0 +1,2 @@\n+a\n+b\n", b"a\nb\n"),
            (b"a\n", b"@@ -1 +0,0 @@\n-a\n", b""),
        )
        for old, hunks, new in cases:
            with self.subTest(hunks=hunks):
                self.assertEqual(after(old, hunks), new)
        wrong = (
            (bare, b"@@ -1,2 +1,2 @@\n a\n-b\n+B\n"),                               # the bare line read as whole
            (b"a\nb\n", b"@@ -1,2 +1,2 @@\n a\n-b\n" + marker + b"+B\n"),             # a whole line read as bare
            (b"a\nb\n", b"@@ -1 +1 @@\n-a\n" + marker + b"+A\n"),                    # a line not the last read bare
            (bare, b"@@ -1 +1 @@\n-a\n" + marker + b"+A\n"),                         # the same, where the last line is bare
            (bare, b"@@ -2,0 +3 @@\n+c\n"),                                          # a line added after a bare one
            # A last line both sides hold says of its newline what the file does, as a line the old side holds must.
            (bare, b"@@ -1,2 +1,2 @@\n-a\n+A\n b\n"),
            (b"a\nb\n", b"@@ -1,2 +1,2 @@\n-a\n+A\n b\n" + marker),
            # A new line with no newline at its end is the file's last: no line of the file follows its hunk, where
            # git would join the two lines into one. (A marker in a hunk that is not the last is no patch at all.)
            (b"a\nb\n", b"@@ -1 +1 @@\n-a\n+A\n" + marker),
            (b"a\nb\nc\n", b"@@ -1,2 +1,2 @@\n-a\n+A\n b\n" + marker),
        )
        for old, hunks in wrong:
            with self.subTest(hunks=hunks):
                self.assertIsNone(after(old, hunks))
        # What is no bytes is no file's content, an empty file's least of all.
        gains = readable(section("docs/a.md", b"@@ -0,0 +1 @@\n+x\n"))[0]["hunks"]
        self.assertEqual(patch.content(b"", gains), b"x\n")
        for old in (None, "", 0, [], {}, "a\n", [b"a"]):
            self.assertIsNone(patch.content(old, gains), old)
            self.assertIsNone(patch.content(old, []), old)      # with no hunk to apply, all the same

        # Nor is a subclass of bytes, whose own methods would be read where the file's lines are asked for.
        class Said(bytes):
            def split(self, *_):
                return [b"a", b""]
        changed = readable(section("docs/a.md", b"@@ -1 +1 @@\n-a\n+A\n"))[0]["hunks"]
        self.assertEqual(patch.content(b"a\n", changed), b"A\n")
        for hunks in (changed, []):
            self.assertIsNone(patch.content(Said(b"zzz\n"), hunks))

    def test_a_patch_lands_the_bytes_it_says_and_no_others(self):
        changes, why = landed(CHANGE)
        self.assertEqual((changes, why), ({"written": {"docs/a.md": (FILE, b"a\nb\nC\nd\ne\nf\ng\nh\n")}, "removed": [],
                                           "read": []}, None))
        self.assertEqual(patch.sources(CHANGE), ["docs/a.md"])
        self.assertEqual((patch.UNREADABLE, patch.NOT_APPLIED, patch.NOT_A_FILE),
                         ("bundle_unreadable", "patch_does_not_apply", "push_not_a_file"))
        # Each file a patch changes, each by its own hunks; a carriage return is a byte of its line, and stays one.
        both = CHANGE + section("run.sh", b"@@ -1 +1,2 @@\n #!/bin/sh\r\n+exit\r\n", extended=b"index 1111111..2222222 100755\n")
        self.assertEqual(landed(both, held=dict(HELD, **{"run.sh": b"#!/bin/sh\r\n"}))[0]["written"],
                         {"docs/a.md": (FILE, b"a\nb\nC\nd\ne\nf\ng\nh\n"), "run.sh": ("100755", b"#!/bin/sh\r\nexit\r\n")})
        # Hunks that are not the file's land nothing, of this file or of any other the patch names.
        wrong = CHANGE + section("run.sh", b"@@ -1 +1 @@\n-#!/bin/bash\n+exit\n", extended=b"index 1111111..2222222 100755\n")
        self.assertEqual(landed(wrong), (None, patch.NOT_APPLIED))
        # A last line with no newline lands with none: no byte is added where git's marker stands.
        bare = (b"diff --git a/n b/n\nnew file mode 100644\nindex 0000000..2222222\n--- /dev/null\n+++ b/n\n"
                b"@@ -0,0 +1 @@\n+x\n\\ No newline at end of file\n")
        self.assertEqual(landed(bare), ({"written": {"n": (FILE, b"x")}, "removed": [], "read": []}, None))

    def test_a_new_a_removed_a_renamed_and_a_copied_file_are_each_what_the_patch_says(self):
        new = (b"diff --git a/docs/n.md b/docs/n.md\nnew file mode 100644\nindex 0000000..2222222\n--- /dev/null\n"
               b"+++ b/docs/n.md\n@@ -0,0 +1,2 @@\n+x\n+y\n")
        self.assertEqual(landed(new)[0], {"written": {"docs/n.md": (FILE, b"x\ny\n")}, "removed": [], "read": []})
        self.assertEqual(patch.sources(new), [])
        empty = b"diff --git a/docs/e b/docs/e\nnew file mode 100755\nindex 0000000..e69de29\n"
        self.assertEqual(landed(empty)[0]["written"], {"docs/e": ("100755", b"")})
        gone = (b"diff --git a/tests/t.py b/tests/t.py\ndeleted file mode 100644\nindex 1111111..0000000\n"
                b"--- a/tests/t.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n")
        self.assertEqual(landed(gone), ({"written": {}, "removed": ["tests/t.py"], "read": []}, None))
        moved = (b"diff --git a/docs/a.md b/docs/b.md\nsimilarity index 87%\nrename from docs/a.md\nrename to docs/b.md\n"
                 b"index 1111111..2222222 100644\n--- a/docs/a.md\n+++ b/docs/b.md\n@@ -1,2 +1,2 @@\n-a\n+A\n b\n")
        self.assertEqual(landed(moved)[0], {"written": {"docs/b.md": (FILE, b"A" + OLD[1:])}, "removed": ["docs/a.md"],
                                            "read": ["docs/a.md"]})
        whole = b"diff --git a/run.sh b/bin/run.sh\nsimilarity index 100%\nrename from run.sh\nrename to bin/run.sh\n"
        self.assertEqual(landed(whole), ({"written": {"bin/run.sh": ("100755", b"#!/bin/sh\n")}, "removed": ["run.sh"],
                                          "read": ["run.sh"]}, None))
        copied = b"diff --git a/docs/a.md b/docs/c.md\nsimilarity index 100%\ncopy from docs/a.md\ncopy to docs/c.md\n"
        self.assertEqual(landed(copied), ({"written": {"docs/c.md": (FILE, OLD)}, "removed": [], "read": ["docs/a.md"]}, None))
        # A section of no hunk lands the bytes that were read, themselves: a copy costs the patch no bytes anew.
        self.assertIs(landed(copied)[0]["written"]["docs/c.md"][1], OLD)
        # A copy reads the file as the admitted commit holds it, whatever another section makes of it.
        both = landed(CHANGE + copied)[0]["written"]
        self.assertEqual(patch.sources(CHANGE + copied), ["docs/a.md"])
        self.assertEqual((both["docs/a.md"][1], both["docs/c.md"][1]), (b"a\nb\nC\nd\ne\nf\ng\nh\n", OLD))
        mode = b"diff --git a/docs/a.md b/docs/a.md\nold mode 100644\nnew mode 100755\n"
        self.assertEqual(landed(mode)[0]["written"], {"docs/a.md": ("100755", OLD)})
        # A mode change may take the bit away as well as give it, with a hunk or without.
        plain = b"diff --git a/run.sh b/run.sh\nold mode 100755\nnew mode 100644\n"
        self.assertEqual(landed(plain)[0]["written"], {"run.sh": (FILE, b"#!/bin/sh\n")})
        edited = plain + b"index 1111111..2222222\n--- a/run.sh\n+++ b/run.sh\n@@ -1 +1 @@\n-#!/bin/sh\n+#!/bin/bash\n"
        self.assertEqual(landed(edited)[0]["written"], {"run.sh": (FILE, b"#!/bin/bash\n")})
        # Each file a rename or a copy reads is said, and each a rename takes away.
        two = (b"diff --git a/docs/a.md b/docs/c.md\nsimilarity index 100%\ncopy from docs/a.md\ncopy to docs/c.md\n"
               b"diff --git a/run.sh b/r2\nsimilarity index 100%\ncopy from run.sh\ncopy to r2\n")
        self.assertEqual(landed(two)[0]["read"], ["docs/a.md", "run.sh"])
        moves = landed(two.replace(b"copy ", b"rename "))[0]
        self.assertEqual((moves["read"], moves["removed"]), (["docs/a.md", "run.sh"], ["docs/a.md", "run.sh"]))
        mixed = landed(two.replace(b"copy from run.sh\ncopy to", b"rename from run.sh\nrename to"))[0]
        self.assertEqual((mixed["read"], mixed["removed"]), (["docs/a.md", "run.sh"], ["run.sh"]))
        # A copy with a hunk is the admitted commit's file with the hunk applied, and the file itself stays.
        changed = (copied.replace(b"100%", b"87%") + b"index 1111111..2222222 100644\n--- a/docs/a.md\n+++ b/docs/c.md\n"
                   b"@@ -1,2 +1,2 @@\n-a\n+A\n b\n")
        self.assertEqual(landed(changed)[0], {"written": {"docs/c.md": (FILE, b"A" + OLD[1:])}, "removed": [], "read": ["docs/a.md"]})
        # A rename and a copy may each change the mode, as a change does.
        runnable = b"diff --git a/docs/a.md b/docs/r\nold mode 100644\nnew mode 100755\nsimilarity index 100%\n"
        self.assertEqual(landed(runnable + b"rename from docs/a.md\nrename to docs/r\n")[0],
                         {"written": {"docs/r": ("100755", OLD)}, "removed": ["docs/a.md"], "read": ["docs/a.md"]})
        self.assertEqual(landed(runnable + b"copy from docs/a.md\ncopy to docs/r\n")[0],
                         {"written": {"docs/r": ("100755", OLD)}, "removed": [], "read": ["docs/a.md"]})
        # A copy of a runnable file is runnable. A file copied and moved in one patch is said to be read once.
        self.assertEqual(landed(b"diff --git a/run.sh b/r2\nsimilarity index 100%\ncopy from run.sh\ncopy to r2\n")[0]["written"],
                         {"r2": ("100755", b"#!/bin/sh\n")})
        self.assertEqual(landed(copied + moved)[0], {"written": {"docs/c.md": (FILE, OLD), "docs/b.md": (FILE, b"A" + OLD[1:])},
                                                     "removed": ["docs/a.md"], "read": ["docs/a.md"]})
        # A copy's mode is else the admitted commit's, whatever another section makes of the file.
        self.assertEqual(landed(mode + copied)[0]["written"], {"docs/a.md": ("100755", OLD), "docs/c.md": (FILE, OLD)})

    def test_a_file_is_written_once_and_only_where_the_patch_says_it_stands(self):
        new = (b"diff --git a/%s b/%s\nnew file mode 100644\nindex 0000000..2222222\n--- /dev/null\n+++ b/%s\n"
               b"@@ -0,0 +1 @@\n+x\n")
        gone = (b"diff --git a/tests/t.py b/tests/t.py\ndeleted file mode 100644\nindex 1111111..0000000\n"
                b"--- a/tests/t.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-x\n")
        moved = b"diff --git a/docs/a.md b/%s\nsimilarity index 100%%\nrename from docs/a.md\nrename to %s\n"
        copied = b"diff --git a/docs/a.md b/%s\nsimilarity index 100%%\ncopy from docs/a.md\ncopy to %s\n"
        not_applied = (
            new % ((b"docs/a.md",) * 3),                                       # a new file where the tree holds one
            section("docs/none.md", b"@@ -1 +1 @@\n-a\n+b\n"),                 # a change to a file the tree has not
            moved % ((b"run.sh",) * 2),                                        # a rename onto a file
            copied % ((b"run.sh",) * 2),                                       # a copy onto a file
            gone[:gone.index(b"--- ")],                                        # a removal, of no hunk, of a file that holds bytes
            gone.replace(b"deleted file mode 100644", b"deleted file mode 100755"),      # another mode than the tree's
            CHANGE.replace(b"2222222 100644", b"2222222 100755"),
            b"diff --git a/docs/a.md b/docs/a.md\nold mode 100755\nnew mode 100644\n",
            # the same of a rename: the mode its index line gives, and the mode it says the file had
            RENAMED.replace(b"2222222 100644", b"2222222 100755"),
            b"diff --git a/docs/a.md b/docs/b.md\nold mode 100755\nnew mode 100644\nsimilarity index 100%\n"
            b"rename from docs/a.md\nrename to docs/b.md\n",
            b"diff --git a/docs/a.md b/docs/c.md\nold mode 100755\nnew mode 100644\nsimilarity index 100%\n"
            b"copy from docs/a.md\ncopy to docs/c.md\n",                       # and of a copy
            section("docs/a.md", b"@@ -2,3 +2,3 @@\n b\n-x\n+C\n d\n"),      # a hunk that is not the file's
            # a copy is held as a change is: the mode its index line gives, and its hunks
            (copied % ((b"docs/c.md",) * 2)).replace(b"100%", b"87%") + b"index 1111111..2222222 100755\n--- a/docs/a.md\n+++ b/docs/c.md\n@@ -1 +1 @@\n-a\n+A\n",
            (copied % ((b"docs/c.md",) * 2)).replace(b"100%", b"87%") + b"index 1111111..2222222 100644\n--- a/docs/a.md\n+++ b/docs/c.md\n@@ -1 +1 @@\n-x\n+A\n",
            # a rename and a copy of a file the tree has not
            moved.replace(b"docs/a.md", b"docs/none.md") % ((b"docs/b.md",) * 2),
            copied.replace(b"docs/a.md", b"docs/none.md") % ((b"docs/c.md",) * 2),
            # a new file, a rename and a copy onto a link or a submodule, which the tree holds as it holds a file
            new % ((b"link",) * 3), new % ((b"vendored",) * 3), moved % ((b"link",) * 2), moved % ((b"vendored",) * 2),
            copied % ((b"link",) * 2), copied % ((b"vendored",) * 2),
        )
        for data in not_applied:
            with self.subTest(data=data):
                self.assertEqual(landed(data), (None, patch.NOT_APPLIED))
        # A removal that leaves bytes is no removal: the tree holds more than the patch takes.
        self.assertEqual(landed(gone, held=dict(HELD, **{"tests/t.py": b"x\ny\n"})), (None, patch.NOT_APPLIED))
        # An empty file is removed with no hunk, as git writes it; one whose bytes were not handed over is not, and that
        # is a person's.
        self.assertEqual(landed(gone[:gone.index(b"--- ")], held={}), (None, patch.TREE_UNREAD))
        self.assertEqual(landed(gone[:gone.index(b"--- ")], held=dict(HELD, **{"tests/t.py": b""}))[0]["removed"], ["tests/t.py"])
        # A file removed that the tree does not hold is not the tree's, with no hunk as with one.
        self.assertEqual(landed(CHANGE + b"diff --git a/missing b/missing\ndeleted file mode 100644\nindex e69de29..0000000\n"),
                         (None, patch.NOT_APPLIED))
        # Bytes read for a name the tree does not hold are no read of the tree: a person's.
        self.assertEqual(landed(section("docs/none.md", b"@@ -1 +1 @@\n-a\n+b\n"), held={"docs/none.md": b"a\n"}),
                         (None, patch.TREE_UNREAD))
        # A file the tree holds whose bytes were not handed over, or are no bytes, is not guessed at: with hunks or
        # with none, nothing lands.
        class Said(bytes):      # nor a subclass of bytes, which would land as the file's bytes, its own methods and all
            pass
        for data in (CHANGE, moved % ((b"docs/b.md",) * 2), copied % ((b"docs/c.md",) * 2), MODE):
            for held in ({}, {"docs/a.md": OLD.decode()}, {"docs/a.md": Said(OLD)}):
                self.assertEqual(landed(data, held=held), (None, patch.TREE_UNREAD), (data, held))
        away = b"diff --git a/tests/t.py b/x\nsimilarity index 100%\nrename from tests/t.py\nrename to x\n"
        twice = (CHANGE + CHANGE, CHANGE + moved % ((b"docs/b.md",) * 2), moved % ((b"docs/b.md",) * 2) + CHANGE,
                 gone + new % ((b"tests/t.py",) * 3), new % ((b"n",) * 3) + new % ((b"n",) * 3),
                 gone + away, moved % ((b"docs/b.md",) * 2) + moved % ((b"docs/c.md",) * 2),      # a file moved once it is gone
                 copied % ((b"docs/c.md",) * 2) + copied % ((b"docs/c.md",) * 2),
                 copied % ((b"docs/c.md",) * 2) + copied % ((b"docs/d.md",) * 2),     # a file copied twice
                 copied % ((b"docs/c.md",) * 2) + b"diff --git a/run.sh b/r2\nsimilarity index 100%\ncopy from run.sh\n"
                 b"copy to r2\n" + copied % ((b"docs/d.md",) * 2),                     # and with another copy between
                 # two files moved onto one name; a new file and a copy on one name
                 moved % ((b"x",) * 2) + away, new % ((b"docs/c.md",) * 3) + copied % ((b"docs/c.md",) * 2))
        for data in twice:
            with self.subTest(data=data):
                self.assertEqual(landed(data), (None, patch.UNREADABLE))

    def test_what_is_no_file_is_never_written(self):
        new = (b"diff --git a/%s b/%s\nnew file mode %s\nindex 0000000..2222222\n--- /dev/null\n+++ b/%s\n"
               b"@@ -0,0 +1 @@\n+docs/a.md\n")
        cases = (
            EMPTY % (b"ok", b"ok") + EMPTY % (b"link/x", b"link/x"),             # each file is asked, not the first
            EMPTY % (b"link/x", b"link/x") + EMPTY % (b"ok", b"ok"),             # nor the last
            new % (b"l", b"l", b"120000", b"l"),                               # a link
            new % (b"m", b"m", b"160000", b"m"),                               # a submodule
            section("link", b"@@ -1 +1 @@\n-docs/a.md\n\\ No newline at end of file\n+run.sh\n\\ No newline at end of file\n",
                    extended=b"index 1111111..2222222 120000\n"),              # a link pointed elsewhere
            b"diff --git a/link b/link\ndeleted file mode 120000\nindex 1111111..0000000\n--- a/link\n+++ /dev/null\n"
            b"@@ -1 +0,0 @@\n-docs/a.md\n\\ No newline at end of file\n",       # a link removed
            b"diff --git a/link b/link\nold mode 100755\nnew mode 100644\n",              # a link taken for a file
            new % (b"link/x", b"link/x", b"100644", b"link/x"),                # a file under a link
            new % (b"run.sh/x", b"run.sh/x", b"100644", b"run.sh/x"),          # a file under a file
            new % (b"docs", b"docs", b"100644", b"docs"),                      # a file where a directory stands
            b"diff --git a/link b/l2\nsimilarity index 100%\nrename from link\nrename to l2\n",    # a link moved
            b"diff --git a/link b/l2\nsimilarity index 100%\ncopy from link\ncopy to l2\n",        # a link copied
            # A submodule changed, removed, moved, and written under: no bytes of one are read, and none are needed.
            section("vendored", b"@@ -1 +1 @@\n-a\n+b\n", extended=b"index 1111111..2222222 160000\n"),
            b"diff --git a/vendored b/vendored\ndeleted file mode 160000\nindex 1111111..0000000\n",
            b"diff --git a/vendored b/v2\nsimilarity index 100%\nrename from vendored\nrename to v2\n",
            b"diff --git a/vendored b/v2\nsimilarity index 100%\ncopy from vendored\ncopy to v2\n",
            new % (b"vendored/x", b"vendored/x", b"100644", b"vendored/x"),
            # A rename and a copy are held as a new file is: none lands under a file, or where a directory stands.
            b"diff --git a/docs/a.md b/run.sh/x\nsimilarity index 100%\nrename from docs/a.md\nrename to run.sh/x\n",
            b"diff --git a/docs/a.md b/docs\nsimilarity index 100%\ncopy from docs/a.md\ncopy to docs\n",
            b"diff --git a/run.sh b/tests\nsimilarity index 100%\nrename from run.sh\nrename to tests\n",
            # Nor under a file that stands further up than its own directory, or that itself stands in a directory.
            new % (b"run.sh/sub/x", b"run.sh/sub/x", b"100644", b"run.sh/sub/x"),
            b"diff --git a/docs/a.md b/link/sub/x\nsimilarity index 100%\ncopy from docs/a.md\ncopy to link/sub/x\n",
            new % (b"docs/a.md/x", b"docs/a.md/x", b"100644", b"docs/a.md/x"),
        )
        for data in cases:
            with self.subTest(data=data):
                self.assertEqual(landed(data), (None, patch.NOT_A_FILE))
        # One file the patch makes under another it makes, of any kind, is no patch git writes: it is not read.
        for data in (new % (b"n", b"n", b"100644", b"n") + new % (b"n/x", b"n/x", b"100644", b"n/x"),
                     new % (b"d/n/x", b"d/n/x", b"100644", b"d/n/x") + new % (b"d/n", b"d/n", b"100644", b"d/n"),
                     new % (b"l", b"l", b"120000", b"l") + new % (b"l/x", b"l/x", b"100644", b"l/x")):
            self.assertEqual(landed(data), (None, patch.UNREADABLE), data)
        # A directory that holds a link or a submodule alone is a directory all the same.
        for tree in ({"d/l": "120000"}, {"d/sub": "160000"}):
            self.assertEqual(landed(new % (b"d", b"d", b"100644", b"d"), tree=tree, held={}), (None, patch.NOT_A_FILE), tree)
        # A directory is one at any depth: where the tree holds `a/b/c`, neither `a/b` nor `a` is a file's place.
        for name in (b"a/b", b"a"):
            self.assertEqual(landed(new % (name, name, b"100644", name), tree=dict(TREE, **{"a/b/c": FILE})),
                             (None, patch.NOT_A_FILE), name)
        # Where a file stands is asked of the tree the push leaves, as git writes it: a file removed or moved away
        # leaves its place to a directory, and a directory whose every file is removed leaves its place to a file.
        empty_gone = b"diff --git a/%s b/%s\ndeleted file mode 100644\nindex e69de29..0000000\n"
        empty_new = b"diff --git a/%s b/%s\nnew file mode 100644\nindex 0000000..e69de29\n"
        self.assertEqual(landed(empty_gone % (b"e", b"e") + empty_new % (b"e/x", b"e/x"), tree={"e": FILE}, held={"e": b""}),
                         ({"written": {"e/x": (FILE, b"")}, "removed": ["e"], "read": []}, None))
        self.assertEqual(landed(empty_new % (b"d", b"d") + empty_gone % (b"d/x", b"d/x"), tree={"d/x": FILE}, held={"d/x": b""}),
                         ({"written": {"d": (FILE, b"")}, "removed": ["d/x"], "read": []}, None))
        away = b"diff --git a/run.sh b/r\nsimilarity index 100%\nrename from run.sh\nrename to r\n"
        self.assertEqual(landed(away + empty_new % (b"run.sh/x", b"run.sh/x"))[0]["written"],
                         {"r": ("100755", b"#!/bin/sh\n"), "run.sh/x": (FILE, b"")})
        into = b"diff --git a/run.sh b/run.sh/x\nsimilarity index 100%\nrename from run.sh\nrename to run.sh/x\n"
        self.assertEqual(landed(into)[0], {"written": {"run.sh/x": ("100755", b"#!/bin/sh\n")}, "removed": ["run.sh"],
                                           "read": ["run.sh"]})      # and a file moved under its own old name
        # Each file removed leaves its place, not the first or the last alone.
        for first, second in ((b"e", b"f"), (b"f", b"e")):
            data = empty_gone % (first, first) + empty_gone % (second, second) + empty_new % (b"f/x", b"f/x")
            self.assertEqual(landed(data, tree={"e": FILE, "f": FILE}, held={"e": b"", "f": b""})[0]["written"],
                             {"f/x": (FILE, b"")}, data)
        # A directory that keeps one file, or a file that stays, is still in the way.
        for data, tree, held in ((empty_new % (b"d", b"d") + empty_gone % (b"d/x", b"d/x"), {"d/x": FILE, "d/y": FILE},
                                  {"d/x": b""}),
                                 (empty_gone % (b"e", b"e") + empty_new % (b"f/x", b"f/x"), {"e": FILE, "f": FILE}, {"e": b""})):
            self.assertEqual(landed(data, tree=tree, held=held), (None, patch.NOT_A_FILE), data)

    def test_no_file_lands_beside_another_that_differs_by_case_alone(self):
        # Where case is not told apart, git checks out two paths that differ by case alone as one: the second lands
        # over the first. So no file is written where it, or a directory above it, is another path the push leaves
        # in another case: a file, a directory, or a file the same patch writes.
        for name in (b"TESTS/t.py", b"Docs/A.md", b"DOCS", b"docs/A.md", b"Run.sh", b"tests/T.PY"):
            self.assertEqual(landed(EMPTY % (name, name)), (None, patch.PATH_TWIN), name)
        self.assertEqual(landed(EMPTY % (b"n", b"n") + EMPTY % (b"N", b"N")), (None, patch.PATH_TWIN))
        self.assertEqual(landed(EMPTY % (b"d/n", b"d/n") + EMPTY % (b"D/m", b"D/m")), (None, patch.PATH_TWIN))
        # A directory at any depth above the file is asked, not the top one or the nearest alone.
        self.assertEqual(landed(EMPTY % (b"Docs/b/x", b"Docs/b/x"), tree={"docs/a.md": FILE}, held={}), (None, patch.PATH_TWIN))
        self.assertEqual(landed(EMPTY % (b"docs/X/n", b"docs/X/n"), tree={"docs/x/m": FILE}, held={}), (None, patch.PATH_TWIN))
        moved = b"diff --git a/%s b/%s\nsimilarity index 100%%\nrename from %s\nrename to %s\n"
        copied = b"diff --git a/%s b/%s\nsimilarity index 100%%\ncopy from %s\ncopy to %s\n"
        self.assertEqual(landed(copied % ((b"docs/a.md", b"docs/A.md") * 2)), (None, patch.PATH_TWIN))
        # A name in another canonical form is the same name: U+037E is a semicolon, U+1FEF a grave accent.
        for name, other in ((b"a;", "a\u037e"), (b"x`", "x\u1fef"), (b"l;/x", "l\u037e"), (b"a;;", "a\u037e\u037e"),
                            (b"x``", "x\u1fef\u1fef")):
            self.assertEqual(landed(EMPTY % (name, name), tree={other: FILE}, held={}), (None, patch.PATH_TWIN), other)
        # A character macOS passes over is dropped from either name: U+200C in the tree's, in a file's or a directory's.
        for other in ("a\u200c.py", "A.py\ufe0f", "\u00ada.py", "a.py\U000e0001", "a.\U000e0fffpy"):
            self.assertEqual(landed(EMPTY % (b"a.py", b"a.py"), tree={other: FILE}, held={}), (None, patch.PATH_TWIN), other)
        self.assertEqual(landed(EMPTY % (b"d/y", b"d/y"), tree={"d\u200d/x": FILE}, held={}), (None, patch.PATH_TWIN))
        for other in ("a\u200c\u200c.py", "a\u200c.p\u200dy", "\u00ad\ufe0fa.py\U000e0001"):
            self.assertEqual(landed(EMPTY % (b"a.py", b"a.py"), tree={other: FILE}, held={}), (None, patch.PATH_TWIN), other)
        # One alone is no twin: a tree that holds such a name takes a push beside it.
        self.assertEqual(landed(EMPTY % (b"a.py", b"a.py"), tree={"\u2764\ufe0f.md": FILE, "a\u200a.py": FILE}, held={})[0]["written"],
                         {"a.py": (FILE, b"")})
        # Each file written is asked, the first and the last alike.
        for data in (EMPTY % (b"Docs/n", b"Docs/n") + EMPTY % (b"ok", b"ok"), EMPTY % (b"ok", b"ok") + EMPTY % (b"Docs/n", b"Docs/n")):
            self.assertEqual(landed(data), (None, patch.PATH_TWIN), data)
        # A directory between is folded as a file is.
        self.assertEqual(landed(EMPTY % (b"r/p;/two/new", b"r/p;/two/new"), tree={"r/p\u037e/one/old": FILE}, held={}),
                         (None, patch.PATH_TWIN))
        # A file changed or moved in beside a twin that stays is refused as a new one is.
        self.assertEqual(landed(MODE, tree={"docs/a.md": FILE, "docs/A.md": FILE}, held={"docs/a.md": OLD}),
                         (None, patch.PATH_TWIN))
        self.assertEqual(landed(moved % ((b"run.sh", b"docs/A.md") * 2)), (None, patch.PATH_TWIN))
        # A file renamed to its own name in another case leaves its old name, and lands; so does a file whose name
        # differs from no other's, beside two the tree already holds in two cases that the patch does not touch.
        self.assertEqual(landed(moved % ((b"docs/a.md", b"docs/A.md") * 2))[0]["written"], {"docs/A.md": (FILE, OLD)})
        self.assertEqual(landed(moved % ((b"docs/a.md", b"Docs/a.md") * 2))[0]["written"], {"Docs/a.md": (FILE, OLD)})
        self.assertEqual(landed(EMPTY % (b"n", b"n"), tree=dict(TREE, **{"x": FILE, "X": FILE}))[0]["written"],
                         {"n": (FILE, b"")})
        self.assertEqual(landed(EMPTY % (b"docs/n", b"docs/n"))[0]["written"], {"docs/n": (FILE, b"")})
        # The code is its own, by its letters, and no other's.
        self.assertEqual(patch.PATH_TWIN, "push_path_collision")
        self.assertNotIn(patch.PATH_TWIN, (patch.UNREADABLE, patch.NOT_APPLIED, patch.NOT_A_FILE))


    def test_what_a_port_did_not_read_is_refused_under_its_own_code(self):
        def applied(*told):
            # A tree or contents in no shape is refused, never raised on (issue 1478): a raise fails the test as an
            # assertion, with its cause kept.
            try:
                return patch.applied(*told)
            except Exception as err:
                raise self.failureException("applied raised on %r" % (told[1:],)) from err

        def landed(data, tree=None, held=None):     # the module's, through the helper above
            return applied(data, TREE if tree is None else tree, HELD if held is None else held)

        # A tree or contents in no shape a port gives is a person's, whatever the patch is: a path is text.
        for tree, held in ((None, HELD), (TREE, None), ([], HELD), (TREE, []), ({**TREE, b"f": FILE}, HELD),
                           ({**TREE, None: FILE}, HELD), ({1: FILE}, HELD), ({**TREE, "unread": None}, HELD),
                           ({**TREE, "lone": "040000"}, HELD), ({**TREE, "n": 100644}, HELD), ({**TREE, "n": b"100644"}, HELD),
                           # a tree that holds a file where it holds a directory; contents whose path is no text, or
                           # that are no bytes, though the patch reads none of them
                           ({**TREE, "run.sh/x": FILE}, HELD), ({**TREE, "docs/a.md/x/y": FILE}, HELD),
                           ({**TREE, "link/x": FILE}, HELD), ({**TREE, "vendored/x": FILE}, HELD),     # or a link, or a submodule
                           # a path git holds in no tree: an empty one, one with an empty part, one with a NUL
                           ({**TREE, "": FILE}, HELD), ({**TREE, "docs//x": FILE}, HELD), ({**TREE, "x/": FILE}, HELD),
                           ({**TREE, "a\x00b": FILE}, HELD),
                           # and a pair in no shape stands anywhere, the first as well as the last
                           ({b"f": FILE, **TREE}, HELD), ({"lone": "040000", **TREE}, HELD), ({1: FILE, **TREE}, HELD),
                           (TREE, {b"other": b"", **HELD}), (TREE, {"tests/t.py": None, "docs/a.md": OLD}),
                           ({"/".join(["d"] * 33): FILE, **TREE}, HELD), ({"docs/./x": FILE, **TREE}, HELD),
                           (TREE, {"other": b"", **HELD}),
                           # git's own directory, in any case; and bytes for a submodule, which has none to read
                           ({**TREE, "d/.git/config": FILE}, HELD), ({**TREE, ".GIT": FILE}, HELD),
                           ({**TREE, "src/.GiT/f": FILE}, HELD),
                           (TREE, {**HELD, "vendored": b"x"}), (TREE, {**HELD, "vendored": b""}),
                           # what stands under a file is in no tree, whatever it is; nor is a surrogate alone
                           ({**TREE, "run.sh/sub": "160000"}, HELD), ({**TREE, "run.sh/l": "120000"}, HELD),
                           ({**TREE, "bad\ud800": FILE}, HELD), ({**TREE, "bad\udfff/x": FILE}, HELD),
                           # nor a `.` or `..` part, which would name another path: docs/./a.md is docs/a.md
                           ({**TREE, "docs/./x": FILE}, HELD), ({**TREE, "docs/../x": FILE}, HELD),
                           ({**TREE, "./x": FILE}, HELD), ({**TREE, "x/..": FILE}, HELD), ({**TREE, ".": FILE}, HELD),
                           (TREE, {**HELD, b"other": b""}), (TREE, {**HELD, "tests/t.py": None}),
                           (TREE, {**HELD, "tests/t.py": "text"})):
            self.assertEqual(applied(CHANGE, tree, held), (None, patch.TREE_UNREAD))
            self.assertEqual(applied(b"no patch\n", tree, held), (None, patch.TREE_UNREAD))
        # Each is of its type exactly: a subclass of dict, str or bytes would be read by its own methods.
        class Map(dict):
            pass

        class Text(str):
            pass

        class Said(bytes):
            pass
        for tree, held in ((Map(TREE), HELD), (TREE, Map(HELD)), ({**TREE, Text("n"): FILE}, HELD),
                           ({**TREE, "n": Text(FILE)}, HELD), (TREE, {"docs/a.md": OLD, Text("run.sh"): b""}),
                           (TREE, {**HELD, "run.sh": Said(b"")})):
            self.assertEqual(applied(CHANGE, tree, held), (None, patch.TREE_UNREAD), (tree, held))
        # A path of more parts than DEEPEST has characters is in no tree a port gives; one of as many parts is.
        # A path whose part holds .git but is not it is a name; a link's bytes may be handed over.
        self.assertIsNone(applied(CHANGE, {**TREE, ".github/x": FILE, "x.git": FILE, "git~1/x": FILE, ".git.": FILE}, HELD)[1])
        # Refusing reads no key that is not plain text, so no method of one is called: not its hash, nor its equality.
        class Counted(str):
            calls = []

            def __hash__(self):
                Counted.calls.append("hash")
                return str.__hash__(self)

            def __eq__(self, other):
                Counted.calls.append("eq")
                return str.__eq__(self, other)
        for tree, held in (({**TREE, Counted("n"): FILE}, HELD), (TREE, {**HELD, Counted("n"): b""}),
                           ({"d/x": FILE, Counted("d"): FILE}, {})):
            del Counted.calls[:]
            self.assertEqual(applied(CHANGE, tree, held), (None, patch.TREE_UNREAD))
            self.assertEqual(Counted.calls, [])
        # A character either side of the surrogates is a character of a name.
        self.assertIsNone(applied(CHANGE, {**TREE, "a\ud7ff": FILE, "b\ue000": FILE}, HELD)[1])
        # A part that begins or ends with dots is a name all the same.
        self.assertIsNone(applied(CHANGE, {**TREE, ".x/...": FILE, "..y": FILE}, HELD)[1])
        deepest = "/".join(["d"] * len(patch.DEEPEST))
        self.assertEqual(applied(CHANGE, {**TREE, deepest + "/e": FILE}, HELD), (None, patch.TREE_UNREAD))
        self.assertIsNone(applied(CHANGE, {**TREE, deepest: FILE}, HELD)[1])
        # A mode git does not write, a file listed before the file above it, an absolute path, and bytes for a name
        # the tree does not hold are in no shape a port gives either.
        for tree, held in (({**TREE, "other": "100600"}, HELD), ({**TREE, "z/child": FILE, "z": FILE}, HELD),
                           ({**TREE, "/x": FILE}, HELD), (TREE, {**HELD, "other": b""})):
            self.assertEqual(applied(CHANGE, tree, held), (None, patch.TREE_UNREAD), (tree, held))
        # Missing bytes are a person's before any fault of the Role's, in whatever section either stands: beside
        # an old mode that is not the tree's, and after a section whose index mode is not.
        wrong = CHANGE.replace(b"2222222 100644", b"2222222 100755")
        self.assertEqual(landed(b"diff --git a/docs/a.md b/docs/a.md\nold mode 100755\nnew mode 100644\n", held={}),
                         (None, patch.TREE_UNREAD))
        self.assertEqual(landed(wrong + GONE, held={"docs/a.md": OLD}), (None, patch.TREE_UNREAD))
        self.assertEqual(landed(CHANGE + GONE, held={"tests/t.py": b"x\n"}), (None, patch.TREE_UNREAD))
        plain = b"diff --git a/run.sh b/run.sh\nold mode 100755\nnew mode 100644\n"     # a runnable file's bytes too
        self.assertEqual(landed(plain, held={}), (None, patch.TREE_UNREAD))
        self.assertEqual(landed(wrong + GONE + EMPTY % (b"n", b"n"), held={"docs/a.md": OLD}), (None, patch.TREE_UNREAD))
        self.assertEqual(landed(wrong + GONE), (None, patch.NOT_APPLIED))
        # A new file reads nothing, and a new file where the tree holds one is the Role's, read or not.
        self.assertEqual(landed(EMPTY % (b"docs/a.md", b"docs/a.md"), held={}), (None, patch.NOT_APPLIED))
        # So is a file the tree holds whose bytes were not handed over, or are no bytes: with hunks or with none, it is
        # not guessed at. What is no patch is the Role's all the same, and so is a file the tree does not hold.
        moved = b"diff --git a/docs/a.md b/docs/b.md\nsimilarity index 100%\nrename from docs/a.md\nrename to docs/b.md\n"
        for data in (CHANGE, moved, COPIED, MODE):
            for held in ({}, {"docs/a.md": OLD.decode()}, {"docs/a.md": None}):
                self.assertEqual(landed(data, held=held), (None, patch.TREE_UNREAD), (data, held))
        # Missing bytes are a person's whatever else the section says: beside a mode that is not the tree's too.
        self.assertEqual(landed(CHANGE.replace(b"2222222 100644", b"2222222 100755"), held={}), (None, patch.TREE_UNREAD))
        # A person's code is its own, by its letters, and none of the Role's.
        self.assertEqual(patch.TREE_UNREAD, "push_tree_unreadable")
        self.assertNotIn(patch.TREE_UNREAD, (patch.UNREADABLE, patch.NOT_APPLIED, patch.NOT_A_FILE, patch.PATH_TWIN))
        for data in (GONE, GONE[:GONE.index(b"--- ")]):      # a file removed, by its hunk or with none
            self.assertEqual(landed(data, held={}), (None, patch.TREE_UNREAD), data)
        self.assertEqual(landed(b"no patch\n", held={}), (None, patch.UNREADABLE))
        self.assertEqual(landed(section("docs/none.md", b"@@ -1 +1 @@\n-a\n+b\n"), held={}), (None, patch.NOT_APPLIED))
        # A link and a submodule are refused before any bytes of one are asked for.
        for name, mode in (("link", b"120000"), ("vendored", b"160000")):
            hunks, extended = b"@@ -1 +1 @@\n-a\n+b\n", b"index 1111111..2222222 %s\n" % mode
            self.assertEqual(landed(section(name, hunks, extended=extended), held={}), (None, patch.NOT_A_FILE), name)

    def test_a_name_is_folded_as_macos_folds_it_wherever_that_is_ascii(self):
        # Every character, against the real fold: where either fold is ASCII, the two are the same. A name's fold is
        # its characters' folds, so this holds for every name of NAME_CHARS and every name it is compared with. Both
        # sides drop the characters IGNORABLE holds; that table is held apart, below.
        def dropped(name):
            return "".join(c for c in name if not any(first <= c <= last for first, last in patch.IGNORABLE))

        for point in range(0x110000):
            if 0xD800 <= point <= 0xDFFF:
                continue
            said = chr(point)
            real = dropped(unicodedata.normalize("NFD", unicodedata.normalize("NFD", said).casefold()))
            if real.isascii() or patch._folded(said).isascii():
                self.assertEqual(patch._folded(said), real, hex(point))
        self.assertEqual(patch._folded("Docs/A\u037e\u1fefK\u212a"), "docs/a;`kk")
        # IGNORABLE is Unicode 13.0's Default_Ignorable_Code_Point, written out (perl 5.34's \p{DICP}): each range's
        # two ends are dropped, and the characters just outside them kept.
        table = [(0xAD, 0xAD), (0x34F, 0x34F), (0x61C, 0x61C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180E),
                 (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF),
                 (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF)]
        self.assertEqual([(ord(first), ord(last)) for first, last in patch.IGNORABLE], table)
        for first, last in table:
            for point in (first, last):
                self.assertEqual(patch._folded("a" + chr(point) + "b"), "ab", hex(point))
            for point in (first - 1, last + 1):
                self.assertEqual(len(patch._folded("a" + chr(point) + "b")), 3, hex(point))

    def test_a_patch_as_git_writes_it_lands_what_git_would(self):
        # Against git itself, on fixed seeds, under no configuration, attributes or ignore rules but git's own. Files
        # changed, removed, moved, copied, made runnable or plain, and added; lines that are empty, end in a carriage
        # return or begin as a patch's own lines do; last lines with and without a newline; read by `git diff` with and
        # without renames, copies and context. Then each patch is broken, at random and with aim, and what `applied`
        # still lands of it is what git lands too.
        quiet = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
        quiet.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1")
        alone = ("git", "-c", "core.attributesFile=" + os.devnull, "-c", "core.excludesFile=" + os.devnull)
        marker = b"\\ No newline at end of file"

        def run(tree, *args, data=None, check=True):
            return subprocess.run(alone + args, cwd=tree, check=check, capture_output=True, input=data, env=quiet)

        def below(rng, most):
            return int(rng.random() * most)     # only random() draws alike on every Python

        def lines(rng, count):
            heads = (b"line ", b"line ", b"line ", b"", b"-", b"+", b"\\ ", b"@@ -1 +1 @@ ", b" ", b"diff --git a/x b/x ")
            return [heads[below(rng, len(heads))] + b"%d %s" % (below(rng, 40), b"x" * below(rng, 4))
                    + (b"\r" if rng.random() < 0.1 else b"") if rng.random() < 0.9 else b"" for _ in range(count)]

        def body(rng):
            said = lines(rng, below(rng, 30))
            return b"\n".join(said) + (b"" if said[-1] and rng.random() < 0.25 else b"\n") if said else b""

        def edit(rng, data):
            said = data.split(b"\n")[:-1] if data.endswith(b"\n") else data.split(b"\n") if data else []
            for _ in range(1 + below(rng, 4)):
                kind = below(rng, 3)
                if kind == 0 or not said:
                    said.insert(below(rng, len(said) + 1), lines(rng, 1)[0])
                elif kind == 1:
                    del said[below(rng, len(said))]
                else:
                    said[below(rng, len(said))] = lines(rng, 1)[0]
            return b"\n".join(said) + (b"" if said[-1] and rng.random() < 0.3 else b"\n") if said else b""

        def snapshot(tree):
            # What git's index holds, each blob's bytes read from git itself, never from a checkout a filter may change.
            listed = [entry.split(b"\t") for entry in run(tree, "ls-files", "-s", "-z").stdout.split(b"\0") if entry]
            return {name.decode(): (meta.split()[0].decode(), run(tree, "cat-file", "blob", meta.split()[1].decode()).stdout)
                    for meta, name in listed}

        def both(tree, first, wrong):
            # What each of git's two ways lands of `wrong` on the tree `first`: the files, or what git said in refusing.
            out = []
            for way in (("--unidiff-zero",), ()):
                run(tree, "read-tree", first)
                applied = run(tree, "apply", "--cached", *way, "-", data=wrong, check=False)
                if applied.returncode:
                    out.append(applied.stderr)
                else:
                    out.append(snapshot(tree))
            return out

        def parted(data):
            # Whether a patch holds the shape in which git's two ways part: removals alone, to a last line with no newline.
            return any(not hunk["new_count"] and hunk["lines"][-1]["bare"] for said in patch.read(data) for hunk in said["hunks"])

        def side(first, count):
            # One side of a hunk's header, for the side's first line: git names the line before where it holds none.
            return b"%d,0" % (first - 1) if not count else b"%d" % first if count == 1 else b"%d,%d" % (first, count)

        def halves(rng, hunk):
            # The hunk as two that touch, each side's lines counted anew: to git, the same change.
            old, new = ([int(n) for n in (part + b",1").split(b",")[:2]] for part in hunk[0][4:hunk[0].index(b" @@", 2)].split(b" +"))
            cuts = [k for k in range(2, len(hunk)) if hunk[k] != marker]
            if not cuts:
                return hunk
            cut, out = cuts[below(rng, len(cuts))], []
            firsts = [old[0] if old[1] else old[0] + 1, new[0] if new[1] else new[0] + 1]
            for part in (hunk[1:cut], hunk[cut:]):
                counts = [len([line for line in part if line[:1] in (b" ", sign)]) for sign in (b"-", b"+")]
                out += [b"@@ -%s +%s @@" % (side(firsts[0], counts[0]), side(firsts[1], counts[1]))] + part
                firsts = [firsts[0] + counts[0], firsts[1] + counts[1]]
            return out

        def broken(rng, data):
            said = data.split(b"\n")[:-1]
            for _ in range(1 + below(rng, 2)):
                at, kind = below(rng, len(said)), below(rng, 10)
                headers = [i for i, line in enumerate(said) if line.startswith(b"@@ -")]
                marked = [i for i, line in enumerate(said) if line == marker]
                if kind == 0:
                    said.insert(at + 1, marker)
                elif kind == 1:
                    said.insert(at, said[at])
                elif kind == 2:
                    del said[at]
                elif kind == 3 and at:
                    said[at - 1], said[at] = said[at], said[at - 1]
                elif kind == 4:
                    said[at] = (b" " if said[at][:1] in (b"-", b"+") else b"+") + said[at][1:]
                elif kind in (5, 6, 7) and headers:
                    i = headers[below(rng, len(headers))]
                    j = min(k for k in range(i + 1, len(said) + 1) if k == len(said) or said[k].startswith((b"@@ -", b"diff ")))
                    if kind == 5:       # the hunk again, where it stands
                        said[j:j] = said[i:j]
                    elif kind == 6:     # a number of its header, one more or one fewer
                        digits = [k for k in range(said[i].index(b" @@", 2)) if said[i][k] in b"0123456789"]
                        k = digits[below(rng, len(digits))]
                        said[i] = said[i][:k] + b"%d" % ((said[i][k] - 48 + (1 if rng.random() < 0.5 else 9)) % 10) + said[i][k + 1:]
                    else:
                        said[i:j] = halves(rng, said[i:j])
                elif kind in (8, 9) and marked:     # git's marker at a file's end dropped, or moved a line up
                    i = marked[below(rng, len(marked))]
                    del said[i]
                    if kind == 9:
                        said.insert(i - 1, marker)
            return b"\n".join(said) + b"\n"

        kinds, copied_with_hunks, lands = set(), 0, 0
        for seed in range(24):
            rng = random.Random(seed)
            with tempfile.TemporaryDirectory() as where:
                tree = pathlib.Path(where) / "tree"
                tree.mkdir()
                run(tree, "init", "-q", "--template=" + os.devnull)
                names = ["a.py", "docs/b.md", "docs/deep/c.txt", "tests/d.py", "e", "run.sh", "one"]
                for name in names:
                    (tree / name).parent.mkdir(parents=True, exist_ok=True)
                    (tree / name).write_bytes(b"\n" if name == "one" else body(rng))
                (tree / "docs" / "long.md").write_bytes(b"".join(b"a long line, number %d\n" % n for n in range(30)))
                os.chmod(tree / "run.sh", 0o700)   # git keeps the owner's execute bit alone
                run(tree, "add", "-A")
                first, before = run(tree, "write-tree").stdout.decode().strip(), snapshot(tree)
                # A file system that keeps no mode would make every file plain, and the modes below would test nothing.
                self.assertEqual(before["run.sh"][0], "100755", "this file system keeps no executable bit")
                for name in names:
                    draw = rng.random()
                    if draw < 0.5:
                        (tree / name).write_bytes(edit(rng, (tree / name).read_bytes()))
                    elif draw < 0.6:
                        (tree / name).unlink()
                    elif draw < 0.7:
                        run(tree, "mv", name, name + ".moved")
                        if rng.random() < 0.5:
                            (tree / (name + ".moved")).write_bytes(edit(rng, (tree / (name + ".moved")).read_bytes()))
                    if 0.4 < draw < 0.5 or 0.65 < draw < 0.75:
                        os.chmod(tree / (name + ".moved" if 0.6 < draw < 0.7 else name), 0o600 if name == "run.sh" else 0o700)
                if rng.random() < 0.6:
                    (tree / "new").mkdir()
                    (tree / "new" / "f.py").write_bytes(body(rng))
                    if rng.random() < 0.5:
                        os.chmod(tree / "new" / "f.py", 0o700)
                if rng.random() < 0.6:
                    (tree / "twin.md").write_bytes(before["docs/long.md"][1] + b"one line more\n")
                run(tree, "add", "-A")
                flags = (("--no-renames",), ("-M",), ("-M", "-C", "--find-copies-harder"), ("-U0", "--no-renames"),
                         ("-U1", "-M"), ("-U0", "-M", "-C", "--find-copies-harder"))[below(rng, 6)]
                data, then = run(tree, "diff", "--cached", *flags, first).stdout, snapshot(tree)
                mode_of = {name: mode for name, (mode, _) in before.items()}
                with self.subTest(seed=seed):
                    sections = patch.read(data)
                    kinds |= {section["kind"] for section in sections}
                    copied_with_hunks += len([s for s in sections if s["kind"] == "copy" and s["hunks"]])
                    need = patch.sources(data)
                    changes, why = patch.applied(data, mode_of, {name: before[name][1] for name in need})
                    self.assertIsNone(why)
                    got = {name: held for name, held in before.items() if name not in changes["removed"]}
                    got.update(changes["written"])
                    self.assertEqual(got, then)
                    self.assertEqual(changes["read"], list(dict.fromkeys(s["old"] for s in sections if s["kind"] in ("rename", "copy"))))
                # The same patch, broken: most of it is then no patch of this tree. What still lands, git lands alike,
                # read in one of its two ways: with `--unidiff-zero`, which it wants for a hunk of no context, or
                # without, where that takes removals at a last line with no newline a line higher than they stand.
                # That it does only where the line above reads alike, or differs in white space at its end alone; a
                # patch of that shape with another hunk of no context neither way lands rightly (the first takes the
                # wrong line, the second refuses the other hunk). Turns of these seeds draw the removals, none with
                # such a line above, and no turn is left out; the shape is held below.
                for turn in range(40):
                    wrong = broken(rng, data)
                    need = patch.sources(wrong)
                    changes, why = patch.applied(wrong, mode_of, {name: before[name][1] for name in need or () if name in before})
                    if why is not None or wrong == data:
                        continue
                    with self.subTest(seed=seed, turn=turn, wrong=wrong):
                        lands += 1
                        got = {name: held for name, held in before.items() if name not in changes["removed"]}
                        got.update(changes["written"])
                        self.assertIn(got, both(tree, first, wrong))
        self.assertEqual(kinds, {"change", "new", "deleted", "rename", "copy"})
        # Enough broken patches still land for the comparison to say something: far fewer, and the breaking has lost its aim.
        self.assertTrue(copied_with_hunks and lands >= 30, (copied_with_hunks, lands))
        # The shape in which git's two ways part, as `git diff` itself writes it, alone and beside another hunk of no
        # context: what `applied` lands is what git's own index holds, whatever `git apply` makes of its own patch.
        for old, new in ((b"b\nb", b"b\n"), (b"x\nb\nb", b"X\nb\n"), (b"x\nb \nb", b"X\nb \n")):
            with tempfile.TemporaryDirectory() as where:
                tree = pathlib.Path(where) / "tree"
                tree.mkdir()
                run(tree, "init", "-q", "--template=" + os.devnull)
                (tree / "f").write_bytes(old)
                run(tree, "add", "-A")
                first = run(tree, "write-tree").stdout.decode().strip()
                (tree / "f").write_bytes(new)
                run(tree, "add", "-A")
                data = run(tree, "diff", "--cached", "-U0", first).stdout
                self.assertTrue(parted(data), data)
                self.assertEqual(patch.applied(data, {"f": FILE}, {"f": old})[0]["written"], {"f": (FILE, new)})


REPO = "combsmith/software-factory"
BRANCH = "factory-work/issue-838-1"
PARENT, ROOT_TREE, MADE = "a" * 40, "b" * 40, "d" * 40
NEW_A = "e" * 40
NEW_TREE, COMMITTED = "c" * 40, "f" * 40
WROTE = {"written": {"docs/a.md": (FILE, b"A\n"), "docs/n.md": ("100755", b"x\n")}, "removed": ["tests/t.py"],
         "read": []}
BLOBS = {"docs/a.md": "QQo=", "docs/n.md": "eAo="}
PUSH = {"repo": REPO, "branch": BRANCH, "parent": PARENT, "head": None, "message": "Add the notes (issue 838)",
        "changes": WROTE, "blobs": BLOBS}
MOVE = dict(PUSH, head=PARENT)
READING = dict(PUSH, changes=None, blobs=None)
NOT_PERMITTED = (None, "push_not_permitted")
GIT = "/repos/" + REPO + "/git/"
AT_BRANCH, AT_COMMIT, AT_TREE = GIT + "ref/heads/" + BRANCH, GIT + "commits/" + PARENT, GIT + "trees/" + ROOT_TREE + "?recursive=1"
BLOB_A, BLOB_T, BLOB_L, BLOB_X = "1" * 40, "2" * 40, "3" * 40, "5" * 40
# The port's listing of the admitted tree, as `adapters/push.py`'s `listed` gives it: marked whole, at the tree read.
LISTING = {"tree": {"docs/a.md": FILE, "docs/b.md": FILE, "tests/t.py": FILE, "bin/l": "120000", "vendor": "160000", "bin/x": "100755"},
           "blobs": {"docs/a.md": (BLOB_A, 2), "docs/b.md": (BLOB_A, 2), "tests/t.py": (BLOB_T, 0), "bin/l": (BLOB_L, 4), "bin/x": (BLOB_X, 9)},
           "sha": ROOT_TREE, "whole": True}
ABSENT = {"status": "404", "body": {"message": "Not Found"}}
COMMIT = {"status": "200", "body": {"sha": PARENT, "tree": {"sha": ROOT_TREE}}}


def ref(sha, branch=BRANCH):
    """The branch's read at `sha`, as GitHub answers it."""
    return {"status": "200", "body": {"ref": "refs/heads/" + branch, "object": {"sha": sha, "type": "commit"}}}


class Text(str):
    """Text of another kind, with the right characters: what `+` and `==` on it do is its own to say."""


class Unequal(str):
    """Text of another kind that equals nothing, so `in` finds no path under it."""
    def __eq__(self, other):
        return False

    __hash__ = str.__hash__


class Raising(str):
    """Text of another kind that may not be compared: a key is held to its type before any comparison reads it."""
    def __eq__(self, other):
        raise AssertionError("a key of another kind was compared")

    __hash__ = str.__hash__


class Mapping(dict):
    """A mapping of another kind, with the right keys: what `in`, `set` and `[]` on it do is its own to say."""


class Listed(list):
    """A list of another kind, with the right things in it."""


class Pair(tuple):
    """A tuple of another kind, with the right two things in it."""


class Said(bytes):
    """Bytes of another kind, with the right bytes."""


class Push(unittest.TestCase):
    def test_a_push_is_told_whole_or_begins_nothing(self):
        def began(told):
            # A push told in no shape is refused, never raised on (issue 1478): a raise fails the test as an
            # assertion, with its cause kept.
            try:
                return push.began(told)
            except Exception as err:
                raise self.failureException("began raised on %r" % (told,)) from err

        for told in (PUSH, MOVE, READING, dict(PUSH, branch="factory-work/issue-1-10"),
                     dict(READING, parent="0123456789abcdef" * 2 + "01234567"), dict(PUSH, repo="Comb_smith9/.github-x")):
            state, why = began(told)
            self.assertIsNone(why, told)
            self.assertIsInstance(state, dict, told)
            self.assertEqual(state["push"], told)
        self.assertEqual(began(PUSH), ({
            "push": PUSH, "tree": None, "before": None, "branch_read": False, "blobs_read": (), "made": {}, "new": None, "checked": False,
            "commit": None, "commit_back": False, "moved": False, "landed": False, "stale": False}, None))
        # A push told wrongly is the Factory's own fault in describing it, never the Role's: a person's (issue 838).
        self.assertEqual(push.NOT_PERMITTED, "push_not_permitted")
        less = {k: v for k, v in PUSH.items() if k != "message"}
        for said, told in (
                ("no push", None), ("a list", [PUSH]), ("a key more", dict(PUSH, tree=ROOT_TREE)), ("a key fewer", less),
                ("a repo of one part", dict(PUSH, repo="software-factory")), ("no repo", dict(PUSH, repo=None)),
                ("a repo of three parts", dict(PUSH, repo=REPO + "/git")), ("no owner", dict(PUSH, repo="/x")),
                ("no name", dict(PUSH, repo="combsmith/")), ("the directory above", dict(PUSH, repo="combsmith/..")),
                ("a repo with a query", dict(PUSH, repo=REPO + "?x")), ("an owner that is a dot", dict(PUSH, repo="./x")),
                ("the default branch", dict(PUSH, branch="main")), ("a tag", dict(PUSH, branch="factory/v0.1.12")), ("a Channel's name", dict(PUSH, branch="factory/v0-next")),
                ("a branch under factory/", dict(PUSH, branch="factory/x")),
                ("a branch that is no text", dict(PUSH, branch=None)),
                ("a work branch of no issue", dict(PUSH, branch="factory-work/issue--1")),
                ("a work branch of issue 0", dict(PUSH, branch="factory-work/issue-0-1")),
                ("a work branch never opened", dict(PUSH, branch="factory-work/issue-838")),
                ("a work branch opened no times", dict(PUSH, branch="factory-work/issue-838-")),
                ("a work branch of three numbers", dict(PUSH, branch="factory-work/issue-838-1-2")),
                ("a work branch opened 0 times", dict(PUSH, branch="factory-work/issue-838-0")),
                ("a branch under a work branch", dict(PUSH, branch=BRANCH + "/x")),
                ("a branch that only ends as one", dict(PUSH, branch="x/" + BRANCH)),
                ("a work branch of an issue that is no number", dict(PUSH, branch="factory-work/issue-x-1")),
                ("a branch as long as a work branch's head", dict(PUSH, branch="x" * len("factory-work/issue-") + "838-1")),
                ("a parent that is a list of characters", dict(PUSH, parent=list(PARENT))),
                ("a parent of a character more", dict(PUSH, parent=PARENT + "a")),
                ("a parent of a letter that is no hex digit", dict(READING, parent="g" * 40)),
                ("a parent of one letter that is no hex digit", dict(READING, parent="a" * 39 + "g")),
                ("a work branch of an issue led by 0", dict(PUSH, branch="factory-work/issue-01-1")),
                ("a work branch opened 01 times", dict(PUSH, branch="factory-work/issue-1-01")),
                ("a work branch of a digit git's own are not", dict(PUSH, branch="factory-work/issue-\u0663-1")),
                ("an owner that is the directory above", dict(PUSH, repo="../x")), ("a name that is a dot", dict(PUSH, repo="x/.")),
                ("a message in parts", dict(PUSH, message=["Add the notes"])),
                ("a parent by its short name", dict(PUSH, parent=PARENT[1:])), ("no parent", dict(PUSH, parent=None)),
                ("a parent in capitals", dict(PUSH, parent=PARENT.upper())),
                ("a parent that is a ref", dict(PUSH, parent="main")),
                ("a head that is another commit", dict(PUSH, head=MADE)), ("a head that is no commit", dict(PUSH, head="")),
                ("a message that is none", dict(PUSH, message=None)), ("an empty message", dict(PUSH, message="")),
                ("changes with no blobs", dict(PUSH, blobs=None)), ("blobs with no changes", dict(PUSH, changes=None)),
                ("a written file with no blob", dict(PUSH, blobs={"docs/a.md": "QQo="})),
                ("a blob of no written file", dict(PUSH, blobs=dict(BLOBS, x="QQo="))),
                ("a blob that is bytes", dict(PUSH, blobs=dict(BLOBS, **{"docs/a.md": b"QQo="}))),
                ("a second blob that is bytes", dict(PUSH, blobs=dict(BLOBS, **{"docs/n.md": b"eAo="}))),
                ("blobs that are a list", dict(PUSH, blobs=list(BLOBS))),
                ("a repo of another kind", dict(PUSH, repo=Text(REPO))), ("a branch of another kind", dict(PUSH, branch=Text(BRANCH))),
                ("a parent of another kind", dict(PUSH, parent=Text(PARENT))), ("a head of another kind", dict(MOVE, head=Text(PARENT))),
                ("a message of another kind", dict(PUSH, message=Text(PUSH["message"]))),
                ("a blob of another kind", dict(PUSH, blobs=dict(BLOBS, **{"docs/a.md": Text("QQo=")}))),
                ("a push of another kind", Mapping(PUSH)), ("blobs of another kind", dict(PUSH, blobs=Mapping(BLOBS))),
                ("a key of the push of another kind", {Text(key): value for key, value in PUSH.items()}),
                ("a last key of the push of another kind, never compared",
                 dict({key: value for key, value in PUSH.items() if key != "blobs"}, **{Raising("blobs"): BLOBS})),
                ("a blob's path of another kind", dict(PUSH, blobs={Text(path): text for path, text in BLOBS.items()}))):
            self.assertEqual(began(told), NOT_PERMITTED, said)
        # The state holds a copy: what the caller changes after the push was checked is never what it holds.
        told = {key: value for key, value in PUSH.items()}
        told["changes"] = {"written": dict(WROTE["written"]), "removed": list(WROTE["removed"]), "read": []}
        told["blobs"] = dict(BLOBS)
        state = began(told)[0]
        told["changes"]["written"]["guards/x.py"] = (FILE, b"")
        told["changes"]["removed"].append("x")
        told["changes"]["read"].append("x")
        told["blobs"]["guards/x.py"] = ""
        told["message"] = "Other"
        self.assertEqual(state["push"], PUSH)

    def test_a_pushs_changes_are_what_applied_gives_path_by_path(self):
        def told(**changed):
            changes = dict(WROTE, **changed)
            blobs = {path: path for path in changes["written"]} if isinstance(changes.get("written"), dict) else {}
            return dict(PUSH, changes=changes, blobs=blobs)
        for good in (told(), told(removed=[]), told(written={}), told(read=["docs/a.md", "docs/z.md"]),
                     told(written={"a/b": (FILE, b"")}, removed=["a/c", "ab"]),
                     # A file replaced by a directory, and a directory by a file: `applied` gives both.
                     told(written={"a/b": (FILE, b"")}, removed=["a"]), told(written={"d": (FILE, b"")}, removed=["d/b"]),
                     # A rename reads the file it removes.
                     told(written={"x": (FILE, b"")}, removed=["tests/t.py"], read=["tests/t.py"])):
            self.assertIsNotNone(push.began(good)[0], good["changes"])
            self.assertIsNone(push.touched(good["changes"])[1])
            held = {path: FILE for path in good["changes"]["removed"] + good["changes"]["read"]}
            self.assertIsNone(push.existing(good["changes"], held)[1])
        wrote = WROTE["written"]
        for said, bad in (
                ("nothing written and nothing removed", told(written={}, removed=[])),
                ("a name above the repo", told(written={"../x": (FILE, b"")})),
                ("git's own directory", told(written={".git/config": (FILE, b"")})),
                ("an empty part", told(written={"tests//t.py": (FILE, b"")})),
                ("a directory's name", told(written={"a/": (FILE, b"")})),
                ("a removed name git does not write", told(removed=["tests/../x"])),
                ("a read name git does not write", told(read=["docs/a b.md"])),
                ("a read path that is no text", told(read=[None])),
                ("a second read name git does not write", told(read=["docs/a.md", "docs/a b.md"])),
                ("a path that is no text", told(written={("docs/a.md",): (FILE, b"")})),
                ("a removed path that is no text", told(removed=[["tests/t.py"]])),
                ("a file written above a file written", told(written={"a": (FILE, b""), "a/b": (FILE, b"")})),
                ("a file written two above a file written", told(written={"a": (FILE, b""), "a/b/c": (FILE, b"")})),
                ("a file written under a file written, deeper", told(written={"a/b": (FILE, b""), "a/b/c": (FILE, b"")})),
                ("a file removed above a file removed", told(written={"x": (FILE, b"")}, removed=["a", "a/b"])),
                ("a file written and removed", told(removed=["docs/a.md"])),
                ("a file removed twice", told(removed=["tests/t.py", "tests/t.py"])),
                ("a file read twice", told(read=["docs/a.md", "docs/a.md"])),
                ("a file read under a file removed", told(written={"x": (FILE, b"")}, removed=["src"], read=["src/old"])),
                ("a file removed under a file read", told(written={"x": (FILE, b"")}, removed=["src/old"], read=["src"])),
                ("a link written", told(written={"l": ("120000", b"x")})),
                ("a submodule written", told(written={"m": ("160000", b"x")})),
                ("a file of text", told(written={"docs/a.md": (FILE, "A\n")})),
                ("a second file that is a link", told(written=dict(wrote, **{"docs/n.md": ("120000", b"x")}))),
                ("a file that is a list", told(written={"docs/a.md": [FILE, b"A\n"]})),
                ("a file with a thing more", told(written={"docs/a.md": (FILE, b"A\n", NEW_A)})),
                ("a file of bytes alone", told(written={"docs/a.md": (b"A\n",)})),
                ("removed as a tuple", told(removed=("tests/t.py",))), ("read as a tuple", told(read=())),
                ("written as a list", told(written=list(wrote))),
                ("a key more", dict(PUSH, changes=dict(WROTE, kept=[]))),
                ("no read", dict(PUSH, changes={"written": wrote, "removed": []})),
                ("no changes at all", dict(PUSH, changes=[], blobs={})),
                ("changes of another kind", dict(PUSH, changes=Mapping(WROTE))),
                ("written of another kind", told(written=Mapping(wrote))),
                ("removed of another kind", told(removed=Listed(["tests/t.py"]))),
                ("read of another kind", told(read=Listed())),
                ("a file of another kind", told(written={"docs/a.md": Pair((FILE, b"A\n"))})),
                ("a file's bytes of another kind", told(written={"docs/a.md": (FILE, Said(b"A\n"))})),
                ("a file's mode of another kind", told(written={"docs/a.md": (Text(FILE), b"A\n")})),
                ("a key of the changes of another kind", dict(PUSH, changes={Text(key): value for key, value in WROTE.items()}))):
            self.assertEqual(push.began(bad), NOT_PERMITTED, said)
            self.assertEqual(push.touched(bad["changes"]), NOT_PERMITTED, said)
            self.assertEqual(push.existing(bad["changes"], {}), NOT_PERMITTED, said)

    def test_the_paths_apply_is_asked_about_are_the_paths_that_land(self):
        changes = {"written": {"docs/b.md": (FILE, b"x\n"), "docs/a.md": (FILE, b"A\n"), "tests/new.py": (FILE, b"")},
                   "removed": ["tests/t.py", "config/x.json"], "read": ["tests/t.py", "docs/a.md"]}
        self.assertEqual(push.touched(changes), ((["config/x.json", "docs/a.md", "docs/b.md", "tests/new.py", "tests/t.py"],
                                                  ["tests/t.py", "docs/a.md"]), None))
        tree = {"docs/a.md": FILE, "tests/t.py": FILE, "config/x.json": FILE, "run.sh": "100755"}
        self.assertEqual(push.existing(changes, tree), (["config/x.json", "docs/a.md", "tests/t.py"], None))
        self.assertEqual(push.existing(dict(changes, removed=[]), tree), (["docs/a.md"], None))
        self.assertEqual(push.existing(dict(changes, removed=[], read=[]), {}), ([], None))
        # A file written over, or a file removed, alone.
        for said in ({"written": {"tests/t.py": (FILE, b"x")}, "removed": [], "read": []},
                     {"written": {}, "removed": ["tests/t.py"], "read": []}):
            self.assertEqual(push.existing(said, {"tests/t.py": FILE}), (["tests/t.py"], None), said)
        self.assertEqual(push.existing(dict(changes, removed=["tests/t.py"], read=["tests/t.py"]), {"tests/t.py": FILE}),
                         (["tests/t.py"], None))
        # A file removed or read that the tree holds as no file, a directory among them, and a file written over a link
        # or a submodule the tree holds, were never `applied`'s.
        for said, tree_said in ((changes, {}), ({"written": {}, "removed": ["tests"], "read": []}, {"tests/t.py": FILE}),
                                ({"written": {"b": (FILE, b"")}, "removed": [], "read": ["a"]}, {}),
                                ({"written": {"m": (FILE, b"")}, "removed": [], "read": []}, {"m": "160000"}),
                                ({"written": {"a": (FILE, b""), "m": (FILE, b"")}, "removed": [], "read": []}, {"m": "160000"}),
                                ({"written": {"l": (FILE, b"")}, "removed": [], "read": []}, {"l": "120000"}),
                                ({"written": {}, "removed": ["l"], "read": []}, {"l": "120000"}),
                                ({"written": {"b": (FILE, b"")}, "removed": [], "read": ["l"]}, {"l": "120000"})):
            self.assertEqual(push.existing(said, tree_said), NOT_PERMITTED, (said, tree_said))
        self.assertEqual(push.existing({"written": {"r": ("100755", b"")}, "removed": ["x"], "read": ["x"]},
                                       {"r": FILE, "x": "100755"}), (["r", "x"], None))
        # A file written over an executable one is a file written over a file.
        self.assertEqual(push.existing({"written": {"r": (FILE, b"")}, "removed": [], "read": []}, {"r": "100755"}),
                         (["r"], None))
        # Changes that the tree they land on cannot hold were never `applied`'s: a file over a directory the tree keeps,
        # at any depth, or under a file it keeps. Where the push removes what stood in the way, they land.
        for wrote, tree_said in (({"tests": (FILE, b"x")}, {"tests/t.py": FILE}), ({"a/b": (FILE, b"")}, {"a": FILE}),
                                 ({"a": (FILE, b"")}, {"a/b/c": FILE}), ({"a/b/c": (FILE, b"")}, {"a": FILE}),
                                 ({"tests/unit": (FILE, b"")}, {"tests/unit/group/t.py": FILE}),
                                 ({"tests/unit/x/y": (FILE, b"")}, {"tests/unit": FILE})):
            said = {"written": wrote, "removed": [], "read": []}
            self.assertEqual(push.existing(said, tree_said), NOT_PERMITTED, tree_said)
        # A file kept still stands in the way, whatever else is removed.
        self.assertEqual(push.existing({"written": {"d": (FILE, b"")}, "removed": ["d/drop"], "read": []},
                                       {"d/drop": FILE, "d/keep": FILE}), NOT_PERMITTED)
        self.assertEqual(push.existing({"written": {"a/b": (FILE, b"")}, "removed": ["a"], "read": []}, {"a": FILE}),
                         (["a"], None))
        self.assertEqual(push.existing({"written": {"d": (FILE, b"")}, "removed": ["d/b"], "read": []},
                                       {"d/b": FILE, "e": FILE}), (["d/b"], None))
        # A tree in no shape a port gives is the port's read that this cannot take: a person's, as the patch guard's.
        for tree_said in (list(tree), None, Mapping(tree), dict(tree, **{"tests/t.py": None}), {5: FILE},
                          {Unequal("tests/t.py"): FILE}, dict(tree, **{"tests/t.py": Text(FILE)}), {"x": "040000"},
                          # A file that is a directory to another, which no tree holds, at any depth
                          dict(tree, **{"docs": FILE}), dict(tree, **{"x/y": FILE, "x/y/z/w": FILE}),
                          # and a path deeper than any name read, before it is split
                          dict(tree, **{"/".join("d" * (len(patch.DEEPEST) + 1)): FILE}), {"tests//t.py": FILE}, {"/a": FILE},
                          # and what the patch guard holds as no tree: a dotted part names another path, as does git's own
                          {"tests/./t.py": FILE}, {"dir/": FILE}, {".GIT/x": FILE}, {"tests/t.py\0": FILE},
                          {"tests/\ud800.py": FILE}, {"x": Raising(FILE)}):
            self.assertEqual(push.existing(changes, tree_said), (None, patch.TREE_UNREAD), tree_said)
        # What `applied` gave is what is asked about, as it gave it.
        got, reason = patch.applied(CHANGE + NEW + GONE + COPIED, TREE, HELD)
        self.assertIsNone(reason)
        self.assertEqual(push.touched(got), ((["docs/a.md", "docs/c.md", "docs/n.md", "tests/t.py"], ["docs/a.md"]), None))
        self.assertEqual(push.existing(got, TREE), (["docs/a.md", "tests/t.py"], None))
        self.assertIsNotNone(push.began(dict(PUSH, changes=got, blobs={path: path for path in got["written"]}))[0])


    @staticmethod
    def read(told=PUSH, branch=None):
        """The state of `told` after its branch, as GitHub answers `branch`, its commit and its tree were read."""
        state, _ = push.began(told)
        for path, answer in ((AT_BRANCH, branch or ABSENT), (AT_COMMIT, COMMIT), (AT_TREE, LISTING)):
            state, why = push.seen(state, "GET", path, None, answer)
            assert why is None, (path, why)
        return state

    def test_a_push_reads_its_branch_commit_tree_and_files_once_each_in_order(self):
        first, _ = push.began(PUSH)
        blob = GIT + "blobs/" + BLOB_A
        self.assertEqual([push.permits(first, "GET", path, None) for path in (AT_BRANCH, AT_COMMIT, AT_TREE, blob)],
                         [True, False, False, False])
        branched, why = push.seen(first, "GET", AT_BRANCH, None, ABSENT)
        self.assertEqual(branched, dict(first, branch_read=True))
        self.assertIsNone(why)
        self.assertEqual([push.permits(branched, "GET", path, None) for path in (AT_BRANCH, GIT + "commits/" + NEW_A, AT_COMMIT)],
                         [False, False, True])
        committed, _ = push.seen(branched, "GET", AT_COMMIT, None, COMMIT)
        self.assertEqual(committed, dict(branched, tree=ROOT_TREE))
        self.assertEqual([push.permits(committed, "GET", path, None) for path in (AT_COMMIT, AT_TREE, blob, AT_TREE[:-12],
                                                                         GIT + "trees/" + NEW_A + "?recursive=1")],
                         [False, True, False, False, False])
        listed = dict(LISTING, tree=dict(LISTING["tree"]), blobs=dict(LISTING["blobs"]))
        state, why = push.seen(committed, "GET", AT_TREE, None, listed)
        self.assertEqual((state, why), (dict(committed, before=LISTING), None))
        # What the state holds is a copy: the caller's listing changed after is not what was taken.
        listed["tree"]["docs/a.md"], listed["blobs"]["x"] = "100755", (BLOB_A, 1)
        self.assertEqual(state["before"], LISTING)
        self.assertFalse(push.permits(state, "GET", AT_TREE, None))
        self.assertEqual(push.seen(committed, "GET", AT_TREE, None, None), (None, push.UNANSWERED))
        # A file's blob is read once, whatever its answer, which the port judges; a link's, a submodule's or another
        # blob is not read.
        for sha, may in ((BLOB_A, True), (BLOB_T, True), (BLOB_X, True), (BLOB_L, False), ("4" * 40, False),
                         (ROOT_TREE, False)):
            self.assertFalse(push.permits(state, "GET", GIT + "trees/" + sha, None), sha)
            self.assertEqual(push.permits(state, "GET", GIT + "blobs/" + sha, None), may, sha)
        once, _ = push.seen(state, "GET", blob, None, {"status": "200", "body": {}})
        self.assertEqual(once, dict(state, blobs_read=(BLOB_A,)))
        # A blob refused, or not answered, is a stop of its own, whoever judges the bytes given.
        for answer, why in ((None, push.UNANSWERED), ({"status": "503", "body": {}}, push.UNANSWERED),
                            ({"status": "404", "body": {}}, push.ANSWER_REFUSED), ({"status": "206", "body": {}}, push.ANSWER_REFUSED),
                            ({"status": "403", "body": {}}, push.ANSWER_REFUSED), ({"status": "401", "body": {}}, push.UNANSWERED),
                            ({"status": "429", "body": {}}, push.RATE_LIMITED)):
            self.assertEqual(push.seen(state, "GET", blob, None, answer), (None, why), answer)
        self.assertEqual([push.permits(once, "GET", GIT + "blobs/" + sha, None) for sha in (BLOB_A, BLOB_T)], [False, True])
        self.assertEqual(push.seen(once, "GET", blob, None, None), NOT_PERMITTED)
        twice, _ = push.seen(once, "GET", GIT + "blobs/" + BLOB_T, None, {"status": "200", "body": {}})
        self.assertEqual(twice["blobs_read"], (BLOB_A, BLOB_T))
        # The branch first: nothing of the commit is read before the branch is, nor once it was not as admitted.
        self.assertEqual(push.seen(first, "GET", AT_COMMIT, None, COMMIT), NOT_PERMITTED)
        self.assertEqual(self.read(MOVE, ref(PARENT))["branch_read"], True)
        self.assertEqual(self.read(READING)["before"], LISTING)
        # Nothing else leaves: a write, a body, another repo's or anything outside git's data, or a path of another kind.
        for method, path, body in (("POST", AT_BRANCH, None), ("POST", GIT + "blobs", {"content": "", "encoding": "base64"}), ("GET", AT_BRANCH, {}),
                                   ("PATCH", GIT + "refs/heads/" + BRANCH, None), ("get", AT_BRANCH, None),
                                   ("GET", "/repos/combsmith/other/git/ref/heads/" + BRANCH, None),
                                   ("GET", "/repos/combsmith/software-factorx/git/ref/heads/" + BRANCH, None),
                                   ("GET", "/repos/" + REPO + "/contents/docs/a.md", None),
                                   ("GET", AT_BRANCH + "/x", None), ("GET", GIT + "commits/" + "c" * 40, None),
                                   ("GET", GIT + "trees/" + ROOT_TREE, None), ("GET", Text(AT_BRANCH), None),
                                   (Text("GET"), AT_BRANCH, None), ("GET", GIT + "blobs/" + BLOB_A, None)):
            self.assertFalse(push.permits(first, method, path, body), (method, path))
            self.assertEqual(push.seen(first, method, path, body, ABSENT), NOT_PERMITTED, (method, path))

    def test_a_listing_the_port_did_not_mark_whole_or_read_at_another_tree_is_refused(self):
        branched, _ = push.seen(push.began(PUSH)[0], "GET", AT_BRANCH, None, ABSENT)
        committed, _ = push.seen(branched, "GET", AT_COMMIT, None, COMMIT)
        self.assertTrue(push.permits(committed, "GET", AT_TREE, None))
        unmarked = {key: value for key, value in LISTING.items() if key != "whole"}
        for said, listing in (("no mark", unmarked), ("a mark that is no True", dict(LISTING, whole=1)),
                              ("another tree's", dict(LISTING, sha=PARENT)),
                              ("GitHub's own answer", {"status": "200", "body": {"sha": ROOT_TREE, "truncated": False, "tree": []}}),
                              ("a key more", dict(LISTING, truncated=False)), ("a mapping of another kind", Mapping(LISTING)),
                              ("paths of another kind", dict(LISTING, tree=list(LISTING["tree"]))),
                              ("blobs of another kind", dict(LISTING, blobs=Mapping(LISTING["blobs"]))),
                              ("a blob of no name", dict(LISTING, blobs={"docs/a.md": (None, 2)})),
                              ("a blob of a list", dict(LISTING, blobs={"docs/a.md": [BLOB_A, 2]})),
                              ("a blob of one thing", dict(LISTING, blobs={"docs/a.md": (BLOB_A,)})),
                              ("a blob of no size", dict(LISTING, blobs={"docs/a.md": (BLOB_A, None)})),
                              ("a blob of a size below 0", dict(LISTING, blobs={"docs/a.md": (BLOB_A, -1)})),
                              ("a mode not git's", dict(LISTING, tree=dict(LISTING["tree"], **{"docs/a.md": "100600"}))),
                              ("a mode of another kind", dict(LISTING, tree=dict(LISTING["tree"], **{"docs/a.md": Text(FILE)}))),
                              ("a path of another kind", dict(LISTING, tree={Raising("docs/a.md"): FILE})),
                              ("a blob's path of another kind", dict(LISTING, blobs={5: (BLOB_A, 2)}))):
            self.assertEqual(push.seen(committed, "GET", AT_TREE, None, listing), NOT_PERMITTED, said)

    def test_each_read_says_whose_a_stop_is(self):
        self.assertEqual((push.BRANCH_MOVED, push.ANSWER_REFUSED, push.UNANSWERED, push.RATE_LIMITED),
                         ("push_branch_moved", "push_answer_refused", "push_unanswered", "push_rate_limited"))
        moved, refused, unanswered = (None, push.BRANCH_MOVED), (None, push.ANSWER_REFUSED), (None, push.UNANSWERED)
        limited = (None, push.RATE_LIMITED)
        for told, answer, why in (
                # The branch as the Decision did not admit it: someone else wrote it.
                (PUSH, ref(NEW_A), moved), (PUSH, ref(PARENT), moved), (MOVE, ABSENT, moved), (MOVE, ref(NEW_A), moved),
                # An answer the push cannot go on from: another branch's, no commit, or a refusal.
                (PUSH, ref(NEW_A, BRANCH + "x"), refused), (MOVE, ref(PARENT, "main"), refused), (MOVE, ref(None), refused), (MOVE, ref("x" * 40), refused),
                (MOVE, {"status": "200", "body": {"ref": "refs/heads/" + BRANCH, "object": PARENT}}, refused),
                (MOVE, {"status": "200", "body": [ref(PARENT)["body"]]}, refused),
                (PUSH, {"status": "422", "body": {}}, refused),
                # A well-formed ref under another status proves nothing: not the admitted head, nor someone's write.
                (MOVE, dict(ref(PARENT), status="422"), refused), (MOVE, dict(ref(NEW_A), status="422"), refused),
                # A ref to what is no commit is no head.
                (MOVE, {"status": "200", "body": dict(ref(PARENT)["body"], object={"sha": PARENT, "type": "blob"})}, refused),
                (MOVE, {"status": "404", "body": None}, moved),
                # No answer, or one read as none.
                (PUSH, None, unanswered), (MOVE, {"status": "500", "body": {}}, unanswered),
                (PUSH, {"status": "401", "body": {}}, unanswered),
                (MOVE, {"status": "403", "body": {}}, unanswered), (PUSH, {"status": "429", "body": {}}, limited), (MOVE, {"status": "599", "body": {}}, unanswered),
                # An answer in no shape `send` gives is the caller's to have checked.
                (PUSH, {"status": 404, "body": {}}, NOT_PERMITTED), (PUSH, {"status": "404"}, NOT_PERMITTED),
                (PUSH, Mapping(ABSENT), NOT_PERMITTED), (PUSH, {"status": "5oops", "body": {}}, NOT_PERMITTED),
                (PUSH, {"status": "600", "body": {}}, NOT_PERMITTED), (PUSH, {"status": "5x0", "body": {}}, NOT_PERMITTED), (PUSH, {"status": "099", "body": {}}, NOT_PERMITTED),
                (PUSH, {"status": Text("404"), "body": {}}, NOT_PERMITTED), (PUSH, {"status": "4040", "body": {}}, NOT_PERMITTED),
                # A key of the body of another kind is held before any key is looked up.
                (MOVE, {"status": "200", "body": {Raising("ref"): "refs/heads/" + BRANCH, "object": {"sha": PARENT}}}, refused),
                (MOVE, {"status": "200", "body": {"ref": "refs/heads/" + BRANCH, "object": {"type": "commit", Text("sha"): PARENT}}}, refused)):
            self.assertEqual(push.seen(push.began(told)[0], "GET", AT_BRANCH, None, answer), why, (told["head"], answer))
        first, _ = push.seen(push.began(PUSH)[0], "GET", AT_BRANCH, None, ABSENT)
        for answer, why in (({"status": "404", "body": {}}, refused), ({"status": "403", "body": {}}, refused),
                            ({"status": "401", "body": {}}, unanswered), ({"status": "429", "body": {}}, limited), ({"status": "200", "body": {"sha": NEW_A, "tree": {"sha": ROOT_TREE}}}, refused),
                            ({"status": "200", "body": {"sha": PARENT, "tree": {"sha": "x"}}}, refused),
                            ({"status": "200", "body": {"sha": PARENT, "tree": ROOT_TREE}}, refused),
                            ({"status": "200", "body": {"sha": PARENT}}, refused), ({"status": "200", "body": None}, refused),
                            ({"status": "200", "body": {"sha": Text(PARENT), "tree": {"sha": ROOT_TREE}}}, refused),
                            ({"status": "201", "body": COMMIT["body"]}, refused),
                            ({"status": "200", "body": {Raising("sha"): PARENT, "tree": {"sha": ROOT_TREE}}}, refused),
                            ({"status": "200", "body": {"sha": PARENT, "tree": {Raising("sha"): ROOT_TREE}}}, refused),
                            (None, unanswered), ({"status": "503", "body": COMMIT["body"]}, unanswered)):
            self.assertEqual(push.seen(first, "GET", AT_COMMIT, None, answer), why, answer)

    def test_a_state_in_no_shape_lets_nothing_leave(self):
        first, _ = push.began(PUSH)
        state = self.read()
        less = {key: value for key, value in first.items() if key != "landed"}
        for said, bad in (("none", None), ("a list", [first]), ("a key fewer", less),
                          ("a mapping of another kind", Mapping(first)), ("a push told wrongly", dict(state, push=dict(PUSH, message=""))),
                          ("a tree of no name", dict(first, tree="x", branch_read=True)), ("a listing before the tree", dict(first, before=LISTING)),
                          ("a listing of another tree", dict(state, tree=NEW_A)), ("a listing unmarked", dict(state, before=dict(LISTING, whole=False))),
                          ("the branch read as 1", dict(first, branch_read=1)), ("landed", dict(first, landed=True)), ("landed as 0", dict(first, landed=0)),
                          ("a blob made", dict(first, made={"docs/a.md": MADE})), ("made as a list", dict(first, made=[])), ("a tree made", dict(first, new=MADE)),
                          ("a tree before the branch", dict(first, tree=ROOT_TREE)),
                          ("moved", dict(first, moved=True)), ("checked", dict(first, checked=True)),
                          ("a branch write refused before any was asked", dict(first, stale=True)), ("stale as 1", dict(first, stale=1)),
                          ("a commit read back", dict(first, commit_back=True)), ("a commit made", dict(first, commit=MADE)),
                          ("a blob read before the listing", dict(first, blobs_read=(BLOB_A,))),
                          ("a blob read twice", dict(state, blobs_read=(BLOB_A, BLOB_A))),
                          ("a link's blob read", dict(state, blobs_read=(BLOB_L,))),
                          ("a blob's name of another kind read", dict(state, blobs_read=(Text(BLOB_A),))),
                          ("blobs read as a list", dict(state, blobs_read=[]))):
            for path in (AT_BRANCH, AT_COMMIT, AT_TREE, GIT + "blobs/" + BLOB_A, GIT + "blobs/" + BLOB_T):
                self.assertFalse(push.permits(bad, "GET", path, None), (said, path))
                self.assertEqual(push.seen(bad, "GET", path, None, ABSENT), NOT_PERMITTED, (said, path))


    # What a push writes, once it read its branch and the admitted tree's listing: a blob of each written content, then
    # one tree of exactly the changes upon that tree.
    TREE = {"base_tree": ROOT_TREE, "tree": [{"path": "docs/a.md", "mode": FILE, "type": "blob", "sha": MADE},
                                             {"path": "docs/n.md", "mode": "100755", "type": "blob", "sha": NEW_A},
                                             {"path": "tests/t.py", "mode": FILE, "type": "blob", "sha": None}]}

    @staticmethod
    def made(state=None):
        """`state`, or `read`'s, after a blob was made of each written file, `docs/a.md`'s named `MADE`."""
        state = state or Push.read()
        for content, name in (("QQo=", MADE), ("eAo=", NEW_A)):
            state, why = push.seen(state, "POST", GIT + "blobs", {"content": content, "encoding": "base64"},
                                   {"status": "201", "body": {"sha": name}})
            assert why is None, why
        return state

    def test_nothing_is_written_before_the_branch_and_the_listing_were_read(self):
        blob = {"content": "QQo=", "encoding": "base64"}
        first, _ = push.began(PUSH)
        branched, _ = push.seen(first, "GET", AT_BRANCH, None, ABSENT)
        committed, _ = push.seen(branched, "GET", AT_COMMIT, None, COMMIT)
        for state in (first, branched, committed, self.read(READING)):
            self.assertFalse(push.permits(state, "POST", GIT + "blobs", blob))
            self.assertEqual(push.seen(state, "POST", GIT + "blobs", blob, {"status": "201", "body": {"sha": MADE}}),
                             NOT_PERMITTED)
        state = self.read()
        self.assertTrue(push.permits(state, "POST", GIT + "blobs", blob))
        self.assertFalse(push.permits(state, "PUT", GIT + "blobs", blob))
        # A state that says the listing was read but not the branch is no state `seen` gives: nothing leaves.
        self.assertFalse(push.permits(dict(state, branch_read=False), "POST", GIT + "blobs", blob))
        # Once a write began, nothing more is read.
        once, _ = push.seen(state, "POST", GIT + "blobs", blob, {"status": "201", "body": {"sha": MADE}})
        self.assertTrue(push.permits(state, "GET", GIT + "blobs/" + BLOB_A, None))
        self.assertFalse(push.permits(once, "GET", GIT + "blobs/" + BLOB_A, None))
        # A push that only removes makes no blob: once its tree is made, nothing is read either.
        gone = dict(PUSH, changes={"written": {}, "removed": ["tests/t.py"], "read": []}, blobs={})
        body = {"base_tree": ROOT_TREE, "tree": [{"path": "tests/t.py", "mode": FILE, "type": "blob", "sha": None}]}
        made, _ = push.seen(self.read(gone), "POST", GIT + "trees", body, {"status": "201", "body": {"sha": NEW_A}})
        self.assertEqual(made["new"], NEW_A)
        self.assertFalse(push.permits(made, "GET", GIT + "blobs/" + BLOB_A, None))
        # A tree made is held only once the listing was read.
        self.assertFalse(push.permits(dict(push.began(gone)[0], new=NEW_A), "GET", AT_BRANCH, None))

    def test_a_blob_is_made_once_of_each_written_content(self):
        state = self.read()
        made = self.made(state)
        self.assertEqual(made, dict(state, made={"docs/a.md": MADE, "docs/n.md": NEW_A}))
        # Each content once, and only one the push writes, as `send` would ask it.
        for body in ({"content": "QQo=", "encoding": "base64"}, {"content": "eAo=", "encoding": "base64"},
                     {"content": "Ywo=", "encoding": "base64"}):
            self.assertFalse(push.permits(made, "POST", GIT + "blobs", body), body)
        for body in ({"content": "Ywo=", "encoding": "base64"}, {"content": "QQo=", "encoding": "utf-8"}, {"content": "QQo="}, dict(content="QQo=", encoding="base64", x=1),
                     {"content": Text("QQo="), "encoding": "base64"}, {"content": "QQo=", "encoding": Text("base64")},
                     Mapping(content="QQo=", encoding="base64"), {Raising("content"): "QQo=", "encoding": "base64"}, None):
            self.assertFalse(push.permits(state, "POST", GIT + "blobs", body), body)
        # Two files of one content are one blob.
        same = dict(PUSH, changes=dict(WROTE, written={"docs/a.md": (FILE, b"A\n"), "docs/b.md": (FILE, b"A\n")}),
                    blobs={"docs/a.md": "QQo=", "docs/b.md": "QQo="})
        both, _ = push.seen(self.read(same), "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"},
                            {"status": "201", "body": {"sha": MADE}})
        self.assertEqual(both["made"], {"docs/a.md": MADE, "docs/b.md": MADE})
        entries = [{"path": path, "mode": FILE, "type": "blob", "sha": MADE} for path in ("docs/a.md", "docs/b.md")]
        self.assertTrue(push.permits(both, "POST", GIT + "trees", {"base_tree": ROOT_TREE, "tree": entries + [
            {"path": "tests/t.py", "mode": FILE, "type": "blob", "sha": None}]}))
        # Two files of one content are one blob however `apply` encodes each: here as GitHub wraps it, with a newline.
        twice = dict(same, blobs={"docs/a.md": "QQo=", "docs/b.md": "QQo=\n"})
        both, _ = push.seen(self.read(twice), "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"},
                            {"status": "201", "body": {"sha": MADE}})
        self.assertEqual(both["made"], {"docs/a.md": MADE, "docs/b.md": MADE})
        self.assertFalse(push.permits(both, "POST", GIT + "blobs", {"content": "QQo=\n", "encoding": "base64"}))
        self.assertTrue(push.permits(both, "POST", GIT + "trees", {"base_tree": ROOT_TREE, "tree": entries + [
            {"path": "tests/t.py", "mode": FILE, "type": "blob", "sha": None}]}))
        self.assertEqual(push.seen(both, "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"},
                                   {"status": "201", "body": {"sha": MADE}}), (None, push.NOT_PERMITTED))
        # Each blob names the files of the content it was made of, in whatever order the blobs are made.
        later, _ = push.seen(state, "POST", GIT + "blobs", {"content": "eAo=", "encoding": "base64"},
                             {"status": "201", "body": {"sha": NEW_A}})
        later, _ = push.seen(later, "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"},
                             {"status": "201", "body": {"sha": MADE}})
        self.assertEqual(later["made"], {"docs/a.md": MADE, "docs/n.md": NEW_A})
        self.assertFalse(push.permits(dict(self.read(twice), made={"docs/b.md": MADE}), "POST", GIT + "blobs",
                                      {"content": "QQo=", "encoding": "base64"}))
        # One base64 for two contents is no push `apply` tells.
        self.assertEqual(push.began(dict(same, changes=dict(WROTE, written={"docs/a.md": (FILE, b"A\n"), "docs/b.md": (FILE, b"B\n")}))),
                         (None, push.NOT_PERMITTED))
        # Files of one content are named by one blob in any state.
        self.assertFalse(push.permits(dict(self.read(same), made={"docs/a.md": MADE}), "POST", GIT + "blobs",
                                      {"content": "QQo=", "encoding": "base64"}))
        # A state that says it made what it did not lets nothing more leave.
        blob = {"content": "eAo=", "encoding": "base64"}
        half, _ = push.seen(state, "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"},
                            {"status": "201", "body": {"sha": MADE}})
        self.assertTrue(push.permits(half, "POST", GIT + "blobs", blob))
        for bad in (dict(half, made={"docs/b.md": MADE}), dict(half, made={"docs/a.md": "x"}), dict(half, new=NEW_A),
                    dict(half, made=Mapping(half["made"])), dict(half, made={"docs/a.md": Text(MADE)}),
                    dict(half, before=None, tree=None)):
            self.assertFalse(push.permits(bad, "POST", GIT + "blobs", blob), bad["made"])

    def test_the_one_tree_names_exactly_the_changes_by_the_blobs_made(self):
        made = self.made()
        # Not before every blob is made.
        half, _ = push.seen(self.read(), "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"},
                            {"status": "201", "body": {"sha": MADE}})
        self.assertFalse(push.permits(half, "POST", GIT + "trees", self.TREE))
        self.assertTrue(push.permits(made, "POST", GIT + "trees", self.TREE))
        tree, why = push.seen(made, "POST", GIT + "trees", self.TREE, {"status": "201", "body": {"sha": "c" * 40}})
        self.assertEqual((tree, why), (dict(made, new="c" * 40), None))
        self.assertFalse(push.permits(tree, "POST", GIT + "trees", self.TREE))
        entries = self.TREE["tree"]
        for said, entries_said in (
                ("an entry fewer", entries[:2]), ("an entry twice", entries + entries[:1]),
                ("a path twice in place of another", [entries[0], entries[0], entries[2]]),
                ("another path", [dict(entries[0], path="docs/b.md")] + entries[1:]),
                ("another blob", [dict(entries[0], sha=NEW_A)] + entries[1:]),
                ("another mode", [dict(entries[0], mode="100755")] + entries[1:]),
                ("a removed file of another mode", entries[:2] + [dict(entries[2], mode="100755")]),
                ("a removed file's blob", entries[:2] + [dict(entries[2], sha=MADE)]),
                ("a written file removed", [dict(entries[0], sha=None)] + entries[1:]),
                ("another file removed", entries[:2] + [dict(entries[2], path="docs/b.md")]),
                ("a mode of another kind", [dict(entries[0], mode=Raising(FILE))] + entries[1:]),
                ("another type", [dict(entries[0], type="commit")] + entries[1:]),
                ("a key more", [dict(entries[0], size=2)] + entries[1:]),
                ("an entry of another kind", [Mapping(entries[0])] + entries[1:]),
                ("a path of another kind", [dict(entries[0], path=Text("docs/a.md"))] + entries[1:]),
                ("a list of another kind", Listed(entries))):
            self.assertFalse(push.permits(made, "POST", GIT + "trees", dict(self.TREE, tree=entries_said)), said)
        for body in (dict(self.TREE, base_tree=PARENT), dict(self.TREE, x=1), Mapping(self.TREE), {"tree": entries}):
            self.assertFalse(push.permits(made, "POST", GIT + "trees", body), body)
        # Changes the admitted tree cannot hold, as `existing` reads them, write nothing: a file over a directory,
        # under a link, over a submodule, or a submodule removed.
        for written, removed in (({"docs": (FILE, b"A\n")}, []), ({"bin/l/y": (FILE, b"A\n")}, []),
                                 ({"vendor": (FILE, b"A\n")}, []), ({"x": (FILE, b"A\n")}, ["vendor"])):
            told = dict(PUSH, changes={"written": written, "removed": removed, "read": []},
                        blobs={path: "QQo=" for path in written})
            state = self.read(told)
            self.assertFalse(push.permits(state, "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"}), written)
            held = dict(state, made={path: MADE for path in written})
            body = {"base_tree": ROOT_TREE, "tree": [{"path": path, "mode": FILE, "type": "blob", "sha": MADE} for path in written]
                    + [{"path": path, "mode": LISTING["tree"][path], "type": "blob", "sha": None} for path in removed]}
            self.assertFalse(push.permits(held, "POST", GIT + "trees", body), written)
        # A removed file the listing does not hold was never `applied`'s to remove.
        gone = self.read(dict(PUSH, changes=dict(WROTE, removed=["tests/u.py"])))
        self.assertFalse(push.permits(gone, "POST", GIT + "blobs", {"content": "QQo=", "encoding": "base64"}))
        self.assertFalse(push.permits(dict(gone, made=made["made"]), "POST", GIT + "trees",
                                      dict(self.TREE, tree=entries[:2] + [dict(entries[2], path="tests/u.py")])))
        # Nor to another repo's git data, nor one name for two contents.
        self.assertFalse(push.permits(made, "POST", "/repos/combsmith/software-factorx/git/trees", self.TREE))
        two = dict(made, made={"docs/a.md": MADE, "docs/n.md": MADE})
        self.assertFalse(push.permits(two, "POST", GIT + "trees", dict(self.TREE, tree=[entries[0], dict(entries[1], sha=MADE), entries[2]])))

    def test_each_write_says_whose_a_stop_is(self):
        state, blob = self.read(), {"content": "QQo=", "encoding": "base64"}
        made = self.made(state)
        for answer, why in (
                # GitHub refused the write, or answered with what was not made.
                ({"status": "422", "body": {}}, push.ANSWER_REFUSED), ({"status": "403", "body": {}}, push.ANSWER_REFUSED),
                # A token expired is the port's; GitHub's limit on it, a code of its own.
                ({"status": "401", "body": {}}, push.UNANSWERED), ({"status": "429", "body": {}}, push.RATE_LIMITED),
                ({"status": "200", "body": {"sha": MADE}}, push.ANSWER_REFUSED),
                ({"status": "201", "body": {"sha": "x"}}, push.ANSWER_REFUSED), ({"status": "201", "body": None}, push.ANSWER_REFUSED),
                ({"status": "201", "body": {"sha": Text(MADE)}}, push.ANSWER_REFUSED),
                ({"status": "201", "body": {Raising("sha"): MADE}}, push.ANSWER_REFUSED),
                # No answer, or GitHub's own failure.
                (None, push.UNANSWERED), ({"status": "502", "body": {}}, push.UNANSWERED),
                # An answer in no shape `send` gives.
                ({"status": 201, "body": {"sha": MADE}}, push.NOT_PERMITTED), ({"status": "201"}, push.NOT_PERMITTED)):
            self.assertEqual(push.seen(state, "POST", GIT + "blobs", blob, answer), (None, why), answer)
            self.assertEqual(push.seen(made, "POST", GIT + "trees", self.TREE, answer), (None, why), answer)
        # A blob named as another content's was not made of these bytes.
        half, _ = push.seen(state, "POST", GIT + "blobs", blob, {"status": "201", "body": {"sha": MADE}})
        self.assertEqual(push.seen(half, "POST", GIT + "blobs", {"content": "eAo=", "encoding": "base64"},
                                   {"status": "201", "body": {"sha": MADE}}), (None, push.ANSWER_REFUSED))
        # A tree named as a blob made is not the tree; one that is the admitted one made nothing of the changes.
        self.assertEqual(push.seen(made, "POST", GIT + "trees", self.TREE, {"status": "201", "body": {"sha": MADE}}),
                         (None, push.ANSWER_REFUSED))
        self.assertEqual(push.seen(made, "POST", GIT + "trees", self.TREE, {"status": "201", "body": {"sha": ROOT_TREE}}),
                         (None, push.ANSWER_REFUSED))


    # What a push writes past its tree, and reads back: the tree made, one commit of it, the branch written once at
    # that commit, and the branch read again.
    AFTER = {"tree": {"docs/a.md": FILE, "docs/b.md": FILE, "docs/n.md": "100755", "bin/l": "120000", "vendor": "160000",
                      "bin/x": "100755"},
             "blobs": {"docs/a.md": (MADE, 2), "docs/b.md": (BLOB_A, 2), "docs/n.md": (NEW_A, 2), "bin/l": (BLOB_L, 4),
                       "bin/x": (BLOB_X, 9)}, "sha": NEW_TREE, "whole": True}
    BACK = {"status": "200", "body": {"sha": COMMITTED, "message": PUSH["message"], "tree": {"sha": NEW_TREE},
                                      "parents": [{"sha": PARENT}]}}

    def landing(self, told=PUSH):
        """Each request of `told` from its tree on, in order, with the answer under which it goes on."""
        write = (("PATCH", GIT + "refs/heads/" + BRANCH, {"sha": COMMITTED, "force": False}, ref(COMMITTED))
                 if told["head"] else
                 ("POST", GIT + "refs", {"ref": "refs/heads/" + BRANCH, "sha": COMMITTED}, dict(ref(COMMITTED), status="201")))
        return [("POST", GIT + "trees", self.TREE, {"status": "201", "body": {"sha": NEW_TREE}}),
                ("GET", GIT + "trees/" + NEW_TREE + "?recursive=1", None, self.AFTER),
                ("POST", GIT + "commits", {"message": told["message"], "tree": NEW_TREE, "parents": [PARENT]},
                 {"status": "201", "body": {"sha": COMMITTED}}),
                ("GET", GIT + "commits/" + COMMITTED, None, self.BACK), write, ("GET", AT_BRANCH, None, ref(COMMITTED))]

    def upto(self, told, steps):
        """The state of `told` once its blobs were made and the first `steps` of `landing` went on."""
        state = self.made(self.read(told, ref(PARENT) if told["head"] else None))
        for method, path, body, answer in self.landing(told)[:steps]:
            state, why = push.seen(state, method, path, body, answer)
            assert why is None, (path, why)
        return state

    def test_a_push_lands_its_commit_and_branch_read_back(self):
        for told in (PUSH, MOVE):
            state, landing = self.upto(told, 0), self.landing(told)
            for at, (method, path, body, answer) in enumerate(landing):
                # Each request leaves in its turn alone, and once.
                for later in landing[at + 1:]:
                    self.assertFalse(push.permits(state, *later[:3]), (at, later[:2]))
                self.assertTrue(push.permits(state, method, path, body), (at, path))
                state, why = push.seen(state, method, path, body, answer)
                self.assertIsNone(why, (at, path))
                self.assertFalse(push.permits(state, method, path, body), (at, path))
            self.assertEqual([state[key] for key in ("new", "checked", "commit", "commit_back", "moved", "landed")],
                             [NEW_TREE, True, COMMITTED, True, True, True])
            for method, path, body, _ in landing[:1] + self.landing(MOVE if told is PUSH else PUSH)[4:5]:
                self.assertFalse(push.permits(state, method, path, body), path)
        # The commit is of the tree made, on the admitted commit, with the push's message, and nothing else.
        checked, commit = self.upto(PUSH, 2), self.landing()[2][2]
        for body in (dict(commit, message="Other"), dict(commit, tree=ROOT_TREE), dict(commit, parents=[PARENT, NEW_A]),
                     dict(commit, parents=[NEW_A]), dict(commit, parents=(PARENT,)), dict(commit, parents=[]), dict(commit, message=Text(commit["message"])),
                     dict(commit, parents=[Text(PARENT)]), dict(commit, x=1), Mapping(commit)):
            self.assertFalse(push.permits(checked, "POST", GIT + "commits", body), body)
        # The branch is made where none was admitted and moved where one was, at the commit read back, never by force.
        made, moving = self.upto(PUSH, 4), self.upto(MOVE, 4)
        for state, method, path, body in (
                (made, "POST", GIT + "refs", {"ref": "refs/heads/" + BRANCH, "sha": NEW_A}),
                (made, "POST", GIT + "refs", {"ref": "refs/heads/main", "sha": COMMITTED}),
                (made, "POST", GIT + "refs", {"ref": Text("refs/heads/" + BRANCH), "sha": COMMITTED}),
                (moving, "PATCH", GIT + "refs/heads/" + BRANCH, {"sha": COMMITTED, "force": True}),
                (moving, "PATCH", GIT + "refs/heads/" + BRANCH, {"sha": NEW_A, "force": False}),
                (moving, "PATCH", GIT + "refs/heads/" + BRANCH, {"sha": COMMITTED, "force": 0}),
                (moving, "PATCH", GIT + "refs/heads/" + BRANCH, {"sha": COMMITTED}),
                (moving, "PATCH", GIT + "refs/heads/main", {"sha": COMMITTED, "force": False}),
                (moving, "POST", GIT + "refs/heads/" + BRANCH, {"sha": COMMITTED, "force": False}),
                (moving, "POST", GIT + "refs", {"ref": "refs/heads/" + BRANCH, "sha": COMMITTED}),
                (made, "PATCH", GIT + "refs/heads/" + BRANCH, {"sha": COMMITTED, "force": False})):
            self.assertFalse(push.permits(state, method, path, body), (method, path, body))
        # Nothing past the tree is written by a state that says it read back what it did not.
        for bad in (dict(made, checked=False), dict(made, commit_back=False), dict(made, new=None),
                    dict(made, commit=None), dict(made, commit="x"), dict(made, landed=True), dict(made, checked=1)):
            self.assertFalse(push.permits(bad, *self.landing()[4][:3]))
        # Nor one that says it made a commit named as what came before it.
        for name in (PARENT, NEW_TREE, MADE):
            self.assertFalse(push.permits(dict(made, commit=name), "POST", GIT + "refs", {"ref": "refs/heads/" + BRANCH, "sha": name}))
        # Nor a tree made named as the admitted commit or a blob.
        for name in (PARENT, MADE):
            self.assertFalse(push.permits(dict(checked, new=name), "POST", GIT + "commits", dict(commit, tree=name)), name)
        self.assertFalse(push.permits(dict(self.upto(PUSH, 5), commit="x"), "GET", AT_BRANCH, None))
        # A read back is of what was made alone.
        self.assertFalse(push.permits(self.upto(PUSH, 1), "GET", AT_TREE, None))
        self.assertFalse(push.permits(self.upto(PUSH, 3), "GET", AT_COMMIT, None))

    def test_a_landed_push_is_keyed_by_the_commit_it_made_on_the_branch_it_was_told(self):  # decisions 1207, 1208
        # The commit made and read back, never the branch's head before the push nor the commit admitted, and the
        # branch the push was told: what applied/1 keys a push_commits by and names.
        for told in (PUSH, MOVE):
            landing = self.landing(told)
            self.assertEqual(push.landed(self.upto(told, len(landing))), (COMMITTED, BRANCH), told["head"])
            # Nothing has landed before the branch is read back at the commit made.
            for steps in range(len(landing)):
                self.assertIsNone(push.landed(self.upto(told, steps)), (told["head"], steps))
        self.assertIsNone(push.landed(self.upto(PUSH, 0)))
        # Whatever commit was made and branch told, those are given; and reading them changes nothing of the state.
        done = self.upto(PUSH, len(self.landing()))
        other = dict(done, commit="0123456789abcdef" * 2 + "01234567",
                     push=dict(done["push"], branch="factory-work/issue-1-10"))
        kept = repr(other)
        self.assertEqual(push.landed(other), ("0123456789abcdef" * 2 + "01234567", "factory-work/issue-1-10"))
        self.assertEqual(push.landed(other), ("0123456789abcdef" * 2 + "01234567", "factory-work/issue-1-10"))
        self.assertEqual(repr(other), kept)
        # A state in no shape seen gives lands nothing, a landing said in another word or with no commit among them.
        done = self.upto(PUSH, len(self.landing()))
        reading, _ = push.began(READING)
        for at, bad in enumerate((dict(done, landed=1), dict(done, landed="yes"), dict(done, commit=None),
                                  dict(done, commit="x"), dict(done, moved=False), dict(done, stale=True),
                                  dict(done, push=dict(done["push"], branch="main")), Mapping(done), None,
                                  {k: v for k, v in done.items() if k != "landed"}, dict(reading, landed=True))):
            self.assertIsNone(push.landed(bad), at)

    def test_each_read_back_and_branch_write_says_whose_a_stop_is(self):
        refused, moved, unanswered = (None, push.ANSWER_REFUSED), (None, push.BRANCH_MOVED), (None, push.UNANSWERED)
        limited, gone = (None, push.RATE_LIMITED), {"status": "404", "body": {}}
        after, blobs = self.AFTER, self.AFTER["blobs"]
        for told in (PUSH, MOVE):
            landing = self.landing(told)
            for step, answer, why in (
                    # The tree read back is the admitted one with exactly the changes in it, or a refusal.
                    (1, dict(after, blobs=dict(blobs, **{"docs/a.md": (BLOB_A, 2)})), refused),
                    (1, dict(after, blobs=dict(blobs, **{"docs/a.md": (MADE, 3)})), refused),
                    (1, dict(after, tree=dict(after["tree"], **{"docs/a.md": "100755"})), refused),
                    (1, dict(after, tree=dict(after["tree"], **{"tests/t.py": FILE}), blobs=dict(blobs, **{"tests/t.py": (BLOB_T, 0)})), refused),
                    (1, dict(after, blobs=dict(blobs, **{"docs/b.md": (NEW_A, 2)})), refused),
                    (1, dict(after, tree=dict(after["tree"], **{"docs/c.md": FILE}), blobs=dict(blobs, **{"docs/c.md": (NEW_A, 2)})), refused),
                    (1, dict(after, tree={k: v for k, v in after["tree"].items() if k != "bin/x"},
                             blobs={k: v for k, v in blobs.items() if k != "bin/x"}), refused),
                    (1, dict(after, tree=dict(after["tree"], **{"bin/x": FILE})), refused),
                    (1, dict(after, whole=False), NOT_PERMITTED), (1, dict(after, sha=ROOT_TREE), NOT_PERMITTED), (1, None, unanswered),
                    # A commit named as what was made before it is none made.
                    (2, {"status": "201", "body": {"sha": PARENT}}, refused), (2, {"status": "201", "body": {"sha": NEW_TREE}}, refused),
                    (2, {"status": "422", "body": {}}, refused), (2, {"status": "401", "body": {}}, unanswered),
                    (2, {"status": "429", "body": {}}, limited),
                    # The commit read back is the one made: its tree, its one parent, its message.
                    (3, dict(self.BACK, body=dict(self.BACK["body"], tree={"sha": ROOT_TREE})), refused),
                    (3, dict(self.BACK, body=dict(self.BACK["body"], parents=[{"sha": PARENT}, {"sha": NEW_A}])), refused),
                    (3, dict(self.BACK, body=dict(self.BACK["body"], message="Other")), refused),
                    (3, dict(self.BACK, body=dict(self.BACK["body"], parents=[{"sha": NEW_A}])), refused),
                    (3, dict(self.BACK, status="201"), refused), (3, dict(self.BACK, body=dict(self.BACK["body"], parents=[])), refused),
                    (3, dict(self.BACK, body=dict(self.BACK["body"], parents=({"sha": PARENT},))), refused),
                    (3, dict(self.BACK, body=dict(self.BACK["body"], sha=NEW_A)), refused),
                    (3, gone, refused), (3, {"status": "403", "body": {}}, refused), (3, None, unanswered),
                    (3, {"status": "401", "body": {}}, unanswered), (3, {"status": "429", "body": {}}, limited),
                    # A branch write refused other than by a 422, which the branch read again judges, is a person's.
                    (4, {"status": "403", "body": {}}, refused),
                    (4, {"status": "404", "body": {}}, refused), (4, dict(ref(NEW_A), status=landing[4][3]["status"]), refused),
                    (4, dict(ref(COMMITTED), status="202"), refused),
                    (4, {"status": "401", "body": {}}, unanswered), (4, {"status": "429", "body": {}}, limited),
                    (4, {"status": "502", "body": {}}, unanswered), (4, None, unanswered),
                    # The branch read again at another commit, or gone, was written by someone else; read as none, it
                    # has not landed.
                    (5, ref(NEW_A), moved), (5, gone, moved), (5, {"status": "403", "body": {}}, refused),
                    (5, ref(COMMITTED, BRANCH + "x"), refused), (5, None, unanswered), (5, {"status": "401", "body": {}}, unanswered),
                    (5, {"status": "500", "body": {}}, unanswered), (5, {"status": "429", "body": {}}, limited)):
                self.assertEqual(push.seen(self.upto(told, step), *landing[step][:3], answer), why, (told["head"], step, answer))
        # A branch write refused with a 422 is judged by the branch read again: moved since the Decision, the Run was
        # overtaken; still where it admitted it, the refusal was GitHub's, a person's; no answer, the port's.
        limits = {"status": "429", "body": {}}
        for told, unmoved, gone in ((PUSH, ABSENT, ref(NEW_A)), (MOVE, ref(PARENT), ABSENT)):
            write = self.landing(told)[4][:3]
            stale, why = push.seen(self.upto(told, 4), *write, {"status": "422", "body": {}})
            self.assertEqual((stale["stale"], stale["moved"], why), (True, False, None))
            self.assertFalse(push.permits(stale, *write))
            self.assertFalse(push.permits(dict(stale, stale=1), "GET", AT_BRANCH, None))
            self.assertFalse(push.permits(dict(self.upto(told, 5), stale=True), "GET", AT_BRANCH, None))
            self.assertFalse(push.permits(stale, *self.landing(MOVE if told is PUSH else PUSH)[4][:3]))
            for answer, said in ((unmoved, refused), (gone, moved), (ref(COMMITTED), moved), (None, unanswered),
                                 ({"status": "500", "body": {}}, unanswered), ({"status": "401", "body": {}}, unanswered),
                                 (limits, limited), ({"status": "403", "body": {}}, refused)):
                self.assertEqual(push.seen(stale, "GET", AT_BRANCH, None, answer), said, (told["head"], answer))
        # A branch made answers 201 and one moved 200: the other status is no answer of that write.
        self.assertEqual(push.seen(self.upto(PUSH, 4), *self.landing()[4][:3], ref(COMMITTED)), refused)
        self.assertEqual(push.seen(self.upto(MOVE, 4), *self.landing(MOVE)[4][:3], dict(ref(COMMITTED), status="201")), refused)


class Odd(str):
    """Text of another kind, that says it equals anything: what a port that went wrong might hand over."""
    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False

    __hash__ = str.__hash__


class Equal(type):
    """A kind whose own kind says it equals any other: a comparison of kinds asks it, where `is` does not."""
    def __eq__(cls, other):
        return True

    def __ne__(cls, other):
        return False

    __hash__ = type.__hash__


class Sly(str, metaclass=Equal):
    """Text of another kind, whose kind says it is `str`."""


def draft(title: str = "Land the push guard", body: str = "What it lands, and why.") -> str | None:
    return opening.refusal(title, body)


class Opening(unittest.TestCase):
    def assertEach(self, code: str, texts) -> None:
        """Each of `texts` gives `code` as a draft's title and as its body, or as its body alone where it holds what a
        body may and a title may not."""
        for text in texts:
            self.assertEqual(draft(body=text), code, repr(text))
            if "\n" not in text and "\t" not in text:
                self.assertEqual(draft(title=text), code, repr(text))

    def assertNone(self, texts) -> None:
        for text in texts:
            self.assertIsNone(draft(body=text), repr(text))
            if "\n" not in text and "\t" not in text and text.split():
                self.assertIsNone(draft(title=text), repr(text))

    def test_a_drafts_title_and_body_are_text_this_reads(self):
        self.assertIsNone(draft())
        # Each refusal is a code of its own, and none is the None that lets a draft open.
        self.assertEqual((opening.UNREADABLE, opening.LINKS, opening.MENTIONS, opening.CLOSES),
                         ("opening_unreadable", "opening_links", "opening_mentions", "opening_closes"))
        # Every control character, between two that show, and every bidi control: a body may hold a break and a tab.
        controls = [chr(code) for code in [*range(0x20), *range(0x7f, 0xa0), 0x2028, 0x2029, 0x061c, 0x200e, 0x200f,
                                           *range(0x202a, 0x202f), *range(0x2066, 0x2070), *range(0xfff9, 0xfffc),
                                           *range(0xe0000, 0xe0080)]]
        for c in controls:
            self.assertEqual(draft(title="a" + c + "b"), opening.UNREADABLE, repr(c))
            self.assertEqual(draft(body="a" + c + "b"), None if c in "\t\n" else opening.UNREADABLE, repr(c))
        # What shows nothing alone is blank: each default-ignorable character, the first and the last of each range,
        # and the Braille blank. Inside a word, as an emoji's joiner or its variation selector is, it is text, and so
        # are the characters either side of the tags.
        blanks = [c for pair in patch.IGNORABLE for c in pair] + ["\u2800", "\u180f", " \u200b\u200d ", "\ufe0f\u2800"]
        for blank in blanks:
            self.assertEqual(draft(title=blank), opening.UNREADABLE, repr(blank))
            self.assertEqual(draft(body=blank), opening.UNREADABLE, repr(blank))
        self.assertNone(["a\u200db", "\U0001F468\u200d\U0001F469", "\u2764\ufe0f", "a\u2800b", "a\U000dffffb",
                         "a\U000e0080b"])
        # A percent-escape is `%` before any hex digit, in either case.
        self.assertEach(opening.UNREADABLE, ["%" + h + "0" for h in "0123456789abcdefABCDEF"])
        self.assertNone(["%g0", "100 %"])
        self.assertNone(["## What\n\n- a\tb\n\nC# 9, 100% sure, 50% off, a < b, a <= b, <3, x & y, a && b, R & D"])
        # No text of its exact kind: text of another kind may say it is anything.
        for wrong in (None, b"x", Odd("x"), Sly("x"), 1, ["x"], {"x": "x"}):
            self.assertEqual(draft(title=wrong), opening.UNREADABLE, repr(wrong))
            self.assertEqual(draft(body=wrong), opening.UNREADABLE, repr(wrong))
        self.assertEqual(draft(body=Odd("")), opening.UNREADABLE)
        # A title is one line, of something; a body is of something, and holds no control character but a line break
        # and a tab.
        for title in ("", " ", "　", "a\nb", "a\tb", "a\rb", "a\x00", "a\x1b", "a\x7f", "a\x85", "a\x9f", "a\u2028",
                      "a\u2029"):
            self.assertEqual(draft(title=title), opening.UNREADABLE, repr(title))
        for body in ("", " ", "\n", " \t\n", "a\rb", "a\r\nb", "\x00", "a\x08", "a\x0b", "a\x1f", "a\x7f", "a\x80", "a\x85", "a\u2028", "a\u2029"):
            self.assertEqual(draft(body=body), opening.UNREADABLE, repr(body))
        # A lone surrogate, as JSON's escape gives one, is no character: no UTF-8 carries it, so GitHub cannot be sent it.
        # The characters either side of the surrogates are text, and so is one outside the Basic Multilingual Plane.
        self.assertEach(opening.UNREADABLE, ["\ud800", "a\ud800b", "a\udbff", "\udc00a", "a\udfff", "\udfff\ud800"])
        self.assertNone(["a\ud7ff", "a\ue000", "a\U0001F642", "\U00010000\U0010FFFF"])
        # Text that reads as other text: a character reference, a percent-escape, raw HTML, and each behind a backslash.
        self.assertEach(opening.UNREADABLE, ["&" + c + "x;" for c in opening.LETTERS + opening.UPPER]
                        + ["<" + c for c in opening.LETTERS + opening.UPPER])
        self.assertEach(opening.UNREADABLE, ["&#35;12", "&#x40;x", "&num;12", "&commat;x", "AT&T", "%23", "%2F", "%E2%80",
                                             "50%a", "<!-- -->", "#<!-- -->12", "<b>", "</b>", "<?x", "<!DOCTYPE", "<A href>",
                                             "&\\#35;", "<\\!-- -->", "%\\23"])
        # The first refusal that holds is the one given.
        self.assertEqual(draft("Land #12", "\x00"), opening.UNREADABLE)
        self.assertEqual(draft("Fixes @a", "#12"), opening.LINKS)
        self.assertEqual(draft("Fixes @a"), opening.MENTIONS)
        self.assertEqual(draft(body="@a closes #12"), opening.LINKS)
        self.assertEqual(draft(body="@a closes"), opening.MENTIONS)

    def test_a_draft_links_mentions_and_closes_nothing(self):
        # Each digit after a mark is a reference.
        for d in "0123456789":
            self.assertEach(opening.LINKS, ["#" + d, "GH-" + d, "issues/" + d, "pull/" + d])
            self.assertEach(opening.MENTIONS, ["@" + d + "x"])
        # A dot segment a browser takes out leads where its path without it does, a backslash read as a slash.
        self.assertEach(opening.LINKS, ["https://github.com/o/r/issues/./12", "https://github.com/o/r/pull/x/../3",
                                        "www.github.com/o/r/issues/./1", "issues\\.\\12", "a/./b", "a/./.github",
                                        "x/..", "x/.. y", "x/. y", "https://example.test/a/..?view=1", "a/.?b"])
        self.assertNone(["see ../docs", "./run.sh", "a.b/c", "e.g. a/b", "a/.../b", "a/.b", "a/..b"])
        # A character that folds to letters joins no keyword to a longer word.
        self.assertEach(opening.CLOSES, ["\u212afixes it", "\u00dffixes it", "\u017fclose it", "\u212aFIXES",
                                         "\u212a\ufb01xes", "\u212aclo\\sed", "fix\u212a"])
        self.assertNone(["pre\ufb01x", "\ufb01xture"])
        # A path folded in case reads as its letters: two long s are `ss`; and a path's slashes are taken out.
        self.assertEach(opening.LINKS, ["i\u017f\u017fues/12", "pu/ll2"])
        # A mention or a keyword on a later line, and a digit before a keyword, which joins it to no word.
        self.assertEqual(draft(body="Summary\n\ncc @reader"), opening.MENTIONS)
        self.assertEqual(draft(body="Summary\n\nIt fixes that."), opening.CLOSES)
        self.assertEach(opening.CLOSES, ["2fix", "_fixes"])
        # The first of a mark's places may be harmless and a later one not.
        self.assertEach(opening.LINKS, ["See #notes, then #12", "GH-x, GH-1", "issues/x issues/1"])
        self.assertEach(opening.MENTIONS, ["the sign @, then @a"] + ["@" + c for c in opening.LETTERS + opening.UPPER])
        self.assertEach(opening.LINKS, [
            "#1", "#0", "x#1", "(#12)", "##12", "owner/repo#12", "Org_name/Repo.js#3", "GH-12", "gh-7", "Gh-1", "xGH-1",
            "GH\\-12", "https://github.com/o/r/issues/12", "HTTPS://WWW.GITHUB.COM/O/R/PULL/3",
            "github.com/o/r/pull/3/files", "www.github.com/o/r/issues/1#issuecomment-2", "https://github.com/o/r/issues//12",
            "/o/r/issue/4", "https://github.com/o/r/pulls/5", "https://github.com/o/r/discussions/6",
            "https://git.example/o/r/issues/7", "issues\\/12", "pull\\12", "[see](12)", "[see]( ./12 )", "![x](a.png)",
            "[x][r]\n\n[r]: 12", "a[^1]\n\n[^1]: note", "[x]\\(12)"])
        # A TeX command that may make a link, in math or not, in any case, and as part of a longer one or a path.
        self.assertEach(opening.LINKS, ["$\\href{12}{see}$", "\\href{https://example.test}{x}", "$\\url{12}$",
                                        "\\url{x}", "\\HREF{x}{y}", "\\Url{x}", "a\\\\href{x}{y}", "$$\n\\url{x}\n$$",
                                        "$\\href {12}{see}$", "$\\mmlToken{mi}[href=\"12\"]{see}$", "\\MMLTOKEN", "\\urlstyle", "C:\\urls"])
        self.assertNone(["href", "url", "a \\ b", "\\hre f", "\\ur l", "$x^2$", "$\\frac{1}{2}$"])
        self.assertNone(["## Summary", "#abc", "# 1", "C#", "issue 12", "pull 3", "pull request 12", "gh -12", "GH-x",
                         "https://github.com/o/r/blob/main/issues.md", "https://github.com/o/r/tree/main/pull",
                         "https://github.com/o/r", "[x]", "a] (b", "x] : y"])

        self.assertEach(opening.MENTIONS, ["@x", "@X", "@0", "@don-petry", "@org/team", "cc @a", "(@a)", "a@b.example",
                                           "@\\user"])
        self.assertNone(["@", "a @ b", "@-x", "@_x", "@.", "the sign @"])

        for word in ("close", "closes", "closed", "fix", "fixes", "fixed", "resolve", "resolves", "resolved"):
            self.assertEach(opening.CLOSES, [word, word.upper(), word.capitalize(), "This " + word + " it.",
                                             word + ": the guard"])
        self.assertEach(opening.CLOSES, ["pre-fix", "fix_up", "fix2", "(resolved)", "ﬁxes", "cloſes", "clo\\sed",
                                         "fix\\ture"])
        self.assertNone(["fixture", "prefix", "suffix", "fixing", "enclosed", "closely", "closing", "reclose", "resolver",
                         "unresolved", "fixtures", "PREFIX", "FIXTURE", "Prefix", "Fixture"])


# A scan beside a secret, as `.github/workflows/sonarcloud.yml` writes it, but for its comments.
SCAN = """name: SonarCloud Analysis
on:
  push:
    branches:
      - main
  pull_request:
  merge_group:
permissions: {}
jobs:
  sonarcloud:
    name: SonarCloud
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    permissions:
      contents: read
    env:
      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
    steps:
      - name: Checkout repository
        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: Set up JDK 21
        uses: actions/setup-java@de7274f081f381c8f8158605e0321c36c376e2e6 # v6.0.1
        with:
          distribution: temurin
          java-version: '21'
      - name: SonarCloud Scan
        if: env.SONAR_TOKEN != ''
        uses: SonarSource/sonarqube-scan-action@d209202bc7d53ff1cc128f7f907dac145c9d6ae9 # v8.3.0
"""
SCAN_AT = ".github/workflows/sonarcloud.yml"
LISTED = [".github/", "sonar-project.properties"]
HOME = "combsmith/software-factory"
SCAN_STEP = "        uses: SonarSource/sonarqube-scan-action@d209202bc7d53ff1cc128f7f907dac145c9d6ae9 # v8.3.0\n"
CHECKOUT_WITH = "          persist-credentials: false\n"


def settings(text: str = SCAN, listed=None, path: str = SCAN_AT):
    return workflows.refusal(path, text, LISTED if listed is None else listed)


def changed(old: str, new: str) -> str:
    assert SCAN.count(old) == 1, old
    return SCAN.replace(old, new)


class Settings(unittest.TestCase):
    def test_a_jobs_settings_on_the_bases_list_pass_and_off_it_are_refused(self):
        self.assertEqual((workflows.UNREADABLE, workflows.UNLISTED), ("settings_unreadable", "settings_unlisted"))
        self.assertIsNone(settings())
        # The repo's own scan, read against the repo's own list, passes: its settings file is on it.
        root = pathlib.Path(__file__).resolve().parents[1]
        own = [e["path"] for e in json.loads((root / "config" / "hooks.json").read_text())["protected"]]
        self.assertIsNone(workflows.refusal(SCAN_AT, (root / SCAN_AT).read_text(), own))
        self.assertEqual(workflows.refusal(SCAN_AT, (root / SCAN_AT).read_text(),
                                           [p for p in own if p != "sonar-project.properties"]), workflows.UNLISTED)
        # Off the list, the scan's settings or its own workflow, it is refused; a folder on it holds what is under it.
        for listed in ([".github/"], ["sonar-project.properties"], [], [".github/workflows/", "sonar-project.properties"],
                       [SCAN_AT, "sonar-project.properties"]):
            expected = None if len(listed) == 2 else workflows.UNLISTED
            self.assertEqual(settings(listed=listed), expected, listed)
        # A pattern, a folder of another name, or a path that only begins as the file does, holds nothing here.
        for listed in ([".github/", "sonar-*.properties"], [".github/", "sonar-project.properties/"],
                       [".git", "sonar-project.properties"], [".github/", "sonar-project"],
                       [".github/workflows", "sonar-project.properties"]):
            self.assertEqual(settings(listed=listed), workflows.UNLISTED, listed)
        # A job that takes settings from no file passes on its workflow alone.
        bare = SCAN.split("      - name: Set up JDK 21\n")[0]
        self.assertIsNone(settings(bare, listed=[".github/"]))
        self.assertEqual(settings(bare, listed=["sonar-project.properties"]), workflows.UNLISTED)
        # Every job is read: a second job's scan is held to the list as the first's is.
        twice = SCAN + "  again:\n    runs-on: ubuntu-24.04\n    steps:\n      - name: Scan\n" + SCAN_STEP
        self.assertIsNone(settings(twice))
        # The scan's file is held whichever job, and whichever step, reads it: before or after one that reads none.
        checkout = "        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"
        first = SCAN + "  again:\n    runs-on: ubuntu-24.04\n    steps:\n      - name: Out\n" + checkout
        after = changed(SCAN_STEP, SCAN_STEP + "      - name: Out\n" + checkout)
        for text in (first, after):
            self.assertIsNone(settings(text))
            self.assertEqual(settings(text, listed=[".github/"]), workflows.UNLISTED)
        self.assertEqual(settings(twice.replace(SCAN_STEP, "        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n", 1),
                                  listed=[".github/"]), workflows.UNLISTED)

    def test_what_the_table_does_not_name_is_refused(self):
        refused = {
            "a command": changed(SCAN_STEP, SCAN_STEP + "        run: make test\n"),
            "another action": changed(SCAN_STEP, "        uses: actions/cache@3d3c42e5aac5ba805825da76410c181273ba90b1\n"),
            "the scan at another pin": changed("d209202bc7d53ff1cc128f7f907dac145c9d6ae9", "v8"),
            "a local action": changed(SCAN_STEP, "        uses: ./.github/actions/scan\n"),
            "an action named in another case": changed("SonarSource/", "sonarsource/"),
            "a workflow called": changed("    runs-on: ubuntu-24.04\n", "    uses: o/r/.github/workflows/x.yml@main\n"),
            "a container": changed("    runs-on: ubuntu-24.04\n", "    runs-on: ubuntu-24.04\n    container: node\n"),
            "a matrix": changed("    runs-on: ubuntu-24.04\n", "    runs-on: ubuntu-24.04\n    strategy:\n      matrix:\n        x: a\n"),
            "defaults": changed("permissions: {}\n", "permissions: {}\ndefaults:\n  run:\n    shell: bash\n"),
            "a working folder": changed(SCAN_STEP, SCAN_STEP + "        working-directory: sub\n"),
            "a checkout's own input": changed(CHECKOUT_WITH, CHECKOUT_WITH + "          repository: o/r\n"),
            "a java version from a file": changed("          java-version: '21'\n", "          java-version-file: .java-version\n"),
            "an input with kids": changed("          fetch-depth: 0\n", "          fetch-depth:\n            x: 0\n"),
            "a step's env": changed(SCAN_STEP, SCAN_STEP + "        env:\n          HOME: x\n"),
            "an env with kids": changed("      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}\n", "      SONAR_TOKEN:\n        x: y\n"),
            "an env of a value": changed("    env:\n      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}\n", "    env: x\n"),
            "a tab": changed("    name: SonarCloud\n", "    name:\tSonarCloud\n"),
            "an anchor": changed("    name: SonarCloud\n", "    name: &n SonarCloud\n"),
            "an alias": changed("    name: SonarCloud\n", "    name: *n\n"),
            "a merge key": changed("    name: SonarCloud\n", "    <<: *n\n"),
            "a tag": changed("    name: SonarCloud\n", "    name: !!str SonarCloud\n"),
            "a block scalar with an indentation mark": changed("        if: env.SONAR_TOKEN != ''\n", "        if: >2\n          true\n"),
            "a block scalar with a comment": changed("        if: env.SONAR_TOKEN != ''\n", "        if: > # x\n          true\n"),
            "a block scalar as an item": changed("          java-version: '21'\n", "          java-version:\n            - |\n              21\n"),
            "a block scalar right after its colon": changed("        if: env.SONAR_TOKEN != ''\n", "        if:|\n          true\n"),
            "a flow list": changed("permissions: {}\n", "permissions: {}\nenv: [a]\n"),
            "a flow mapping": changed("      fetch-depth: 0\n", "      fetch-depth: {a: 0}\n"),
            "a quote left open": changed("          java-version: '21'\n", "          java-version: '21\n"),
            "a quoted key": changed("    name: SonarCloud\n", "    \"name\": SonarCloud\n"),
            "a key given twice": changed(SCAN_STEP, SCAN_STEP + SCAN_STEP),
            "a job given twice": SCAN + "  sonarcloud:\n    runs-on: ubuntu-24.04\n    steps:\n      - name: x\n" + SCAN_STEP,
            "a dash alone on its line": changed("      - name: SonarCloud Scan\n", "      -\n        name: SonarCloud Scan\n"),
            "a quote inside its quotes": changed("          java-version: '21'\n", "          java-version: '2'1'\n"),
            "a lone quote": changed("          java-version: '21'\n", "          java-version: '\n"),
            "an item among the jobs": SCAN + "  - runs-on: ubuntu-24.04\n    steps:\n      - name: x\n" + SCAN_STEP,
            "a checkout of another commit": changed(CHECKOUT_WITH, CHECKOUT_WITH + "          ref: refs/pull/1/head\n"),
            "a key and its colon run together": changed("    name: SonarCloud\n", "    name:SonarCloud\n"),
            "an empty key": changed("    name: SonarCloud\n", "    name: SonarCloud\n    : x\n"),
            "an empty job key": SCAN + "  :\n    runs-on: ubuntu-24.04\n    steps:\n      - name: x\n" + SCAN_STEP,
            "a line of no key": changed("    name: SonarCloud\n", "    name: SonarCloud\n    stray\n"),
            "a kid off its column": changed("      contents: read\n", "      contents: read\n     x: y\n"),
            "a job named in quotes": SCAN + "  \"other\":\n    runs-on: ubuntu-24.04\n    steps:\n      - name: x\n" + SCAN_STEP,
            "a value with kids": changed("    name: SonarCloud\n", "    name: SonarCloud\n      x: y\n"),
            "an item among a job's keys": changed("    timeout-minutes: 15\n", "    - timeout-minutes: 15\n"),
            "a key among the steps": changed("      - name: Checkout repository\n", "      x: y\n      - name: Checkout repository\n"),
            "a step that uses nothing": changed("      - name: SonarCloud Scan\n", "      - name: Nothing\n      - name: SonarCloud Scan\n"),
            "a job with no steps": SCAN + "  other:\n    runs-on: ubuntu-24.04\n",
            "a job whose steps are none": SCAN + "  other:\n    runs-on: ubuntu-24.04\n    steps:\n",
            "steps of a mapping": SCAN + "  other:\n    runs-on: ubuntu-24.04\n    steps:\n      a:\n" + SCAN_STEP,
            "a key given twice where it is not read": changed("      contents: read\n", "      contents: read\n      contents: write\n"),
            "an input from an expression": changed("          java-version: '21'\n",
                                                   "          java-version: ${{ hashFiles('ci/jdk17') != '' && '17' || '21' }}\n"),
            "a double-quoted escape": changed("    name: SonarCloud\n", "    name: \"label\\tx\"\n"),
            "a double-quoted escaped quote": changed("    name: SonarCloud\n", "    name: \"label\\\"\"\n"),
            "a double-quoted escape left open": changed("    name: SonarCloud\n", "    name: \"label\\\"\n"),
            "a double quote left open": changed("    name: SonarCloud\n", "    name: \"label\n"),
            "a job of a value": SCAN + "  other: x\n",
            "steps of a value": SCAN.split("    steps:\n")[0] + "    steps: x\n",
            "a key of no table": changed("permissions: {}\n", "permissions: {}\nother: x\n"),
            "no jobs": SCAN.split("jobs:\n")[0],
            "jobs of none": SCAN.split("jobs:\n")[0] + "jobs:\n",
            "an item at the top": "- x\n" + SCAN,
        }
        for why, text in refused.items():
            self.assertEqual(settings(text, listed=LISTED + ["x/"]), workflows.UNREADABLE, why)
        # A command is read, but `refusal` is told no default branch, so every command is refused as one a branch may start.
        self.assertEqual(settings(changed("      - name: Set up JDK 21\n", "      - run: make\n      - name: Set up JDK 21\n")),
                         workflows.STARTED)
        # What is no exact kind, or no workflow, reads nothing.
        for path, text, listed in ((".github/x.yml", SCAN, LISTED), (".github/workflows/../../x.yml", SCAN, LISTED),
                                   (".github/workflows/a/x.yml", SCAN, LISTED), (".github/workflows/", SCAN, LISTED),
                                   (".github/workflows/..", SCAN, LISTED),
                                   ("docs/abcdefghijklmx.yml", SCAN, LISTED + ["docs/"]), (Odd(SCAN_AT), SCAN, LISTED), (SCAN_AT, Odd(SCAN), LISTED),
                                   (SCAN_AT, SCAN, tuple(LISTED)), (SCAN_AT, SCAN, [".github/", Odd("sonar-project.properties")]),
                                   (None, SCAN, LISTED), (SCAN_AT, None, LISTED), (SCAN_AT, SCAN, None)):
            self.assertEqual(workflows.refusal(path, text, listed), workflows.UNREADABLE, (path, listed))
        # What is read but not looked into, the events and the permissions, may be quoted and commented, but a flow form
        # there is refused as anywhere: the lines are read before their keys.
        self.assertEqual(settings(changed("  merge_group:\n", "  merge_group:\n    types: [checks_requested]\n")),
                         workflows.UNREADABLE)
        for text in (changed("      contents: read\n", "      contents: \"read\" # a comment\n"),
                     changed("    name: SonarCloud\n", "    # a comment\n\n    name: 'Sonar Cloud'\n")):
            self.assertIsNone(settings(text), text)

    def test_every_route_that_points_the_scan_at_another_settings_file_is_refused(self):
        routes = {
            "the scan's settings file named": SCAN_STEP + "        with:\n          args: -Dproject.settings=other.properties\n",
            "the scan's base named": SCAN_STEP + "        with:\n          args: -Dsonar.projectBaseDir=sub\n",
            "any argument to the scan": SCAN_STEP + "        with:\n          args: -Dsonar.verbose=true\n",
            "the scan's base given": SCAN_STEP + "        with:\n          projectBaseDir: sub\n",
            "the scan's base given as it is": SCAN_STEP + "        with:\n          projectBaseDir: .\n",
            "the scanner's options": SCAN_STEP + "        env:\n          SONAR_SCANNER_OPTS: -Dproject.settings=x\n",
            "the scanner's parameters": SCAN_STEP + "        env:\n          SONAR_SCANNER_JSON_PARAMS: x\n",
            "the scanner's old parameters": SCAN_STEP + "        env:\n          SONARQUBE_SCANNER_PARAMS: x\n",
        }
        for why, step in routes.items():
            self.assertEqual(settings(changed(SCAN_STEP, step)), workflows.UNREADABLE, why)
        # A line's end YAML reads where this reads none hides what follows it in a value: each is refused, anywhere.
        hidden = "        with:%s          args: -Dproject.settings=other.properties\n"
        for end in ("\r", "\x85", "\u2028", "\u2029", "\ufeff", "\x00", "\x1f", "\x7f", "\x9f", "\t"):
            self.assertEqual(settings(changed("      - name: SonarCloud Scan\n", "      - name: SonarCloud Scan" + end + hidden % end)),
                             workflows.UNREADABLE, repr(end))
            self.assertEqual(settings(end + SCAN), workflows.UNREADABLE, repr(end))
        self.assertIsNone(settings(changed("      - name: SonarCloud Scan\n", "      - name: SonarCloud Scan \u00a0~\n")))
        # The scanner's other variables are names outside the table.
        for name in ("SONARCLOUD_URL", "SONAR_HOST_URL", "SONAR_ROOT_CERT", "SONAR_USER_HOME", "INPUT_ARGS"):
            self.assertEqual(settings(changed(SCAN_STEP, SCAN_STEP + "        env:\n          %s: x\n" % name)),
                             workflows.UNREADABLE, name)
        # The same names given to the job, or to the workflow, are refused too, and so is a checkout put elsewhere.
        for name in ("SONAR_SCANNER_OPTS", "SONAR_SCANNER_JSON_PARAMS", "SONARQUBE_SCANNER_PARAMS"):
            self.assertEqual(settings(changed("      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}\n",
                                              "      SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}\n      %s: x\n" % name)),
                             workflows.UNREADABLE, name)
            self.assertEqual(settings(changed("permissions: {}\n", "permissions: {}\nenv:\n  %s: x\n" % name)),
                             workflows.UNREADABLE, name)
        self.assertEqual(settings(changed(CHECKOUT_WITH, CHECKOUT_WITH + "          path: sub\n")), workflows.UNREADABLE)
        # The two names the table allows, at each level, pass.
        self.assertIsNone(settings(changed("permissions: {}\n", "permissions: {}\nenv:\n  GITHUB_TOKEN: x\n")))
        self.assertIsNone(settings(changed(SCAN_STEP, SCAN_STEP + "        env:\n          SONAR_TOKEN: x\n")))


CONTRACT_AT = "acceptance/512.json"


def contract(**over) -> dict:
    """The example acceptance contract, as a person approved it, with `over` in place of its fields."""
    root = pathlib.Path(__file__).resolve().parents[1]
    said = json.loads((root / "examples" / "acceptance.json").read_text())
    said.update(over)
    return said


def criterion(kind: str, ref) -> dict:
    return {"id": "AC-9", "statement": "A criterion of its own kind.", "priority": "P1", "check": {"kind": kind, "ref": ref}}


class Judged(unittest.TestCase):
    def test_what_judges_the_implementing_role_is_added_to_the_list_its_push_may_not_touch(self):
        from harness import apply
        self.assertEqual((judging.UNREADABLE, judging.CONSUMER), ("contract_unreadable", "consumer_manifest_unread"))
        said = contract()
        patterns, why = judging.paths(said, CONTRACT_AT)
        self.assertIsNone(why)
        # The contract's own file, each protected path, and each test's file, once each and in that order.
        tests = [c["check"]["ref"].partition("::")[0] for c in said["criteria"] if c["check"]["kind"] == "test"]
        self.assertEqual(patterns[0], CONTRACT_AT)
        self.assertEqual(set(patterns), {CONTRACT_AT} | set(said["protected_paths"]) | set(tests))
        self.assertEqual(len(patterns), len(set(patterns)))
        # In the order the contract gives them, and a file two tests name once.
        two = [criterion("test", "spec/x_test.py::test_a"), criterion("test", "spec/x_test.py::test_b"), criterion("test", "a.py::t")]
        self.assertEqual(judging.paths(contract(criteria=two, protected_paths=["b.py", "a.py"]), "acceptance/9.json"),
                         (["acceptance/9.json", "b.py", "a.py", "spec/x_test.py"], None))
        # A test the contract names but does not protect is refused, and so is the contract where it was read; a
        # criterion of another kind names no file. The file is the ref up to its first `::`, or the ref whole.
        extra = said["criteria"] + [criterion("test", "spec/b_test.py::Case::test_b"), criterion("test", "spec/c_test.py::t"),
                                    criterion("static", "dependency-diff"), criterion("role", "pr-review")]
        patterns, _ = judging.paths(contract(criteria=extra, protected_paths=["docs/a.md", "fixtures/"]), "acceptance/9.json")
        self.assertEqual(patterns, ["acceptance/9.json", "docs/a.md", "fixtures/"] + tests + ["spec/b_test.py", "spec/c_test.py"])
        # Added to the base's list, push_refusal matches them as it matches the list: a test or the contract the work is
        # judged by is refused, in another case too, and a file beside it lands.
        listed = ["guards/", "config/hooks.json"]
        for path in ("spec/b_test.py", "SPEC/b_test.py", "acceptance/9.json", "docs/a.md", "guards/x.py"):
            self.assertEqual(apply.push_refusal([path], [None], listed + patterns), "push_protected", path)
        for path in ("spec/b_test.py", "acceptance/9.json", "docs/a.md"):
            self.assertIsNone(apply.push_refusal([path], [None], listed), path)
        for path in ("spec/a_test.py", "spec/b_test.py.orig", "dependency-diff", "pr-review"):
            self.assertIsNone(apply.push_refusal([path], [None], listed + patterns), path)
        self.assertEqual(apply.push_refusal(["fixtures/x.json"], [None], listed + patterns), "push_protected")

    def test_a_contract_of_no_shape_read_here_is_unreadable(self):
        unreadable = (None, judging.UNREADABLE)
        good = criterion("test", "t.py::test_a")
        for said, at in ((None, CONTRACT_AT), ([], CONTRACT_AT), (contract(), None), (contract(), ""), (contract(), Odd(CONTRACT_AT)),
                         (contract(schema="acceptance/2"), CONTRACT_AT), (contract(schema=Odd("acceptance/1")), CONTRACT_AT),
                         ({k: v for k, v in contract().items() if k != "schema"}, CONTRACT_AT),
                         (contract(protected_paths=[]), CONTRACT_AT), (contract(protected_paths=None), CONTRACT_AT),
                         (contract(protected_paths="a.py"), CONTRACT_AT), (contract(protected_paths=["a.py", ""]), CONTRACT_AT),
                         (contract(protected_paths=["a.py", Odd("b.py")]), CONTRACT_AT),
                         ({k: v for k, v in contract().items() if k != "protected_paths"}, CONTRACT_AT),
                         (contract(criteria=[]), CONTRACT_AT), (contract(criteria=None), CONTRACT_AT),
                         (contract(criteria=good), CONTRACT_AT), (contract(criteria=(good,)), CONTRACT_AT),
                         (contract(criteria=[good, criterion("static", None)]), CONTRACT_AT),
                         (contract(protected_paths=("a.py",)), CONTRACT_AT), (contract(criteria=[good, "AC-2"]), CONTRACT_AT),
                         (contract(criteria=[good, dict(good, check=None)]), CONTRACT_AT),
                         (contract(criteria=[good, dict(good, check={"kind": "test"})]), CONTRACT_AT),
                         (contract(criteria=[good, dict(good, check={"ref": "t.py"})]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("", "t.py")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion(Odd("test"), "t.py")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", Odd("t.py"))]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "::test_a")]), CONTRACT_AT),
                         # A test's ref in any form but path::test names no file this can refuse.
                         (contract(criteria=[good, criterion("test", "tests.test_guards.Judged.test_x")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "spec/foo_spec.rb:42")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "src/foo.test.ts > suite > it")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "tests/a.py ::t")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "npm test")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "t.py::")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "tests/::t")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("test", "../t.py::t")]), CONTRACT_AT),
                         # A kind the schema does not name.
                         (contract(criteria=[good, criterion("Test", "t.py::t")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion(" test", "t.py::t")]), CONTRACT_AT),
                         (contract(criteria=[good, criterion("tests", "t.py::t")]), CONTRACT_AT),
                         # A path, the contract's own or a protected one, that is no pattern of the list's syntax.
                         (contract(), "issue 512"), (contract(), "acceptance/"), (contract(), "a/../b.json"), (contract(), "./a.json"),
                         (contract(protected_paths=["a/../b.py"]), CONTRACT_AT), (contract(protected_paths=["a b.py"]), CONTRACT_AT),
                         (contract(protected_paths=["a\\b.py"]), CONTRACT_AT), (contract(protected_paths=["/a.py"]), CONTRACT_AT),
                         (contract(protected_paths=["a//b.py"]), CONTRACT_AT), (contract(protected_paths=["a/."]), CONTRACT_AT)):
            self.assertEqual(judging.paths(said, at), unreadable, (said, at))
        # Another kind's ref names no file to refuse, whatever its form, and is read; so is a name of three dots.
        for ref in ("::x", "npm test", "spec/foo_spec.rb:42"):
            self.assertIsNone(judging.paths(contract(criteria=[good, criterion("static", ref)]), CONTRACT_AT)[1], ref)
        self.assertEqual(judging.paths(contract(protected_paths=[".../a*.py"]), "a/...")[0][:2], ["a/...", ".../a*.py"])

    def test_a_push_to_any_repo_but_the_factorys_own_is_refused_until_a_consumers_manifest_is_read(self):
        own = "combsmith/software-factory"
        self.assertIsNone(judging.consumer(own, own))
        for repo, ours in (("combsmith/markets", own), ("Combsmith/Software-Factory", own), (own + "-canary", own),
                           ("", ""), (None, None), (own, None), (None, own), (Odd(own), own), (own, Odd(own)), ([own], own),
                           (" ", " "), ("combsmith", "combsmith"), ("a/b/c", "a/b/c"), ("/b", "/b"), ("a/", "a/"), ("a/..", "a/.."),
                           ("./b", "./b"), ("a b/c", "a b/c"), ("a/b\n", "a/b\n")):
            self.assertEqual(judging.consumer(repo, ours), judging.CONSUMER, (repo, ours))

    def test_tests_names_the_file_of_each_test_criterion_once_in_order(self):
        two = [criterion("test", "spec/x_test.py::test_a"), criterion("static", "dependency-diff"),
               criterion("test", "a.py::t"), criterion("test", "spec/x_test.py::test_b")]
        self.assertEqual(judging.tests(contract(criteria=two)), (["spec/x_test.py", "a.py"], None))
        self.assertEqual(judging.tests(contract(criteria=[criterion("human", "the Maintainer")])), ([], None))
        for said in (None, contract(schema="acceptance/2"), contract(protected_paths=[]), contract(criteria=[]),
                     contract(criteria=[criterion("test", "npm test")])):
            self.assertEqual(judging.tests(said), (None, judging.UNREADABLE), said)


AT = "acceptance/512.json"
SPEC = "tests/test_availability.py"


def pushed(**over) -> dict:
    """qa-lead's contract for issue 512, its one test where verify finds it, with `over` in place of its fields."""
    said = {"schema": judging.SCHEMA, "protected_paths": [AT, SPEC], "criteria": [criterion("test", SPEC + "::test_a")]}
    said.update(over)
    return said


def written(*paths, removed=(), read=()) -> dict:
    """Changes as `guards/patch.py`'s `applied` gives them, writing a file at each of `paths`."""
    return {"written": {path: (FILE, b"x\n") for path in paths}, "removed": list(removed), "read": list(read)}


class Names(list):
    """A list of names that says it holds every name: what no port gives."""

    def __contains__(self, name):
        return True


class Contracted(unittest.TestCase):
    def test_the_role_it_holds_is_qa_leads_by_its_manifest(self):  # issue 2439
        manifest = pathlib.Path(__file__).resolve().parent.parent / "roles" / "qa-lead.json"
        self.assertEqual(contracted.ROLE, json.loads(manifest.read_text())["name"])

    def test_qa_leads_push_writes_its_contract_and_the_tests_it_names_alone_each_new(self):
        self.assertEqual((contracted.BEYOND, contracted.UNREAD), ("push_beyond_contract", "push_contract_unread"))
        tree = {"docs/a.md": FILE, "tests/t.py": FILE}
        said = pushed()
        self.assertIsNone(contracted.refusal(512, said, written(AT, SPEC), tree))
        self.assertIsNone(contracted.refusal(512, said, written(SPEC, AT), {}))
        # A contract with no criterion of kind test is pushed alone.
        alone = pushed(criteria=[criterion("static", "dependency-diff")])
        self.assertIsNone(contracted.refusal(512, alone, written(AT), tree))
        self.assertEqual(contracted.refusal(512, alone, written(AT, SPEC), tree), contracted.BEYOND)
        # Two tests in one file write it once.
        two = [criterion("test", "tests/test_x.py::a"), criterion("test", "tests/test_x.py::b")]
        self.assertIsNone(contracted.refusal(512, pushed(criteria=two), written(AT, "tests/test_x.py"), tree))
        beyond = (
            # A path beyond the contract and its tests, a test left out, another issue's contract.
            written(AT, SPEC, "docs/b.md"), written(AT, SPEC, "kernel/decide.py"), written(AT),
            written("acceptance/513.json", SPEC), written("Acceptance/512.json", SPEC), written(AT, SPEC.upper()),
            # A file already there, changed or removed, or one read by a rename or a copy.
            written(AT, SPEC, "docs/a.md"), written(AT, SPEC, removed=["tests/t.py"]),
            written(AT, SPEC, read=["docs/a.md"]), written(AT, SPEC, removed=["docs/a.md"], read=["docs/a.md"]))
        for changes in beyond:
            self.assertEqual(contracted.refusal(512, said, changes, tree), contracted.BEYOND, changes)
        # The contract or a test the tree holds already is changed, never added.
        for there in (AT, SPEC):
            self.assertEqual(contracted.refusal(512, said, written(AT, SPEC), dict(tree, **{there: FILE})), contracted.BEYOND, there)
        # A push that leaves its contract out holds no contract to read, as `named` finds before the mint.
        self.assertEqual(contracted.refusal(512, said, written(SPEC), tree), contracted.UNREAD)

    def test_names_that_go_beyond_its_contract_are_refused_as_its_full_refusal_would(self):  # issue 2443
        self.assertIsNone(contracted.named(512, [AT, SPEC], []))
        self.assertIsNone(contracted.named(512, (AT,), ()))
        for written_, read, code in (([AT, SPEC, "docs/b.md"], [], contracted.BEYOND), ([AT, SPEC], ["docs/a.md"], contracted.BEYOND),
                                     ([AT, "tests/a/test_x.py"], [], contracted.BEYOND),
                                     (["acceptance/513.json", SPEC], [], contracted.BEYOND), ([SPEC], [], contracted.UNREAD)):
            self.assertEqual(contracted.named(512, written_, read), code, (written_, read))
            # The full refusal gives the same code, however the contract reads.
            changes = dict(written(*written_), read=read)
            self.assertEqual(contracted.refusal(512, pushed(), changes, {"docs/a.md": FILE}), code, (written_, read))
        self.assertEqual(contracted.named(512, [], []), contracted.UNREAD)
        for issue, written_, read in ((True, [AT], []), (0, [AT], []), ("512", [AT], []), (512, None, []),
                                      (512, [AT], None), (512, [AT, 1], []), (512, [AT], [None]), (512, AT, []),
                                      (512, Names([AT]), []), (512, [AT], Names())):
            self.assertEqual(contracted.named(issue, written_, read), push.NOT_PERMITTED, (issue, written_, read))

    def test_a_bundle_is_refused_before_the_mint_unless_each_section_makes_a_new_file(self):  # issue 2453
        made = EMPTY % (AT.encode(), AT.encode()) + NEW
        self.assertEqual(contracted.created(made), ({"written": {AT: (FILE, b""), "docs/n.md": (FILE, b"x\ny\n")},
                                                     "removed": [], "read": []}, None))
        # A removal, a change, a rename, a copy and a change of mode are beyond, beside a new file or alone.
        for section_ in (GONE, CHANGE, RENAMED, COPIED, MODE):
            self.assertEqual(contracted.created(made + section_), (None, contracted.BEYOND), section_)
            self.assertEqual(contracted.created(section_), (None, contracted.BEYOND), section_)
        # Else it is refused as `patch.applied` refuses it on a tree that holds none of its files.
        twins = EMPTY % (b"docs/x", b"docs/x") + EMPTY % (b"docs/X", b"docs/X")
        for data, code in ((b"x", patch.UNREADABLE), (None, patch.UNREADABLE), (twins, patch.PATH_TWIN)):
            self.assertEqual(contracted.created(data), (None, code), data)

    def test_a_test_is_one_test_file_under_tests_where_verify_finds_it(self):
        for at in ("tests/test_x.py", "tests/test_.py", "tests/test_X_9.py"):
            self.assertIsNone(contracted.refusal(512, pushed(criteria=[criterion("test", at + "::a")]), written(AT, at), {}), at)
        # Each is refused though the push writes exactly the contract and it: a file outside `tests/`, in a folder
        # below it, of another name or suffix, or no module's name, which discovery passes over without a word.
        for at in ("docs/test_x.py", "test_x.py", "kernel/test_x.py", "Tests/test_x.py", "tests/a/test_x.py",
                   "tests/test_a/test_x.py",
                   "tests/acceptance/test_availability.py", "tests/x_test.py", "tests/conftest.py", "tests/__init__.py",
                   "tests/test_x.pyc", "tests/test_x.txt", "tests/test_x.PY", "tests/test_*.py", "tests/*.py", AT,
                   "tests/test_x.tests.py", "tests/test_a-b.py", "tests/test_.x.py", "tests/test_x.py.py"):
            said = pushed(criteria=[criterion("test", at + "::a")])
            self.assertEqual(contracted.refusal(512, said, written(AT, at), {}), contracted.BEYOND, at)
        # The schema's example names a Consumer's test, below `tests/`: until the manifest says where, it is refused.
        example = contract()
        self.assertEqual(contracted.refusal(512, example, written(*judging.tests(example)[0], AT), {}), contracted.BEYOND)

    def test_a_contract_issue_or_push_in_no_shape_is_refused_under_its_owners_code(self):
        said, changes = pushed(), written(AT, SPEC)
        # The pushed contract is the Role's text: one read here as none is its attempt.
        for bad in (None, [], {}, pushed(schema="acceptance/2"), pushed(criteria=[criterion("test", "npm test")]),
                    pushed(protected_paths=None)):
            self.assertEqual(contracted.refusal(512, bad, changes, {}), contracted.UNREAD, bad)
        # The issue is the admitted Decision's, and changes or a tree in no shape the Factory's telling or the port's read.
        for issue in (True, 0, -512, "512", 512.0, None):
            self.assertEqual(contracted.refusal(issue, said, changes, {}), push.NOT_PERMITTED, issue)
        self.assertEqual(contracted.refusal(1, pushed(criteria=[criterion("human", "x")]), written("acceptance/1.json"), {}), None)
        for bad in (None, {}, written(), dict(written(AT), read="x"), {"written": {AT: ("120000", b"x")}, "removed": [], "read": []}):
            self.assertEqual(contracted.refusal(512, said, bad, {}), push.NOT_PERMITTED, bad)
        self.assertEqual(contracted.refusal(512, said, changes, None), patch.TREE_UNREAD)
        self.assertEqual(contracted.refusal(512, None, None, {}), push.NOT_PERMITTED)


# The admitted tree for the existing-test guard: a test, its helper, a fixture and a note under tests/, and a file beside.
KEPT = {"tests/test_a.py": FILE, "tests/support.py": FILE, "tests/fixtures/x.json": FILE, "tests/AGENTS.md": FILE,
        "docs/a.md": FILE}


class Kept(unittest.TestCase):
    def test_a_push_that_changes_removes_or_renames_a_file_the_tree_holds_under_tests_is_refused(self):  # FR-14
        self.assertEqual(kept.ALTERED, "push_test_altered")
        for path in ("tests/test_a.py", "tests/support.py", "tests/fixtures/x.json", "tests/AGENTS.md"):
            for changes in (written(path), written(removed=[path]), written("docs/b.md", removed=[path], read=[path]),
                            written("tests/test_new.py", path), {"written": {path: ("100755", b"x\n")}, "removed": [], "read": []}):
                self.assertEqual(kept.refusal(changes, KEPT), kept.ALTERED, changes)

    def test_a_new_file_python_may_import_in_place_of_a_test_the_tree_holds_is_refused(self):  # FR-14
        tree = dict(KEPT, **{"docs/tool.py": FILE, "tests/fixtures/happy": FILE})
        for path in ("tests/test_a/__init__.py", "tests/test_a.cpython-312-darwin.so", "tests/test_a.pyc",
                     "tests/support/__init__.py", "tests/support.abi3.so"):
            self.assertEqual(kept.refusal(written(path), tree), kept.ALTERED, path)
        # A name that only begins as a test's does, a folder beside a file not .py, and a module outside tests/ are not it.
        for path in ("tests/test_ab.py", "tests/test_a_b/__init__.py", "tests/fixtures/x/y.json", "tests/fixtures/x.yaml", "tests/fixtures/ha/b.json",
                     "docs/tool/__init__.py", "docs/tool.so"):
            self.assertIsNone(kept.refusal(written(path), tree), path)

    def test_a_new_test_a_copy_of_one_and_a_change_outside_tests_are_let_through(self):  # FR-14
        tree = dict(KEPT, **{"testsx/a.py": FILE, "tests.md": FILE, "Tests/b.py": FILE, "docs/tests/c.py": FILE})
        for changes in (written("tests/test_new.py"), written("tests/fixtures/y.json"), written("docs/a.md"),
                        written("docs/b.md", read=["tests/support.py"]), written(removed=["docs/a.md"]),
                        written("testsx/a.py"), written("tests.md"), written("Tests/b.py"), written("docs/tests/c.py")):
            self.assertIsNone(kept.refusal(changes, tree), changes)

    def test_changes_or_a_tree_in_no_shape_are_refused_under_the_codes_existing_gives(self):  # FR-14
        for bad in (None, {}, written(), dict(written("tests/test_a.py"), read="x"),
                    written(removed=["tests/none.py"])):
            self.assertEqual(kept.refusal(bad, KEPT), push.NOT_PERMITTED, bad)
        for tree in (None, {"tests/test_a.py": "040000"}, []):
            self.assertEqual(kept.refusal(written("tests/test_a.py"), tree), patch.TREE_UNREAD, tree)


TEST_AT = ".github/workflows/test.yml"
# A job that runs a command and holds no secret: its own permissions let its token write nothing, and it names none.
TEST = """name: Test
on:
  pull_request:
permissions: write-all
jobs:
  test:
    runs-on: ubuntu-24.04
    permissions:
      contents: read
    steps:
      - name: Test
        run: make test
"""


def at(test: str = TEST, listed=None, scan: str = SCAN) -> str:
    """refusal_at of the scan beside the test workflow, against `listed` or the scan's own list."""
    return workflows.refusal_at({SCAN_AT: scan, TEST_AT: test}, LISTED if listed is None else listed, "main", HOME)


def tested(old: str, new: str) -> str:
    assert TEST.count(old) == 1, old
    return TEST.replace(old, new)


class Secrets(unittest.TestCase):
    def test_only_a_job_that_holds_a_secret_is_held_at_a_commit(self):
        # A job that holds no secret is not read: it may run a command. Read as `refusal` reads, every job held, it may not.
        self.assertIsNone(at())
        self.assertEqual(workflows.refusal(TEST_AT, TEST, LISTED), workflows.STARTED)
        # Its own permissions are what count, else its workflow's.
        own = "    permissions:\n      contents: read\n"
        for workflow, job in (("permissions: write-all\n", own), ("permissions: {}\n", ""), ("permissions: read-all\n", ""),
                              ("permissions: 'read-all' # a comment\n", ""), ("permissions: write-all\n", "    permissions: {}\n"),
                              ("permissions: write-all\n", "    permissions: read-all\n"),
                              ("permissions: write-all\n", "    permissions:\n      contents: read\n      id-token: none\n")):
            self.assertIsNone(at(tested(own, job).replace("permissions: write-all\n", workflow)), (workflow, job))
        # Each way a job holds one, so is read and refused for its command: with no permissions at the job or its
        # workflow, the repo's default, taken as write until adapters/settings.py reads it.
        holds = {
            "no permissions anywhere": tested(own, "").replace("permissions: write-all\n", ""),
            "its workflow's write, and none of its own": tested(own, ""),
            "a write of its own": tested("      contents: read\n", "      contents: write\n"),
            "a write of its own beside its workflow's read": tested("      contents: read\n", "      contents: write\n")
            .replace("permissions: write-all\n", "permissions: read-all\n"),
            "write-all of its own": tested(own, "    permissions: write-all\n"),
            "an id token": tested("      contents: read\n", "      contents: read\n      id-token: write\n"),
            "permissions of no value": tested(own, "    permissions:\n"),
            "a scope of no word read": tested("      contents: read\n", "      contents: reader\n"),
            "a scope with kids": tested("      contents: read\n", "      contents:\n        x: read\n"),
            "a scope of an item": tested("      contents: read\n", "      - read\n"),
            "permissions of the text {} quoted": tested(own, "    permissions: '{}'\n"),
            "permissions of the text {} double-quoted": tested(own, '    permissions: "{}"\n'),
            "a secret named in its env": tested("    steps:\n", "    env:\n      X: ${{ secrets.X }}\n    steps:\n"),
            "a secret named in a step": tested("        run: make test\n", "        run: make test ${{ secrets.X }}\n"),
            "a secret named in capitals": tested("        run: make test\n", "        run: echo ${{ SECRETS.X }}\n"),
            "the secrets whole": tested("        run: make test\n", "        run: echo ${{ toJSON(secrets) }}\n"),
            "a secret named in a condition": tested("      - name: Test\n", "      - name: Test\n        if: secrets.X != ''\n"),
            "a secret named by a key": tested("    steps:\n", "    secrets: inherit\n    steps:\n"),
            "a secret named in its workflow's env": tested("permissions: write-all\n", "permissions: write-all\nenv:\n  X: ${{ secrets.X }}\n"),
            "a secret its workflow is called with": tested("  pull_request:\n", "  workflow_call:\n    secrets:\n      X:\n"),
            "another workflow called": tested("    runs-on: ubuntu-24.04\n", "    uses: o/r/.github/workflows/x.yml@main\n"),
            # A call with no steps of its own passes the runner rule, so here it is its call that holds it (issue 1380).
            "another workflow called alone": tested("    runs-on: ubuntu-24.04\n", "    uses: o/r/.github/workflows/x.yml@main\n")
            .replace("    steps:\n      - name: Test\n        run: make test\n", ""),
            # Actions may read a key in any case: one with a capital is never passed over.
            "its own permissions with a capital": tested("    permissions:\n      contents: read\n", "    Permissions:\n      contents: write\n")
            .replace("permissions: write-all\n", "permissions: read-all\n"),
            "another workflow called with a capital": tested("    runs-on: ubuntu-24.04\n", "    Uses: o/r/.github/workflows/x.yml@main\n"),
            "a key with a capital at the top": tested("permissions: write-all\n", "permissions: write-all\nEnv:\n  X: y\n"),
        }
        # Each is refused under its exact code: a command where a branch but the default may start it, or what the table
        # does not read, a quoted `{}`, a name outside `ENV`, a key outside the table or a call among it.
        unread = {"permissions of the text {} quoted", "permissions of the text {} double-quoted", "a secret named in its env",
                  "a secret named by a key", "a secret named in its workflow's env", "another workflow called",
                  "another workflow called alone",
                  "its own permissions with a capital", "another workflow called with a capital", "a key with a capital at the top"}
        self.assertLess(unread, set(holds))
        for why, text in holds.items():
            self.assertEqual(at(text), workflows.UNREADABLE if why in unread else workflows.STARTED, why)
        # Read as it holds one, a job is held as `refusal` holds it: the scan beside the test, off the list, is refused.
        self.assertEqual(at(listed=[".github/"]), workflows.UNLISTED)
        self.assertEqual(at(listed=[]), workflows.UNLISTED)
        # A job that holds a secret, by the repo's default, and keeps to the table passes on the list, and off it is refused.
        kept = tested("        run: make test\n", "        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n") \
            .replace("permissions: write-all\n", "").replace(own, "")
        self.assertIsNone(at(kept, listed=LISTED))
        self.assertEqual(workflows.refusal_at({TEST_AT: kept}, ["sonar-project.properties"], "main", HOME), workflows.UNLISTED)
        # A workflow none of whose jobs holds a secret need not be on the list, nor hold to the table's keys.
        self.assertIsNone(workflows.refusal_at({TEST_AT: tested("permissions: write-all\n", "defaults:\n  run:\n    shell: bash\n")}, [], "main", HOME))
        # A secret another job names is that job's: a job of the scan's workflow that names none and may write nothing
        # is not read, though it runs a command.
        beside = SCAN + "  test:\n    runs-on: ubuntu-24.04\n    permissions:\n      contents: read\n    steps:\n      - run: make\n"
        self.assertIsNone(workflows.refusal_at({SCAN_AT: beside}, LISTED, "main", HOME))
        self.assertEqual(workflows.refusal(SCAN_AT, beside, LISTED), workflows.STARTED)
        # However deep a job that holds none is written, it is read, and not read into.
        deep = "    strategy:\n" + "".join(" " * (6 + n) + "x%d:\n" % n for n in range(600)) + " " * 606 + "y: z\n"
        self.assertIsNone(at(tested("    steps:\n", deep + "    steps:\n")))
        # Every job of a workflow is asked: one that holds beside one that holds none is read.
        both = TEST + "  other:\n    runs-on: ubuntu-24.04\n    permissions: write-all\n    steps:\n      - run: make\n"
        self.assertEqual(at(both), workflows.STARTED)

    def test_at_a_commit_every_workflow_is_read_whole_and_the_first_reason_given(self):
        # The test job, with no permissions at it or its workflow, holds a secret, so is read and refused for its command.
        begun = tested("    permissions:\n      contents: read\n", "").replace("permissions: write-all\n", "")
        files = {TEST_AT: begun, ".github/workflows/a.yml": SCAN, SCAN_AT: SCAN}
        # In their paths' order, whatever order they were given in: a.yml is held to the list first.
        self.assertEqual(workflows.refusal_at(files, [".github/workflows/sonarcloud.yml", ".github/workflows/test.yml",
                                                      "sonar-project.properties"], "main", HOME), workflows.UNLISTED)
        self.assertEqual(workflows.refusal_at(files, LISTED, "main", HOME), workflows.STARTED)
        # One refused among those that pass refuses the commit, wherever it stands.
        for path in (".github/workflows/a.yml", ".github/workflows/z.yml"):
            self.assertEqual(workflows.refusal_at({SCAN_AT: SCAN, TEST_AT: TEST, path: begun}, LISTED, "main", HOME), workflows.STARTED, path)
            # So does one this does not read, a tab in it, whichever reason the others would give after it.
            tab = begun.replace("        run: make test\n", "        run:\tmake test\n")
            self.assertEqual(workflows.refusal_at({SCAN_AT: SCAN, TEST_AT: begun, path: tab}, LISTED, "main", HOME),
                             workflows.UNREADABLE if path < TEST_AT else workflows.STARTED, path)
            self.assertEqual(workflows.refusal_at({SCAN_AT: SCAN, path: tab}, LISTED, "main", HOME), workflows.UNREADABLE, path)
        # A commit with no workflow refuses nothing.
        self.assertIsNone(workflows.refusal_at({}, [], "main", HOME))
        # What the narrow form does not read is read nowhere, in a job that holds no secret too: it may name one.
        for why, text in (("a block scalar with an indentation mark", tested("        run: make test\n", "        run: |2\n          echo ${{ secrets.X }}\n")),
                          ("a tab", tested("        run: make test\n", "        run:\tmake test\n")),
                          ("an escape that spells a secret", tested("        run: make test\n", '        run: "${{ \\x73ecrets.X }}"\n')),
                          ("an anchor", tested("    runs-on: ubuntu-24.04\n", "    runs-on: &r ubuntu-24.04\n")),
                          ("a key given twice", tested("      contents: read\n", "      contents: read\n      contents: write\n")),
                          ("permissions given twice", tested("    runs-on: ubuntu-24.04\n", "    runs-on: ubuntu-24.04\n    permissions: write-all\n")),
                          ("permissions given twice, the quiet first", tested("    steps:\n", "    permissions: write-all\n    steps:\n")),
                          ("jobs given twice", TEST + "jobs:\n  other:\n    runs-on: x\n    steps:\n      - run: make\n"),
                          ("an item among the jobs", TEST + "  - runs-on: x\n"),
                          ("a job of no body", tested("permissions: write-all\n", "permissions: read-all\n") + "  other:\n"),
                          ("a job of a value", TEST + "  other: x\n"),
                          ("an item at the top", "- x\n" + TEST),
                          ("no jobs", TEST.split("jobs:\n")[0]),
                          ("jobs of none", TEST.split("jobs:\n")[0] + "jobs:\n")):
            self.assertEqual(workflows.refusal_at({TEST_AT: text}, LISTED, "main", HOME), workflows.UNREADABLE, why)
        # What is no exact kind reads nothing, with no workflow too.
        for files, listed in ((None, LISTED), ([(TEST_AT, TEST)], LISTED), ({TEST_AT: None}, LISTED), ({TEST_AT: TEST.encode()}, LISTED),
                              ({Odd(TEST_AT): TEST}, LISTED), ({TEST_AT: TEST, None: TEST}, LISTED), ({".github/test.yml": TEST}, LISTED),
                              ({".github/workflows/a/test.yml": TEST}, LISTED), ({TEST_AT: TEST}, tuple(LISTED)),
                              ({}, None), ({}, tuple(LISTED)), ({}, [Odd(".github/")]), ({TEST_AT: TEST}, [None])):
            self.assertEqual(workflows.refusal_at(files, listed, "main", HOME), workflows.UNREADABLE, (files, listed))


RELEASE_AT = ".github/workflows/release.yml"
# A job that holds a secret and runs a command, in a workflow no branch but the default may start.
RELEASE = """name: Release
on:
  workflow_dispatch:
    inputs:
      version:
        required: true
  schedule:
    - cron: "41 6 * * 1-5"
  push:
    branches:
      - main
jobs:
  release:
    runs-on: ubuntu-24.04
    env:
      GITHUB_TOKEN: ${{ secrets.RELEASE_TOKEN }}
    steps:
      - name: Release
        run: |
          python3 -m release cut
"""
EVENTS = """on:
  workflow_dispatch:
    inputs:
      version:
        required: true
  schedule:
    - cron: "41 6 * * 1-5"
  push:
    branches:
      - main
"""


def released(text: str = RELEASE, listed=None, default="main"):
    return workflows.refusal_at({RELEASE_AT: text}, LISTED if listed is None else listed, default, HOME)


def started(on: str) -> str:
    """The release workflow, its events those of `on`, a whole `on:` key or none."""
    return RELEASE.replace(EVENTS, on)


class Commands(unittest.TestCase):
    def test_a_keys_block_scalar_is_read_as_its_value(self):
        # A block scalar is read whole as its key's value, literal or folded, its chomping mark or none.
        for mark in ("|", "|-", "|+", ">", ">-", ">+"):
            self.assertIsNone(released(RELEASE.replace("        run: |\n", "        run: %s\n" % mark)), mark)
        # What it holds is its key's value: a secret named in it, on any line, a comment's among them, is seen.
        quiet = "    permissions:\n      contents: read\n    steps:\n"
        for mark, line in (("|", "echo ${{ secrets.X }}"), (">-", "# ${{ secrets.X }}"), ("|+", "  more: ${{ secrets.X }}"),
                           (">", "${{ secrets.X }}"), ("|-", "${{ secrets.X }}"), (">+", "${{ secrets.X }}")):
            text = TEST.replace("permissions: write-all\n", "").replace("        run: make test\n",
                                                                          "        run: %s\n          make\n\n          %s\n" % (mark, line))
            self.assertEqual(workflows.refusal_at({TEST_AT: text}, LISTED, "main", HOME), workflows.STARTED, line)
            self.assertIsNone(workflows.refusal_at({TEST_AT: text.replace(line, "make test")}, LISTED, "main", HOME), line)
            self.assertIn(quiet, text)
        # It ends at the first line that stands no further right than its key; that line is read as a key.
        after = TEST.replace("        run: make test\n", "        run: |\n          make\n        env:\n          GITHUB_TOKEN: ${{ secrets.X }}\n")
        self.assertEqual(workflows.refusal_at({TEST_AT: after}, LISTED, "main", HOME), workflows.STARTED)
        under = TEST.replace("        run: make test\n", "        run: |\n          make\n      - name: Again\n        run: make\n")
        self.assertIsNone(workflows.refusal_at({TEST_AT: under}, LISTED, "main", HOME))
        self.assertEqual(workflows.refusal(TEST_AT, under, LISTED), workflows.STARTED)
        # A line its key's column holds is not its value: a key given twice there is refused, as anywhere.
        twice = TEST.replace("        run: make test\n", "        run: |\n          make\n        run: make\n")
        self.assertEqual(workflows.refusal_at({TEST_AT: twice}, LISTED, "main", HOME), workflows.UNREADABLE)
        # A line left of the block's first, yet right of its key, is neither its value nor a key: refused.
        self.assertEqual(released(RELEASE.replace("          python3 -m release cut\n", "            true\n          true\n")),
                         workflows.UNREADABLE)
        self.assertIsNone(released(RELEASE.replace("          python3 -m release cut\n", "          true\n\n            true\n")))
        # A block scalar of no lines is an empty value; one given as a list item, or with an indentation mark, is refused.
        self.assertIsNone(released(RELEASE.replace("        run: |\n          python3 -m release cut\n",
                                                   "        if: |\n        run: make\n")))
        for text in (RELEASE.replace("        run: |\n", "        run: |1\n"), RELEASE.replace("        run: |\n", "        run: >2-\n"),
                     RELEASE.replace("      - main\n", "      - |\n        main\n"), RELEASE.replace("        run: |\n", "        run:|\n"),
                     # A header this does not read, with no line after it, is not read as the empty block either.
                     RELEASE.replace("        run: |\n          python3 -m release cut\n", "        if: >2\n        run: make\n"),
                     RELEASE.replace("        run: |\n          python3 -m release cut\n", "        if: > # x\n        run: make\n"),
                     RELEASE.replace("      - main\n", "      - |\n")):
            self.assertEqual(released(text), workflows.UNREADABLE, text)

    def test_a_command_beside_a_secret_passes_only_where_the_default_branch_alone_may_start_it(self):
        self.assertEqual(workflows.STARTED, "settings_started")
        self.assertIsNone(released())
        # Its workflow must be on the base's list, as every job's is.
        self.assertEqual(released(listed=["sonar-project.properties"]), workflows.UNLISTED)
        # Each event the ruling names passes alone: a dispatch, the schedule, and a push to the default branch alone.
        for on in ("on: workflow_dispatch\n", "on:\n  workflow_dispatch:\n", "on:\n  schedule:\n    - cron: x\n",
                   "on:\n  push:\n    branches:\n      - main\n", "on:\n  push:\n    branches:\n      - 'main' # the default\n",
                   "on:\n  push:\n    branches:\n      - main\n      - main\n"):
            self.assertIsNone(released(started(on)), on)
        # Every other event, or a push a branch but the default may start, refuses the command.
        for on in ("on:\n  pull_request:\n", "on:\n  pull_request_target:\n", "on:\n  merge_group:\n",
                   "on:\n  workflow_run:\n    workflows:\n      - ci\n", "on:\n  workflow_call:\n", "on:\n  issue_comment:\n",
                   "on:\n  workflow_dispatch:\n  pull_request:\n", "on:\n  pull_request:\n  workflow_dispatch:\n",
                   "on:\n  push:\n    branches:\n      - dev\n      - main\n", "on:\n  push:\n", "on: push\n", "on: schedule\n", "on:\n",
                   "on:\n  - workflow_dispatch\n", "", "on:\n  push:\n    branches:\n      - main\n      - dev\n",
                   "on:\n  push:\n    branches:\n      - dev\n", "on:\n  push:\n    branches: main\n",
                   "on:\n  push:\n    branches:\n", "on:\n  push:\n    branches:\n      - main\n    tags:\n      - v1\n",
                   "on:\n  push:\n    tags:\n      - v1\n    branches:\n      - main\n",
                   "on:\n  push:\n    branches-ignore:\n      - dev\n", "on:\n  push:\n    branches:\n      - '*'\n",
                   "on:\n  push:\n    branches:\n      - main*\n", "on:\n  push:\n    branches:\n      - x: main\n",
                   "on:\n  push:\n    branches:\n      x: main\n",
                   "on:\n  push:\n    branches:\n      - main\n    paths:\n      - x\n", "on:\n  Push:\n    branches:\n      - main\n"):
            self.assertEqual(released(started(on)), workflows.STARTED, on)
        # The default branch is the one named, word for word: told another, none, or one with a pattern's mark, it refuses.
        for default in ("dev", "Main", "", None, b"main", 1, "ma*n", "main?", "[main]", "!main", "main+"):
            self.assertEqual(released(default=default), workflows.STARTED, default)
        self.assertIsNone(released(started("on:\n  push:\n    branches:\n      - ma-in_1.x/y\n"), default="ma-in_1.x/y"))
        # A pattern's mark in its name matters only to a push's filter: a dispatch or the schedule alone passes.
        for on in ("on: workflow_dispatch\n", "on:\n  schedule:\n    - cron: x\n"):
            self.assertIsNone(released(started(on), default="release+stable"), on)
        # A name with a pattern's mark, or none, is never matched, though the list names it word for word.
        for default in ("ma*n", "main?", "main+", "!main", "[main]", ""):
            self.assertEqual(released(started("on:\n  push:\n    branches:\n      - '%s'\n" % default), default=default),
                             workflows.STARTED, default)
        # `refusal` is told no default branch: a command there is always refused.
        self.assertEqual(workflows.refusal(RELEASE_AT, RELEASE, LISTED), workflows.STARTED)
        # A command beside an action, its inputs, or an `env:` name outside the table is refused in a workflow off the
        # list, though no work branch may start it; on the list, the workflow passes whole, its steps unread.
        off = ["sonar-project.properties"]
        step = "        run: |\n          python3 -m release cut\n"
        for why, new in (("beside an action", step + "        uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1\n"),
                         ("beside inputs", step + "        with:\n          x: y\n"),
                         ("an env name outside the table", step + "        env:\n          RELEASE: x\n"),
                         ("a command with kids", "        run:\n          x: y\n"),
                         ("a command of the empty mapping", "        run: {}\n"), ("a command of no text", "        run: ''\n"),
                         ("a command of no value", "        run:\n"), ("a command of a block of no lines", "        run: |\n"),
                         ("a working folder", step + "        working-directory: x\n"),
                         ("a shell", step + "        shell: bash\n")):
            self.assertEqual(released(RELEASE.replace(step, new), listed=off), workflows.UNREADABLE, why)
            self.assertIsNone(released(RELEASE.replace(step, new)), why)
        self.assertEqual(released(RELEASE.replace(step, step + "        env:\n          GITHUB_TOKEN: x\n"), listed=off),
                         workflows.UNLISTED)
        # Once a command is refused, nothing after it is read: the first step that fails gives the reason.
        later = RELEASE.replace(step, step + "      - uses: actions/cache@v4\n")
        self.assertEqual(released(later.replace("      - uses: actions/cache@v4\n", ""), listed=off), workflows.UNLISTED)
        self.assertEqual(released(later, listed=off), workflows.UNREADABLE)
        self.assertEqual(released(started("on:\n  pull_request:\n").replace(step, step + "      - uses: actions/cache@v4\n")),
                         workflows.STARTED)
        # A job that holds no secret may still run a command on any event; one that holds one beside it is refused.
        quiet = TEST.replace("permissions: write-all\n", "")
        self.assertIsNone(workflows.refusal_at({TEST_AT: quiet, RELEASE_AT: RELEASE}, LISTED, "main", HOME))
        self.assertEqual(workflows.refusal_at({TEST_AT: quiet, RELEASE_AT: started("on:\n  pull_request:\n")}, LISTED, "main", HOME),
                         workflows.STARTED)


CALLED_AT = ".github/workflows/called.yml"
# A job that holds a secret and runs a command, in a workflow only another may start, by `workflow_call`.
CALLED = """name: Called
on:
  workflow_call:
jobs:
  work:
    runs-on: ubuntu-24.04
    env:
      GITHUB_TOKEN: ${{ secrets.X }}
    steps:
      - name: Work
        run: python3 -m harness.run
"""
CALLER_AT = ".github/workflows/zcaller.yml"
HOME_CALL = HOME + "/.github/workflows/called.yml@factory/v0-next"
LOCAL_CALL = "./.github/workflows/called.yml"
POLLER_AT = ".github/workflows/poller.yml"
LIVE = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"


def caller(uses: str, on: str = "on:\n  workflow_dispatch:\n", name: str = "lane") -> str:
    """A workflow of one job that calls `uses` with every secret, started on `on`."""
    return "name: Caller\n%sjobs:\n  %s:\n    uses: %s\n    secrets: inherit\n" % (on, name, uses)


def calling(text: str, uses: str) -> str:
    """`text` with one more job, which calls `uses`."""
    return text + "  next:\n    uses: %s\n    secrets: inherit\n" % uses


def judged(files: dict, listed=None, home=HOME):
    return workflows.refusal_at(files, LISTED if listed is None else listed, "main", home)


class Gated(unittest.TestCase):
    def test_a_listed_workflow_no_work_branch_can_start_passes_whole(self):
        # What the table does not read passes in it: no patch can change it, and no work branch can start it.
        step = "        run: |\n          python3 -m release cut\n"
        loose = RELEASE.replace(step, step + "      - uses: actions/cache@v4\n        env:\n          RELEASE: x\n")
        self.assertIsNone(released(loose))
        self.assertEqual(released(loose, listed=["sonar-project.properties"]), workflows.UNREADABLE)
        self.assertEqual(released(loose.replace(EVENTS, "on:\n  pull_request:\n")), workflows.STARTED)
        # Its lines are still read whole in the narrow form: a tab in it is refused.
        self.assertEqual(released(loose.replace("python3 -m release cut", "\tpython3")), workflows.UNREADABLE)
        # Each job of it that holds a secret and runs steps runs on GitHub's own Linux runner, named word for word.
        runs = "    runs-on: ubuntu-24.04\n"
        hosted = ("ubuntu-latest", "ubuntu-24.04", "ubuntu-22.04", "ubuntu-24.04-arm", "ubuntu-22.04-arm")
        self.assertEqual(workflows.HOSTED, hosted)
        for label in hosted:
            self.assertIsNone(released(RELEASE.replace(runs, "    runs-on: %s\n" % label)), label)
        for given in ("    runs-on: self-hosted\n", "    runs-on:\n      - self-hosted\n", "    runs-on: ${{ matrix.os }}\n",
                      "    runs-on: windows-latest\n", "    runs-on: Ubuntu-24.04\n", "    runs-on: 'ubuntu-24.04 '\n", ""):
            self.assertEqual(released(RELEASE.replace(runs, given)), workflows.UNREADABLE, given)
        # Every job of it that holds a secret is held so, one beside another in the same workflow.
        other = "  other:\n    runs-on: self-hosted\n    steps:\n      - run: make\n"
        self.assertEqual(released(RELEASE.replace("jobs:\n", "jobs:\n" + other) + other.replace("other", "last")), workflows.UNREADABLE)
        # Where a work branch may start it too: the runner is read before its command.
        holding = tested("    permissions:\n      contents: read\n", "")
        self.assertEqual(at(holding), workflows.STARTED)
        self.assertEqual(at(holding.replace(runs, "    runs-on: self-hosted\n")), workflows.UNREADABLE)
        # A job that holds no secret runs on such a label too, beside a secret's job or alone, in any workflow of the
        # commit, beside a gated one or not, and is refused in each form the secret's job is; one that calls a workflow is read where
        # that workflow stands (issue 1380).
        self.assertIsNone(at(TEST))
        for given in ("    runs-on: self-hosted\n", "    runs-on: [ubuntu-24.04, self-hosted]\n", "    runs-on: [ubuntu-24.04]\n",
                      "    runs-on:\n      - ubuntu-24.04\n",
                      "    runs-on:\n      group: larger\n", "    runs-on: ${{ matrix.os }}\n", "    runs-on: macos-latest\n",
                      "    runs-on: Ubuntu-24.04\n", ""):
            self.assertEqual(at(TEST.replace(runs, given)), workflows.UNREADABLE, given)
            for beside in ({}, {SCAN_AT: SCAN}, {POLLER_AT: workflows.SHIM}):
                files = {TEST_AT: TEST, ".github/workflows/z.yml": TEST.replace(runs, given), **beside}
                self.assertEqual(workflows.refusal_at(files, LISTED, "main", HOME), workflows.UNREADABLE, (given, beside))
        self.assertEqual(at(TEST.replace("    runs-on:", "    Runs-on:")), workflows.UNREADABLE)
        # Every workflow's runners are held before any is read: a refusal of an earlier one does not hide it (Carbon).
        holding = tested("    permissions:\n      contents: read\n", "")
        for name in ("a.yml", "z.yml"):
            files = {".github/workflows/m.yml": holding, ".github/workflows/" + name: TEST.replace(runs, "    runs-on: self-hosted\n")}
            self.assertEqual(workflows.refusal_at(files, LISTED, "main", HOME), workflows.UNREADABLE, name)
        # A job on GitHub's runner beside one that is not, in the same workflow, refuses it (Astra).
        both = TEST + TEST[TEST.index("  test:\n"):].replace("  test:\n", "  second:\n").replace(runs, "    runs-on: self-hosted\n")
        self.assertEqual(at(both), workflows.UNREADABLE)
        self.assertIsNone(at(TEST + TEST[TEST.index("  test:\n"):].replace("  test:\n", "  second:\n")))
        # A call that names a runner or steps of its own is no call GitHub runs, and is refused, gated or not (Astra).
        self.assertIsNone(judged({CALLER_AT: caller(HOME_CALL)}))
        for extra in ("    runs-on: self-hosted\n", "    runs-on: ubuntu-24.04\n", "    steps:\n      - run: make\n"):
            self.assertEqual(judged({CALLER_AT: caller(HOME_CALL) + extra}), workflows.UNREADABLE, extra)
        self.assertIsNone(released(RELEASE))
        # A workflow read alone holds every job to the runner by the table, and one with no body is refused.
        self.assertEqual(workflows.refusal(TEST_AT, TEST.replace(runs, "    runs-on: self-hosted\n"), LISTED), workflows.UNREADABLE)
        self.assertEqual(workflows.refusal(TEST_AT, TEST + "  empty:\n", LISTED), workflows.UNREADABLE)
        # A gated workflow passes only where each of its secret jobs does: a call to another repo's workflow beside a
        # job on GitHub's runner refuses it, though the runner rule passes the call.
        other = "  other:\n    uses: other/repo/.github/workflows/x.yml@main\n"
        self.assertEqual(released(RELEASE + other), workflows.UNREADABLE)
        # A job of it that calls another workflow calls one of this folder by its path, or the home repo's at a Release's
        # or a Channel's tag, word for word; any other call is refused.
        for uses in (HOME_CALL, HOME_CALL.replace("v0-next", "v0-stable"), HOME_CALL.replace("v0-next", "v12.0.3"),
                     HOME_CALL.replace("v0-next", "v10-next"), HOME_CALL.replace(".yml@", ".yaml@")):
            self.assertIsNone(judged({CALLER_AT: caller(uses)}), uses)
        # A call by its path reaches a workflow the commit holds.
        self.assertIsNone(judged({CALLER_AT: caller(LOCAL_CALL), CALLED_AT: CALLED}))
        self.assertEqual(judged({CALLER_AT: caller("./.github/workflows/missing.yml"), CALLED_AT: CALLED}), workflows.STARTED)
        self.assertEqual(judged({CALLER_AT: caller("./.github/workflows/missing.yml")}), workflows.UNREADABLE)
        for uses in ("o/r/.github/workflows/called.yml@factory/v0-next", HOME_CALL.replace("factory/v0-next", "main"),
                     HOME_CALL.replace("factory/v0-next", "a" * 40), HOME_CALL.replace("v0-next", "v1.2"),
                     HOME_CALL.replace("v0-next", "v1.2.3.4"), HOME_CALL.replace("v0-next", "vx-next"),
                     HOME_CALL.replace("v0-next", "v0-beta"), HOME_CALL.replace("v0-next", "1.2.3"),
                     HOME_CALL.replace("v0-next", "v-next"), HOME_CALL.replace("v0-next", "v1..2"),
                     HOME_CALL.replace("v0-next", "v0-next-x"), HOME_CALL.replace("factory/v0-next", "v0-next"),
                     HOME_CALL.replace("v0-next", "x0-next"), HOME_CALL.replace("v0-next", "v01.2.3"),
                     HOME_CALL.replace("v0-next", "v1.02.3"), HOME_CALL.replace("v0-next", "v00-next"),
                     HOME_CALL.replace("called.yml", "called.txt"), HOME_CALL.replace("called.yml", "a/called.yml"),
                     HOME_CALL.replace("called.yml", "called yml"), HOME.upper() + HOME_CALL[len(HOME):],
                     "x" + HOME_CALL, "./.github/workflows/missing.yml", "./called.yml", "./.github/workflows/called.yml@main"):
            self.assertEqual(judged({CALLER_AT: caller(uses)}), workflows.UNREADABLE, uses)
        # The home repo is the one the caller names: another, or none, passes no call.
        for home in ("combsmith/other", "combsmith", "", None, "combsmith/software-factory/x", "a/b c"):
            self.assertEqual(judged({CALLER_AT: caller(HOME_CALL)}, home=home), workflows.UNREADABLE, home)
        self.assertEqual(judged({CALLER_AT: caller("a/b/c" + HOME_CALL[len(HOME):])}, home="a/b/c"), workflows.UNREADABLE)
        # A caller a work branch may start, or one off the list, is read as the table says: its call refuses it.
        self.assertEqual(judged({CALLER_AT: caller(HOME_CALL, "on:\n  pull_request:\n")}), workflows.UNREADABLE)
        self.assertEqual(judged({CALLER_AT: caller(HOME_CALL)}, listed=["sonar-project.properties"]), workflows.UNREADABLE)

    def test_a_secret_handed_to_a_called_workflow_is_held(self):
        # A secret given as an input reaches a called job that names none: every job of a workflow another may call
        # holds one, so it runs on a hosted label, and its command passes only where its callers pass it.
        handed = caller(LOCAL_CALL).replace("    secrets: inherit\n", "    with:\n      token: ${{ secrets.DEPLOY }}\n")
        quiet = CALLED.replace("    env:\n      GITHUB_TOKEN: ${{ secrets.X }}\n", "    permissions: read-all\n")
        for on in ("on:\n  workflow_call:\n", "on: workflow_call\n", "on:\n  - workflow_call\n", "on:\n  Workflow_Call:\n",
                   "on:\n  workflow_call:\n  workflow_dispatch:\n"):
            called = quiet.replace("on:\n  workflow_call:\n", on)
            passed = on in ("on:\n  workflow_call:\n", "on: workflow_call\n")
            self.assertEqual(judged({CALLED_AT: called, CALLER_AT: handed}), None if passed else workflows.STARTED, on)
            self.assertEqual(judged({CALLED_AT: called.replace("ubuntu-24.04", "self-hosted"), CALLER_AT: handed}),
                             workflows.UNREADABLE, on)
            # With no caller, its command is refused, however `workflow_call` is given.
            self.assertEqual(judged({CALLED_AT: called}), workflows.STARTED, on)
        self.assertIsNone(judged({CALLED_AT: quiet.replace("on:\n  workflow_call:\n", "on:\n  workflow_dispatch:\n")}))
        # A call by its path reaches a workflow on the list alone.
        first = ".github/workflows/a.yml"
        self.assertEqual(judged({first: handed, CALLED_AT: CALLED}, listed=[first]), workflows.UNREADABLE)
        self.assertIsNone(judged({first: handed, CALLED_AT: CALLED}, listed=[first, CALLED_AT]))

    def test_a_key_with_a_capital_refuses_a_gated_workflow(self):
        # Actions may read a key in any case, so what a gated workflow's keys say is never passed over unread.
        self.assertIsNone(released())
        for old, new in (("on:\n", "ON:\n"), ("jobs:\n", "jobs:\n  other:\n    Runs-On: self-hosted\n    steps:\n      - run: make\n"),
                         ("    runs-on: ubuntu-24.04\n", "    runs-on: ubuntu-24.04\n    Runs-On: self-hosted\n")):
            self.assertEqual(released(RELEASE.replace(old, new, 1)), workflows.UNREADABLE, new)
        self.assertEqual(released(RELEASE + "Jobs:\n  other:\n    runs-on: self-hosted\n    steps:\n      - run: make\n"),
                         workflows.UNREADABLE)
        self.assertEqual(judged({CALLER_AT: caller(HOME_CALL).replace("    uses:", "    Uses:")}), workflows.UNREADABLE)

    def test_a_called_workflow_passes_where_every_job_naming_it_is_gated_or_at_the_home_tag(self):
        # Every job that names it calls it at the home repo's tag: what runs is the Release's, never this commit's.
        self.assertIsNone(judged({CALLED_AT: CALLED, CALLER_AT: caller(HOME_CALL)}))
        self.assertIsNone(judged({CALLED_AT: CALLED, CALLER_AT: caller(HOME_CALL), ".github/workflows/zz.yml": caller(HOME_CALL)}))
        # A job that calls another file, though its name ends as this one's, does not name it.
        self.assertIsNone(judged({CALLED_AT: CALLED, CALLER_AT: caller(HOME_CALL), ".github/workflows/zz.yml":
                                  caller(HOME_CALL.replace("called.yml", "precalled.yml"))}))
        # Or by its path here, from a workflow itself gated; or both.
        self.assertIsNone(judged({CALLED_AT: CALLED, CALLER_AT: caller(LOCAL_CALL)}))
        self.assertIsNone(judged({CALLED_AT: CALLED, CALLER_AT: caller(LOCAL_CALL), ".github/workflows/zz.yml": caller(HOME_CALL)}))
        # No caller at all: refused, a command beside its secret.
        self.assertEqual(judged({CALLED_AT: CALLED}), workflows.STARTED)
        self.assertEqual(judged({CALLED_AT: CALLED, CALLER_AT: caller(HOME_CALL.replace("called", "other"))}), workflows.STARTED)
        # One job that names it in any other form refuses it, beside callers that would pass. That caller refuses on its
        # own read too, so this refusal is defence in depth: only the reason shows it.
        for other in (HOME_CALL.replace("factory/v0-next", "main"), HOME_CALL.replace("factory/v0-next", "a" * 40),
                      "o/r/.github/workflows/called.yml@factory/v0-next", HOME_CALL.replace("v0-next", "v0-beta"),
                      LOCAL_CALL + "@main"):
            files = {CALLED_AT: CALLED, ".github/workflows/zz.yml": caller(other), CALLER_AT: caller(HOME_CALL)}
            self.assertEqual(judged(files), workflows.STARTED, other)
        # So does one job of a caller beside another of it that would pass.
        both = caller(LOCAL_CALL, "on:\n  pull_request:\n").replace("    secrets: inherit\n", "") + "  last:\n    uses: %s\n" % HOME_CALL
        self.assertEqual(judged({CALLED_AT: CALLED, CALLER_AT: both}), workflows.STARTED)
        # A caller by its path that a work branch may start refuses it (defence in depth, as above).
        self.assertEqual(judged({CALLED_AT: CALLED, CALLER_AT: caller(LOCAL_CALL, "on:\n  pull_request:\n")}), workflows.STARTED)
        # Its one trigger is the call: beside another, or off the list, it is refused, called at the tag or not.
        beside = CALLED.replace("  workflow_call:\n", "  workflow_call:\n  workflow_dispatch:\n")
        self.assertEqual(judged({CALLED_AT: beside, CALLER_AT: caller(HOME_CALL)}), workflows.STARTED)
        self.assertIsNone(judged({CALLED_AT: CALLED.replace("on:\n  workflow_call:\n", "on: workflow_call\n"), CALLER_AT: caller(HOME_CALL)}))
        self.assertEqual(judged({CALLED_AT: CALLED, CALLER_AT: caller(HOME_CALL)}, listed=[CALLER_AT]), workflows.STARTED)
        # Callers that come back to it refuse it, and so does a chain past its depth.
        a, b = ".github/workflows/a.yml", ".github/workflows/b.yml"
        cycle = {a: calling(CALLED, "./" + b), b: calling(CALLED, "./" + a)}
        self.assertEqual(judged(cycle), workflows.STARTED)
        self.assertEqual(judged(dict(cycle, **{CALLER_AT: caller("./" + a)})), workflows.STARTED)
        chain = {CALLER_AT: caller("./.github/workflows/c1.yml"), ".github/workflows/c1.yml": calling(CALLED, "./.github/workflows/c2.yml"),
                 ".github/workflows/c2.yml": CALLED}
        self.assertIsNone(judged(chain))
        chain[".github/workflows/c2.yml"] = calling(CALLED, "./.github/workflows/c3.yml")
        chain[".github/workflows/c3.yml"] = CALLED
        self.assertEqual(len(workflows.DEPTH), len(("c3's caller c2", "c2's caller c1", "c1's caller zcaller")))
        self.assertIsNone(judged(chain))
        chain[".github/workflows/c3.yml"] = calling(CALLED, "./.github/workflows/c4.yml")
        chain[".github/workflows/c4.yml"] = CALLED
        self.assertEqual(judged(chain), workflows.STARTED)

    def test_the_pollers_shim_passes_word_for_word_on_the_list(self):
        from tools import check_workflows
        self.assertEqual(workflows.SHIM, check_workflows.POLLER_SHIM)
        self.assertIsNone(judged({POLLER_AT: workflows.SHIM}))
        self.assertIsNone(judged({POLLER_AT: (LIVE / "poller.yml").read_text()}))
        self.assertIsNone(judged({POLLER_AT: "# a comment\n" + workflows.SHIM.replace("inherit\n", "inherit # all\n")}))
        # Any change but a comment is a workflow a work branch may start, and its call is read nowhere.
        three = '    - cron: "13 * * * *"\n    - cron: "33 * * * *"\n    - cron: "53 * * * *"\n'
        six = '    - cron: "3 * * * *"\n    - cron: "13 * * * *"\n    - cron: "23 * * * *"\n    - cron: "33 * * * *"\n' \
              '    - cron: "43 * * * *"\n    - cron: "53 * * * *"\n'
        self.assertIn(six, workflows.SHIM)
        for old, new in ((six, three), ('"13 * * * *"', '"14 * * * *"'), ("    secrets: inherit\n", "    secrets: inherit\n    with:\n      x: y\n"),
                         ("  pass:\n", "  pass:\n    if: github.event.workflow_run.head_branch != ''\n"),
                         ("@factory/v0-next", "@main"), ("      - ci\n", "      - ci\n      - other\n"),
                         ("permissions: {}\n", "")):
            self.assertEqual(judged({POLLER_AT: workflows.SHIM.replace(old, new)}), workflows.UNREADABLE, new)
        # Off the list, or for another home repo, it is refused too.
        self.assertEqual(judged({POLLER_AT: workflows.SHIM}, listed=["sonar-project.properties"]), workflows.UNREADABLE)
        self.assertEqual(judged({POLLER_AT: workflows.SHIM}, home="combsmith/other"), workflows.UNREADABLE)
        # At another path it is another workflow, which GitHub runs beside the poller: refused.
        self.assertEqual(judged({".github/workflows/extra.yml": workflows.SHIM}), workflows.UNREADABLE)

    def test_this_repos_own_workflows_pass_against_its_own_list(self):
        listed = [e["path"] for e in json.loads((LIVE.parent.parent / "config" / "hooks.json").read_text())["protected"]]
        files = {".github/workflows/" + p.name: p.read_text() for p in sorted(LIVE.iterdir()) if p.suffix in (".yml", ".yaml")}
        self.assertIn(POLLER_AT, files)
        self.assertIsNone(workflows.refusal_at(files, listed, "main", HOME))
        # Each called one passes for its callers alone: without them, it is refused.
        for path in (".github/workflows/pass.yml", ".github/workflows/run-jobs.yml", ".github/workflows/approve-job.yml",
                     ".github/workflows/queue-job.yml"):
            alone = {p: t for p, t in files.items() if p == path or "@factory/" not in t}
            self.assertIsNotNone(workflows.refusal_at(alone, listed, "main", HOME), path)
            roots = {p: workflows._root(t) for p, t in alone.items()}
            self.assertFalse(workflows._gated(path, roots, listed, "main", HOME, ()), path)


ACTIONS = 15368


def _ran(runs, seen, suites, actions, base, home=REPO):
    """`grant.ran` of `runs` named `(event, path, branch)`, each from the head repository `home`, read of `REPO`."""
    return grant.ran(tuple(run + (home,) for run in runs), seen, suites, actions, base, REPO)


INERT = (("deletion", (), (), ()), ("non_fast_forward", (), (), ()), ("pull_request", (), (), ()),
         ("merge_queue", (), (), ()), ("creation", (), (), ()), ("update", (), (), ()))


def required(*checks) -> tuple:
    return ("required_status_checks", tuple(checks), (), ())


def recorded_rules() -> list:
    """The rules of this repo's ruleset of `main` and of P-57's canary ruleset, as `(type, parameters)` pairs."""
    root = LIVE.parent.parent
    main = json.loads((root / "config" / "rulesets.json").read_text())["rulesets"]["main"]["rules"]
    found = json.loads((root / "trials" / "P-57.json").read_text())["exchanges"]
    canary = [rule for e in found if "/rulesets/" in e["request"]["call"] for rule in e["response"]["body"]["rules"]]
    return list(main.items()) + [(rule["type"], rule.get("parameters", {})) for rule in canary]


PULL = dict(grant.RECORDED)["pull_request"]
QUEUE = dict(grant.RECORDED)["merge_queue"]
SCANNED = ("code_scanning", (), ("code_scanning_tools",), ("CodeQL",))


class Grant(unittest.TestCase):
    """A branch's rules and a commit's reports as `adapters/settings.py` reads them, judged for decision 0239's grant
    (issue 1901, parts 2 and 3)."""

    def test_rules_that_build_and_report_nothing_unseen_let_the_grant_stand(self):
        for rules in ((), INERT, INERT + (required(("verify", ACTIONS), ("lint", ACTIONS)),), (required(),),
                      (("code_scanning", (), (), ()),) + INERT, (SCANNED, ("pull_request", (), PULL, ()),
                      ("merge_queue", (), QUEUE, ())), (("pull_request", (), PULL[:1], ()), ("update", (), ("x",), ())),
                      (("code_scanning", (), ("code_scanning_tools",), ("CodeQL", "CodeQL")),),
                      (("required_status_checks", (("verify", ACTIONS),), ("required_status_checks", "x"), ()),)):
            self.assertIsNone(grant.refusal(rules, "not-configured", ACTIONS), rules)
        self.assertIsNone(grant.refusal((required(("verify", 7)),), "not-configured", 7))
        self.assertIsNone(grant.refusal((required(("verify", 1)),), "not-configured", 1))

    def test_each_rule_the_read_cannot_see_refuses_the_grant_by_its_code(self):
        for rules, scan, code in (((required(("p2-queue-check", None)),), "not-configured", "grant_check_unpinned"),
                                  ((required(("ci/outside", 7)),), "not-configured", "grant_check_outside"),
                                  ((required(("verify", ACTIONS), ("ci", ACTIONS + 1)),), "not-configured",
                                   "grant_check_outside"),
                                  ((("workflows", (), (), ()),), "not-configured", "grant_workflow_rule"),
                                  ((("required_deployments", (), (), ()),), "not-configured", "grant_rule_unknown"),
                                  ((("file_path_restriction", (), (), ()),), "not-configured", "grant_rule_unknown"),
                                  ((("Deletion", (), (), ()),), "not-configured", "grant_rule_unknown"),
                                  ((("deletion ", (), (), ()),), "not-configured", "grant_rule_unknown"),
                                  ((("pull_request", (), PULL + ("automatic_copilot_code_review_enabled",), ()),),
                                   "not-configured", "grant_parameter_unknown"),
                                  ((("pull_request", (), tuple(sorted(PULL + ("automatic_copilot_code_review_enabled",))),
                                     ()),), "not-configured", "grant_parameter_unknown"),
                                  ((("code_scanning", (), ("code_scanning_tools",), ("Semgrep", "CodeQL")),),
                                   "not-configured", "grant_scan_tool_outside"),
                                  ((("pull_request", (), ("Merge_method",), ()),), "not-configured",
                                   "grant_parameter_unknown"),
                                  ((("merge_queue", (), ("Merge_method",), ()),), "not-configured",
                                   "grant_parameter_unknown"),
                                  ((("merge_queue", (), QUEUE + ("x",), ()),), "not-configured", "grant_parameter_unknown"),
                                  ((("merge_queue", (), PULL[:1], ()),), "not-configured", "grant_parameter_unknown"),
                                  ((("code_scanning", (), ("code_scanning_tools", "x"), ("CodeQL",)),), "not-configured",
                                   "grant_parameter_unknown"),
                                  ((("code_scanning", (), ("code_scanning_tools",), ("Semgrep",)),), "not-configured",
                                   "grant_scan_tool_outside"),
                                  ((("code_scanning", (), ("code_scanning_tools",), ("CodeQL", "codeql")),),
                                   "not-configured", "grant_scan_tool_outside")):
            self.assertEqual(grant.refusal(INERT + rules, scan, ACTIONS), code, rules)

    def test_the_first_rule_that_refuses_gives_its_code(self):
        unpinned, outside = required(("a", None)), required(("b", 7))
        for rules, code in (((("workflows", (), (), ()), unpinned), "grant_workflow_rule"),
                            ((unpinned, ("workflows", (), (), ())), "grant_check_unpinned"),
                            ((outside, unpinned), "grant_check_outside"),
                            ((required(("a", None), ("b", 7)),), "grant_check_unpinned"),
                            ((required(("b", 7), ("a", None)),), "grant_check_outside"),
                            ((("code_scanning", (), (), ()), ("workflows", (), (), ())), "grant_workflow_rule"),
                            ((("x", (), (), ()), ("code_scanning", (), (), ())), "grant_rule_unknown"),
                            ((("merge_queue", (), ("x",), ()), ("code_scanning", (), (), ("x",))),
                             "grant_parameter_unknown"),
                            ((("code_scanning", (), (), ("x",)), ("merge_queue", (), ("x",), ())),
                             "grant_scan_tool_outside"),
                            ((("code_scanning", (), ("x",), ("x",)),), "grant_parameter_unknown"),
                            ((("merge_queue", (), ("x",), ()), ("workflows", (), (), ())), "grant_parameter_unknown")):
            self.assertEqual(grant.refusal(rules, "not-configured", ACTIONS), code, rules)

    def test_the_parameters_held_are_those_this_repos_ruleset_and_p57_record(self):
        union = {}
        for kind, parameters in recorded_rules():
            if parameters and kind not in ("required_status_checks", "update"):
                union[kind] = tuple(sorted(set(union.get(kind, ())) | set(parameters)))
        self.assertEqual(union, dict(grant.RECORDED))
        self.assertEqual(set(union), {"pull_request", "merge_queue", "code_scanning"})

    def test_default_setup_configured_refuses_the_grant_whatever_the_rules(self):
        for rules in ((), INERT, (required(),), (required(("verify", ACTIONS)),), (("code_scanning", (), (), ()),),
                      (("workflows", (), (), ()),), (required(("ci", 7)),), (("x", (), (), ()),)):
            self.assertEqual(grant.refusal(rules, "configured", ACTIONS), "grant_scan_configured", rules)

    def test_what_is_in_no_shape_the_port_gives_is_unreadable(self):
        for rules in (None, [], list(INERT), ((),), (("deletion",),), (("deletion", (), ()),), (("deletion", [], (), ()),),
                      (["deletion", (), (), ()],), (("", (), (), ()),), ((Text("deletion"), (), (), ()),),
                      ((None, (), (), ()),), (("deletion", (("verify", ACTIONS),), (), ()),),
                      (required(["verify", ACTIONS]),), (required(("verify",)),),
                      (("required_status_checks", [("verify", ACTIONS)], (), ()),),
                      (("deletion", (), (), (), ()),), (("pull_request", (), ["merge_method"], ()),),
                      (("pull_request", (), ("",), ()),), (("pull_request", (), (Text("merge_method"),), ()),),
                      (("pull_request", (), (None,), ()),), (("pull_request", (), Pair(("merge_method",)), ()),),
                      (("code_scanning", (), (), ["CodeQL"]),), (("code_scanning", (), (), ("",)),),
                      (("code_scanning", (), (), (Text("CodeQL"),)),), (("code_scanning", (), (), (None,)),),
                      (("deletion", (), (), ("CodeQL",)),), (("required_status_checks", (), (), ("CodeQL",)),),
                      (required(("verify", ACTIONS, 1)),), (required(("", ACTIONS)),), (required((Text("v"), ACTIONS)),),
                      (required(("verify", True)),), (required(("verify", "15368")),), (required(("verify", 1.0)),),
                      (Pair(("deletion", (), (), ())),), Pair(INERT), (required(Pair(("verify", ACTIONS))),),
                      (("required_status_checks", Pair((("verify", ACTIONS),)), (), ()),),
                      (("deletion", Pair(()), (), ()),),
                      # A malformed rule or check beside a well-formed one, after it and before it.
                      INERT + (("", (), (), ()),), (("deletion", (), (), ()), ("deletion",)),
                      (("", (), (), ()), ("deletion", (), (), ())),
                      (("pull_request", (), ("merge_method", ""), ()),), (("code_scanning", (), (), ("CodeQL", "")),),
                      (required(("verify", ACTIONS), ("", ACTIONS)),), (required(("verify", ACTIONS), ("verify", "1")),),
                      (required(("", ACTIONS), ("verify", ACTIONS)),)):
            # Whatever the scan says: a rule in no shape is unreadable before default setup is judged.
            for scan in ("not-configured", "configured"):
                self.assertEqual(grant.refusal(rules, scan, ACTIONS), "grant_unreadable", (rules, scan))
        for scan in (None, "", "Configured", "on", Text("configured"), ["configured"]):
            self.assertEqual(grant.refusal(INERT, scan, ACTIONS), "grant_unreadable", scan)
        for actions in (None, 0, -1, True, "15368", 15368.0):
            self.assertEqual(grant.refusal(INERT, "configured", actions), "grant_unreadable", actions)

    def test_a_commit_only_the_repos_own_apps_report_on_lets_the_grant_stand(self):
        own = (ACTIONS, 7)
        for suites, deployers in (((), ()), (((ACTIONS, 3),), ()), (((ACTIONS, 3), (7, 1)), (ACTIONS, 7)),
                                  (((7, 1), (ACTIONS, 0)), (7, 7))):
            self.assertIsNone(grant.reported(suites, 0, deployers, own), (suites, deployers))
        self.assertIsNone(grant.reported(((1, 1),), 0, (1,), (1,)))

    def test_a_suite_with_no_run_reports_nothing(self):
        self.assertIsNone(grant.reported(((12526, 0), (347564, 0), (ACTIONS, 2)), 0, (), (ACTIONS,)))
        self.assertEqual(grant.reported(((12526, 0), (347564, 1)), 0, (), (ACTIONS,)), "grant_suite_outside")

    def test_each_report_from_outside_the_workflows_refuses_the_grant_by_its_code(self):
        for suites, statuses, deployers, code in ((((12526, 1),), 0, (), "grant_suite_outside"),
                                                  (((12526, 2),), 0, (), "grant_suite_outside"),
                                                  (((ACTIONS, 1), (ACTIONS + 1, 1)), 0, (), "grant_suite_outside"),
                                                  ((), 1, (), "grant_status_reported"),
                                                  ((), 99, (), "grant_status_reported"),
                                                  ((), 0, (None,), "grant_deployment_outside"),
                                                  ((), 0, (ACTIONS, 7), "grant_deployment_outside")):
            self.assertEqual(grant.reported(suites, statuses, deployers, (ACTIONS,)), code, (suites, statuses, deployers))

    def test_a_releases_own_deployment_refuses_the_grant_until_main_moves(self):
        # The Release App's token leaves its deployment's App null (P-30): a named limit (the Solution Architect, 12-14).
        self.assertEqual(grant.reported(((ACTIONS, 1),), 0, (None,), (ACTIONS, 5502359)), "grant_deployment_outside")

    def test_the_first_report_that_refuses_gives_its_code(self):
        for suites, statuses, deployers, code in ((((7, 1),), 1, (None,), "grant_suite_outside"),
                                                  (((7, 0),), 1, (None,), "grant_status_reported"),
                                                  (((ACTIONS, 1),), 0, (None, ACTIONS), "grant_deployment_outside")):
            self.assertEqual(grant.reported(suites, statuses, deployers, (ACTIONS,)), code, (suites, statuses, deployers))

    def test_reports_in_no_shape_the_port_gives_are_unreadable(self):
        for suites in (None, [], [(ACTIONS, 1)], ((ACTIONS,),), ((ACTIONS, 1, 1),), ([ACTIONS, 1],), Pair(((ACTIONS, 1),)),
                       (Pair((ACTIONS, 1)),), ((0, 1),), ((-1, 1),), ((True, 1),), ((None, 1),), (("15368", 1),),
                       ((ACTIONS, -1),), ((ACTIONS, True),), ((ACTIONS, 1.0),), ((ACTIONS, None),),
                       ((ACTIONS, 1), (7, False))):
            self.assertEqual(grant.reported(suites, 0, (), (ACTIONS,)), "grant_unreadable", suites)
        for statuses in (None, -1, True, 1.0, "0", ()):
            self.assertEqual(grant.reported((), statuses, (), (ACTIONS,)), "grant_unreadable", statuses)
        for deployers in (None, [], [None], (0,), (-1,), (True,), ("15368",), (1.0,), Pair((ACTIONS,)), ((ACTIONS,),), (ACTIONS, 15368.0)):
            self.assertEqual(grant.reported((), 0, deployers, (ACTIONS,)), "grant_unreadable", deployers)
        for own in (None, (), [ACTIONS], ACTIONS, (0,), (True,), ("15368",), (ACTIONS, None), Pair((ACTIONS,))):
            self.assertEqual(grant.reported((), 0, (), own), "grant_unreadable", own)

    def test_a_branch_ruleset_neither_active_nor_disabled_refuses_the_grant(self):
        active, off, tags = ("branch", "active"), ("branch", "disabled"), ("tag", "active")
        for rulesets in ((), (active,), (off,), (active, off, tags), (("tag", "evaluate"),), (("tag", "disabled"),)):
            self.assertIsNone(grant.evaluated(rulesets), rulesets)
        for rulesets, code in ((((("branch", "evaluate"),)), "grant_ruleset_evaluated"),
                               ((active, tags, ("branch", "evaluate")), "grant_ruleset_evaluated"),
                               ((("branch", "Evaluate"),), "grant_ruleset_unknown"),
                               ((("branch", "active "),), "grant_ruleset_unknown"),
                               ((("branch", "new"),), "grant_ruleset_unknown"),
                               ((("push", "active"),), "grant_ruleset_unknown"),
                               ((("push", "disabled"),), "grant_ruleset_unknown"),
                               ((("Tag", "active"),), "grant_ruleset_unknown"),
                               ((("tag", "new"),), "grant_ruleset_unknown"),
                               ((("tag", "Evaluate"),), "grant_ruleset_unknown"),
                               ((tags, ("tag", "new"), ("branch", "evaluate")), "grant_ruleset_unknown"),
                               ((("tag", "evaluate"), ("tag", "new")), "grant_ruleset_unknown"),
                               ((("tag", "evaluate"), ("branch", "evaluate")), "grant_ruleset_evaluated"),
                               ((("branch", "evaluate"), ("tag", "new")), "grant_ruleset_evaluated"),
                               ((("".join(("br", "anch")), "evaluate"),), "grant_ruleset_evaluated"),
                               ((("repository", "evaluate"),), "grant_ruleset_unknown"),
                               ((("branch", "evaluate"), ("push", "active")), "grant_ruleset_evaluated"),
                               ((("push", "active"), ("branch", "evaluate")), "grant_ruleset_unknown")):
            self.assertEqual(grant.evaluated(rulesets), code, rulesets)

    def test_rulesets_in_no_shape_the_port_gives_are_unreadable(self):
        for rulesets in (None, [], [("branch", "active")], ("branch", "active"), (("branch",),), (("branch", "active", "x"),),
                         (["branch", "active"],), (Pair(("branch", "active")),), Pair((("branch", "active"),)),
                         (("", "active"),), (("branch", ""),), ((None, "active"),), (("branch", None),),
                         ((Text("branch"), "active"),), (("branch", Text("active")),), (("tag", Text("active")),),
                         (("tag", 7),), (("branch", "active"), ("branch", True)), (("branch", "evaluate"), None)):
            self.assertEqual(grant.evaluated(rulesets), "grant_unreadable", rulesets)

    def test_a_run_of_a_workflow_the_read_saw_lets_the_grant_stand(self):
        seen = (".github/workflows/verify.yml", ".github/workflows/lint.yaml")
        self.assertIsNone(_ran((("push", ".github/workflows/Pages.YML", "main"),), (".github/workflows/Pages.YML",), (),
                                    ACTIONS, "main"))
        for runs in ((), ((("push", seen[0], "main"),)), (("pull_request", seen[0], "refs/pull/7/merge"), ("merge_group", seen[1], None)),
                     (("schedule", seen[1], "work"), ("push", seen[1], "main"))):
            self.assertIsNone(_ran(runs, seen, (), ACTIONS, "main"), runs)
        self.assertIsNone(_ran((), (), (), ACTIONS, "main"))
        # Issue 2464: a workflow's run of no head repository is judged by its path.
        self.assertIsNone(_ran((("push", seen[0], "main"),), seen, (), ACTIONS, "main", None))
        # Issue 2522: and an ordinary run from another repo's head, since only a dynamic run's head is judged.
        self.assertIsNone(_ran((("pull_request", seen[0], "refs/pull/7/merge"),), seen, (), ACTIONS, "main",
                               "someone/software-factory"))

    def test_a_run_of_no_workflow_the_read_saw_refuses_the_grant(self):
        seen = (".github/workflows/verify.yml", ".github/workflows/lint.yaml")
        for runs in ((("dynamic", "dynamic/pages/pages-build-deployment", "main"),), (("dynamic", seen[0], "main"),),
                     (("push", "dynamic/dependabot/dependabot-updates", "main"),),
                     (("push", seen[0] + "@refs/heads/main", "main"),), (("push", ".github/workflows/verify", "main"),),
                     (("push", ".github/workflows/Verify.yml", "main"),), (("push", "other/" + seen[0], "main"),),
                     (("push", ".github/workflows/release.yml", "main"),), (("push", seen[0], "main"), ("dynamic", seen[1], None)),
                     (("dynamic", seen[1], "work"), ("push", seen[0], "main")),
                     (("push", seen[0], "main"), ("push", ".github/workflows/x.yml", "main")),
                     (("merge_group", ".github/workflows/release.yml", None),),
                     (("pull_request", ".github/workflows/verify.yaml", "refs/pull/7/merge"),),
                     (("push", seen[0], "main"), ("dynamic", seen[0], "main"), ("push", seen[0], "main"))):
            self.assertEqual(_ran(runs, seen, (), ACTIONS, "main"), "grant_run_outside", runs)
        self.assertEqual(_ran((("push", seen[0], "main"),), (), (), ACTIONS, "main"), "grant_run_outside")

    def test_code_scannings_dynamic_run_on_the_base_alone_lets_the_grant_stand(self):
        # Issue 2256 (P-117): code scanning's dynamic run builds the branch it names; on the base, it builds no work branch.
        scan, seen = "dynamic/github-code-scanning/codeql", (".github/workflows/verify.yml",)
        for runs, base in (((("dynamic", scan, "main"),), "main"), ((("dynamic", scan, "trunk"),), "trunk"),
                           ((("push", seen[0], "main"), ("dynamic", scan, "main"), ("merge_group", seen[0], None)), "main"),
                           ((("dynamic", scan, "main"), ("dynamic", scan, "main")), "main")):
            self.assertIsNone(_ran(runs, seen, (), ACTIONS, base), (runs, base))
        # A pull request's ref, another branch or none is refused; so is a run of any other dynamic path, even on the base.
        for branch in ("refs/pull/7/head", "refs/pull/7/merge", "work", None, "Main", "main ", "refs/heads/main",
                       "gh-readonly-queue/main/pr-7-" + "a" * 40):
            self.assertEqual(_ran((("dynamic", scan, branch),), seen, (), ACTIONS, "main"), "grant_run_outside", branch)
        self.assertEqual(_ran((("dynamic", scan, "main"),), seen, (), ACTIONS, "trunk"), "grant_run_outside")
        for path in ("dynamic/pages/pages-build-deployment", "dynamic/dependabot/dependabot-updates",
                     "dynamic/copilot-swe-agent/copilot", "dynamic/github-code-scanning/codeql@main",
                     "dynamic/github-code-scanning/CodeQL", "dynamic/github-code-scanning", seen[0]):
            self.assertEqual(_ran((("dynamic", path, "main"),), seen, (), ACTIONS, "main"), "grant_run_outside", path)
        for event in ("push", "pull_request", "merge_group", "Dynamic"):
            self.assertEqual(_ran(((event, scan, "main"),), seen, (), ACTIONS, "main"), "grant_run_outside", event)
        self.assertEqual(_ran((("dynamic", scan, "main"), ("dynamic", scan, "work")), seen, (), ACTIONS, "main"),
                         "grant_run_outside")
        self.assertEqual(_ran((("dynamic", scan, "main"), ("push", ".github/workflows/x.yml", "main")), seen, (), ACTIONS,
                                   "main"), "grant_run_outside")

    def test_code_scannings_run_on_the_base_from_another_head_or_none_refuses_the_grant(self):
        # Issue 2464: a fork's head, or none, is refused.
        scan, seen = "dynamic/github-code-scanning/codeql", (".github/workflows/verify.yml",)
        for home in ("someone/software-factory", "combsmith/software-factory-fork", "combsmith/Software-Factory",
                     "software-factory", None):
            self.assertEqual(_ran((("dynamic", scan, "main"),), seen, (), ACTIONS, "main", home), "grant_run_outside", home)
        self.assertEqual(grant.ran((("dynamic", scan, "main", REPO),), seen, (), ACTIONS, "main", "someone/software-factory"),
                         "grant_run_outside")
        # Issue 2522: each run by its own head, so a second run from a fork is refused after one from the repo.
        self.assertEqual(grant.ran((("dynamic", scan, "main", REPO), ("dynamic", scan, "main", "someone/software-factory")),
                                   seen, (), ACTIONS, "main", REPO), "grant_run_outside")

    def test_runs_or_paths_in_no_shape_the_port_gives_are_unreadable(self):
        good = ("push", ".github/workflows/verify.yml", "main", REPO)
        seen = (good[1],)
        for runs in (None, [], [good], good, ((),), (("push",),), (good[:2],), (good[:3],), (good + ("x",),), (list(good),),
                     (Pair(good),), Pair((good,)), (("", good[1], "main", REPO),), (("push", "", "main", REPO),),
                     ((None, good[1], "main", REPO),), (("push", None, "main", REPO),), ((Text("push"), good[1], "main", REPO),),
                     (("push", Text(good[1]), "main", REPO),), (("push", 1, "main", REPO),), (good, ("push",)), (("push",), good),
                     (None,), (good, None), (7,), (("dynamic", good[1], "main", REPO), ("push",)), (("push", good[1], "", REPO),),
                     (("push", good[1], 7, REPO),), (("push", good[1], Text("main"), REPO),), (("push", good[1], ["main"], REPO),),
                     (("push", good[1], True, REPO),), (("dynamic", "dynamic/github-code-scanning/codeql", ("main",), REPO),),
                     # Issue 2464: a head repository is a name or None.
                     (("push", good[1], "main", ""),), (("push", good[1], "main", 7),), (("push", good[1], "main", Text(REPO)),),
                     (("push", good[1], "main", {"full_name": REPO}),)):
            self.assertEqual(grant.ran(runs, seen, (), ACTIONS, "main", REPO), "grant_unreadable", runs)
        for paths in (None, [], list(seen), good[1], ("",), (None,), (Text(good[1]),), Pair(seen), (good[1], ""),
                      ("", good[1]), {good[1]: "on: push"}, ("dynamic/dependabot/dependabot-updates",),
                      (".github/workflows/sub/verify.yml",), ("verify.yml",), (".github/workflows/",),
                      (".github/workflows/README.md",), (".github/workflows/..",), (".github/workflows/verify",),
                      (".github/workflows/ver ify.yml",), (".github/workflows/v%41.yml",), (".github/workflowsXverify.yml",), (".github/verify.yml",),
                      (good[1], "other/.github/workflows/verify.yml")):
            self.assertEqual(grant.ran((good,), paths, (), ACTIONS, "main", REPO), "grant_unreadable", paths)
            self.assertEqual(grant.ran((), paths, (), ACTIONS, "main", REPO), "grant_unreadable", paths)

        for suites in (None, [], [(ACTIONS, 1)], ((ACTIONS, -1),), ((ACTIONS,),), ((ACTIONS, 1, 1),), ((0, 1),),
                       ((ACTIONS, True),), ((True, 1),), ((ACTIONS, "1"),), ((str(ACTIONS), 1),), ((ACTIONS, None),),
                       ((ACTIONS, 1), None), (Pair((ACTIONS, 1)),), Pair(((ACTIONS, 1),))):
            self.assertEqual(grant.ran((good,), seen, suites, ACTIONS, "main", REPO), "grant_unreadable", suites)
        for actions in (None, 0, -1, True, str(ACTIONS), (ACTIONS,), float(ACTIONS)):
            self.assertEqual(grant.ran((good,), seen, (), actions, "main", REPO), "grant_unreadable", actions)
        # Issue 2256: a base no branch's name is unreadable, with no run as with one.
        for base in (None, "", Text("main"), 7, ("main",), ["main"]):
            self.assertEqual(grant.ran((good,), seen, (), ACTIONS, base, REPO), "grant_unreadable", base)
            self.assertEqual(grant.ran((), seen, (), ACTIONS, base, REPO), "grant_unreadable", base)
        # Issue 2464: so is a repo no repository's name.
        for repo in (None, "", Text(REPO), 7, (REPO,), [REPO]):
            self.assertEqual(grant.ran((good,), seen, (), ACTIONS, "main", repo), "grant_unreadable", repo)
            self.assertEqual(grant.ran((), seen, (), ACTIONS, "main", repo), "grant_unreadable", repo)

    def test_more_actions_suites_that_ran_than_runs_are_unreadable(self):
        # Decision 2292 (P-111): an Actions suite that ran holds one run, re-run or not; its count is its jobs'.
        seen = (".github/workflows/verify.yml", ".github/workflows/lint.yaml")
        one, two = ("push", seen[0], "main"), ("push", seen[1], "main")
        for runs, suites in (((), ((ACTIONS, 1),)), ((one,), ((ACTIONS, 2), (ACTIONS, 1))),
                             ((one,), ((57789, 0), (ACTIONS, 1), (ACTIONS, 1))),
                             ((one, two), ((ACTIONS, 1), (ACTIONS, 3), (ACTIONS, 1))),
                             (((one[0], "dynamic/pages/pages-build-deployment", "main"),), ((ACTIONS, 1), (ACTIONS, 1)))):
            self.assertEqual(_ran(runs, seen, suites, ACTIONS, "main"), "grant_unreadable", (runs, suites))
        for runs, suites in (((), ()), ((), ((ACTIONS, 0),)), ((), ((57789, 3),)), ((one,), ((ACTIONS, 5),)),
                             ((one,), ((ACTIONS, 1), (ACTIONS, 0), (57789, 2))), ((one, two), ((ACTIONS, 1),)),
                             ((one, two), ((ACTIONS, 2), (ACTIONS, 1))), ((one, two), ())):
            self.assertIsNone(_ran(runs, seen, suites, ACTIONS, "main"), (runs, suites))
        self.assertIsNone(_ran((one,), seen, ((57789, 1),), 57789, "main"))
        self.assertEqual(_ran((), seen, ((57789, 1),), 57789, "main"), "grant_unreadable")
        # The count is judged before the runs, as the last of the first loop shows; a run of no seen path as many as
        # the suites refuses by its own code.
        self.assertEqual(_ran(((one[0], "dynamic/pages/pages-build-deployment", "main"),), seen, ((ACTIONS, 1),), ACTIONS,
                                   "main"), "grant_run_outside")

if __name__ == "__main__":
    unittest.main()
