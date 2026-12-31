# ONotes — Encrypted Operator Notebook
# A terminal notebook for operators / pentesters: notebooks and notes with
# search and templates, attachment metadata (hash + path, never embedding the
# binary), an engagement log, redaction for safe-to-share exports, and export.
# Notebooks are encrypted at rest (AES-256-CBC via PyCryptodome when present,
# otherwise a stdlib HMAC-CTR fallback), with password locking, auto-lock and
# re-key. Interactive menu + non-interactive CLI. Standard library core.

__version__ = "2.0.0"
__author__  = "khaled.s.haddad"
__website__ = "owlsec.org"
__license__ = "GPL-3.0"
