#!/bin/bash
set -e
sh ./compile.sh
git add --all
git commit -m "Upload $(date)"
git push
