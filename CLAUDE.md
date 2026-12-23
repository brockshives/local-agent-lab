# For Claude Code working in this folder

This is a local-model lab for one Windows PC with an NVIDIA GPU. `README.md` says what it is.

- **Asked to set it up or install it:** follow `SETUP.md` from the top. Ask its three questions first, then
  run `setup\install.ps1`. Computer control is separate: `noca\SETUP-NOCA.md`, only when asked.
- **Asked to use the swarm for a task:** `hive\README.md`, "How Claude uses it" and "What a job is".
- **Before loading any model**, look at `nvidia-smi`. If the GPU is busy with a game, a render or another
  model, say so and ask; a swarm and a big chat model do not fit on the card together.
- **Report with evidence.** A step is done when a command's output shows it. When a check fails, give the
  expected and the seen. Never change a check or a pinned hash to make something pass; a hash mismatch means
  stop and tell the owner.
- **Ask before** anything outside this folder (the installer's one outside change is OpenCode's config, and it
  keeps a backup), anything that needs an administrator prompt, and any download the owner has not agreed to.
- **Paths:** nothing here has a fixed location. The lab folder is wherever this was cloned; the models folder
  is in `local.json`. Do not write a drive letter into any script. Run Python as `python -I`.
- **Windows shell notes:** PowerShell 5.1 has no `&&`. Do not pipe the output of a command that starts
  long-lived children (`noca-up.ps1`, a model server): the pipe never closes. Run WSL commands from script
  files, not inline `bash -c '...'`. The `.sh` files must keep Unix line endings.
