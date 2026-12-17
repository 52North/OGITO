# Project Authorization Service

A FastCGI authorization backend for the gateway in front of the OGITO backend services (e.g. QGIS Server). For each backend request it checks the user's access token and whether the user's roles satisfy the `requiredRole` of the requested QGIS project in `projects.json` - the same rules the OGITO frontend uses to show projects. It is called server-to-server by the gateway, never by the browser.

By default the service validates the token itself (signature, issuer, audience, expiry) and takes roles only from that validated token, independent of any validation done by the gateway.

## Usage

```
GET /authorize?query=<URL-encoded query string of the original backend request>
Authorization: Bearer <access token>
```

| Request part | Required | Explanation | Example |
|---|---|---|---|
| `Authorization` header | yes | `Bearer` access token of the user - required for every request, also for open projects | `Bearer eyJhbGciOi...` |
| `query` parameter | yes | Complete query string of the original backend request, URL-encoded | `SERVICE%3DWMS%26map%3D%2Fetc%2Fqgisserver%2Fmy_project.qgs%26REQUEST%3DGetMap` |
| `map` / `MAP` (inside `query`) | yes | Path of the requested QGIS project; only `map` or `MAP` are recognized | `/etc/qgisserver/my_project.qgs` |
| `asset` (inside `query`) | for KoboToolbox | KoboToolbox requests (`SERVICE=KOBOTOOLBOX`, any case) must name an asset registered under the project's `kobotoolboxLayers[]` | `aBcDeFgHiJkLmNoPqRsTuV` |

**Example** - authorizing `?SERVICE=WMS&map=/etc/qgisserver/my_project.qgs&REQUEST=GetMap`:
```
GET /authorize?query=SERVICE%3DWMS%26map%3D%2Fetc%2Fqgisserver%2Fmy_project.qgs%26REQUEST%3DGetMap
Authorization: Bearer <access token>
```

**Responses** (JSON body, e.g. `{"project": "my_project.qgs", "allowed": true}`; details in the Apache error log, prefix `[AUTHZ]`):

| Code | Meaning |
|---|---|
| `200` | Access granted |
| `400` | `query` missing, no `map`/`MAP` in it, or (KoboToolbox) no `asset` |
| `401` | `Authorization` header missing/malformed, or token invalid/expired |
| `403` | Project not in `projects.json` (and not in `OGITO_OPEN_PROJECT_FILES`), or the user's roles don't satisfy its `requiredRole` |
| `404` | KoboToolbox only: `asset` not registered under this project |
| `500` | `projects.json` missing/invalid, or `OGITO_OIDC_JWKS_URI`/`OGITO_OIDC_ISSUER` not set while token validation is on |

## Configuration

### Environment variables

Set via the Apache vhost or equivalent in other web servers; restart web server after changing them.

| Variable | Explanation | Default | Example |
|---|---|---|---|
| `OGITO_PROJECTS_JSON_PATH` | Path to the OGITO frontend's `projects.json`; changes are picked up without restart, if it is missing or invalid all requests fail with `500` | `/etc/ogito/projects.json` | `/srv/ogito/projects.json` |
| `QGIS_PROJECTS_FOLDER` | Folder of the QGIS project files; joined with `qgisProjectFilename` and compared with the request's `map` value (exact match). Empty: `map` must equal `qgisProjectFilename` | *(empty)* | `/etc/qgisserver/` |
| `OGITO_ADMIN_ROLE` | Role that may access every registered project; should match `auth.adminRole` in `appsettings.json` | *(empty - no admin)* | `OGITO_ADMIN` |
| `OGITO_ROLES_CLAIM` | Token claim holding the user's roles: a key, or a dotted path for nested claims; should match `auth.rolesClaim` in `appsettings.json` | `https://ogito.app/roles` | `realm_access.roles` |
| `OGITO_OPEN_PROJECT_FILES` | Comma-separated QGIS project file names (without path) that are allowed although not in `projects.json`; a valid token is still required | *(empty)* | `test.qgs,demo.qgz` |
| `OGITO_VALIDATE_TOKEN` | `false` skips token validation and trusts the token as-is - **only if the gateway already validates it** (e.g. `mod_auth_openidc`) | `true` | `false` |
| `OGITO_OIDC_JWKS_URI` | IdP's JWKS endpoint for signature checks; required if validation is on | *(empty)* | `https://<tenant>/.well-known/jwks.json` |
| `OGITO_OIDC_ISSUER` | Expected token issuer; must match `auth.issuer` in `appsettings.json`; required if validation is on | *(empty)* | `https://<tenant>/` |
| `OGITO_OIDC_AUDIENCE` | Expected token audience; must match `auth.customQueryParams.audience` in `appsettings.json`; empty skips the check | *(empty)* | `https://<your api>` |
| `OGITO_OIDC_ALGORITHMS` | Comma-separated accepted signing algorithms; must match the IdP | `RS256` | `RS256,ES256` |

