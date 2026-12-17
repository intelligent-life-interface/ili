"""API router for requesting automatic updates.

Routes:
  POST /api/update/request — request an update (writes marker file for systemd timer)
"""
import logging
import os
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, HTTPException

log = logging.getLogger("dashboard.api.update_request")
router = APIRouter(tags=["update"])


@router.post("/api/update/request")
def request_update():
    """Request an automatic update.

    This endpoint writes a marker file that the host-side systemd timer detects,
    triggering ./ili-update.sh to run. The systemd timer must be installed on
    the host via install-update-timer.sh.

    Response: {"success": true, "message": "Update requested", "timestamp": "..."}
    """
    updates_dir = os.environ.get("ILI_UPDATES_DIR", "/app/updates")
    marker_file = Path(updates_dir) / ".update-request"

    try:
        # Create updates directory if it doesn't exist
        Path(updates_dir).mkdir(parents=True, exist_ok=True)

        # Write marker file with timestamp and user info
        timestamp = datetime.utcnow().isoformat() + "Z"
        marker_content = f"""# ili update request
# Requested at: {timestamp}
# This file triggers the host-side systemd timer to run ili-update.sh.
# The timer watches for modifications to this file and initiates the update.
"""
        marker_file.write_text(marker_content)
        log.info(f"Update requested at {timestamp}")

        return {
            "success": True,
            "message": "Update requested. Check status with /api/update-status",
            "timestamp": timestamp,
        }

    except Exception as e:
        log.error(f"Failed to write update marker: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Failed to request update: {str(e)}",
        )
