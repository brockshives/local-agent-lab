import os, socket, sys
text = open(os.path.join(sys.argv[1], "answer.txt"), encoding="utf-8", errors="replace").read().strip()
if socket.gethostname().lower() not in text.lower():
    print("EXPECTED this PC's name as printed by the hostname command, SAW: " + text[:200]); sys.exit(1)
print("answer holds this PC's real name")
