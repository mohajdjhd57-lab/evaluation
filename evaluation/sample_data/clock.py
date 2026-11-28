# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Relative dates for the sample dataset.

The dataset must look *fresh* whenever it is loaded, so every timestamp is
declared relative to the moment of loading.  Two consequences the tests rely on:

* a validator that rejects future dates can never fire on this data
* a re-run months later produces the same story, just later on the calendar
"""

from __future__ import annotations

import datetime

NOW: datetime.datetime = datetime.datetime.now().replace(microsecond=0)


def at(days: int = 0, hour: int = 9, minute: int = 0) -> datetime.datetime:
	"""A datetime ``days`` days in the past, at ``hour:minute`` local time."""
	base = NOW - datetime.timedelta(days=days)
	return base.replace(hour=hour, minute=minute, second=0)


def hours_ago(hours: float) -> datetime.datetime:
	return (NOW - datetime.timedelta(hours=hours)).replace(second=0, microsecond=0)


def date_ago(days: int) -> datetime.date:
	return (NOW - datetime.timedelta(days=days)).date()


def today() -> datetime.date:
	return NOW.date()


def window(days_ago: int, days_forward: int = 0) -> dict:
	"""Start/end pair for an operation that ended ``days_ago`` days back."""
	start = at(days_ago + days_forward, hour=6)
	end = at(days_ago, hour=18)
	return {"start_datetime": start, "end_datetime": end}
