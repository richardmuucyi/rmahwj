"""Read skills out of git repositories, fetching only the files that are needed."""
import hashlib
import os
import re
import shutil
import threading

from .common import Problem, home, run, version_key

URL = re.compile(r"^(https://|ssh://|file://|[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+:|/|[A-Za-z]:[\\/])")


class Repo:
    _all, _guard = {}, threading.Lock()

    @classmethod
    def get(cls, url):
        if not isinstance(url, str) or not URL.match(url):
            raise Problem("%r is not a repository address (https://, ssh, or a local path)" % (url,))
        with cls._guard:
            return cls._all.setdefault(url, cls(url))

    def __init__(self, url):
        self.url = url
        slug = re.sub(r"[^A-Za-z0-9]+", "-", re.sub(r"\.git$", "", url)).strip("-")[-50:]
        self.dir = home() / "cache" / ("%s-%s.git" % (slug, hashlib.sha256(url.encode()).hexdigest()[:8]))
        self.lock, self.fresh, self.error = threading.Lock(), False, None

    def git(self, *args, **kw):
        # No password prompt, and none of the transports that can start a program (ext::).
        env = {"GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "https:ssh:file"}
        env.update(kw.pop("env", {}))
        if "GIT_SSH_COMMAND" not in os.environ:
            env["GIT_SSH_COMMAND"] = "ssh -oBatchMode=yes"
        return run(["git", "--git-dir", str(self.dir)] + list(args), env=env, **kw)

    def refresh(self):
        """Clone or fetch, once per run. A failure is remembered, so 28 skills from one repo wait once."""
        with self.lock:
            if self.error:
                raise Problem(self.error)
            if self.fresh:
                return self
            if self.dir.exists():
                r = self.git("fetch", "-q", "--force", "--prune", "--filter=blob:none", "origin",
                             "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*", timeout=180)
            else:
                tmp = self.dir.with_suffix(".part")
                shutil.rmtree(str(tmp), ignore_errors=True)
                self.dir.parent.mkdir(parents=True, exist_ok=True)
                r = self.git("clone", "-q", "--bare", "--filter=blob:none", "--", self.url, str(tmp), timeout=300)
                if r.ok:
                    os.replace(str(tmp), str(self.dir))
                else:
                    shutil.rmtree(str(tmp), ignore_errors=True)
            if not r.ok:
                self.error = "%s: %s" % (self.url, r.why())
                raise Problem(self.error)
            self.fresh = True
            return self

    def resolve(self, ref=None):
        """The commit a source follows: a branch, a tag, a commit, "latest-tag", or the default branch."""
        if ref == "latest-tag":
            tags = [t for t in self.git("tag", "-l").out.split() if re.match(r"^\D{0,20}\d+(\.\d+)+$", t)]
            if not tags:
                raise Problem("%s has no version tags" % self.url)
            ref = max(tags, key=version_key)
        names = ["refs/heads/" + ref, "refs/tags/" + ref, ref] if ref else ["HEAD"]
        for n in names:
            r = self.git("rev-parse", "-q", "--verify", "--end-of-options", n + "^{commit}")
            if r.ok:
                return r.out.strip()
        if not ref:
            m = re.search(r"ref: refs/heads/(\S+)\s+HEAD", self.git("ls-remote", "--symref", "origin", "HEAD").out)
            if m:
                self.git("symbolic-ref", "HEAD", "refs/heads/" + m.group(1))
                return self.resolve(m.group(1))
        raise Problem("%s has no branch, tag or commit named %s" % (self.url, ref or "HEAD"))

    def tree(self, commit, path):
        """{relative path: (mode, blob id)} of a skill folder. A path to one file stands for its SKILL.md."""
        path = path.strip("/")
        spec = "%s:%s" % (commit, path)
        kind = self.git("cat-file", "-t", spec).out.strip()
        if kind == "blob":
            return {"SKILL.md": ("100644", self.git("rev-parse", spec).out.strip())}
        if kind != "tree":
            raise Problem("%s has no %s at %s; the skill may have moved" % (self.url, path or "/", commit[:8]))
        r = self.git("ls-tree", "-r", "-z", spec)
        if not r.ok:
            raise Problem("%s: %s" % (self.url, r.why()))
        out = {}
        for line in r.out.split("\0"):
            if line:
                meta, name = line.split("\t", 1)
                mode, _, oid = meta.split()
                out[name] = (mode, oid)
        return out

    def blobs(self, oids):
        """{blob id: bytes}, fetching the missing ones in one request rather than one request each."""
        oids = sorted(set(oids))
        if not oids:
            return {}
        feed = ("\n".join(oids) + "\n").encode()
        probe = self.git("cat-file", "--batch-check", data=feed, env={"GIT_NO_LAZY_FETCH": "1"}, timeout=120)
        missing = [l.split()[0] for l in probe.out.splitlines() if l.endswith(" missing")]
        with self.lock:
            for i in range(0, len(missing), 400):
                self.git("fetch", "-q", "--no-tags", "--no-write-fetch-head", "--filter=blob:none", "origin",
                         *missing[i:i + 400], timeout=180)
        r = self.git("cat-file", "--batch", data=feed, binary=True, timeout=180)
        out, buf, pos = {}, r.out, 0
        while pos < len(buf):
            end = buf.index(b"\n", pos)
            head = buf[pos:end].split()
            if len(head) != 3:
                raise Problem("%s: could not read file %s" % (self.url, head[0].decode()[:12]))
            size = int(head[2])
            out[head[0].decode()] = buf[end + 1:end + 1 + size]
            pos = end + 1 + size + 1
        if len(out) != len(oids):
            raise Problem("%s: %s" % (self.url, r.why() if not r.ok else "some files could not be read"))
        return out

    def history(self, commit, path):
        """{relative path: [(blob id, commit), ...]}, newest first: every version each file has had."""
        path = path.strip("/")
        single = self.git("cat-file", "-t", "%s:%s" % (commit, path)).out.strip() == "blob"
        r = self.git("log", "-m", "--raw", "--no-abbrev", "--no-renames", "-z", "--format=%x01%H", commit, "--",
                     path or ".", timeout=180)
        out, at, meta = {}, None, None
        for tok in r.out.split("\0"):
            tok = tok.lstrip("\n")
            if tok.startswith("\x01"):
                at, tok = tok[1:41], tok[41:].lstrip("\n")
            if tok.startswith(":"):
                meta = tok.split()
            elif tok and meta:
                name = "SKILL.md" if single else tok[len(path) + 1:] if path else tok
                if set(meta[3]) != {"0"} and all(meta[3] != o for o, _ in out.get(name, [])):
                    out.setdefault(name, []).append((meta[3], at))
                meta = None
        return out

    def skill_paths(self, commit):
        """{skill folder name: [paths in the repo]} for every SKILL.md, the shortest path first."""
        out = {}
        for f in self.git("ls-tree", "-r", "-z", "--name-only", commit).out.split("\0"):
            if f == "SKILL.md" or f.endswith("/SKILL.md"):
                p = f[:-9]
                out.setdefault(p.rsplit("/", 1)[-1] if p else "", []).append(p)
        return {n: sorted(ps, key=lambda p: (p.count("/"), p)) for n, ps in out.items()}


def blob_id(data, like=""):
    """The name git gives this content, to recognise an old version without downloading it."""
    h = hashlib.sha256 if len(like) == 64 else hashlib.sha1
    return h(b"blob %d\0" % len(data) + data).hexdigest()
