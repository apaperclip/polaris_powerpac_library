#!/usr/bin/env bash
# Sourced by .devcontainer/post-create.sh after the project setup.

# pi coding agent (https://www.npmjs.com/package/@earendil-works/pi-coding-agent); its config is bound from the
# host folder ~/pi/library at ~/.pi/agent.
print_info "Installing the pi coding agent..."
npm install --global --ignore-scripts @earendil-works/pi-coding-agent || echo "⚠ pi install failed; run: npm install -g @earendil-works/pi-coding-agent" >&2

# The aiopolaris_powerpac working copy mounted beside this repository (POLARIS_LIB_DIR on the host): the container's
# tools in its folder and its own environment. Never fatal — the container must start without the library.
if [[ -f /workspaces/aiopolaris_powerpac/pyproject.toml ]]; then
    print_info "Setting up the aiopolaris_powerpac working copy..."
    script/library setup || echo "⚠ Library setup failed; run: script/library setup" >&2
fi
