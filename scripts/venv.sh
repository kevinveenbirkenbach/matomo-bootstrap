#!/usr/bin/env bash
# Param: $1 folder of the virtual environment, $2 Python that creates it
set -euo pipefail

venv="$1"
python="$2"

works() {
	"${venv}/bin/$1" "$2" >/dev/null 2>&1
}

newest_python() {
	[ -d "${venv}/bin" ] || return 0
	find "${venv}/bin" -name 'python3.[0-9]*' -exec test -x {} \; -printf '%f\n' |
		sort -V | tail -n 1
}

python_of_pip() {
	local name
	[ -x "${venv}/bin/pip" ] || return 1
	name="$(basename "$(sed -n '1s/^#!//p' "${venv}/bin/pip")")"
	[ -x "${venv}/bin/${name}" ] && echo "${name}"
}

repair_python() {
	local target
	echo "Repairing ${venv}/bin/python symlink ..."
	target="$(newest_python)"
	if [ -z "${target}" ]; then
		target="$(python_of_pip)" || return 0
	fi
	ln -sfn "${target}" "${venv}/bin/python"
	ln -sfn "${target}" "${venv}/bin/python3"
}

require() {
	if ! works "$1" "$2"; then
		echo "ERROR: Could not repair ${venv}/bin/$1 in existing ${venv}."
		echo "Run 'make clean' once or remove ${venv} manually."
		exit 2
	fi
}

if [ ! -d "${venv}" ]; then
	echo "Creating ${venv} ..."
	"${python}" -m venv "${venv}"
fi
works python -V || repair_python
require python -V
if ! works pip --version; then
	echo "Repairing pip via ensurepip ..."
	if ! "${venv}/bin/python" -m ensurepip --upgrade --default-pip >/dev/null 2>&1; then
		echo "ensurepip failed."
	fi
fi
require pip --version
