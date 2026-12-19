"""Exercise real pushes to a disposable local remote. Never contact GitHub."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HOOKS = Path(__file__).resolve().parents[1] / ".githooks"


class PushTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "work"
        self.repo.mkdir()
        self.log = self.root / "commands"
        self.env = dict(os.environ, HOME=str(self.root), PATH=f"{self.root}:{os.environ['PATH']}", TRACE=str(self.log))
        for name in ("npm", "shellcheck", "gitleaks"):
            tool = self.root / name
            tool.write_text('#!/bin/sh\necho "${0##*/} $*" >> "$TRACE"\n'
                            'case "${0##*/} $* " in "$FAIL "*) exit 1;; esac\nexit 0\n')
            tool.chmod(0o755)
        self.git("init", "-q", "-b", "main")
        self.git("init", "-q", "--bare", "../remote")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.git("config", "core.hooksPath", str(HOOKS))
        for path in ("ui/package.json", "image/boot/network-config", "image/boot/user-data",
                     "image/build.sh", "helper/test_sample.py"):
            self.write(path, "")
        self.write("helper/test_sample.py", "import unittest\nclass Sample(unittest.TestCase):\n    def test_ok(self): pass\n")
        self.commit()

    def git(self, *args, check=True):
        result = subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True, text=True)
        if check:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def write(self, path, data):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(data)

    def commit(self):
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "fixture")

    def blocked(self, *refs):
        result = self.git("push", "../remote", *(refs or ["main"]), check=False)
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("ls-remote", "../remote").stdout, "")

    def test_clean_snapshot_runs_required_checks(self):
        self.write("helper/test_sample.py", "raise RuntimeError('uncommitted')\n")
        self.git("push", "../remote", "main")
        for step in ("gitleaks git", "shellcheck ", "npm ci", "npm audit", "npm run typecheck",
                     "npm run test:unit", "npm run build"):
            self.assertIn(step, self.log.read_text())

    def test_failing_tools_block_upload(self):
        for tool in ("gitleaks", "shellcheck", "npm audit", "npm run build"):
            with self.subTest(tool=tool):
                self.env["FAIL"] = tool
                self.blocked()

    def test_missing_scanner_blocks_upload(self):
        (self.root / "gitleaks").unlink()
        self.env["PATH"] = f"{self.root}:/usr/bin:/bin"
        self.blocked()

    def test_second_push_checks_new_commits(self):
        self.git("push", "../remote", "main")
        original = self.git("ls-remote", "../remote").stdout
        self.write(".env.local", "EXAMPLE=value")
        self.commit()
        result = self.git("push", "../remote", "main", check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(original, self.git("ls-remote", "../remote").stdout)

    def test_bad_second_ref_blocks_everything(self):
        self.git("branch", "good")
        self.write("helper/test_sample.py", "raise RuntimeError('broken test')\n")
        self.commit()
        self.git("tag", "-am", "test tag", "bad")
        self.git("switch", "-q", "good")
        self.blocked("good", "refs/tags/bad")

    def test_removed_backup_in_history_is_still_blocked(self):
        self.write("backups/private.tar.gz", "fixture")
        self.commit()
        self.git("rm", "-q", "backups/private.tar.gz")
        self.commit()
        self.blocked()

    def test_active_network_settings_block_upload(self):
        self.write("image/boot/network-config", "network: {}\n")
        self.commit()
        self.blocked()

    def test_tag_annotation_is_scanned(self):
        self.git("tag", "-am", "sample message", "release")
        self.env["FAIL"] = "gitleaks stdin"
        self.blocked("refs/tags/release")

    def test_failing_hook_regression_blocks_push(self):
        self.write("tests/test_pre_push.py", "raise RuntimeError('hook regression')\n")
        self.commit()
        self.blocked()

    def test_backup_folder_blocks_even_an_example_filename(self):
        self.write("backups/.env.example", "fixture")
        self.commit()
        self.blocked()


if __name__ == "__main__":
    unittest.main()
