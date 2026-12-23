"""Temporary SSH service for NOCA's "My real PC" mode. Runs as you, in your own Windows session.

NOCA installs and starts its Windows controllers over SSH. Instead of Windows' own SSH server (which would need
your Microsoft account password), this small server accepts one user name with a random throwaway password and
runs what NOCA sends as an ordinary process of yours. It is started only while real PC mode is being set up or
switched on/off, and it listens only on this PC's WSL-facing address.

    venv\\Scripts\\python.exe ssh_bridge.py --listen <WSL-facing address> --port 2022

Files next to this script (created on first run, readable by your user only through the folder's permissions):
    ssh-password.txt   the throwaway password NOCA uses
    ssh-host-key       this server's host key
    ssh-bridge.log     one line per login and per command (commands are logged, their input is not)
"""
import argparse, asyncio, hmac, os, secrets, subprocess, sys, time

import asyncssh

HERE = os.path.dirname(os.path.abspath(__file__))
PASSWORD_FILE = os.path.join(HERE, "ssh-password.txt")
HOSTKEY_FILE = os.path.join(HERE, "ssh-host-key")
LOG_FILE = os.path.join(HERE, "ssh-bridge.log")
USER = os.environ.get("USERNAME", "user")


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    try:
        print(line, flush=True)
    except Exception:
        pass


def password():
    if not os.path.exists(PASSWORD_FILE):
        with open(PASSWORD_FILE, "w", encoding="ascii") as f:
            f.write(secrets.token_urlsafe(32))
    return open(PASSWORD_FILE, encoding="ascii").read().strip()


class Server(asyncssh.SSHServer):
    def connection_made(self, conn):
        self._peer = conn.get_extra_info("peername")[0]
        log(f"connection from {self._peer}")

    def begin_auth(self, username):
        return True

    def password_auth_supported(self):
        return True

    def kbdint_auth_supported(self):
        return False

    def public_key_auth_supported(self):
        return False

    def validate_password(self, username, pw):
        ok = username.lower() == USER.lower() and hmac.compare_digest(pw, password())
        log(f"login {'accepted' if ok else 'REFUSED'} for {username!r} from {self._peer}")
        return ok


async def handle_process(process):
    command = process.command
    if not command:
        process.stderr.write(b"interactive shells are not offered\r\n")
        process.exit(1)
        return
    if isinstance(command, bytes):
        command = command.decode("utf-8", "replace")
    log("run: " + command[:200].replace("\n", " "))
    loop = asyncio.get_running_loop()
    comspec = os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe")
    first = (command.strip().split(None, 1) or [""])[0].lower()
    if first in ("powershell", "powershell.exe", "pwsh", "pwsh.exe"):
        # Started directly: cmd.exe refuses lines over 8,191 characters and NOCA's lock script is longer.
        cmdline = command
    else:
        # "/s /c" makes cmd run the line exactly as sent, the way Windows' own SSH server does.
        cmdline = f'"{comspec}" /d /s /c "{command}"'
    try:
        proc = subprocess.Popen(cmdline, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception as e:  # pragma: no cover
        process.stderr.write(f"could not start: {e}\r\n".encode())
        process.exit(126)
        return

    async def pump_out(src, dst):
        while True:
            data = await loop.run_in_executor(None, src.read1, 65536)
            if not data:
                break
            dst.write(data)
            await dst.drain()

    def feed(data):
        try:
            proc.stdin.write(data)
            proc.stdin.flush()
        except OSError:
            pass

    async def pump_in():
        try:
            while True:
                data = await process.stdin.read(65536)
                if not data:
                    break
                await loop.run_in_executor(None, feed, data)
        except (asyncssh.BreakReceived, asyncssh.SignalReceived, asyncssh.TerminalSizeChanged):
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass

    t_in = asyncio.ensure_future(pump_in())
    outs = [asyncio.ensure_future(pump_out(proc.stdout, process.stdout)),
            asyncio.ensure_future(pump_out(proc.stderr, process.stderr))]
    rc = await loop.run_in_executor(None, proc.wait)
    await asyncio.gather(*outs, return_exceptions=True)
    t_in.cancel()
    process.exit(rc if rc is not None else 1)
    log(f"exit {rc}: " + command[:80].replace("\n", " "))


class WinSFTP(asyncssh.SFTPServer):
    """Maps SFTP paths the way Windows' OpenSSH does: /C:/Users/x <-> C:\\Users\\x."""

    def map_path(self, path):
        p = path.decode("utf-8", "replace") if isinstance(path, bytes) else path
        if len(p) >= 3 and p[0] == "/" and p[2] == ":":
            p = p[1:]
        if p in ("", ".", "/"):
            p = os.path.expanduser("~")
        return os.path.normpath(p).encode("utf-8")

    def reverse_map_path(self, path):
        p = path.decode("utf-8", "replace") if isinstance(path, bytes) else path
        p = p.replace("\\", "/")
        if len(p) >= 2 and p[1] == ":":
            p = "/" + p
        return p.encode("utf-8")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", required=True, help="address to listen on (the WSL-facing address of this PC)")
    ap.add_argument("--port", type=int, default=2022)
    a = ap.parse_args()
    if a.listen in ("0.0.0.0", "::", ""):
        sys.exit("refusing to listen on every address; give the WSL-facing address")
    if not os.path.exists(HOSTKEY_FILE):
        asyncssh.generate_private_key("ssh-ed25519").write_private_key(HOSTKEY_FILE)
    password()
    await asyncssh.create_server(Server, a.listen, a.port, server_host_keys=[HOSTKEY_FILE], encoding=None,
                                 process_factory=handle_process, sftp_factory=WinSFTP, allow_scp=False,
                                 login_timeout=30)
    log(f"listening on {a.listen}:{a.port} as user {USER}")
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except SystemExit as e:
        if e.code:
            log(f"stopped: {e.code}")
    except Exception as e:  # anything else goes to the log, since no console is attached
        log(f"FAILED: {type(e).__name__}: {e}")
