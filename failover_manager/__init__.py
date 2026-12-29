"""Offline failover decision policy (see ``failover_manager`` module)."""

from .failover_manager import CostScope, FailureCategory, FailoverManager

__all__ = ["CostScope", "FailureCategory", "FailoverManager"]
__version__ = "2.0.0rc1"
