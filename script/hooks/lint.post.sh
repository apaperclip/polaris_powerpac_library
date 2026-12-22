# shellcheck shell=bash
# Sourced by script/lint after its own steps: formats the dashboard strategy's JavaScript.

echo ""
log_header "Formatting the frontend JavaScript"
# shellcheck source=script/hooks/frontend.sh
source script/hooks/frontend.sh
frontend_prettier --write
log_success "Frontend JavaScript formatted"
