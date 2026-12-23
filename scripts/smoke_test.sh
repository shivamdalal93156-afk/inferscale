#!/bin/sh
set -eu
curl -iN -H "Authorization: Bearer ${API_KEY:?}" -H 'Content-Type: application/json' -d '{"model":"mock","messages":[{"role":"user","content":"Hello"}],"temperature":0,"stream":true,"max_tokens":12}' http://127.0.0.1:8000/v1/chat/completions
