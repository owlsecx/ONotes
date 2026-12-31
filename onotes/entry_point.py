from __future__ import annotations

from .interrupt import single_interrupt
from pathlib import Path
import os
import sys

from .cli_non_interactive_mode import cli_main
from .colour_design_system import C, color
from .config import safe_exc
from .errors import CryptoError, NotebookError
from .main_menu import main_menu
from .session_autolock import SESSION, close_current

# ═══════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════


def _safe_excepthook(exc_type, exc, tb) -> None:  # type: ignore[no-untyped-def]
    """Last-resort handler: report the exception TYPE only, so no
    plaintext, password or key material reaches the terminal/logs.
    Set ONOTES_DEBUG=1 to see a sanitized stack (frames only)."""
    print(color(f"\n  [✘] Internal error: {exc_type.__name__}", C.RED), file=sys.stderr)
    if os.environ.get("ONOTES_DEBUG") == "1" and tb is not None:
        import traceback as _tb
        for fr in _tb.extract_tb(tb):
            print(f"      at {Path(fr.filename).name}:{fr.lineno} in {fr.name}", file=sys.stderr)
    print(color("  [*] Notebook files on disk are only replaced atomically after a "
                "successful encrypt.", C.DIM), file=sys.stderr)

def main() -> None:
    single_interrupt()
    sys.excepthook = _safe_excepthook
    if len(sys.argv) > 1:
        try:
            sys.exit(cli_main())
        except KeyboardInterrupt:
            print("\n[!] Interrupted.", file=sys.stderr)
            sys.exit(130)
        except (NotebookError, CryptoError) as e:
            print(color(f"  [✘] {e}", C.RED), file=sys.stderr)
            sys.exit(1)
        except SystemExit:
            raise
        except Exception as e:
            print(color(f"  [✘] Error: {safe_exc(e)}", C.RED), file=sys.stderr)
            sys.exit(1)
    else:
        try:
            main_menu()
        except KeyboardInterrupt:
            if SESSION.nb and not SESSION.nb.locked and SESSION.nb.dirty:
                try:
                    SESSION.nb.save()
                except Exception:
                    pass
            close_current(save=False)
            print(color("\n\n  [!] Interrupted. Goodbye!\n", C.YELLOW))
            sys.exit(0)
        except SystemExit:
            raise
        except Exception as e:
            close_current(save=False)
            print(color(f"\n  [✘] Fatal error: {safe_exc(e)}", C.RED))
            sys.exit(1)
