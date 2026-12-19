"""Release policy checks run on Linux alongside the helper suite."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/image.yml").read_text()


class ReleaseSecurity(unittest.TestCase):
    def test_checkout_does_not_keep_credentials(self):
        steps = WORKFLOW.split("uses: actions/checkout@")[1:]
        self.assertTrue(steps)
        for step in steps:
            self.assertIn("persist-credentials: false", step.split("\n      - ")[0])

    def test_audit_and_boot_required_before_publication(self):
        before_release, publish, _ = WORKFLOW.partition("- name: Publish release")
        self.assertTrue(publish)
        commands = [line.strip() for line in before_release.splitlines()]
        for command in ("npm audit --audit-level=high", 'run: sudo image/verify.sh --require-boot "$IMAGE"'):
            with self.subTest(command=command):
                self.assertIn(command, commands, command)

    def test_required_boot_refuses_unsupported_host(self):
        with tempfile.TemporaryDirectory() as tmp:
            uname = Path(tmp) / "uname"
            uname.write_text("#!/bin/sh\necho x86_64\n")
            uname.chmod(0o755)
            result = subprocess.run(["bash", ROOT / "image/verify.sh", "--require-boot", tmp],
                                    env={**os.environ, "PATH": tmp + ":" + os.environ["PATH"]},
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires native arm64", result.stderr)

    def test_image_rejects_personal_settings_and_unsafe_ssh(self):
        with tempfile.TemporaryDirectory() as tmp:
            boot = Path(tmp) / "boot/firmware"
            boot.mkdir(parents=True)
            for name in ("config.txt", "cmdline.txt"):
                (boot / name).touch()
            ssh = Path(tmp) / "etc/ssh/sshd_config.d/00-audio-os.conf"
            ssh.parent.mkdir(parents=True)
            for changed in ("user-data", "network-config", "ssh", None):
                for name in ("user-data", "network-config"):
                    (boot / name).write_text("# example\n\n  # note\n" + ("active: true\n" if changed == name else ""))
                defaults = (ROOT / "os/rootfs/etc/ssh/sshd_config.d/00-audio-os.conf").read_text()
                override = "PermitRootLogin yes\nKbdInteractiveAuthentication yes\nPasswordAuthentication yes\n"
                ssh.write_text((override if changed == "ssh" else "") + defaults)
                # Other offline checks always fail on this intentionally incomplete filesystem.
                result = subprocess.run(["bash", ROOT / "image/verify.sh", tmp], capture_output=True, text=True)
                for label in ("boot: user-data inactive", "boot: network-config inactive",
                              "sshd: PermitRootLogin no", "sshd: KbdInteractiveAuthentication no",
                              "sshd: password login off"):
                    unsafe = changed == ("ssh" if label.startswith("sshd:") else label.split()[1])
                    with self.subTest(changed=changed, label=label):
                        self.assertIn(("FAIL  " if unsafe else "ok    ") + label,
                                      result.stderr if unsafe else result.stdout, label)
