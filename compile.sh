#!/bin/bash
set -e
echo "Compiling..."
python3 makompile.py
echo "lartu.net" > docs/CNAME
echo "Compiled!"
