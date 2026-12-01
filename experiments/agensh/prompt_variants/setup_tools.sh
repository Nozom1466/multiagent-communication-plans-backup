#!/bin/bash
# User-space runtime for run_cases.py (same pinned versions as scripts/agensh/reproduce.sh, different location).
# These are the commands that were run by hand on 2026-11-30; the script as a whole has not been re-executed.
set -euo pipefail
B=${NB32_BASE:-/data/user_data/demiw/capstone_md}
T=$B/tools
mkdir -p "$T/runtime/mysql"
[[ -d $T/Agensh-upstream/.git ]] || { git clone https://github.com/microsoft/Agensh.git "$T/Agensh-upstream"
    git -C "$T/Agensh-upstream" checkout --detach 2dae4e14a653da48549fd9aa093f834841475d6c; }
[[ -x $T/node-v22.23.1-linux-x64/bin/node ]] || curl -fsSL --retry 3 https://nodejs.org/dist/v22.23.1/node-v22.23.1-linux-x64.tar.xz | tar -xJ -C "$T"
export PATH=$T/node-v22.23.1-linux-x64/bin:$PATH
(cd "$T/Agensh-upstream/mini-router" && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
[[ -x $T/runtime/mysql/bin/mysqld ]] || curl -fsSL --retry 3 https://cdn.mysql.com/archives/mysql-8.0/mysql-8.0.40-linux-glibc2.17-x86_64-minimal.tar.xz | tar -xJ --strip-components=1 -C "$T/runtime/mysql"
[[ -x $T/runtime/mattermost/bin/mattermost ]] || curl -fsSL --retry 3 https://releases.mattermost.com/10.6.0/mattermost-team-10.6.0-linux-amd64.tar.gz | tar -xz -C "$T/runtime" --wildcards 'mattermost/bin/mattermost' 'mattermost/config/*' 'mattermost/i18n/*' 'mattermost/templates/*' 'mattermost/fonts/*'
(cd "$T/runtime" && sha256sum -c - <<'HASHES'
0dd70942ecd769094751f0e74d128de5b2ceafb1d27edd3d9ee3899ec91e4095  mattermost/bin/mattermost
f1b5b0afaf0d39224707aa24213ba0902c9eb08f785b8715a35c4f93cbf9211a  mysql/bin/mysqld
HASHES
)
[[ -x $T/runtime/board-env/bin/python ]] || uv venv --python /usr/bin/python3.12 "$T/runtime/board-env"
uv pip install --python "$T/runtime/board-env/bin/python" -r "$T/Agensh-upstream/board-service/requirements.txt"
# The study's network_board.py and services_main.py require the checkout at <repo parent>/Agensh-upstream.
[[ -e $B/Agensh-upstream ]] || ln -s tools/Agensh-upstream "$B/Agensh-upstream"
