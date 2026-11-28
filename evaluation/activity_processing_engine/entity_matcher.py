# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Fuzzy matching of extracted entities against existing master records.

The matcher is deliberately simple and explainable: it normalises the text
(Arabic diacritics, alef/hamza variants, tatweel, punctuation), scores the
candidate list with :func:`difflib.SequenceMatcher` plus a containment bonus,
and returns the best ``limit`` results above ``threshold``.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

import frappe

#: characters that carry no meaning for a name comparison
ARABIC_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670\u06D6-\u06ED]")
TATWEEL = "\u0640"
NON_WORD = re.compile(r"[^\w\s]+", re.UNICODE)
WHITESPACE = re.compile(r"\s+")

#: alef / hamza / ya variants are folded so "أحمد" == "احمد"
LETTER_FOLDING = str.maketrans(
	{
		"أ": "ا",
		"إ": "ا",
		"آ": "ا",
		"ٱ": "ا",
		"ى": "ي",
		"ئ": "ي",
		"ؤ": "و",
		"ة": "ه",
	}
)

#: how many rows are scored per lookup (bounds the cost on large sites)
MAX_CANDIDATES = 500

#: bonus applied when one name fully contains the other
CONTAINMENT_BONUS = 0.15


def normalize_arabic_name(name: str) -> str:
	"""Normalise a person/place name for comparison."""
	if not name:
		return ""
	name = name.replace(TATWEEL, "")
	name = ARABIC_DIACRITICS.sub("", name)
	name = name.translate(LETTER_FOLDING)
	name = NON_WORD.sub(" ", name)
	name = WHITESPACE.sub(" ", name).strip().lower()
	return name


def similarity_score(name_a: str, name_b: str) -> float:
	"""Similarity of two names as a 0-1 ratio."""
	a = normalize_arabic_name(name_a)
	b = normalize_arabic_name(name_b)
	if not a or not b:
		return 0.0
	if a == b:
		return 1.0

	ratio = SequenceMatcher(None, a, b).ratio()
	if a in b or b in a:
		ratio = max(ratio, 0.85) + CONTAINMENT_BONUS
	return round(min(ratio, 1.0), 4)


class EntityMatcher:
	"""Score the records of one DocType against a free-text query."""

	def __init__(self, doctype: str, name_field: str = "name"):
		self.doctype = doctype
		self.name_field = name_field

	def find_candidates(
		self, query: str, limit: int = 5, threshold: float = 0.45
	) -> list[dict]:
		"""Return up to ``limit`` candidates scoring ``>= threshold``.

		Each row is ``{"doctype", "name", "label", "score"}`` sorted by score.
		"""
		query = (query or "").strip()
		if not query:
			return []

		rows = self._load_candidates(query)
		scored = []
		for row in rows:
			label = row.get(self.name_field) or row.get("name") or ""
			score = similarity_score(query, label)
			if score < threshold:
				continue
			scored.append(
				{
					"doctype": self.doctype,
					"name": row.get("name"),
					"label": label,
					"score": round(score, 2),
				}
			)

		scored.sort(key=lambda row: row["score"], reverse=True)
		return scored[: max(int(limit or 5), 1)]

	def _load_candidates(self, query: str) -> list[dict]:
		"""Narrow the search in SQL before scoring it in Python."""
		first_token = normalize_arabic_name(query).split(" ")[0]
		filters = {}
		if first_token:
			# ``like`` on the raw column keeps the query cheap; the fold in
			# similarity_score() takes care of the orthographic variants.
			filters = {self.name_field: ("like", f"%{first_token[:3]}%")}

		rows = frappe.get_all(
			self.doctype,
			fields=[self.name_field, "name"],
			filters=filters,
			limit_page_length=MAX_CANDIDATES,
		)
		if rows or not filters:
			return rows

		# the fold changed the leading characters - fall back to a full scan
		return frappe.get_all(
			self.doctype,
			fields=[self.name_field, "name"],
			limit_page_length=MAX_CANDIDATES,
		)


def match_person(query: str, limit: int = 5, threshold: float = 0.45) -> list[dict]:
	return EntityMatcher("Personality", "personality_name").find_candidates(
		query, limit=limit, threshold=threshold
	)


def match_location(query: str, limit: int = 5, threshold: float = 0.45) -> list[dict]:
	return EntityMatcher("Geolocation", "name1").find_candidates(
		query, limit=limit, threshold=threshold
	)


def match_unit(query: str, limit: int = 5, threshold: float = 0.45) -> list[dict]:
	return EntityMatcher("Force Arrangement", "name_div").find_candidates(
		query, limit=limit, threshold=threshold
	)
