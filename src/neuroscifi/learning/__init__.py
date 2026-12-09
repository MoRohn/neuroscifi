"""The learning cycle (RECURSIVE): Neuro records what it decided and how that turned out, finds where it was
confidently wrong, practises on generated worlds while it sleeps, and proposes changes to how it responds to a
changed reading; the owner adopts or rolls back each one.

This package ships off. `config` holds its settings (one `meta` row, "learning"), and `record` is the one module that
writes its tables (schema version 28). Nothing in instance/ imports it at module level: store.py and schema.py are in
the MCS session's pinned import closure, and a restore reaches `record` through a lazy import.
"""
