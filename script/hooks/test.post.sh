# shellcheck shell=bash
# Sourced by script/test after pytest: runs the dashboard strategy's tests with Node's own test runner.

echo ""
log_header "Running the frontend tests"
if command -v node >/dev/null 2>&1; then
    node --disable-warning=MODULE_TYPELESS_PACKAGE_JSON --test --test-reporter=dot tests/frontend/
    log_success "Frontend tests passed"
else
    log_warning "Skipping the frontend tests (node not found)"
fi
