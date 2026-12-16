"""Importing this package registers every factor module in it."""
from . import (  # noqa: F401
    conclusion,
    delivery,
    homework,
    individual_attention,
    introduction,
    llm_judged,
    new_joiners,
    participation,
    presence,
    technical,
    understanding,
)
from .base import REGISTRY, ClassContext, Evidence, Factor, FactorResult  # noqa: F401
