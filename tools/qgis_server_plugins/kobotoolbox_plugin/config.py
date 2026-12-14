#Config parameters (env) for KoboToolbox QGIS Server plugin

import os

#API KEY
KOBO_API_KEY = os.environ.get("KOBO_API_KEY", "")

#Base URL of Kobo server
KOBO_URL = os.environ.get("KOBO_URL", "")

#max returned submission
#known limitation: currently no paging implemented
KOBO_REQUEST_LIMIT = int(
    os.getenv("KOBO_REQUEST_LIMIT", 5000)
)

# Properties to drop from the output besides the "_"-prefixed Kobo metadata.
# Matched by exact raw field path only (e.g. "group/field"), never by leaf name.
# Comma-separated if set via env, e.g. "meta/instanceID,formhub/uuid".
_DEFAULT_HIDDEN_PROPERTIES = [
    "meta/instanceID",
    "meta/deprecatedID",
    "meta/rootUuid",
    "formhub/uuid",
    "deviceid",
]
KOBO_HIDDEN_PROPERTIES = (
    [p.strip() for p in os.environ["KOBO_HIDDEN_PROPERTIES"].split(",") if p.strip()]
    if os.environ.get("KOBO_HIDDEN_PROPERTIES")
    else _DEFAULT_HIDDEN_PROPERTIES
)

# Filesystem path to a copy of assets/configuration/projects.json
OGITO_PROJECTS_JSON_PATH = os.environ.get("OGITO_PROJECTS_JSON_PATH", "/etc/ogito/projects.json")

ALLOWED_PARAMS = {"SERVICE", "MAP", "ASSET", "SUBMISSION", "ATTACHMENT", "LANG", "FULL_LABELS"}

LOG_TAG = "KoboToolboxService"