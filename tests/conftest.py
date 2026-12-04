"""Tests never call a model: the LLM factors and the review agent are switched off here."""
import os

os.environ["OCQA_LLM"] = "off"
os.environ.pop("OCQA_LLM_FALLBACK", None)
