"""The quote must appear word for word in the page the worker fetched (read from the fetch cache)."""
import hashlib
import json
import os
import re
import sys

work, job = sys.argv[1], sys.argv[2]
try:
    fact = json.load(open(os.path.join(work, "fact.json"), encoding="utf-8"))
except ValueError as exc:
    print(f"EXPECTED fact.json to be valid JSON\nSAW: {exc}")
    sys.exit(1)
flat = lambda text: re.sub(r"\s+", " ", str(text)).strip()
problems = []
if not isinstance(fact, dict) or sorted(fact) != ["claim", "quote", "source_url"]:
    print(f"EXPECTED one object with exactly the keys claim, quote, source_url\nSAW {sorted(fact) if isinstance(fact, dict) else type(fact).__name__}")
    sys.exit(1)
url = str(fact["source_url"])
cache = os.path.join(job, "run", "cache", hashlib.sha1(url.encode("utf-8")).hexdigest() + ".txt")
if not os.path.exists(cache):
    problems.append(f"source_url: SAW {url!r}, which is not a page you fetched with fetch_url (use the exact URL you fetched)")
else:
    page = flat(open(cache, encoding="utf-8").read())
    quote = flat(fact["quote"])
    if len(quote) < 40:
        problems.append(f"quote: EXPECTED at least 40 characters copied from the page, SAW {len(quote)}")
    elif quote not in page:
        problems.append("quote: EXPECTED text copied word for word from the fetched page, SAW text that is not on the page. Copy it exactly from the fetch_url result")
    elif "river ayr" not in quote.lower():
        problems.append("quote: EXPECTED a passage that mentions the River Ayr, SAW one that does not")
if len(flat(fact["claim"])) < 20:
    problems.append("claim: EXPECTED one sentence in your own words, SAW almost nothing")
if problems:
    print("\n".join(problems))
    sys.exit(1)
print("quote found word for word in the fetched page and mentions the River Ayr")
