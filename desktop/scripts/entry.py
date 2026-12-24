"""Entry point for the frozen (PyInstaller) build."""
import multiprocessing
import sys

# MUST come first. In a frozen app `sys.executable` is this program, so when a library starts a
# multiprocessing helper (tqdm's lock does, during the model download) the helper is this program
# run again with `-c "from multiprocessing.resource_tracker import main; ..."`. Without this call
# each copy opened the whole app again and spawned its own helper: a fork bomb (seen 2026-12-25).
multiprocessing.freeze_support()

# Second lock on the same door: only ever start the app for arguments we know.
if any(a.startswith("-") and a != "--selftest" for a in sys.argv[1:]):
    sys.exit(2)

if sys.stdout is None or sys.stderr is None:
    # A windowed Windows build has no console. Libraries that print progress (model downloads)
    # crash on a missing stream, and a log file is what a bug report needs anyway.
    from lbc.settings import default_path

    log = default_path().with_name("live-captions.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(log, "w", encoding="utf-8", buffering=1)

from lbc.app import main  # noqa: E402

main()
