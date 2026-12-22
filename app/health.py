"""Docker's health check: is JobRat answering? Docker starts it as root, so it gives that up first."""
import os, urllib.request

if os.getuid() == 0:
    try:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
    except PermissionError:  # the container has no right to change users
        pass
urllib.request.urlopen(f"http://127.0.0.1:{os.environ.get('PORT', '2412')}/api/meta", timeout=4)
