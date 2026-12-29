"""Start a built app and check that it runs its own recorder."""
import os
import subprocess
import sys
import tempfile
import time

os.environ["WHOPINGED_DATA"] = tempfile.mkdtemp()
from whopinged import recorder  # noqa: E402

app = subprocess.Popen([os.path.abspath(sys.argv[1])])
try:
    for _ in range(40):
        time.sleep(1)
        if app.poll() is not None:
            sys.exit(f"The app stopped with code {app.returncode}.")
        if recorder.running():
            break
    else:
        sys.exit("The app did not start its recorder.")
    time.sleep(5)
    if app.poll() is not None or not recorder.running():
        sys.exit("The app or its recorder stopped.")
    print("The app and its recorder are running.")
finally:
    app.kill()
