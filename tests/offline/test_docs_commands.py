# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Every command the docs print must exist.

A copy-pasted ``bench execute`` that points at a renamed function is worse than no
documentation: it fails on the reader's machine, at the moment they are already in
trouble. This suite resolves the dotted paths and script paths the docs use.

It cannot prove the command *works* (that needs a bench); it proves it is not stale.
"""

from __future__ import annotations

import pathlib
import re
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[2]

DOC_FILES = [APP_ROOT / "README.md", *sorted((APP_ROOT / "docs").glob("*.md"))]

EXECUTE_RE = re.compile(r"bench\s+--site\s+\S+\s+execute\s+([\w.*<>-]+)")
SCRIPT_RE = re.compile(r"python3?\s+(scripts/[\w./-]+\.py)")
MODULE_RE = re.compile(r"python3?\s+-m\s+(evaluation[\w.]*)")


def placeholder(value: str) -> bool:
	return any(token in value for token in ("*", "<", ">")) or value.endswith(".")


def resolve(dotted: str) -> str | None:
	"""Return a problem description, or ``None`` when the path resolves."""
	module_path, _, attribute = dotted.rpartition(".")
	if not module_path:
		return f"{dotted} has no module part"
	source = APP_ROOT / module_path.replace(".", "/")
	candidates = [source.with_suffix(".py"), source / "__init__.py"]
	for candidate in candidates:
		if candidate.exists():
			if re.search(rf"^def {re.escape(attribute)}\(", candidate.read_text(encoding="utf-8"), re.M):
				return None
			return f"{module_path}.{attribute}: no such function"
	return f"{module_path}: module does not exist"


class TestDocumentedCommands(unittest.TestCase):
	def test_execute_targets_exist(self):
		"""Only this app's functions are resolvable here; ``frappe.*``/``erpnext.*`` are not.

		Framework paths are still checked by hand against the v15 source (e.g.
		``frappe.utils.nestedset.rebuild_tree`` exists), but a test cannot see another
		app's tree, so they are asserted to be well-formed instead of resolvable.
		"""
		problems = []
		for path in DOC_FILES:
			for dotted in EXECUTE_RE.findall(path.read_text(encoding="utf-8")):
				if placeholder(dotted):
					continue
				if not dotted.startswith("evaluation."):
					if len(dotted.split(".")) < 3:
						problems.append(f"{path.name}: bench execute {dotted} is not a dotted path")
					continue
				problem = resolve(dotted)
				if problem:
					problems.append(f"{path.name}: bench execute {dotted} -> {problem}")
		self.assertEqual(problems, [], "\n".join(problems))

	def test_script_paths_exist(self):
		problems = []
		for path in DOC_FILES:
			for script in SCRIPT_RE.findall(path.read_text(encoding="utf-8")):
				if placeholder(script):
					continue
				if not (APP_ROOT / script).exists():
					problems.append(f"{path.name}: {script} does not exist")
		self.assertEqual(problems, [], "\n".join(problems))

	def test_module_entry_points_exist(self):
		problems = []
		for path in DOC_FILES:
			for module in MODULE_RE.findall(path.read_text(encoding="utf-8")):
				source = APP_ROOT / module.replace(".", "/")
				if not (source.with_suffix(".py").exists() or (source / "__init__.py").exists()):
					problems.append(f"{path.name}: python -m {module} has no module")
		self.assertEqual(problems, [], "\n".join(problems))

	def test_the_docs_mention_commands_at_all(self):
		"""Guard against the regexes silently matching nothing."""
		text = "\n".join(path.read_text(encoding="utf-8") for path in DOC_FILES)
		self.assertGreater(len(EXECUTE_RE.findall(text)), 8)
		self.assertGreater(len(SCRIPT_RE.findall(text)), 5)


if __name__ == "__main__":  # pragma: no cover
	unittest.main()
