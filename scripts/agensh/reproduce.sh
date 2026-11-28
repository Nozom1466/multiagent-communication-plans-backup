#!/bin/bash
# Run from the repository root on BABEL. Bootstraps only the case study's runtime.
set -euo pipefail
export UV_CONCURRENT_INSTALLS=2 UV_CONCURRENT_DOWNLOADS=2 RAYON_NUM_THREADS=2
upstream=${AGENSH_ROOT:-"$(dirname "$PWD")/Agensh-upstream"}
runtime="$PWD/results/agensh/runtime"
mkdir -p "$runtime" results/agensh/{logs,main,pilot,oracle}
if [[ ! -d "$upstream/.git" ]]; then
    git clone https://github.com/microsoft/Agensh.git "$upstream"
    git -C "$upstream" checkout --detach 2dae4e14a653da48549fd9aa093f834841475d6c
fi
test "$(git -C "$upstream" rev-parse HEAD)" = 2dae4e14a653da48549fd9aa093f834841475d6c || { echo "Use an upstream checkout at 2dae4e14a653da48549fd9aa093f834841475d6c"; exit 1; }
git -C "$upstream" diff --quiet HEAD
(cd "$upstream/mini-router" && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
if [[ ! -x "$runtime/mysql/bin/mysqld" ]]; then
    mkdir -p "$runtime/mysql"
    curl -fsSL --retry 3 https://cdn.mysql.com/archives/mysql-8.0/mysql-8.0.40-linux-glibc2.17-x86_64-minimal.tar.xz | tar -xJ --strip-components=1 -C "$runtime/mysql"
fi
if [[ ! -x "$runtime/mattermost/bin/mattermost" ]]; then
    curl -fsSL --retry 3 https://releases.mattermost.com/10.6.0/mattermost-team-10.6.0-linux-amd64.tar.gz | tar -xz -C "$runtime" --wildcards 'mattermost/bin/mattermost' 'mattermost/config/*' 'mattermost/i18n/*' 'mattermost/templates/*' 'mattermost/fonts/*'
fi
(cd "$runtime" && sha256sum -c - <<'HASHES'
0dd70942ecd769094751f0e74d128de5b2ceafb1d27edd3d9ee3899ec91e4095  mattermost/bin/mattermost
f1b5b0afaf0d39224707aa24213ba0902c9eb08f785b8715a35c4f93cbf9211a  mysql/bin/mysqld
HASHES
)
test -x "$runtime/board-env/bin/python" || uv venv --python /usr/bin/python3.12 "$runtime/board-env"
uv pip install --python "$runtime/board-env/bin/python" -r "$upstream/board-service/requirements.txt"
node scripts/agensh/verify_domain.mjs