### `projects.json`

Properties this service evaluates per project entry. See the frontend's [project configuration documentation](../../README.md#project-configuration) for the full format.

| Property | Explanation | Example |
|---|---|---|
| `qgisProjectFilename` | QGIS project file the entry protects (see `QGIS_PROJECTS_FOLDER`) | `"my_project.qgs"` |
| `requiredRole` | Missing: every user with a valid token. List: users with at least one of these roles, or the admin role. Empty list `[]`: admin role only | `["ROLE_A", "ROLE_B"]` |
| `kobotoolboxLayers[].asset` | KoboToolbox assets that may be requested with this project's `map` | `"aBcDeFgHiJkLmNoPqRsTuV"` |

## Access Control Concepts

**The security boundary is the QGIS project file (`.qgs`/`.qgz`), not the OGITO project entry in `projects.json`.**
The requested file is taken from the request's `map` parameter and matched against the `qgisProjectFilename` of the `projects.json` entries; the matching entry's `requiredRole` decides. This is because the actual data lives in the backend services (QGIS Server).

### Consequences

- If two `projects.json` entries use the **same** `qgisProjectFilename`, they share the same access constraints - different `requiredRole` values do not create different access levels to that data.
- A QGIS project file not found in `projects.json` is denied (`403`), unless it's listed in `OGITO_OPEN_PROJECT_FILES`.
- Matching is always the exact full path: `map=/some/other/folder/my_project.qgs` does **not** match `qgisProjectFilename: "my_project.qgs"` unless `QGIS_PROJECTS_FOLDER` is `/some/other/folder/`. If QGIS Server requests carry a path, `QGIS_PROJECTS_FOLDER` must be set, otherwise every request is denied (`403`).

## Deployment

### Production

Example for Apache with `mod_fcgid` on Debian/Ubuntu, script folder `/var/www/scripts`:

1. ( Install Apache, FastCGI and Python: `apt install apache2 libapache2-mod-fcgid python3 python3-venv`, then `a2enmod fcgid` )
2. Copy `authorize.fcgi` and `kobotoolbox_authz.py` to `/var/www/scripts/`
3. Create a virtual environment there (if not existing yet) and install the dependencies - none exists by default, and the dependencies (e.g. `flipflop`) are not available as system packages. The venv is shared with other OGITO scripts in this folder (e.g. `tools/geopy_geocoder`), so install each script's requirements into it:
   ```
   python3 -m venv /var/www/scripts/venv
   /var/www/scripts/venv/bin/pip install -r <repo>/tools/project_authz/requirements.txt
   ```
4. The script's first line must point to that environment's Python (default: `#!/var/www/scripts/venv/bin/python3`); make the script executable and readable for the web server user (`chmod +x authorize.fcgi`, `chown -R www-data: /var/www/scripts`)
5. Add to the Apache vhost and reload Apache:
   ```
   ScriptAlias /authorize /var/www/scripts/authorize.fcgi
   SetEnv OGITO_PROJECTS_JSON_PATH "/etc/ogito/projects.json"
   SetEnv QGIS_PROJECTS_FOLDER "/etc/qgisserver/"
   # ... further variables, see Configuration

   <Directory "/var/www/scripts">
       Options +ExecCGI
       AddHandler fcgid-script .fcgi
       Require all granted
       # pass the Authorization header to the script - without it every request gets 401
       CGIPassAuth On
   </Directory>
   ```

### Apache gateway (`mod_authnz_fcgi`)

