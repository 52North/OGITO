"""
parses project.json file and caches pareses projects configuration
cache is invalidated if project.json file was modified
"""
import json
import os

try:
    from . import config
except ImportError:
    import config

_projects_cache = {"mtime": None, "projects": None}


def _load_projects(log):
    try:
        mtime = os.path.getmtime(config.QGIS_PROJECTS_JSON_PATH)
    except OSError as e:
        log(f"Warning: could not stat {config.QGIS_PROJECTS_JSON_PATH}: {e}")
        return None

    if _projects_cache["mtime"] == mtime:
        return _projects_cache["projects"]

    try:
        with open(config.QGIS_PROJECTS_JSON_PATH, "r", encoding="utf-8") as f:
            projects = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        log(f"Warning: could not read/parse {config.QGIS_PROJECTS_JSON_PATH}: {e}")
        return None

    _projects_cache["mtime"] = mtime
    _projects_cache["projects"] = projects
    return projects

def get_projects_conf(log=print):
    return _load_projects(log)

def get_approved_submissions_only(asset_uid, log=print):
    """True if any projects.json kobotoolbox_layer[] entry for this asset
    sets approvedSubmissionsOnly to true.

    Defaults to False (no filtering)
    """
    projects = get_projects_conf(log)
    if not projects:
        return False

    approved_only = False
    for project in projects:
        for kobo_layer in project.get("kobotoolbox_layer") or []:
            if kobo_layer.get("asset") == asset_uid and kobo_layer.get("approvedSubmissionsOnly"):
                approved_only = True
    return approved_only
