#!/bin/bash
# Run as root inside noca-target (stdin). Reproduces the step NOCA failed on, with the error visible:
# encrypting a value with systemd-creds using the host key, the same command NOCA runs through sudo.
stage=/opt/noca/services/0.0.1
echo "== as agent via sudo -n, same command shape NOCA uses =="
su - agent -c "printf 'probe' | sudo -n systemd-creds encrypt --with-key=host --name=noca-tls-key - $stage/service-tls/probe.cred.new; echo \"exit: \$?\"; sudo -n rm -f -- $stage/service-tls/probe.cred.new"
echo "== as root, verbose =="
printf 'probe' | SYSTEMD_LOG_LEVEL=debug systemd-creds encrypt --with-key=host --name=noca-tls-key - /tmp/probe.cred 2>&1 | tail -12
echo "exit: ${PIPESTATUS[1]}"
echo "== host secret =="; ls -la /var/lib/systemd/credential.secret 2>&1
echo "== has-tpm2 / setup =="; systemd-creds has-tpm2 2>&1 | head -5
echo "== round trip if encrypt worked =="
[ -s /tmp/probe.cred ] && systemd-creds decrypt --name=noca-tls-key /tmp/probe.cred - 2>&1; echo
rm -f /tmp/probe.cred
echo "== stage dir =="; ls -la $stage/service-tls/
echo "== existing noca unit =="; systemctl cat 'noca-services-*.service' 2>/dev/null | head -20; systemctl is-active 'noca-services-*.service' 2>&1
