"""Explicit runtime composition for an installed insane-search compatible fetcher.

The collection domain accepts a callable instead of importing a developer-local skill or
browser runtime.  Deployments opt in by naming their approved adapter in the environment.
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable
from typing import Any

INSANE_SEARCH_FETCHER_ENV = "PALGAM_INSANE_SEARCH_FETCHER"


def configured_insane_search_fetcher(environ: dict[str, str] | None = None) -> Callable[..., Any]:
    """Load the explicitly configured ``module:callable`` engine adapter.

    No default path is attempted: a missing or malformed setting is an operator setup
    error, rather than permission to fall back to HTTP or browser automation.
    """

    environment = os.environ if environ is None else environ
    setting = environment.get(INSANE_SEARCH_FETCHER_ENV, "").strip()
    module_name, separator, attribute = setting.partition(":")
    if not setting or not separator or not module_name or not attribute or ":" in attribute:
        raise RuntimeError(f"{INSANE_SEARCH_FETCHER_ENV} must name module:callable")
    try:
        module = importlib.import_module(module_name)
    except (ImportError, ValueError) as error:
        raise RuntimeError("configured insane-search fetcher is unavailable") from error
    fetcher = getattr(module, attribute, None)
    if not callable(fetcher):
        raise RuntimeError("configured insane-search fetcher is not callable")
    return fetcher
