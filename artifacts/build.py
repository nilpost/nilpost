#!/usr/bin/env python3
"""Build the Claude artifact copy of each public project from its GitHub source, and check sync.

  python3 artifacts/build.py check          compare GitHub, website and artifact for every project
  python3 artifacts/build.py build [id ...]  build into artifacts/.out/<id>, ready to publish

published.json records the commit each artifact was last published from. Needs git, npm and
Node 22+. Nothing here publishes: see README.md.
"""
import hashlib, html, json, os, re, shutil, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE, OUT = HERE / ".cache", HERE / ".out"
PROJECTS = json.loads((HERE / "projects.json").read_text())
PUBLISHED = json.loads((HERE / "published.json").read_text()) if (HERE / "published.json").exists() else {}
# Everything the artifact depends on besides the project itself. Raise BUILD_VERSION when a
# change to this script alters what it builds.
BUILD_VERSION = b"1"
TOOLING = ["shim.js", "shim.css"]


def run(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"{' '.join(cmd)} failed:\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
    return r.stdout.strip()


def head(repo):
    return run("git", "ls-remote", f"https://github.com/{repo}.git", "HEAD").split()[0]


def recipe(p):
    h = hashlib.sha256(json.dumps(p, sort_keys=True).encode())
    h.update(BUILD_VERSION)
    for f in TOOLING + (["stringsense.tsx"] if p["kind"] == "stringsense" else []) + [f"thumbs/{p['id']}.png"]:
        if (HERE / f).exists():
            h.update((HERE / f).read_bytes())
    return h.hexdigest()[:12]


def checkout(p):
    d = CACHE / p["id"]
    if not d.exists():
        run("git", "clone", "-q", "--depth", "1", f"https://github.com/{p['repo']}.git", str(d))
    else:
        run("git", "fetch", "-q", "--depth", "1", "origin", "HEAD", cwd=d)
        run("git", "reset", "-q", "--hard", "FETCH_HEAD", cwd=d)
    return d, run("git", "rev-parse", "HEAD", cwd=d)


def npm_install(d):
    lock = hashlib.sha256((d / "package-lock.json").read_bytes()).hexdigest()
    mark = d / "node_modules/.lock-hash"
    if not mark.exists() or mark.read_text() != lock:
        run("npm", "ci", "--no-audit", "--no-fund", cwd=d)
        mark.write_text(lock)


def sub(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"expected exactly one {old[:70]!r}, found {text.count(old)}; the app changed, update build.py")
    return text.replace(old, new)


def build(p):
    src, sha = checkout(p)
    out = OUT / p["id"]
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    if p["kind"] == "static":
        for f in p["files"]:
            s = src / p["root"] / f
            shutil.copytree(s, out / f) if s.is_dir() else shutil.copy(s, out / f)
    elif p["kind"] == "vite":
        npm_install(src)
        run("npx", "vite", "build", "--base", "./", "--outDir", str(out), "--emptyOutDir", cwd=src)
    elif p["kind"] == "stringsense":
        stringsense(src, out)
    page = (out / "index.html").read_text()
    if p["id"] == "home-layout-studio":
        # The artifact host sets its own content security policy; the app's stricter one blocks the host's scripts.
        page, n = re.subn(r'\s*<meta http-equiv="Content-Security-Policy"[^>]*>', "", page)
        page, m = re.subn(r'\s*<p class="fine"><a href="recovery\.html".*?</p>', "", page)
        if (n, m) != (1, 1):
            raise SystemExit("home-layout-studio changed, update build.py")
    e = lambda s: html.escape(s, quote=True)
    page, n = re.subn(r"(<title>)(.*?)(</title>)", lambda m: f"""<title>{e(p['title'])}</title>
<meta name="claude:search" content="{e(p['search'])}">
<link rel="artifact-thumbnail" href="thumb.png">
<meta name="source-commit" content="{p['repo']}@{sha}">
<link rel="stylesheet" href="shim.css">
<script src="shim.js"></script>""", page, count=1, flags=re.S)
    if n != 1:
        raise SystemExit("no <title> in the page")
    if 'name="description"' not in page:
        page = page.replace('<meta name="claude:search"', f'<meta name="description" content="{e(p["about"])}">\n<meta name="claude:search"', 1)
    live = f' <a href="{e(p["live"])}" target="_blank" rel="noopener">Website</a>' if p["live"] else ""
    foot = f'<div id="artifact-about">{e(p["about"])}{live} <a href="https://github.com/{p["repo"]}" target="_blank" rel="noopener">Source on GitHub</a></div>\n'
    i = page.rindex("</body>")
    page = page[:i] + foot + page[i:]
    (out / "index.html").write_text(page)
    for f in ("shim.js", "shim.css"):
        shutil.copy(HERE / f, out / f)
    shutil.copy(HERE / "thumbs" / f"{p['id']}.png", out / "thumb.png")
    return {"id": p["id"], "commit": sha, "recipe": recipe(p), "files": sorted(str(f.relative_to(out)) for f in out.rglob("*") if f.is_file())}


def stringsense(src, out):
    """The site renders on a Worker. The artifact renders the same components in the browser."""
    npm_install(src)
    app = src / ".artifact"
    shutil.rmtree(app, ignore_errors=True)
    app.mkdir()
    shutil.copy(HERE / "stringsense.tsx", app / "main.tsx")
    # Languages are separate pages on the site; in the artifact they switch in place.
    f = src / "components/string-sense.tsx"
    f.write_text(sub(f.read_text(), "window.location.assign(`/${value}`);", "setLocale(value);"))
    f = src / "components/feedback/feedback-dialog.tsx"
    f.write_text(sub(f.read_text(), "pageUrl: window.location.href", 'pageUrl: "Claude artifact"'))
    (app / "index.html").write_text("""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>StringSense</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@100..900&family=Geist+Mono:wght@100..900&display=swap">
<style>body{--font-geist-sans:"Geist",sans-serif;--font-geist-mono:"Geist Mono",monospace}</style>
</head>
<body>
<div id="root"></div>
<script type="module" src="./main.tsx"></script>
</body>
</html>
""")
    (app / "vite.config.mjs").write_text(f"""import react from "@vitejs/plugin-react";
export default {{ root: {json.dumps(str(app))}, base: "./", plugins: [react()], publicDir: false,
  resolve: {{ alias: {{ "@": {json.dumps(str(src))} }} }}, build: {{ outDir: {json.dumps(str(out))}, emptyOutDir: true }} }};
""")
    run("npx", "vite", "build", "--config", str(app / "vite.config.mjs"), cwd=src)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 sync-check"})
    return urllib.request.urlopen(req, timeout=20).read()


def without_beacon(page):
    """Cloudflare adds its analytics script to pages it serves to browsers. That is not a code change."""
    page = re.sub(rb"\s*(<!-- Cloudflare.*?-->)?\s*<script[^>]*static\.cloudflareinsights\.com[^>]*></script>\s*(<!-- End.*?-->)?", b"", page)
    return re.sub(rb"\s+(?=</body>)", b"", page).strip()


def website(p, sha):
    """Does the public website serve the same code as GitHub?"""
    if not p["live"]:
        return "no website"
    if p["kind"] == "static":
        same = without_beacon(get(p["live"])) == without_beacon(get(f"https://raw.githubusercontent.com/{p['repo']}/{sha}/{p['root']}/index.html".replace("/./", "/")))
        return "in sync" if same else f"DIFFERENT ({p['deploy']})"
    if p.get("twin"):
        # The website deploys from a private repo, so compare the code folders by git tree id.
        def trees(repo):
            r = subprocess.run(["gh", "api", f"repos/{repo}/git/trees/HEAD"], capture_output=True, text=True)
            return {t["path"]: t["sha"] for t in json.loads(r.stdout)["tree"]} if r.returncode == 0 else None
        a, b = trees(p["repo"]), trees(p["twin"])
        if not a or not b:
            return "not checked (needs gh signed in as the owner)"
        diff = [k for k in ("app", "components", "lib", "i18n", "public", "worker", "package-lock.json") if a.get(k) != b.get(k)]
        return "source in sync" if not diff else f"DIFFERENT source: {', '.join(diff)} ({p['deploy']})"
    r = subprocess.run(["gh", "run", "list", "-R", p["repo"], "-w", "deploy-cloudflare.yml", "-s", "success", "-L", "1", "--json", "headSha"], capture_output=True, text=True)
    if r.returncode or not json.loads(r.stdout or "[]"):
        return "not checked"
    deployed = json.loads(r.stdout)[0]["headSha"]
    if deployed == sha:
        return "in sync"
    c = subprocess.run(["gh", "api", f"repos/{p['repo']}/compare/{deployed}...{sha}", "--jq", ".files[].filename"], capture_output=True, text=True)
    code = [f for f in c.stdout.split() if not (f.endswith(".md") or f.startswith("docs/"))]
    return "in sync" if c.returncode == 0 and not code else f"BEHIND ({p['deploy']})"


def check(p):
    sha, pub = head(p["repo"]), PUBLISHED.get(p["id"], {})
    if not pub:
        art = "NOT PUBLISHED"
    elif pub["commit"] != sha:
        art = f"BEHIND (built from {pub['commit'][:7]})"
    else:
        art = "in sync" if pub["recipe"] == recipe(p) else "NEEDS REBUILD (artifact setup changed)"
    return f"{p['id']:20} GitHub {sha[:7]}  website: {website(p, sha):18}  artifact: {art}"


if __name__ == "__main__":
    cmd, ids = (sys.argv[1] if len(sys.argv) > 1 else "check"), sys.argv[2:]
    chosen = [p for p in PROJECTS if not ids or p["id"] in ids]
    if unknown := set(ids) - {p["id"] for p in chosen}:
        raise SystemExit(f"unknown project: {', '.join(unknown)}")
    with ThreadPoolExecutor(3) as ex:
        if cmd == "check":
            lines = list(ex.map(check, chosen))
            print("\n".join(lines))
            sys.exit(any(re.search(r"DIFFERENT|BEHIND|NEEDS|NOT PUB", l) for l in lines))
        elif cmd == "build":
            built = list(ex.map(build, chosen))
            (OUT / "built.json").write_text(json.dumps(built, indent=1))
            for b in built:
                print(b["id"], b["commit"][:7], len(b["files"]), "files")
        else:
            raise SystemExit(__doc__)
