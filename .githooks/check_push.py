"""Validate the objects Git is about to send, independently of the working tree."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile

# Audited public history, including the original upstream OS. Never exclude a
# remote-tracking branch: it could move and hide a commit from another push.
BASE = "be7e85258651527e742aef1c3d1b2eacad7e047f"
PRIVATE = re.compile(
    r"(^|/)(backups/|out/|\.env(?!\.example$)(?:\.|$)|id_(?:rsa|ed25519|dsa|ecdsa)$|"
    r"[^/]*settings-backup[^/]*\.tar\.gz$)|\.(?:key|pfx|p12|img(?:\.gz|\.xz)?)$", re.I
)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, stdin=subprocess.DEVNULL, **kwargs)


def git(*args):
    return run("git", *args, stdout=subprocess.PIPE).stdout


def check_history(commit):
    revision = commit
    if subprocess.run(["git", "cat-file", "-e", BASE], stderr=subprocess.DEVNULL).returncode == 0:
        revision = f"{BASE}..{commit}"
    run("gitleaks", "git", "--redact=100", "--no-banner", f"--log-opts=--full-history -m {revision}")
    for oid in git("rev-list", revision).decode().splitlines():
        names = git("diff-tree", "--root", "-m", "--no-renames", "--diff-filter=ACMRT",
                    "--no-commit-id", "--name-only", "-r", "-z", oid)
        for name in os.fsdecode(names).split("\0"):
            if PRIVATE.search(name):
                raise ValueError(f"private file in {oid[:10]}: {name!r}")
            if name in ("image/boot/user-data", "image/boot/network-config"):
                lines = git("show", f"{oid}:{name}").splitlines()
                if any(line.strip() and not line.lstrip().startswith(b"#") for line in lines):
                    raise ValueError(f"personal settings in {oid[:10]}: {name}")


def check_snapshot(commit):
    with tempfile.TemporaryDirectory(prefix="audio-os-") as tmp:
        root = Path(tmp)
        archive = root / "source.tar"
        run("git", "archive", "--output", archive, commit)
        run("tar", "-xf", archive, "-C", root)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        scripts = [p for folder in ("os", "image", "helper", "ui") for p in (root / folder).rglob("*.sh")]
        scripts += list((root / "os/rootfs/usr/lib/audio-os").glob("kiosk-*"))
        maint = [root / "os/DEBIAN" / name for name in ("postinst", "prerm", "postrm")]
        for script in scripts:
            run("bash", "-n", script)
        for script in maint:
            if script.exists():
                run("sh", "-n", script)
                scripts.append(script)
        run("shellcheck", *scripts)
        run("python3", "-m", "unittest", "discover", "-s", "helper", cwd=root, env=env)
        if (root / "tests/test_pre_push.py").is_file():
            run("python3", "tests/test_pre_push.py", cwd=root, env=env)
        for args in (("ci", "--no-audit", "--no-fund"), ("audit",), ("run", "typecheck"),
                     ("run", "test:unit"), ("run", "build")):
            run("npm", *args, cwd=root / "ui", env=env)


def main():
    updates = list(sys.stdin)
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError("full Git history is required")
    checked = set()
    for update in updates:
        _, oid, ref, _ = update.split()
        if set(oid) == {"0"}:
            continue  # deletion sends no new objects
        commit = git("rev-parse", "--verify", oid + "^{commit}").decode().strip()
        while oid != commit:
            tag = git("cat-file", "tag", oid)
            subprocess.run(["gitleaks", "stdin", "--redact=100", "--no-banner"], input=tag, check=True)
            oid = tag.splitlines()[0].split()[1].decode()
        if commit not in checked:
            print(f"Checking {ref} at {commit[:10]} before upload", flush=True)
            check_history(commit)
            check_snapshot(commit)
            checked.add(commit)
    if checked:
        print("Local push checks passed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Push blocked: {error}")
