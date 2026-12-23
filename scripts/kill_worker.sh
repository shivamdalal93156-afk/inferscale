#!/bin/sh
set -eu
docker compose kill w1
sleep 8
docker compose up -d w1
