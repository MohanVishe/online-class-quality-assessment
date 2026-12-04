"""Importing this package registers every factor module in it."""
from . import (  # noqa: F401
    conclusion,
    delivery,
    homework,
    individual_attention,
    introduction,
    new_joiners,
    presence,
    technical,
    understanding,
)
from .base import REGISTRY, ClassContext, Evidence, Factor, FactorResult  # noqa: F401
