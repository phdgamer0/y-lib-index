#!/usr/bin/env python3
"""Validate the entries of the y-- library index.

usage: tools/validate.py [--network] [--allow-local] [libs/name.json ...]   (default: every file in libs/)

Checks the schema of each entry. With --network it also checks, for every version, that the repository answers,
that the tag exists and points at the recorded commit, and that ylib.json at that tag matches the entry.
--allow-local accepts file:// repository URLs (tests of yenv only; the public index uses https).
Exit status 0 when every entry is valid.
"""
import json, os, re, subprocess, sys, tempfile

NAME = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?$")
SHA = re.compile(r"^[0-9a-f]{40}$")
KEYS = {"name", "description", "repo", "kind", "modules", "versions"}
MODULE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
VKEYS = {"tag", "commit", "abi"}


def check_schema(path, e, allow_local):
    errs = []
    base = os.path.basename(path)
    if not isinstance(e, dict):
        return [f"{base}: not a JSON object"]
    for k in e:
        if k not in KEYS:
            errs.append(f"{base}: unknown key '{k}'")
    name = e.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        errs.append(f"{base}: 'name' must be lower case letters, digits, '-' or '_', starting with a letter")
    elif base != name + ".json":
        errs.append(f"{base}: the file must be named {name}.json")
    if not isinstance(e.get("description"), str) or not e["description"].strip() or len(e["description"]) > 200:
        errs.append(f"{base}: 'description' must be a non-empty string of at most 200 characters")
    repo = e.get("repo")
    ok_url = isinstance(repo, str) and (repo.startswith("https://") or (allow_local and repo.startswith("file://")))
    if not ok_url or any(c in repo for c in " \t\n\"'`$;|&<>\\"):
        errs.append(f"{base}: 'repo' must be an https:// git URL")
    if e.get("kind") not in ("cpp", "ymm"):
        errs.append(f"{base}: 'kind' must be \"cpp\" or \"ymm\"")
    mods = e.get("modules")
    if mods is not None and (not isinstance(mods, list) or not mods or not all(isinstance(m, str) and MODULE.match(m) for m in mods)):
        errs.append(f"{base}: 'modules' must be a list of module names (the names after `import`)")
    vs = e.get("versions")
    if not isinstance(vs, dict) or not vs:
        errs.append(f"{base}: 'versions' must be an object with at least one version")
        return errs
    for v, d in vs.items():
        if not SEMVER.match(v):
            errs.append(f"{base}: version '{v}' is not x.y.z")
        if not isinstance(d, dict):
            errs.append(f"{base}: version {v} must be an object")
            continue
        for k in d:
            if k not in VKEYS:
                errs.append(f"{base}: version {v}: unknown key '{k}'")
        tag = d.get("tag")
        if not isinstance(tag, str) or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$", tag or ""):
            errs.append(f"{base}: version {v}: 'tag' must be a git tag name")
        if not isinstance(d.get("commit"), str) or not SHA.match(d["commit"]):
            errs.append(f"{base}: version {v}: 'commit' must be the full 40 character sha the tag points at")
        abi = d.get("abi")
        if not isinstance(abi, list) or not abi or not all(isinstance(a, int) and not isinstance(a, bool) and a >= 1 for a in abi):
            errs.append(f"{base}: version {v}: 'abi' must be a list of ABI versions (integers, 1 or more)")
    return errs


def git(*a, cwd=None):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, timeout=120)


def check_network(path, e):
    errs = []
    base = os.path.basename(path)
    repo = e["repo"]
    for v, d in e["versions"].items():
        tag = d["tag"]
        r = git("ls-remote", "--", repo, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}")
        if r.returncode != 0:
            errs.append(f"{base}: version {v}: cannot reach {repo}: {r.stderr.strip()[:200]}")
            break
        shas = {}
        for line in r.stdout.splitlines():
            sha, ref = line.split()
            shas[ref] = sha
        got = shas.get(f"refs/tags/{tag}^{{}}") or shas.get(f"refs/tags/{tag}")
        if not got:
            errs.append(f"{base}: version {v}: tag '{tag}' does not exist in {repo}")
            continue
        if got != d["commit"]:
            errs.append(f"{base}: version {v}: tag '{tag}' points at {got}, the entry says {d['commit']}")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            r = git("clone", "--quiet", "--depth", "1", "--branch", tag, "--", repo, tmp + "/src")
            if r.returncode != 0:
                errs.append(f"{base}: version {v}: cannot clone tag {tag}: {r.stderr.strip()[:200]}")
                continue
            mp = tmp + "/src/ylib.json"
            if not os.path.isfile(mp):
                errs.append(f"{base}: version {v}: no ylib.json at tag {tag}")
                continue
            try:
                m = json.load(open(mp))
            except ValueError as ex:
                errs.append(f"{base}: version {v}: ylib.json at tag {tag} is not valid JSON ({ex})")
                continue
            errs += [f"{base}: version {v}: {x}" for x in check_manifest(m, e["name"], e["kind"], v, d["abi"], e.get("modules"))]
    return errs


def check_manifest(m, index_name, kind, version, abis, modules=None):
    """What a ylib.json must say (the same check yenv submit runs)."""
    errs = []
    if not isinstance(m, dict):
        return ["ylib.json is not a JSON object"]
    n = m.get("name")
    if not isinstance(n, str) or n.lower() != index_name:
        errs.append(f"ylib.json 'name' is {n!r}, the index name is {index_name!r} (case does not matter)")
    if m.get("version") != version:
        errs.append(f"ylib.json 'version' is {m.get('version')!r}, expected {version!r}")
    if m.get("kind") != kind:
        errs.append(f"ylib.json 'kind' is {m.get('kind')!r}, expected {kind!r}")
    if kind == "cpp":
        if m.get("abi") not in abis:
            errs.append(f"ylib.json 'abi' is {m.get('abi')!r}, not in the entry's list {abis}")
    if not (isinstance(m.get("entry"), str) and m["entry"]) and not (isinstance(m.get("modules"), list) and m["modules"]):
        errs.append("ylib.json needs 'entry' (the library file) or a 'modules' list")
    if modules:
        have = {x.get("module") for x in m.get("modules", []) if isinstance(x, dict)} if isinstance(m.get("modules"), list) else set()
        if isinstance(m.get("module"), str):
            have.add(m["module"])
        for x in modules:
            if x not in have:
                errs.append(f"ylib.json does not describe the module {x!r} the entry lists")
    if not isinstance(m.get("dependencies", {}), dict):
        errs.append("ylib.json 'dependencies' must be an object")
    return errs


def main(argv):
    net = "--network" in argv
    local = "--allow-local" in argv
    files = [a for a in argv if not a.startswith("--")]
    here = os.path.dirname(os.path.abspath(__file__))
    if not files:
        d = os.path.join(here, "..", "libs")
        files = sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))
    errs, names = [], {}
    for f in files:
        try:
            e = json.load(open(f))
        except ValueError as ex:
            errs.append(f"{os.path.basename(f)}: not valid JSON ({ex})")
            continue
        es = check_schema(f, e, local)
        errs += es
        if not es:
            if e["name"] in names:
                errs.append(f"{e['name']}: listed twice")
            names[e["name"]] = f
            if net:
                errs += check_network(f, e)
    for x in errs:
        print("error:", x)
    print(f"{len(files)} entr{'y' if len(files) == 1 else 'ies'} checked, {len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
