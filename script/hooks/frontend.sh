# shellcheck shell=bash
# The dashboard strategy's JavaScript, shared by the lint, lint-check and test hooks. Prettier is called with an empty
# ignore file because .prettierignore excludes custom_components/ as a whole.

FRONTEND_FILES=(custom_components/polaris_powerpac/frontend/*.js tests/frontend/*.mjs)

frontend_prettier() {
    if [[ ! -x ./node_modules/.bin/prettier ]]; then
        log_warning "Skipping the frontend JavaScript (npm not ready)"
        return 0
    fi
    ./node_modules/.bin/prettier --ignore-path /dev/null --log-level warn "$@" "${FRONTEND_FILES[@]}"
}
