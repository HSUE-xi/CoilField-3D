"""Check the Git index for accidental workstation details and secrets.

Run after staging and before committing. Matches are reported by relative
filename and line number only, without printing the sensitive text itself.
"""

import re
import subprocess
import sys


PATTERNS = {
    "absolute Windows path": re.compile(r"(?i)(?<![a-z0-9])[a-z]:[\\/][^\s]"),
    "absolute home path": re.compile(r"/(?:Users|home)/[^/\s]+"),
    "UNC path": re.compile(r"\\\\[A-Za-z0-9_.-]+\\[A-Za-z0-9_$.-]+"),
    "private key": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "common access token": re.compile(
        r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})"
    ),
}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")


def git_bytes(*args):
    result = subprocess.run(["git", *args], capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError("Cannot read Git index; run from the repository root")
    return result.stdout


def main():
    failed = False
    count = 0
    for raw_name in git_bytes("ls-files", "-z").split(b"\0"):
        if not raw_name:
            continue
        name = raw_name.decode("utf-8")
        content = git_bytes("show", ":" + name)
        if b"\0" in content:
            print(f"REVIEW {name}: binary file requires manual inspection")
            failed = True
            continue
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            print(f"REVIEW {name}: non-UTF-8 file requires manual inspection")
            failed = True
            continue
        count += 1
        for line_no, line in enumerate(text.splitlines(), 1):
            labels = [label for label, pattern in PATTERNS.items() if pattern.search(line)]
            if any(match.group(1).lower() != "users.noreply.github.com"
                   for match in EMAIL.finditer(line)):
                labels.append("personal email address")
            if labels:
                print(f"FAIL {name}:{line_no}: {', '.join(labels)}")
                failed = True
    if failed:
        print("Privacy check failed; review the index before committing.")
        return 1
    print(f"Privacy check passed: {count} staged text files reviewed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
