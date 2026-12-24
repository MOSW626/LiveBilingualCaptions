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

from lbc.settings import default_path  # noqa: E402

LOG = default_path().with_name("live-captions.log")

if sys.stdout is None or sys.stderr is None:
    # A windowed Windows build has no console. Libraries that print progress (model downloads)
    # crash on a missing stream, and a log file is what a bug report needs anyway.
    LOG.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout = sys.stderr = open(LOG, "w", encoding="utf-8", buffering=1)
else:
    # Started from a terminal or a pipe: Windows gives those a legacy code page (cp1252, cp949)
    # and printing Korean raised UnicodeEncodeError (seen in CI, 2026-12-25).
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")

try:
    from lbc.app import main

    main()
except Exception:
    # A windowed build shows an unhandled error as a dialog that waits for a click and tells the
    # user nothing they can send us. Put the traceback in the log file and leave.
    import traceback

    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        traceback.print_exc(file=f)
    traceback.print_exc()
    sys.exit(1)
