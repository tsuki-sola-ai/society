import subprocess, sys
for c in (["scripts/koushin.py"], ["scripts/koushin.py"], ["scripts/validate.py"], ["scripts/build.py", "--check"], ["scripts/koushin.py", "--release", "all"], ["scripts/validate.py"], ["scripts/build.py", "--check"]):
    r = subprocess.run([sys.executable] + c, capture_output=True, text=True)
    print("##", *c, r.returncode); print("\n".join(l for l in (r.stdout + r.stderr).splitlines() if not l.startswith("    ")))
