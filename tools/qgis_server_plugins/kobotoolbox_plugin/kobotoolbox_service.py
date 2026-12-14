import json
import traceback
import urllib.error

from qgis.core import Qgis, QgsMessageLog
from qgis.server import QgsService

from .submissions_to_geojson import build_geojson, fetch_attachment, is_timeout
from .request_validation import validate_request, RequestValidationError
from . import config


class KoboToolboxService(QgsService):
    """QGIS Server custom service - a request with &SERVICE=KOBOTOOLBOX and
    a mandatory &asset=<kobo asset uid> is routed here. &map=<qgis project
    path> is optional and not validated by this plugin itself - whether a
    request is allowed at all (including, for KoboToolbox requests, whether
    `asset` is actually registered under the project named by `map`) is
    decided upstream, by tools/project_authz's authorize.fcgi (see its
    kobotoolbox_authz.py) before the request ever reaches here. `map`, when
    given, is only used to build this request's own generated attachment
    proxy URLs (see submissions_to_geojson.py's build_attachment_proxy_url()).
    No other query parameters are accepted. Two modes:

    - &map=<path>&asset=<uid>[&lang=<label language>][&full_labels=true]:
      fetches that KoboToolbox form's submissions (see
      submissions_to_geojson.py for the actual KoboToolbox API logic and its
      remaining configuration) and returns them as a GeoJSON
      FeatureCollection, whose attachment properties are proxy URLs back to
      this same service (see the second mode) rather than KoboToolbox's own
      direct download_url. `lang` picks which translation of the form's
      question/choice labels to use (default: the form's first/default
      language). `full_labels=true` uses each question's full label as its
      property key instead of its short technical field name (default:
      false - the OGITO frontend always passes full_labels=true, see
      kobotoolbox-layers.ts).
    - &map=<path>&asset=<uid>&submission=<id>&attachment=<id>: proxies one
      specific attachment's raw bytes straight through from KoboToolbox,
      with its real Content-Type.
    """

    def __init__(self):
        QgsService.__init__(self)

    def name(self):
        return "KOBOTOOLBOX"

    def version(self):
        return "0.1.0"

    def executeRequest(self, request, response, project):
        # request.parameters() keys are uppercased by QGIS Server regardless
        # of how the client sent them (e.g. "asset" or "Asset" both land
        # under "ASSET" here) - verified against a live QGIS Server
        # instance. Note this is unrelated to SERVICE's own VALUE, which
        # must match name() exactly ("KOBOTOOLBOX") - also verified live:
        # "&SERVICE=kobotoolbox" (lowercase) is NOT routed here at all.
        params = request.parameters()

        try:
            asset_uid = validate_request(params)
        except RequestValidationError as e:
            self._respond_error(response, e.status_code, e.error, e.message)
            return

        # optional - authorization (matching &map against projects.json) now
        # happens upstream, in project_authz; still threaded into generated
        # attachment proxy URLs when present, see build_attachment_proxy_url()
        map_value = params.get("MAP")

        submission_id = params.get("SUBMISSION")
        attachment_id = params.get("ATTACHMENT")

        if submission_id or attachment_id:
            if not (submission_id and attachment_id):
                self._respond_error(response, 400, "'submission' and 'attachment' must both be given together.")
                return
            self._proxy_attachment(response, asset_uid, submission_id, attachment_id)
            return

        # optional - see submissions_to_geojson.py's build_geojson() docstring
        language = params.get("LANG") or None
        use_full_labels = (params.get("FULL_LABELS") or "").strip().lower() == "true"

        self._respond_geojson(response, asset_uid, map_value, language, use_full_labels)

    def _respond_geojson(self, response, asset_uid, map_value, language, use_full_labels):
        try:
            geojson = build_geojson(
                log=lambda msg: QgsMessageLog.logMessage(msg, config.LOG_TAG, Qgis.Info),
                asset_uid=asset_uid,
                proxy_attachments=True,
                map_value=map_value,
                language=language,
                use_full_labels=use_full_labels,
            )
        except urllib.error.HTTPError as e:
            self._respond_kobo_http_error(response, e, f"submissions request (asset={asset_uid})")
            return
        except Exception as e:
            if is_timeout(e):
                self._respond_timeout(response, e)
                return
            QgsMessageLog.logMessage(
                f"Failed to build KoboToolbox GeoJSON: {e}\n{traceback.format_exc()}",
                config.LOG_TAG,
                Qgis.Critical,
            )
            self._respond_error(response, 500, "Failed to fetch KoboToolbox submissions.")
            return

        response.setStatusCode(200)
        response.setHeader("Content-Type", "application/json")
        response.write(json.dumps(geojson))

    def _proxy_attachment(self, response, asset_uid, submission_id, attachment_id):
        try:
            content, content_type = fetch_attachment(asset_uid, submission_id, attachment_id)
        except urllib.error.HTTPError as e:
            self._respond_kobo_http_error(
                response, e,
                f"attachment request (asset={asset_uid}, submission={submission_id}, attachment={attachment_id})",
            )
            return
        except Exception as e:
            if is_timeout(e):
                self._respond_timeout(response, e)
                return
            QgsMessageLog.logMessage(
                f"Failed to fetch KoboToolbox attachment: {e}\n{traceback.format_exc()}",
                config.LOG_TAG,
                Qgis.Critical,
            )
            self._respond_error(response, 500, "Failed to fetch KoboToolbox attachment.")
            return

        response.setStatusCode(200)
        response.setHeader("Content-Type", content_type)
        response.write(content)

    def _respond_kobo_http_error(self, response, error, what):
        """Only a KoboToolbox 404 (unknown asset/submission/attachment) is
        passed on as-is. Anything else - notably 401/403 caused by this
        server's own Kobo token - becomes 502, so the client never mistakes
        it for a problem with its own login."""
        QgsMessageLog.logMessage(
            f"KoboToolbox rejected {what}: {error}",
            config.LOG_TAG,
            Qgis.Warning,
        )
        if error.code == 404:
            self._respond_error(response, 404, "Not found in KoboToolbox.")
        else:
            self._respond_error(response, 502, "KoboToolbox request failed.")

    def _respond_timeout(self, response, error):
        QgsMessageLog.logMessage(
            f"KoboToolbox request timed out after {config.KOBO_TIMEOUT}s: {error}",
            config.LOG_TAG,
            Qgis.Warning,
        )
        self._respond_error(response, 504, "KoboToolbox did not respond in time.")

    def _respond_error(self, response, status_code, error, message=None):
        body = {"error": error}
        if message:
            body["message"] = message
        response.setStatusCode(status_code)
        response.setHeader("Content-Type", "application/json")
        response.write(json.dumps(body))


class KoboToolboxServerPlugin:

    def __init__(self, serverIface):
        serverIface.serviceRegistry().registerService(KoboToolboxService())
