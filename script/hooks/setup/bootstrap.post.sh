# shellcheck shell=bash
# Sourced by script/setup/bootstrap once the environments are built.
#
# Where the aiopolaris_powerpac working copy sits beside this repository (the dev container mounts it from the host
# folder in POLARIS_LIB_DIR), install it editable into the active Home Assistant environment, over the PyPI pin from
# requirements.txt, so Home Assistant and the tests run the working copy. CI and checkouts without it keep PyPI.
#
# Home Assistant's own package constraints apply: a library dependency that would move a package Home Assistant pins
# fails here, loudly, instead of quietly changing the development environment.

_library_dir="$(dirname "$PWD")/aiopolaris_powerpac"
if [[ -f "$_library_dir/pyproject.toml" ]]; then
    log_header "Installing the aiopolaris_powerpac working copy (editable)"
    _constraints="$(python -c 'import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')"
    if uv pip install --quiet --python .venv --constraint "$_constraints" --editable "$_library_dir"; then
        log_success "Home Assistant uses the working copy at $_library_dir"
    else
        log_warning "The working copy did not install within Home Assistant's constraints; the PyPI version stays"
    fi
    unset _constraints
else
    log_info "No aiopolaris_powerpac working copy beside this repository; the PyPI version from requirements.txt stays"
fi
unset _library_dir
