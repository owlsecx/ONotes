<h1 align="center">🦉 ONotes</h1>

<p align="center"><b>Encrypted Operator Notebook</b><br/>
notebooks · notes · search · templates · attachment hashes · engagement log · redact · lock · re-key</p>

<p align="center">
  <img src="https://img.shields.io/badge/Platform-Linux-0a0a0a?style=flat-square&labelColor=b30000" alt="Platform Linux"/>
  <img src="https://img.shields.io/badge/Category-OUtility-0a0a0a?style=flat-square&labelColor=b30000" alt="Category OUtility"/>
  <img src="https://img.shields.io/badge/License-GPL--3.0--only-0a0a0a?style=flat-square&labelColor=b30000" alt="License GPL-3.0-only"/>
  <img src="https://img.shields.io/badge/Python-3.8%2B-0a0a0a?style=flat-square&labelColor=b30000" alt="Python 3.8+"/>
  <img src="https://img.shields.io/badge/OwlSec-Toolkit-0a0a0a?style=flat-square&labelColor=b30000" alt="OwlSec Toolkit"/>
  <img src="https://img.shields.io/badge/Version-1.0-0a0a0a?style=flat-square&labelColor=b30000" alt="Version 1.0"/>
</p>

<p align="center">
  <a href="https://github.com/owlsecx/ONotes/releases/tag/v1.0"><b>⬇️ Download v1.0</b></a> ·
  <a href="https://owlsec.org"><b>owlsec.org</b></a>
</p>

---

> ⚠️ **AUTHORISED USE ONLY** — Use only on systems you own or have explicit written permission to test. Unauthorised use is illegal.

> ⚠️ **ONotes is a software notebook, not a hardware security module.** Keys live
> in process memory while a notebook is open; a compromised host (keylogger,
> memory dump, root attacker) defeats any software encryption. Use full-disk
> encryption and treat exported plaintext as sensitive.

## 📌 Overview

> 🔓 Fully open source (GNU GPL-3.0) · standard-library core; optional `pycryptodome` for AES-256.

ONotes is a terminal **notebook for operators and pentesters**. It keeps
notebooks and notes with full-text **search** and **templates**, records
**attachment metadata** (absolute path, size, mtime and SHA-256 — binaries are
never embedded), maintains an **engagement log**, and offers **redaction** for
safe-to-share exports plus plain **export**. Notebooks are **encrypted at rest**:
AES-256-CBC + HMAC-SHA256 when PyCryptodome is present, otherwise a pure-stdlib
HMAC-CTR fallback. It supports password **locking**, **auto-lock** and **re-key**,
and runs as an interactive menu or a non-interactive CLI.

## 💭 Why I built this

Engagement notes end up in a dozen plaintext files and a scratch doc — findings,
creds, client names, all unprotected. I wanted a single encrypted notebook built
for the workflow: fast notes and search, templates for repeatable write-ups, an
engagement log, attachment hashes for chain-of-custody, and redaction so I can
share a sanitised export without hand-scrubbing. Encryption is on by default,
with a stdlib fallback so it works anywhere, and hard warnings about what
software crypto can and cannot protect.

## ✨ Features

- **Notebooks & notes** with tags, pin/favourite, edit/delete
- **Search** across notes; reusable **templates**
- **Attachment metadata** — path + size + mtime + SHA-256 (no binary embedding)
- **Engagement log**
- **Redaction** engine for safe-to-share exports; plain **export**
- **Encryption at rest** — AES-256-CBC+HMAC (PyCryptodome) or stdlib HMAC-CTR
- Password **lock**, **auto-lock**, **re-key**, secret scan
- Interactive menu TUI and a full non-interactive CLI

## ⚙️ Requirements

- **Linux**
- Prebuilt binary: nothing else needed
- From source: Python 3.8+, standard library only
- Optional (`pip install .[aes]`): `pycryptodome`

## 📥 Install

```bash
git clone https://github.com/owlsecx/ONotes.git
cd ONotes
pip install .           # core (stdlib HMAC-CTR crypto)
pip install '.[aes]'    # + pycryptodome for AES-256-CBC
# or: python3 -m onotes
```

## 🚀 Usage

```bash
ONotes                                            # interactive menu
ONotes --new ops                                   # create a notebook
ONotes --open ops --add --title Recon --body "…"    # add a note
ONotes --open ops --list                           # list notes
ONotes --open ops --search creds                   # search
ONotes --open ops --export --redact -o safe.md      # redacted export
```

(Use `--password-stdin` to pipe the notebook password in scripts.)

## 🗂️ Project layout

A Python package (`onotes/`): `colour_design_system`, `banner`, `ui_primitives`,
`config`, `errors`, `deps` (optional PyCryptodome), `crypto_container`,
`password_input`, `value_helpers`, `notebook_store`, `search`, `templates`,
`attachment_metadata`, `redaction`, `export`, `session_autolock`, `rendering`,
the module files (`module_notebooks`, `module_notes`, `module_search`,
`module_templates`, `module_attachments`, `module_engagement_log`,
`module_export`, `module_lock`, `module_import`, `module_settings_about`),
`main_menu`, `cli_non_interactive_mode` and `entry_point`.

## 🤝 Feedback and security

Report suspected vulnerabilities privately to **team@owlsec.org**. See the [security policy](https://github.com/owlsecx/owl-os/blob/main/SECURITY.md).

For non-security bugs and suggestions, [open an issue](https://github.com/owlsecx/ONotes/issues).

See [TRUST.md](https://github.com/owlsecx/owl-os/blob/main/TRUST.md) for release verification and licensing information.

## 📦 Part of OwlSec Toolkit

This tool is part of the [OwlSec collection](https://github.com/owlsecx/owl-os#tools) of 313 open-source tools. [Owl OS 1.0 Security Core](https://owlsec.org) includes 275+ original tools and 100+ industry-standard tools.

## ©️ License

© 2026 Khaled.s.Haddad / Owlsec LLC — [GNU General Public License v3.0 only](LICENSE) (SPDX: `GPL-3.0-only`).
