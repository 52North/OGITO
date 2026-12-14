# KoboToolbox QGIS Server Plugin

A [QGIS Server custom service](https://docs.qgis.org/3.44/en/docs/pyqgis_developer_cookbook/server.html#custom-services) that fetches submissions from a KoboToolbox form and returns them as a GeoJSON `FeatureCollection`, so that QGIS Server serves as proxy between QGITO frontend and KoboToolbox API.

## Usage

Requests to QGIS Server with `&SERVICE=KOBOTOOLBOX` are routed to this service.

- **`SERVICE`'s value must match `KOBOTOOLBOX` exactly** (verified live - `&SERVICE=kobotoolbox` lowercase is not routed here at all and falls through to QGIS Server's generic "unsupported service" error instead).
- **Parameter names themselves are case-insensitive** (`&asset=`, `&ASSET=`, `&Asset=` all work - QGIS Server normalizes parameter keys to uppercase before this service ever sees them).
- **Only `service`, `map`, `asset`, `submission`, `attachment`, `lang` and `full_labels` are accepted** - any other query parameter gets `400 Bad Request` (`Unexpected parameter(s): ...`).

**`asset` is mandatory** - a request missing it gets `400 Bad Request`, before anything else runs. **`map` is optional** and, if given, is only used to build this request's own generated attachment proxy URLs (see below) - this plugin does **not** validate `map` against `projects.json` itself. That authorization check - the `(map, asset)` pair must be registered in `projects.json`'s `kobotoolbox_layer[]` - now lives upstream, in `tools/project_authz`'s `authorize.fcgi` (see its `kobotoolbox_authz.py`), which is meant to sit in front of every backend request once the gateway exists. **Calling this plugin directly (as is still the case today, with no gateway wired up yet) is therefore unauthenticated and unauthorized at this layer** - it trusts whatever `asset` it's given and fetches it. This parameter-shape validation lives in `request_validation.py`'s `validate_request()`, not inline in the service class.

There are then two modes, depending on whether `submission`/`attachment` are also given:

### `&map=<qgs project path>&asset=<kobo asset uid>[&lang=<language>][&full_labels=true]` - submissions as GeoJSON

