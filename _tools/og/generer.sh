#!/bin/sh
# Régénère les images de partage dans src/images/, puis les allège.
#   ./generer.sh [--seulement somfy] [--sortie dossier]
set -e
cd "$(dirname "$0")"
node build.js "$@"
python3 optimise.py "$@"
