"""The release build's inputs stay fixed: every action at a commit, every build package at its hashes."""

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
        return fh.read()


class BuildInputTests(unittest.TestCase):
    def test_every_action_is_fixed_to_a_commit(self):
        uses = re.findall(r"uses:\s*(\S+)", read(".github/workflows/ci.yml"))
        self.assertTrue(uses)
        for use in uses:
            self.assertRegex(use, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40}$")

    def test_the_build_installs_only_hashed_packages(self):
        installs = [line for line in read(".github/workflows/ci.yml").splitlines() if "pip install" in line]
        self.assertTrue(installs)
        for line in installs:
            self.assertIn("--require-hashes", line)
            self.assertIn("-r build-requirements.txt", line)
        packages = [line for line in read("build-requirements.txt").splitlines() if re.match(r"[A-Za-z]", line)]
        self.assertIn("pyinstaller", " ".join(packages))
        self.assertIn("certifi", " ".join(packages))
        for line in packages:
            self.assertRegex(line, r"==")


if __name__ == "__main__":
    unittest.main()
