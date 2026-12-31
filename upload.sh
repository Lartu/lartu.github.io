#!/bin/bash
set -e
sh ./compile.sh
echo "Uploading..."
git add --all
git commit -m "Upload $(date)"
git push
echo "Uploaded!"
