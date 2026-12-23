#!/bin/bash
# Run inside noca-operator (any user). Shows whether llama-swap is reachable through the forward.
echo "--- llama-swap through the forward (127.0.0.1:19292) ---"
curl -s -m 10 -o /dev/null -w 'HTTP %{http_code} %{errormsg}\n' http://127.0.0.1:19292/v1/models
curl -s -m 10 http://127.0.0.1:19292/v1/models | jq -r '.data[].id' | tr '\n' ' '; echo
echo "--- Windows localhost directly from WSL (expected to fail in NAT mode) ---"
curl -s -m 5 -o /dev/null -w 'HTTP %{http_code} %{errormsg}\n' http://127.0.0.1:9292/v1/models
