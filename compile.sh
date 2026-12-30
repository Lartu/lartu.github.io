#!/bin/bash
set -e
python3 makompile.py
echo "lartu.net" > docs/CNAME
