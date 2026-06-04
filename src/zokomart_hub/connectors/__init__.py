"""Connectors isolate *how* the Hub talks to each external system.

Each connector owns the auth, transport, and parsing for one system, and exposes
methods that speak in terms of the internal models in ``models.py``.
"""
