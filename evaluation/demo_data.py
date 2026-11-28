# Copyright (c) 2026, Aljahmi and contributors
# For license information, please see license.txt
"""Deprecated aliases for :mod:`evaluation.experimental_data`.

The old demo dataset (a dozen records, with a few field names that did not
exist) has been replaced by the comprehensive dataset in
:mod:`evaluation.experimental_data`, which covers all 79 DocTypes and is verified
offline.  These two names stay so existing commands keep working:

    bench --site <site> execute evaluation.demo_data.create_demo_data
    bench --site <site> execute evaluation.demo_data.delete_demo_data

New code should call ``evaluation.experimental_data.create_sample_data`` and
``evaluation.experimental_data.delete_sample_data`` directly.
"""

from __future__ import annotations


def create_demo_data() -> dict:
	"""Deprecated alias for :func:`evaluation.experimental_data.create_experimental_data`."""
	from evaluation.experimental_data import create_experimental_data

	return create_experimental_data(verbose=True)


def delete_demo_data() -> dict:
	"""Deprecated alias for :func:`evaluation.experimental_data.delete_experimental_data`."""
	from evaluation.experimental_data import delete_experimental_data

	return delete_experimental_data(verbose=True)
