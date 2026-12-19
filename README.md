# y-lib-index

The registry of y-- libraries. `yenv install <name>` looks the name up here, finds the git repository and the
version, builds (C++) or copies (`.ymm`) the library, and puts it where `import` and the strict checker find it.

The index is only data: one file per library in `libs/`, no code of the libraries.

## Format

`libs/<name>.json`:

```json
{
  "name": "json",
  "description": "JSON, CBOR, BSON and other binary formats.",
  "repo": "https://github.com/phdgamer0/y-lib-json",
  "kind": "cpp",
  "versions": {
    "0.1.0": { "tag": "v0.1.0", "commit": "<40 character sha the tag points at>", "abi": [1] }
  }
}
```

| key | meaning |
| --- | --- |
| `name` | lower case letters, digits, `-`, `_`; the file is `libs/<name>.json` |
| `description` | one line, at most 200 characters |
| `repo` | public `https://` git URL |
| `kind` | `cpp` (built with the library kit, `liby-<name>.so`) or `ymm` (a pure y-- library, `.ymm` files) |
| `modules` | optional: the module names the library provides (`["Http", "Socket"]`), when they are not the library name in another case. `yenv` uses it to find the library for an `import Http` in a project; the check requires `ylib.json` to describe each one |
| `versions` | version `x.y.z` to `tag`, `commit` (the full sha the tag points at) and `abi`: the ABI versions of ymm it works with (`include/ylang/abi.hpp`, `YLANG_ABI_VERSION`; for a `ymm` library the ABI does not matter, list `[1]`) |

The repository must have `ylib.json` in its root at that tag. It is the library manifest:

```json
{ "name": "json", "version": "0.1.0", "kind": "cpp", "entry": "liby-json.so", "abi": 1, "dependencies": {} }
```

`name` is the library name (same as the index name, case does not matter), `version` equals the version key,
`kind` equals the index `kind`, `entry` is the library file (`.ymm` file for `ymm` libraries; a library that builds
several modules lists them in `modules: [{"module": "Http", "entry": "liby-http.so"}, ...]`), `abi` is the ABI the
signatures were written for, `dependencies` maps other library names to version requirements. A C++ library built
with `y-lib-kit` writes the manifest itself, with all its signatures: run a program that imports it with
`YMM_LIB_DESCRIBE=<folder>` and copy `<folder>/ylib.json` to the repository. See the library kit README.

## Submit a library

1. Put `ylib.json` in the root of your repository, commit it, and tag the release (`git tag v0.1.0 && git push origin v0.1.0`).
2. Check it: `yenv submit <your library folder>` validates the manifest and prints the index entry.
3. Fork this repository, add `libs/<name>.json` (or add a version to your existing file), open a pull request.
   The check (`tools/validate.py --network`) must pass: schema, the repository answers, the tag exists and points at
   `commit`, `ylib.json` at the tag matches the entry.
4. A new version is another pull request that adds a key to `versions`. Do not change or delete a published version:
   the tag and commit of a version are what people installed.

Run the check yourself: `python3 tools/validate.py --network libs/<name>.json` (without `--network` only the schema).

## Using it

`yenv install json`, `yenv install json@0.1.0`, `yenv install <git URL>` (a library that is not in the index).
Yenv keeps a clone of this repository in `~/.yenv/index`. `YENV_INDEX_URL` points it at another copy.
