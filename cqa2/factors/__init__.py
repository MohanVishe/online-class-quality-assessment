"""Importing this package registers every factor module in it."""
from . import conclusion, homework, individual_attention, introduction, new_joiners, understanding  # noqa: F401
from .base import REGISTRY, ClassContext, Evidence, Factor, FactorResult  # noqa: F401
