#!/usr/bin/env bash
set -euo pipefail

version="0.13.10"
archive="uv-x86_64-unknown-linux-gnu.tar.gz"
expected_sha256="bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c"

if [[ "$(uname -s)" != "Linux" || "$(uname -m)" != "x86_64" ]]; then
    printf '%s\n' "This bootstrap is pinned to uv ${version} for Linux x86_64 GNU." >&2
    exit 1
fi
if ! getconf GNU_LIBC_VERSION >/dev/null 2>&1; then
    printf '%s\n' "This bootstrap requires glibc for the pinned GNU release archive." >&2
    exit 1
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
repo_root="$(cd -- "${script_dir}/../.." && pwd)"
tools_dir="${repo_root}/.tools"
base_url="https://github.com/astral-sh/uv/releases/download/${version}"
mkdir -p -- "${tools_dir}"
tmp_dir="$(mktemp -d "${tools_dir}/.uv-bootstrap.XXXXXX")"
trap 'rm -rf -- "${tmp_dir}"' EXIT

curl --fail --location --silent --show-error --proto '=https' --tlsv1.2 \
    "${base_url}/${archive}" \
    --output "${tmp_dir}/${archive}"
curl --fail --location --silent --show-error --proto '=https' --tlsv1.2 \
    "${base_url}/${archive}.sha256" \
    --output "${tmp_dir}/${archive}.sha256"

checksum_contents="$(<"${tmp_dir}/${archive}.sha256")"
if [[ "${checksum_contents}" != "${expected_sha256}  ${archive}" ]]; then
    printf '%s\n' "The official checksum asset does not match the pinned uv ${version} digest." >&2
    exit 1
fi
(
    cd -- "${tmp_dir}"
    sha256sum --check --strict "${archive}.sha256"
)

tar --extract --gzip --file "${tmp_dir}/${archive}" --directory "${tmp_dir}"
archive_dir="${tmp_dir}/uv-x86_64-unknown-linux-gnu"
install -m 0755 "${archive_dir}/uv" "${tmp_dir}/uv"
installed_version="$("${tmp_dir}/uv" --version)"
if [[ "${installed_version}" != "uv ${version} (x86_64-unknown-linux-gnu)" ]]; then
    printf '%s\n' "Unexpected uv version from verified archive: ${installed_version}" >&2
    exit 1
fi

mv -- "${tmp_dir}/uv" "${tools_dir}/uv"
printf 'Installed %s at %s\n' "${installed_version}" "${tools_dir}/uv"
