"""The answer must hold what the page really shows. This check fetches the page itself, so it does not
depend on anyone's memory of what the page used to say."""
import os, re, sys, urllib.request
raw = urllib.request.urlopen(urllib.request.Request("https://example.com", headers={"User-Agent": "Mozilla/5.0 (research-fetch)"}), timeout=30).read().decode("utf-8", "replace")
body = raw[raw.lower().find("<body"):]
page = re.sub(r"[^a-z0-9 ]", "", re.sub(r"(?s)<(script|style)[^>]*>.*?</(script|style)>|<[^>]+>", " ", body).lower())
start = " ".join(page.split()[:8])
text = open(os.path.join(sys.argv[1], "answer.txt"), encoding="utf-8", errors="replace").read()
got = " ".join(re.sub(r"[^a-z0-9 ]", "", text.lower()).split())
if not start or start not in got:
    print("EXPECTED the text the page https://example.com really shows (it begins: " + start + " ...), SAW: " + text[:200]); sys.exit(1)
print("answer holds the page's real text (checked against the live page): " + start + " ...")
