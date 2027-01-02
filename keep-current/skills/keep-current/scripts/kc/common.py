"""Paths, processes, versions and small file helpers shared by every part of keep-current."""
import contextlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path


WINDOWS = os.name == "nt"


class Problem(Exception):
    """Something the user has to know or decide. Printed as one plain message, without a traceback."""


def claude_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser()


def home():
    return Path(os.environ.get("KEEP_CURRENT_HOME") or claude_dir() / "keep-current").expanduser()


def skills_dir():
    return Path(os.environ.get("KEEP_CURRENT_SKILLS") or claude_dir() / "skills").expanduser()


class Result:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err

    @property
    def ok(self):
        return self.code == 0

    def why(self):
        """The last line that says something, for a one-line reason."""
        lines = [l.strip() for l in (self.err + "\n" + self.out).splitlines() if l.strip()]
        fatal = [l for l in lines if re.search(r"fatal|error|denied|failed|refused|not found|timed out", l, re.I)]
        return (fatal or lines or ["exit code %s" % self.code])[-1][:300]


def run(argv, timeout=60, env=None, cwd=None, data=None, binary=False):
    """Run a program without a shell and without a terminal to prompt on. Never raises for a failing program."""
    exe = shutil.which(argv[0], path=(env or {}).get("PATH"))
    if not exe:
        return Result(127, b"" if binary else "", "%s: command not found" % argv[0])
    full = dict(os.environ, **(env or {}))
    feed = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
    try:
        p = subprocess.run([exe] + [str(a) for a in argv[1:]], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, env=full, cwd=cwd, **feed)
    except subprocess.TimeoutExpired:
        return Result(124, b"" if binary else "", "%s timed out after %s s" % (argv[0], timeout))
    except OSError as e:
        return Result(126, b"" if binary else "", "%s: %s" % (argv[0], e))
    err = p.stderr.decode("utf-8", "replace")
    return Result(p.returncode, p.stdout if binary else p.stdout.decode("utf-8", "replace"), err)


def is_link(path):
    """A symbolic link, or a Windows junction: a link to a folder that Path.is_symlink does not call one."""
    try:
        s = os.lstat(str(path))
    except OSError:
        return False
    return stat.S_ISLNK(s.st_mode) or WINDOWS and s.st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT


def can_run(path):
    """Whether a file is a program. Windows goes by the ending of its name, and calls every file executable."""
    if WINDOWS:
        return Path(path).suffix.lower() in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";")
    return os.access(str(path), os.X_OK)


def remove(path):
    """Delete a folder if it is there. Git marks its files read-only, and Windows keeps those until the mark is off."""
    def again(delete, p, _):
        if WINDOWS:
            with contextlib.suppress(OSError):
                os.chmod(p, stat.S_IWRITE)
                delete(p)
    shutil.rmtree(str(path), onerror=again)


def delete(path):
    """Delete a file. Windows keeps a read-only one until that mark is off; other systems do not ask."""
    if WINDOWS:
        os.chmod(str(path), stat.S_IWRITE)
    os.unlink(str(path))


def replace(new, old):
    """os.replace, which on Windows needs two things more: a read-only file must lose that mark first, and a virus
    scanner can hold a fresh file for a moment."""
    marked = WINDOWS and os.path.isfile(str(old)) and not os.access(str(old), os.W_OK)
    if marked:
        os.chmod(str(old), stat.S_IWRITE)
    for wait in (0.05, 0.1, 0.2, 0.4, None):
        try:
            return os.replace(str(new), str(old))
        except PermissionError:
            if not WINDOWS or wait is None:
                if marked:
                    os.chmod(str(old), stat.S_IREAD)
                raise
            time.sleep(wait)


def write_bytes(path, data, executable=None):
    """Write a file so that a reader sees the old text or the new one, never half of it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".keep-current-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o644
        if executable is not None:
            mode = mode | 0o111 if executable else mode & ~0o111
        os.chmod(tmp, mode)
        replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            delete(tmp)
        raise


def write_json(path, value):
    write_bytes(path, (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=False) + "\n").encode("utf-8"))


def read_json(path, default):
    path = Path(path)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Problem("%s is not valid JSON (%s). Fix it by hand; nothing was changed." % (path, e))


@contextlib.contextmanager
def lock():
    """One writer at a time: two Claude sessions must not update the same things together."""
    try:
        home().mkdir(parents=True, exist_ok=True)
        d = home() / "lock"
        for attempt in (1, 2):
            try:
                d.mkdir()
                break
            except FileExistsError:
                age = time.time() - d.stat().st_mtime
                if attempt == 1 and age > 1800:
                    shutil.rmtree(str(d), ignore_errors=True)
                    continue
                raise Problem("Another keep-current run is changing things (lock %s, %d s old). Wait for it, or delete "
                              "that folder if no run is alive." % (d, age))
    except PermissionError as e:
        raise Problem("Cannot write to %s (%s). If Claude Code's sandbox is on, run this command outside it."
                      % (home(), e.strerror))
    try:
        yield
    finally:
        shutil.rmtree(str(d), ignore_errors=True)


VERSION = re.compile(r"\d+(?:\.\d+)+(?:-[0-9A-Za-z.]+)?(?:_\d+)?")


def find_version(text):
    m = VERSION.search(text or "")
    return m.group(0) if m else None


def version_key(v):
    """Order versions: numbers first, a pre-release before its release, a Homebrew revision (_1) after it."""
    m = re.match(r"[^\d]*(\d+(?:\.\d+)*)(-[0-9A-Za-z.]+)?(?:_(\d+))?", v or "")
    if not m:
        return None
    nums = [int(x) for x in m.group(1).split(".")]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    pre = tuple(int(x) if x.isdigit() else -1 for x in re.findall(r"\d+|[A-Za-z]+", m.group(2) or ""))
    return (tuple(nums), 0 if m.group(2) else 1, pre, int(m.group(3) or 0))


def is_newer(a, b):
    """True when version a is newer than b; False when it is not, or when either cannot be read."""
    ka, kb = version_key(a), version_key(b)
    return bool(ka and kb and ka > kb)


UNREACHED = " (no network, or the Bash sandbox blocks it)"


def fetch_json(url, timeout=25):
    """Read JSON over HTTPS. curl first: it uses the system's certificates, which Python often does not."""
    if shutil.which("curl"):
        r = run(["curl", "-fsSL", "--proto", "=https", "-m", str(timeout), "-A", "keep-current-skill", url], timeout + 5)
        if not r.ok:
            raise Problem("%s: %s%s" % (url, r.why(), UNREACHED if r.code in (5, 6, 7, 28, 56) else ""))
        text = r.out
    else:
        import urllib.request
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "keep-current-skill"})
            with urllib.request.urlopen(req, timeout=timeout) as f:
                text = f.read().decode("utf-8")
        except OSError as e:
            raise Problem("%s: %s%s" % (url, e, UNREACHED))
    try:
        return json.loads(text)
    except ValueError:
        raise Problem("%s did not answer with JSON" % url)


CONFIG_HELP = "see references/sources.md"


def load_config():
    c = read_json(home() / "sources.json", {})
    if not isinstance(c, dict):
        raise Problem("sources.json must hold an object; %s" % CONFIG_HELP)
    c.setdefault("version", 1)
    c.setdefault("ignore", [])
    c.setdefault("skills", {})
    c.setdefault("clis", {})
    c.setdefault("plugins", {})
    return c


def save_config(c):
    write_json(home() / "sources.json", c)
