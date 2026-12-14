#!/bin/bash

if [ ! -f package.sh ]; then
    echo "Please run this script from the directory it is in."
    exit 1
fi

APP_DIR=${PWD##*/}

echo "Creating ${APP_DIR}.tgz"

find . -type d -name __pycache__ -delete

COPYFILE_DISABLE=1 tar czf "${APP_DIR}.tgz" -C ../ \
    --no-xattrs \
    --exclude '*/__pycache__/*' \
    --exclude '.git*' \
    --exclude '.vscode*' \
    --exclude '.env' \
    --exclude '.venv' \
    --exclude '.DS_Store' \
    --exclude '*.tgz' \
    --exclude '*.tar.gz' \
    --exclude '*.sh' \
    --exclude 'local' \
    --exclude 'metadata/local.meta' \
    --exclude "${APP_DIR}/tests" \
    "${APP_DIR}"

echo "Done!"
