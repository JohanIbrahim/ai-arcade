"""Start one service in the Player bundle: python service_boot.py <deps folder> <uvicorn arguments...>

The bundle keeps each service's packages in app/<service>/_deps, which is on PYTHONPATH. Python does not read
.pth files in PYTHONPATH folders, but some packages need theirs (pywin32, pulled in by CrewAI on Windows,
adds win32/ and win32/lib and loads its DLLs that way). site.addsitedir() treats the folder like a venv's
site-packages, .pth files included, then uvicorn runs exactly as `python -m uvicorn ...` would.
Developer runs do not use this: their venvs' site-packages already work that way.
"""
import runpy
import site
import sys


def main():
    if len(sys.argv) < 3:
        print("usage: service_boot.py <deps folder> <uvicorn arguments...>")
        return 2
    site.addsitedir(sys.argv[1])
    sys.argv = ["uvicorn", *sys.argv[2:]]
    runpy.run_module("uvicorn", run_name="__main__", alter_sys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
