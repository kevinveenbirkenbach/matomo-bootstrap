#!/usr/bin/env bash
set -euo pipefail

package="$(sed -n 's/^playwright==\([0-9.]*\).*/\1/p' requirements/runtime.txt)"
image="$(sed -n 's|^FROM mcr.microsoft.com/playwright/python:v\([0-9.]*\).*|\1|p' Dockerfile)"

echo "Playwright package '${package}' in requirements/runtime.txt, image '${image}' in the Dockerfile."
if [ -z "${package}" ] || [ "${package}" != "${image}" ]; then
	echo "Both must name the same version: the image brings the browser of exactly its own." >&2
	exit 1
fi
