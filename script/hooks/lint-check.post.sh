# shellcheck shell=bash
# Sourced by script/lint-check after its own steps: checks the dashboard strategy's JavaScript is formatted.

echo ""
log_header "Checking the frontend JavaScript's formatting"
# shellcheck source=script/hooks/frontend.sh
source script/hooks/frontend.sh
frontend_prettier --check
log_success "Frontend JavaScript is formatted"