Apache httpd has no HTTP-based authorization request, so for an Apache gateway `authorizer.py` runs the same checks as a FastCGI *authorizer* on a TCP port (default `9000`, `OGITO_AUTHZ_FCGI_PORT`). It loads `authorize.fcgi` unchanged, reads the [environment variables](#environment-variables) from its own environment and takes the original request's query string and `Authorization` header directly like:

```
OGITO_VALIDATE_TOKEN=false /var/www/scripts/venv/bin/python3 /var/www/scripts/authorizer.py
```

Gateway configuration: `mod_auth_openidc` validates the token, the authorizer only checks project and roles (`mod_auth_openidc` and `mod_authnz_fcgi` enabled):
```
# server level, outside <VirtualHost>
AuthnzFcgiDefineProvider authz ogito_authz fcgi://localhost:9000/

# inside <VirtualHost>
OIDCOAuthVerifyJwksUri "https://<tenant>/.well-known/jwks.json"
OIDCOAuthRemoteUserClaim sub
<Location "/qgis/">
    AuthType oauth20
    CGIPassAuth On
    AuthzSendForbiddenOnFailure On
    <RequireAll>
        Require valid-user
        Require claim "iss:https://<tenant>/"
        Require claim "aud:https://<your api>"
        Require ogito_authz
    </RequireAll>
</Location>

# ModSecurity (mod_security2): reject requests QGIS Server reads differently (see Known limitations)
SecRuleEngine On
SecRequestBodyAccess On
SecRequestBodyLimit 16777216
SecRequestBodyNoFilesLimit 16777216
SecRequestBodyInMemoryLimit 16777216
SecRequestBodyLimitAction Reject
SecRule REQUEST_METHOD "@unconditionalMatch" "id:1000,phase:1,pass,nolog,ctl:requestBodyProcessor=URLENCODED"
SecRule QUERY_STRING "@rx (?:^|&)((?i:map|service|asset))=([^&]*)&(?:.*&)?(?i:\1)=(?!\2(?:&|$))" "id:1001,phase:1,deny,status:403,t:none,t:urlDecode"
<Location "/qgis/">
    SecRule ARGS_POST_NAMES "@rx (?i)^(map|service|asset)$" "id:1002,phase:2,deny,status:403"
</Location>
```
A missing or invalid token returns `401`, every other denial `403` (the authorizer's status codes are not passed on). Legend URLs advertised by QGIS Server must contain the `map` parameter (QGIS Server's advertised WMS URL), otherwise legend requests are rejected.

mod_security2 settings:  
* `SecRequestBodyInMemoryLimit` must be as large as the body limit: with disk buffering (default above 128 KB) the connection is dropped.
* Do not load the OWASP Core Rule Set (Debian/Ubuntu package `modsecurity-crs`, installed as a recommended package of `libapache2-mod-security2`): because it parses XML bodies as form data, its XSS rules block WFS POST requests (HTTP 403). Install with `apt install --no-install-recommends libapache2-mod-security2` or remove `modsecurity-crs`.

### Local execution

Run the script directly in a terminal (from this folder, with a virtual environment `venv` created here and `requirements.txt` installed). Configuration is taken from the shell environment:
```
OGITO_TEST_TOKEN=<access token> \
OGITO_OIDC_JWKS_URI=https://<tenant>/.well-known/jwks.json \
OGITO_OIDC_ISSUER=https://<tenant>/ \
OGITO_OIDC_AUDIENCE=https://<your api> \
./venv/bin/python authorize.fcgi
```
In a terminal the script doesn't start a server. It sends one test request for `/etc/qgisserver/ogito_starter.qgs` and prints the status, the headers and the JSON response. A valid token returns `200` or `403` depending on the user's roles; a missing or invalid token returns `401`.

`OGITO_TEST_TOKEN` is the access token to test with (e.g. copied from the running OGITO app via the browser devtools). Unless set in the environment, `OGITO_PROJECTS_JSON_PATH` defaults to `../../src/assets/configuration/projects.json`, `QGIS_PROJECTS_FOLDER` to `/etc/qgisserver/` and `OGITO_ADMIN_ROLE` to `OGITO_ADMIN`. To test another project or a KoboToolbox request, change `sample_qgis_query` in the `__main__` block of `authorize.fcgi`.

## Known limitations

* The security boundary is the QGIS project file, not the project entry in the OGITO frontend - see [Access Control Concepts](#access-control-concepts).
* **The script must see the same parameters as QGIS Server.** It checks the first `map`/`service`/`asset` of the query string, but QGIS Server
  * uses the **last** occurrence of a parameter, matched case-insensitively (`?map=<open project>&MAP=<restricted project>`),
  * reads parameters from **any request body that isn't XML**, whatever its `Content-Type`; body parameters override the query string,
  * ignores `map` entirely if `QGIS_PROJECT_FILE` is set.

  The caller (gateway) must therefore reject repeated `map`/`service`/`asset` parameters with different values (identical repeats are harmless; OpenLayers adds `SERVICE`/`VERSION` a second time) and request bodies containing them (see [Apache gateway](#apache-gateway-mod_authnz_fcgi)), and `QGIS_PROJECT_FILE` must not be set.
* **⚠ Docker: `projects.json` changes may not be picked up**: with `projects.json` bind-mounted as a single file, an edit saved by most editors is never seen by the running container - restart the containers after changing `projects.json` (e.g. `requiredRole`); with Docker Desktop, restart Docker Desktop itself.
