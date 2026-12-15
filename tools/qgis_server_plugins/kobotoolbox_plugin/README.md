# KoboToolbox QGIS Server Plugin

A [QGIS Server custom service](https://docs.qgis.org/3.44/en/docs/pyqgis_developer_cookbook/server.html#custom-services) that fetches submissions from a KoboToolbox form and returns them as a GeoJSON `FeatureCollection` -  QGIS Server serves as proxy between QGITO frontend and KoboToolbox API.

## Usage

Requests with `SERVICE=KOBOTOOLBOX` are routed to this service. Parameter names are case-insensitive; the value `KOBOTOOLBOX` is not. Any parameter not listed below is rejected with `400`.

| Parameter | Required | Explanation | Example |
|---|---|---|---|
| `SERVICE` | yes | Must be exactly `KOBOTOOLBOX` | `KOBOTOOLBOX` |
| `asset` | yes | KoboToolbox asset (form) uid; letters and digits only | `aBcDeFgHiJkLmNoPqRsTuV` |
| `lang` | no | Label language, an exact entry of the form's translations; default: first language | `English (en)` |
| `full_labels` | no | `true`: question labels as property keys instead of field paths. Default `false` | `true` |
| `submission` | with `attachment` | Submission id - only if request for attachment | `1234` |
| `attachment` | with `submission` | Attachment id - only if request for attachment | `567` |
| `map` | no | QGIS project path; not checked here, only passed on into generated attachment URLs (`&map param is required for auth check in `tools/project_authz`) | `/etc/qgisserver/my_project.qgs` |

**Submissions as GeoJSON `FeatureCollection`:**
```
?SERVICE=KOBOTOOLBOX&map=/etc/qgisserver/my_project.qgs&asset=aBcDeFgHiJkLmNoPqRsTuV&full_labels=true
```
Attachment fields contain proxy URLs back to this service (attachment mode), so the KoboToolbox token never reaches the client. `approvedSubmissionsOnly`/`hiddenProperties` come from `projects.json` only (see Configuration) and can't be set by the client.

**Attachment (raw bytes with their real `Content-Type`):**
```
?SERVICE=KOBOTOOLBOX&map=/etc/qgisserver/my_project.qgs&asset=aBcDeFgHiJkLmNoPqRsTuV&submission=1234&attachment=567
```

**Errors** - JSON body `{"error": "..."}`; details only in the QGIS Server log (tag `KoboToolboxService`):

| Code | Cause |
|---|---|
| `400` | Unknown parameter; `asset` missing; `asset`/`submission`/`attachment` with invalid characters; only one of `submission`/`attachment` given |
| `404` | Asset, submission or attachment unknown in KoboToolbox |
| `502` | Any other KoboToolbox error, e.g. invalid `KOBO_API_KEY` (`401`/`403` from KoboToolbox are never passed on) |
| `504` | KoboToolbox did not respond within `KOBO_TIMEOUT` |
| `500` | Anything else, e.g. KoboToolbox unreachable or (GeoJSON mode only) `projects.json` missing/invalid |


## Configuration

### Environment variables

Set in the QGIS Server environment; restart QGIS Server after changing them.

| Variable | Explanation | Default | Example |
|---|---|---|---|
| `KOBO_URL` | Base URL of the KoboToolbox server | *(empty - required)* | `https://kf.kobotoolbox.org` |
| `KOBO_API_KEY` | KoboToolbox API token, used server-side only - never commit it | *(empty - required)* | `<api token>` |
| `KOBO_TIMEOUT` | Timeout in seconds per KoboToolbox request; exceeded → `504` | `30` | `60` |
| `KOBO_REQUEST_LIMIT` | Max. number of submissions returned per layer; more are silently cut off | `5000` | `10000` |
| `KOBO_HIDDEN_PROPERTIES` | Comma-separated field paths to hide for all forms; **added** to the defaults, never replacing them | `meta/instanceID`, `meta/deprecatedID`, `meta/rootUuid`, `formhub/uuid`, `deviceid` | `group/field,other/field` |
| `OGITO_PROJECTS_JSON_PATH` | Path to the OGITO frontend's `projects.json`; changes are picked up without restart, if it is missing or invalid all requests fail with `500` | `/etc/ogito/projects.json` | `/srv/ogito/projects.json` |

### `projects.json` (per KoboToolbox layer)

Settings in a project's `kobotoolbox_layer[]` entries that this plugin applies. They apply per `asset` - if several layers use the same asset, their settings are combined (any `approvedSubmissionsOnly: true` wins, `hiddenProperties` are merged). See the frontend's [project configuration documentation](../../../README.md#project-configuration) for all other layer properties.

| Property | Explanation | Default | Example |
|---|---|---|---|
| `asset` | KoboToolbox asset uid the settings apply to | - | `"aBcDeFgHiJkLmNoPqRsTuV"` |
| `approvedSubmissionsOnly` | Only return submissions with validation status "Approved" | `false` | `true` |
| `hiddenProperties` | Field paths to hide, in addition to `KOBO_HIDDEN_PROPERTIES`; must be the full path as in KoboToolbox (`group/field`); a repeat group's path hides the whole repeat | `[]` | `["respondent/age"]` |

## Installation

QGIS Server loads server plugins from the directory named by the `QGIS_PLUGINPATH` environment variable (see the [server manual](https://docs.qgis.org/3.44/en/docs/server_manual/config.html#environment-variables)). Copy (or mount) this entire `kobotoolbox_plugin/` folder into that directory - no separate "enable" step is needed, QGIS Server picks up any plugin with `server=True` in its `metadata.txt`.

## Known limitations

* **Repeat groups untested**: label matching assumes repeat-item keys are full paths (e.g. `members/age`) - not yet verified against a real form with repeats.
* **Not every select type gets labels**: `or_other` (with a list name in the type string, and its generated `other` code/`<name>_other` field), `select_*_from_file` and Kobo `rank`/`score` questions show raw codes.
* **Form versions/updates not handled**: labels and choices come from the current form version only - submissions made before a question was moved, renamed or deleted show raw paths/codes.
* **No paging implemented**: no paging implement for retrieval of submission from KoboToolbox, max. number of submissions can be configured with `KOBO_REQUEST_LIMIT`
* **Config per asset, not per OGITO layer**: `hiddenProperties` and `approvedSubmissionsOnly` are looked up by asset uid - if several layers use the same asset, all their settings are combined (union / any `true`).
* **⚠ Attachments are always retrievable**: the attachment proxy (`&submission=…&attachment=…`) does not apply `approvedSubmissionsOnly` or `hiddenProperties` - any attachment of an allowed asset can be fetched directly by its ids (numeric, guessable), even if the GeoJSON hides its submission or field.
* **⚠ Docker: `projects.json` changes may not be picked up**: with `projects.json` bind-mounted as a single file, an edit saved by write-and-rename (most editors) is never seen by the running container - 
  * always restart containers when changing `requiredRoles` config



