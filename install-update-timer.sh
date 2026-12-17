#!/usr/bin/env bash
# install-update-timer.sh — Install systemd user units for automatic ili updates
#
# This script installs systemd user units that allow the Dashboard
# "Jetzt updaten" button to trigger automatic updates without user intervention.
#
# Usage:
#   cd ~/ili  # or wherever you cloned the ili repository
#   bash ./install-update-timer.sh
#
# Uninstall:
#   systemctl --user disable --now ili-update.path ili-update.service
#   rm ~/.config/systemd/user/ili-update.{path,service}
#   systemctl --user daemon-reload

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log()     { printf "${BLUE}[install-update-timer]${NC} %s\n" "$*"; }
success() { printf "${GREEN}✓${NC} %s\n" "$*"; }
error()   { printf "${RED}✗${NC} %s\n" "$*" >&2; }
warn()    { printf "${YELLOW}⚠${NC} %s\n" "$*"; }
die()     { error "$*"; exit 1; }

# Get the absolute path to this repository
ILI_REPO="$(cd "$(dirname "$0")" && pwd)"
log "ili repository: $ILI_REPO"

# Verify we're in a git repository
if ! git -C "$ILI_REPO" rev-parse --git-dir > /dev/null 2>&1; then
    die "Not in a git repository. Run this from the ili repository root."
fi

# Create necessary directories
mkdir -p ~/.config/systemd/user
mkdir -p "$ILI_REPO/updates"

log "Installing systemd user units..."

# Install path unit (watches for update requests)
log "Installing ili-update.path..."
sed "s|__ILI_REPO__|$ILI_REPO|g" \
    "$ILI_REPO/deploy/systemd/ili-update.path" \
    > ~/.config/systemd/user/ili-update.path
success "ili-update.path installed"

# Install service unit (runs the update)
log "Installing ili-update.service..."
sed "s|__ILI_REPO__|$ILI_REPO|g" \
    "$ILI_REPO/deploy/systemd/ili-update.service" \
    > ~/.config/systemd/user/ili-update.service
success "ili-update.service installed"

# Reload systemd configuration
log "Reloading systemd user configuration..."
systemctl --user daemon-reload
success "systemd configuration reloaded"

# Enable and start the path unit
log "Enabling ili-update.path..."
systemctl --user enable ili-update.path
systemctl --user start ili-update.path
success "ili-update.path enabled and started"

# Enable the service unit (will be triggered by the path unit)
log "Enabling ili-update.service..."
systemctl --user enable ili-update.service
success "ili-update.service enabled"

# Check if linger is enabled
if ! loginctl show-user "$USER" | grep -q "Linger=yes"; then
    warn "User linger is not enabled. The update timer will stop when you log out."
    warn "To enable it permanently, run:"
    echo "  loginctl enable-linger"
fi

log "Installation complete!"
echo ""
log "Verify installation:"
echo "  systemctl --user status ili-update.path"
echo "  systemctl --user status ili-update.service"
echo ""
log "View logs:"
echo "  journalctl --user -u ili-update -f"
echo ""
log "To uninstall:"
echo "  systemctl --user disable --now ili-update.path ili-update.service"
echo "  rm ~/.config/systemd/user/ili-update.{path,service}"
echo "  systemctl --user daemon-reload"
