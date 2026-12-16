# shellcheck shell=bash
# Sourced by script/develop just before it starts Home Assistant.
#
# With the aiopolaris_powerpac working copy installed editable (script/hooks/setup/bootstrap.post.sh), Home Assistant
# must not check it against the manifest's PyPI pin: once the working copy's version moves past the pin, it would
# silently install the PyPI release over it. The function below takes over script/develop's plain `hass` call.

if python - <<'PY' 2>/dev/null
import json, sys
from importlib.metadata import distribution
info = json.loads(distribution("aiopolaris-powerpac").read_text("direct_url.json") or "{}")
sys.exit(0 if info.get("dir_info", {}).get("editable") else 1)
PY
then
    log_info "aiopolaris_powerpac: the editable working copy; Home Assistant skips its pip check"
    hass() {
        # After the caller's arguments: script/develop finds its own instance by "hass --config <dir>".
        command hass "$@" --skip-pip-packages aiopolaris-powerpac
    }
fi
