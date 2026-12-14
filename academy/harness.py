"""Check runner. The web server starts this in a separate process:

    python3 harness.py config.json

so a learner's infinite loop or crash can never take the course down.
The config names the mission, step, code file and where to write results.
"""
import json
import os
import sys
import traceback


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        cfg = json.load(f)

    # Import the course package from the repo root, not from this folder.
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != here]
    sys.path.insert(0, os.path.dirname(here))

    from academy import checklib, checks

    ctx = checklib.Ctx(cfg)
    checklib.install_sandbox()
    try:
        checks.run(ctx, cfg["mission"], cfg["step"])
    except Exception:  # a bug in a check must still produce a readable result
        ctx.fail("The checker hit an internal error", "```text\n" + traceback.format_exc(limit=4) + "\n```")

    result = {"passed": ctx.passed, "results": ctx.results}
    with open(cfg["out"], "w", encoding="utf-8") as f:
        json.dump(result, f)
    sys.__stdout__.flush()
    os._exit(0)  # don't wait for threads the learner's code may have left hanging


if __name__ == "__main__":
    main()
