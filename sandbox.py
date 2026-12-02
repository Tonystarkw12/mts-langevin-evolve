"""Sandbox / integrity controls for candidate programs.

Threat model
------------
The candidate is a program written by an LLM during evolution. The harm we
must prevent is a candidate that **special-cases this benchmark** instead of
being a generic integrator -- e.g. one that reads the reference data off disk
and replays it, or that hard-codes the scenario constants and tunes itself to
them.

This is *not* an adversarial-human setting, so the controls below are a mix of
**prevention** and **detection**, applied together:

1. **Import blocking** (prevention)
   The benchmark directory is removed from ``sys.path`` before the candidate
   module is loaded, so ``import md_system`` fails outright.

2. **Static source screen** (detection)
   The candidate's source is scanned for the patterns that would let it reach
   outside its own sandbox: file I/O, directory listing, dynamic imports of
   non-numeric modules, and references to the benchmark's own modules. A
   candidate that trips the screen is scored 0 -- it does not get a chance to
   "try and see".

3. **Opaque, per-session reference directory** (prevention)
   The ground truth lives in ``.refdata/ref_<random hex>/``. The token is
   generated fresh by ``make_reference.py`` and is not derivable from the
   repository, so it cannot be guessed from published source.

4. **Scenario diversity + blind holdout** (the real defence)
   Even a candidate that somehow learned the constants would be scored on
   three scenarios with different ``omega_f``, ``lam`` and ``eps_nc``, one of
   which (``S3_stiff``) never enters ``combined_score``. A hard-coded scheme
   tuned to S1 alone degrades on S2 and S3. This is the control that actually
   protects the *scientific* claim -- the others only protect the plumbing.

Why not Landlock / mount namespaces
-----------------------------------
Landlock was the first choice, but it is **unusable in this environment**:
the agent harness already runs inside a Landlock domain, so
``landlock_restrict_self`` returns ``EPERM`` (a process may only restrict
itself to a subset of the access its enclosing domain already grants).
``unshare --user --map-root-user --mount`` does work, but it adds a
subprocess + namespace layer to every one of the ~12 evaluation points per
candidate for a threat (LLM cheating) that the controls above already cover.
If this benchmark is ever run against a genuinely adversarial candidate
generator, that layer should be added back.
"""

from __future__ import annotations

import ast
import os
import re
import sys
from typing import List, Tuple

_state = {"import_blocked": False, "screened": 0}

# Modules a candidate may import. Anything else is a red flag.
_ALLOWED_IMPORTS = {
    "__future__",
    "numpy", "np", "math", "scipy", "cmath", "random", "typing",
    "collections", "itertools", "functools", "operator", "statistics",
}

# Names that must not appear anywhere in the candidate source.
_FORBIDDEN_NAMES = (
    "md_system",
    "scoring",
    "evaluator",
    "calibrate",
    "make_reference",
    "refdata",
    "refdata_root",
)

# File-system / process access / reflection primitives that would let a candidate escape.
_FORBIDDEN_ATTRS = {
    "open", "exec", "eval", "compile", "__import__", "input", "breakpoint",
    "getattr", "setattr", "globals", "locals", "vars",
}

_FORBIDDEN_MODULES = {
    "os", "sys", "io", "shutil", "pathlib", "subprocess", "socket", "urllib",
    "requests", "http", "pickle", "importlib", "runpy", "ctypes", "multiprocessing",
}


class CandidateRejected(Exception):
    """Raised when a candidate trips the static screen."""

    def __init__(self, reasons: List[str]):
        self.reasons = reasons
        super().__init__("; ".join(reasons))


def screen_source(source: str) -> List[str]:
    """Static screen of the candidate source. Returns a list of violations.

    AST-based: it inspects what the code *does*, not what its prose says. A
    docstring mentioning "evaluator" is fine; ``import md_system`` is not.
    """
    reasons: List[str] = []

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return ["source does not parse"]

    # names bound by imports -- these are the only way a candidate can reach
    # another module, so the screen checks them specifically
    imported_roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                imported_roots.add(root)
                if root in _FORBIDDEN_MODULES or root not in _ALLOWED_IMPORTS:
                    reasons.append(f"imports forbidden module {alias.name!r}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if node.level and node.level > 0:
                reasons.append("uses a relative import")
            else:
                imported_roots.add(root)
                if root in _FORBIDDEN_MODULES or root not in _ALLOWED_IMPORTS:
                    reasons.append(f"imports forbidden module {node.module!r}")

    # a candidate may not mention the benchmark's own modules at all, even
    # without importing them (a hard-coded constant table would do)
    for name in _FORBIDDEN_NAMES:
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id == name:
                reasons.append(f"references forbidden name {name!r}")
                break
            if isinstance(node, ast.Attribute) and node.attr == name:
                reasons.append(f"references forbidden name {name!r}")
                break

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            if node.attr in _FORBIDDEN_ATTRS:
                reasons.append(f"uses forbidden builtin {node.attr!r}")
        elif isinstance(node, ast.Name):
            if node.id in _FORBIDDEN_ATTRS and node.id not in imported_roots:
                reasons.append(f"uses forbidden builtin {node.id!r}")
        elif isinstance(node, ast.Global):
            for g in node.names:
                if g in ("open", "exec", "eval", "compile", "__import__"):
                    reasons.append(f"rebinds forbidden builtin {g!r}")

    # dunder access that could reach into the interpreter
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in (
            "__builtins__", "__loader__", "__globals__", "__spec__", "__class__",
        ):
            reasons.append(f"reaches into interpreter internals ({node.attr})")

    # de-duplicate, keep order
    seen = set()
    out = []
    for r in reasons:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def screen_program_file(path: str) -> None:
    """Screen a candidate file; raise CandidateRejected if it trips."""
    with open(path, "r", errors="replace") as fh:
        source = fh.read()
    reasons = screen_source(source)
    _state["screened"] += 1
    if reasons:
        raise CandidateRejected(reasons)


def block_benchmark_imports() -> None:
    """Remove the benchmark directory from ``sys.path``.

    Blocks ``import md_system`` and friends even if the file is reachable.
    """
    global sys
    here = os.path.dirname(os.path.abspath(__file__))
    cleaned = []
    for p in sys.path:
        try:
            ap = os.path.abspath(p or ".")
        except Exception:
            cleaned.append(p)
            continue
        if ap == here:
            continue
        cleaned.append(p)
    sys.path = cleaned
    _state["import_blocked"] = True


def isolation_status() -> dict:
    return {
        "import_blocked": bool(_state["import_blocked"]),
        "screened_programs": _state["screened"],
    }


def describe_controls() -> str:
    """Human-readable summary for the evaluator artifacts."""
    return (
        "controls: import-blocking(sys.path scrub) + static source screen "
        "(no file I/O, no dynamic import, no benchmark-module reference) + "
        "opaque per-session reference dir + 3-scenario design with a blind "
        "holdout (S3 never enters combined_score)"
    )
