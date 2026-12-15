"""
parses project.json file and caches pareses projects configuration
cache is invalidated if project.json file was modified

Fails closed: if projects.json can't be stat'ed/read/parsed, the cache is
dropped and ProjectsConfigError is raised - an older cached configuration
is never used instead of the current file.
"""
import json
import os

try:
    from . import config
except ImportError:
    import config

_projects_cache = {"mtime": None, "projects": None}


class ProjectsConfigError(Exception):
    """projects.json could not be loaded."""


def _fail(log, reason):
    _projects_cache["mtime"] = None
    _projects_cache["projects"] = None
    log(f"Error: {reason}")
    raise ProjectsConfigError(f"Projects configuration unavailable: {reason}")


def _load_projects(log):
    try:
        mtime = os.path.getmtime(config.OGITO_PROJECTS_JSON_PATH)
    except OSError as e:
        _fail(log, f"could not stat {config.OGITO_PROJECTS_JSON_PATH}: {e}")

    if _projects_cache["mtime"] == mtime:
        return _projects_cache["projects"]

    try:
        with open(config.OGITO_PROJECTS_JSON_PATH, "r", encoding="utf-8") as f:
            projects = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        _fail(log, f"could not read/parse {config.OGITO_PROJECTS_JSON_PATH}: {e}")

    if not isinstance(projects, list):
        _fail(log, f"{config.OGITO_PROJECTS_JSON_PATH} is not a JSON array")

    _projects_cache["mtime"] = mtime
    _projects_cache["projects"] = projects
    return projects

def get_projects_conf(log=print):
    return _load_projects(log)

def get_approved_submissions_only(asset_uid, log=print):
    """True if any projects.json kobotoolboxLayers[] entry for this asset
    sets approvedSubmissionsOnly to true.

    Defaults to False (no filtering) if no entry sets it.
    """
    approved_only = False
    for project in get_projects_conf(log):
        for kobo_layer in project.get("kobotoolboxLayers") or []:
            if kobo_layer.get("asset") == asset_uid and kobo_layer.get("approvedSubmissionsOnly"):
                approved_only = True
    return approved_only


def get_hidden_properties(asset_uid, log=print):
    """Union of every projects.json kobotoolboxLayers[] entry's
    hiddenProperties for this asset - additional to config.KOBO_HIDDEN_PROPERTIES.

    Known limitation:
    this is keyed by Kobo asset uid, not by which OGITO project/layer entry a given request is actually for.
    The same asset referenced by multiple entries always gets the union of all their configured hiddenProperties, since a request alone can't tell which "layer" it was made for.
    """
    hidden = set()
    for project in get_projects_conf(log):
        for kobo_layer in project.get("kobotoolboxLayers") or []:
            if kobo_layer.get("asset") == asset_uid:
                hidden.update(kobo_layer.get("hiddenProperties") or [])
    return hidden