1. fetches that KoboToolbox form's schema and submissions from the KoboToolbox API,
2. builds a GeoJSON `FeatureCollection` out of them (see `submissions_to_geojson.py`'s `build_geojson()` - this is the same logic as its standalone CLI script, just returning the dict instead of writing it to a file), and
3. returns that GeoJSON as the HTTP response body (`Content-Type: application/json`).

Both `lang` and `full_labels` are optional, per-request (not static config):
* **`lang`**: which translation of the form's question/choice labels to use, matching an entry of the form's `content.translations` exactly (e.g. `English (en)`). Omit it (default) to use the form's first/default language; an unrecognized value falls back to the first language too (logged as a warning).
* **`full_labels`**: `true` to use each question's full label as its property key instead of its short technical field name (e.g. `qualify/type`). Defaults to `false` otherwise. **The OGITO frontend always sends `full_labels=true`** (see `src/app/map/kobotoolbox-utils/kobotoolbox-layers.ts`), so the layer panel's attribute table shows readable labels - a request made without it (e.g. plain `curl`) gets short technical keys instead.

Submissions can additionally be restricted to only those KoboToolbox has marked **"Approved"** (`_validation_status.label == "Approved"`), via `projects.json`'s `kobotoolbox_layer[].approvedSubmissionsOnly` - see `projects_config.py`. This is **not** a request parameter - there is deliberately no way for a client to set or override it; the plugin looks it up itself, server-side, by the request's own `asset` value, so a client can see the configured value (`projects.json` is a public static asset) but never change it or bypass it.

Any attachment field (e.g. a photo upload question) is **not** exposed as KoboToolbox's own direct `download_url` - it's rewritten to a same-origin proxy URL back to this same service's attachment mode below, carrying the same `map` value the GeoJSON request itself was given (if any), e.g.:
```
?service=KOBOTOOLBOX&map=/etc/qgisserver/ogito_starter.qgs&asset=aHBbFBnFtx9giNjQjVkxkf&submission=1215&attachment=153
```
(relative to whatever base URL the GeoJSON itself was requested from). This keeps the KoboToolbox token server-side only - clients never see or need it.

On failure, responds with a small JSON error body (no internal details) and logs the details to the QGIS Server log under the `KoboToolboxService` tag. Status codes, the same for both modes:
* `404` - KoboToolbox doesn't know the asset/submission/attachment
* `502` - any other KoboToolbox error, incl. `401`/`403` from an invalid server token (never passed on as-is, so a client can't mistake it for its own login failing)
* `504` - KoboToolbox didn't respond within `KOBO_TIMEOUT`
* `500` - anything else (e.g. `projects.json` unavailable, KoboToolbox unreachable)

### `&map=<path>&asset=<uid>&submission=<submission id>&attachment=<attachment id>` - attachment proxy

Fetches that one attachment directly from KoboToolbox (`fetch_attachment()`) and streams its raw bytes back with its real `Content-Type` (e.g. `image/jpeg`) - verified live with a real photo attachment (1.4 MB JPEG, byte-for-byte and content-type identical to fetching it directly).

`submission` and `attachment` must be given together - one without the other is `400 Bad Request`. KoboToolbox errors are mapped as described above (e.g. an attachment id that doesn't exist → `404`).

## Configuration

**All of it lives in `config.py`** - every constant and every environment-variable-derived value this plugin uses, in one place. `LANGUAGE`/`USE_FULL_LABELS` are deliberately **not** here anymore - see `&lang`/`&full_labels` above, they're per-request now. `KOBO_ASSET_UID`/`OUTPUT_FILE` aren't here either - they're local variables inside `submissions_to_geojson.py`'s own `main()`, the only place that still needs them (fill in a real asset uid there for local/manual CLI runs). `QGIS_PROJECT_FOLDER` isn't here anymore either - this plugin no longer validates `map` against `projects.json` itself, see `tools/project_authz`'s `kobotoolbox_authz.py` for where that logic (and that setting's equivalent, `QGIS_PROJECTS_FOLDER`) now lives. `OGITO_PROJECTS_JSON_PATH` **is** back, though, for an unrelated reason - see below.

* **`KOBO_API_KEY`**/**`KOBO_URL`**: read from the environment (see `starter_project/docker/docker-compose.yml`'s `qgis_server` service), falling back to `""` if unset. `KOBO_API_KEY` is a real credential - never commit a real value for it (or `KOBO_URL`, which is deployment-specific) into `docker-compose.yml`.
* **`KOBO_TIMEOUT`**: timeout in seconds for each KoboToolbox API request (default `30`). A timeout is answered with `504` instead of `500`.
* **`KOBO_HIDDEN_PROPERTIES`**: properties to drop from the GeoJSON output besides Kobo's own `_`-prefixed metadata. Always includes the defaults (`meta/instanceID`, `meta/deprecatedID`, `meta/rootUuid`, `formhub/uuid`, `deviceid`); a comma-separated list in the environment (e.g. `KOBO_HIDDEN_PROPERTIES=group/field,other/field`) is **added** to them, it never replaces them. Entries (and per-layer `hiddenProperties` in `projects.json`) are matched by **exact raw field path** only, e.g. `respondent/age` - a bare leaf name like `age` matches nothing inside a group. Hiding a repeat group's own path hides the whole repeat. Layer entries matching no field are logged as a warning.
* **`OGITO_PROJECTS_JSON_PATH`**: filesystem path to a copy of the OGITO client's `src/assets/configuration/projects.json` mounted into this container, falling back to `/etc/ogito/projects.json` if unset. Used **only** by `projects_config.py` to look up per-layer display-filtering config (`approvedSubmissionsOnly`, `hiddenProperties`) by asset uid - this is a plain configuration lookup, not an authorization check, so it doesn't reintroduce the `(map, asset)` authorization concern that moved to `tools/project_authz`.
* **`ALLOWED_PARAMS`**, **`LOG_TAG`**: the request-shape allowlist and the shared QGIS Server log tag - plain constants, not env-backed.

`kobotoolbox_service.py` and `request_validation.py` always `from . import config` (fine - they're only ever loaded as part of this package by QGIS Server). `submissions_to_geojson.py` and `projects_config.py` fall back to plain imports (`import config`, `import projects_config`) if the relative import fails, since the script also still runs standalone, where there's no parent package for a relative import to resolve against.

Standalone CLI run (from any directory - Python puts the script's own folder on the import path):
```
KOBO_URL=... KOBO_API_KEY=... OGITO_PROJECTS_JSON_PATH=src/assets/configuration/projects.json \
  python3 tools/qgis_server_plugins/kobotoolbox_plugin/submissions_to_geojson.py
```
`OGITO_PROJECTS_JSON_PATH` must point to a readable `projects.json` (default `/etc/ogito/projects.json` usually doesn't exist outside the container) - the CLI applies the same `hiddenProperties`/`approvedSubmissionsOnly` config and fails without it. Fill in `KOBO_ASSET_UID` in `main()` first.

## Known limitations

* **Repeat groups untested**: label matching assumes repeat-item keys are full paths (e.g. `members/age`) - not yet verified against a real form with repeats.
* **Not every select type gets labels**: `or_other` (with a list name in the type string, and its generated `other` code/`<name>_other` field), `select_*_from_file` and Kobo `rank`/`score` questions show raw codes.
* **Form versions/updates not handled**: labels and choices come from the current form version only - submissions made before a question was moved, renamed or deleted show raw paths/codes.
* **No paging implemented**: no paging implement for retrieval of submission from KoboToolbox, max. number of submissions can be configured with `KOBO_REQUEST_LIMIT`
* **Config per asset, not per OGITO layer**: `hiddenProperties` and `approvedSubmissionsOnly` are looked up by asset uid - if several layers use the same asset, all their settings are combined (union / any `true`).
* **⚠ Attachments are always retrievable**: the attachment proxy (`&submission=…&attachment=…`) does not apply `approvedSubmissionsOnly` or `hiddenProperties` - any attachment of an allowed asset can be fetched directly by its ids (numeric, guessable), even if the GeoJSON hides its submission or field.
* **⚠ Docker: `projects.json` changes may not be picked up**: with `projects.json` bind-mounted as a single file, an edit saved by write-and-rename (most editors) is never seen by the running container - 
  * always restart containers when changing `requiredRoles` config

## Files

* `__init__.py` - defines `serverClassFactory(serverIface)`, the entry point QGIS Server calls at startup.
* `config.py` - every constant and env-var this plugin reads, see Configuration above.
* `kobotoolbox_service.py` - the `QgsService` subclass (`KOBOTOOLBOX`/`1.0.0`) and the plugin class that registers it. Delegates request validation to `request_validation.py` and just maps its result onto an HTTP response.
* `request_validation.py` - the allowed-parameters check and the mandatory-`asset` check (`validate_request()`). Raises `RequestValidationError(status_code, error, message=None)` on rejection; `kobotoolbox_service.py` just forwards those three fields into its own `_respond_error()`. The `(map, asset)` vs. `projects.json` authorization check that used to live here has moved to `tools/project_authz`'s `kobotoolbox_authz.py`.
* `projects_config.py` - looks up per-layer display-filtering config (`approvedSubmissionsOnly`, `hiddenProperties`) from `projects.json` by asset uid, see Configuration above. Fails closed: if `projects.json` can't be loaded, requests fail with 500 - an older cached copy is never used. No `qgis.core` import (takes a `log` callable instead, same convention as `build_geojson()`) so it stays importable from `submissions_to_geojson.py`'s standalone CLI mode too.
* `submissions_to_geojson.py` - the actual KoboToolbox API logic. `build_geojson()` is used by both this plugin and the script's own CLI entry point (`python3 submissions_to_geojson.py`, unchanged - still fetches and writes `kobo_submissions.geojson` to disk, using KoboToolbox's own `download_url`s directly rather than proxy URLs, since there's no QGIS Server to proxy through in that case). `build_attachment_proxy_url()` and `fetch_attachment()` back the attachment-proxy mode described above. Also where `approvedSubmissionsOnly` filtering is actually applied, right after fetching submissions and before building any GeoJSON features.
* `metadata.txt` - QGIS plugin metadata; `server=True` is what makes QGIS Server load it as a server plugin.

## Installation

QGIS Server loads server plugins from the directory named by the `QGIS_PLUGINPATH` environment variable (see the [server manual](https://docs.qgis.org/3.44/en/docs/server_manual/config.html#environment-variables)). Copy (or mount) this entire `kobotoolbox_plugin/` folder into that directory - no separate "enable" step is needed, QGIS Server picks up any plugin with `server=True` in its `metadata.txt`.

Wired into `starter_project/docker/docker-compose.yml`'s `qgis_server` service: the whole `tools/qgis_server_plugins/` folder (not just this one plugin - any sibling plugin added there later is picked up the same way) is mounted to `/etc/qgisserver/plugins`, with `QGIS_PLUGINPATH=/etc/qgisserver/plugins` set accordingly. `projects.json` is also mounted (read-only, same as `tools/project_authz`'s container) at the path `OGITO_PROJECTS_JSON_PATH` expects - used only by `projects_config.py`'s display-filtering lookup, not for authorization. Verified live against that container:
```
GET /?SERVICE=KOBOTOOLBOX&map=<path>&asset=<uid>&evil=1                        -> 400 (unexpected parameter)
GET /?SERVICE=KOBOTOOLBOX&asset=<real asset uid>                               -> 200 (map omitted entirely - no longer required by this plugin)
GET /?SERVICE=KOBOTOOLBOX&map=<path>                                           -> 400 (missing &asset)
GET /?SERVICE=KOBOTOOLBOX&map=<any path>&asset=<real asset uid>                -> 200, real GeoJSON FeatureCollection, short technical property keys (full_labels defaults to false) - note `map` is NOT checked against projects.json here anymore (see tools/project_authz/kobotoolbox_authz.py for where that now happens, once a gateway calls it in front of this service)
GET /?SERVICE=KOBOTOOLBOX&map=<real path>&asset=<real asset uid>&full_labels=true  -> 200, same data with full question labels as property keys instead
GET /?SERVICE=KOBOTOOLBOX&map=<path>&asset=<uid>&submission=<id>&attachment=<id>      -> 200, real attachment bytes with the correct Content-Type
GET /?SERVICE=KOBOTOOLBOX&map=<path>&asset=<uid>&submission=<id>&attachment=<bad id>  -> 404 (KoboToolbox 404); other KoboToolbox errors -> 502
```
