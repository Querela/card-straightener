# Which files does a Python program really open?

An audit hook records every file that a Python process opens, every module it imports and every program it starts, without changing the program. Used in [plan 46](../plans/46-test-runs.md) to check that `run_tests.py --changed` chooses every test that depends on a changed file.

## How it works

1. **`sitecustomize` gets the code in.** At startup, Python tries to import a module of this name. With its folder in `PYTHONPATH`, it runs before the program itself. Child processes inherit the variable, so Python processes that the program starts are recorded too.
2. **`sys.addaudithook` watches.** Since Python 3.8 ([PEP 578](https://peps.python.org/pep-0578/)), the interpreter reports certain actions as events, and calls the hook with the name and arguments of each.

| Event | Recorded as | Meaning |
| --- | --- | --- |
| `open`, `os.listdir`, `os.scandir` | `O path` | a file or folder was opened |
| `import` | `M module` | a module was imported |
| `subprocess.Popen` | `P command` | a program was started |

## The hook

Save as `sitecustomize.py` in an empty folder outside the project, and adjust `ROOT` and `PACKAGE`:

```python
import os
import sys

ROOT = "/path/to/card-straightener/"
PACKAGE = "card_straightener"
OUT = os.environ.get("AUDIT_OUT")

if OUT:
    # opened once, before the hook: os.write raises no further "open" event
    fd = os.open(OUT, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    seen = set()

    def note(kind, text):
        if (kind, text) not in seen:
            seen.add((kind, text))
            os.write(fd, f"{kind} {text}\n".encode())

    def hook(event, args):
        if event in ("open", "os.listdir", "os.scandir") and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.path.abspath(os.fsdecode(args[0]))
            if path.startswith(ROOT) and "/.venv/" not in path and "__pycache__" not in path:
                note("O", path[len(ROOT):])
        elif event == "import" and args[0].startswith(PACKAGE):
            note("M", args[0])
        elif event == "subprocess.Popen":
            note("P", " ".join(map(str, args[1])).replace("\n", " ")[:150])

    sys.addaudithook(hook)
```

## Use

```bash
# one test file; the list is in /tmp/audit.txt afterwards
AUDIT_OUT=/tmp/audit.txt PYTHONPATH=/path/to/hook PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q tests/python/test_bleed.py
sort -u /tmp/audit.txt
```

Without `AUDIT_OUT` the hook does nothing. The file is appended to, so delete it before a new run.

## Limits

- **Python only.** Of Node and other programs, only the start is recorded.
- **Not what C code opens itself:** `cv2.imread`, for example, raises no event.
- **Opened does not mean needed.** `test_borders` and `test_icons` seemed to use every module, but only pack the sources into a zip.
- A hook cannot be removed while its process runs. It ends with the process.
- A `sitecustomize` that the environment already has is hidden by this one.