"""Run the hidden test for one function against the worker's solution.py, in a separate process."""
import os
import subprocess
import sys

work, name = sys.argv[1], sys.argv[2]
test = os.path.join(os.path.dirname(__file__), "code_tests", name + ".py")
driver = (
    "import sys; sys.path.insert(0, sys.argv[1]); ns = {}; exec(open(sys.argv[2]).read(), ns)\n"
    "fails = []\n"
    "for arg, want in ns['CASES']:\n"
    "    try:\n"
    "        got = ns['f'](arg)\n"
    "    except Exception as exc:\n"
    "        got = 'raised ' + type(exc).__name__ + ': ' + str(exc)\n"
    "    if got != want: fails.append(f'input {arg!r}: EXPECTED {want!r}, SAW {got!r}')\n"
    "for arg in ns['BAD']:\n"
    "    if not ns['bad'](arg): fails.append(f'input {arg!r}: EXPECTED ValueError, SAW no ValueError')\n"
    "for label, ok in ns.get('EXTRA', []):\n"
    "    if not ok: fails.append('EXPECTED ' + label + ', SAW it does not hold')\n"
    "total = len(ns['CASES']) + len(ns['BAD']) + len(ns.get('EXTRA', []))\n"
    "print('\\n'.join(fails[:8]) if fails else f'all {total} hidden test cases pass')\n"
    "sys.exit(1 if fails else 0)\n"
)
try:
    done = subprocess.run([sys.executable, "-I", "-c", driver, work, test], capture_output=True, text=True,
                          timeout=30, cwd=work)
except subprocess.TimeoutExpired:
    print("EXPECTED the tests to finish in 30 seconds\nSAW a timeout (infinite loop?)")
    sys.exit(1)
print((done.stdout + done.stderr).strip()[-2000:])
sys.exit(done.returncode)
