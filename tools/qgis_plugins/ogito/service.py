import json
from datetime import datetime, timezone
from pathlib import Path

from geopy.exc import GeocoderServiceError
from qgis.core import Qgis, QgsMessageLog
from qgis.server import QgsServerRequest, QgsService

from .geocode import Geocoder
from .images import FORMATS, MAX_BYTES, ImageError, fetch_image, store_image


class OgitoService(QgsService):
    def __init__(self, iface):
        super().__init__()
        self.iface = iface
        self.geocoder = Geocoder()
        self.directory = Path(iface.getEnv("OGITO_IMAGE_DIR") or iface.getEnv("DESTFOLDER")
                              or "/var/lib/ogito/images")
        self.field = iface.getEnv("FORMFIELD") or "image"
        self.max_bytes = int(iface.getEnv("SIZELIMIT") or MAX_BYTES // 1024) * 1024
        extensions = iface.getEnv("EXTENSIONS")
        self.extensions = {e.strip().lower() for e in extensions.split(",")} if extensions else FORMATS

    def name(self):
        return "OGITO"

    def version(self):
        return "1.0"

    def executeRequest(self, request, response, project):
        operation = request.parameter("REQUEST").upper()
        method = request.method()
        try:
            if operation == "GEOCODE" and method == QgsServerRequest.GetMethod:
                result = self.geocoder.search(request)
            elif operation == "IMAGE" and method == QgsServerRequest.PostMethod:
                content_type = request.header("Content-Type") or self.iface.getEnv("CONTENT_TYPE")
                result = store_image(self.directory, content_type, bytes(self.iface.requestHandler().data()),
                                     self.field, self.max_bytes, self.extensions)
                response.setStatusCode(201)
            elif operation == "IMAGE" and method in (QgsServerRequest.GetMethod, QgsServerRequest.DeleteMethod):
                path, mime = fetch_image(self.directory, request.parameter("FILENAME"))
                if method == QgsServerRequest.GetMethod:
                    response.setHeader("Content-Type", mime)
                    response.setHeader("X-Content-Type-Options", "nosniff")
                    response.write(path.read_bytes())
                    return
                path.unlink()
                result = {"filename": path.name, "message": "successfully deleted file"}
            elif operation == "PING" and method == QgsServerRequest.GetMethod:
                result = {"message": "OGITO services available"}
            elif operation in ("GEOCODE", "IMAGE", "PING"):
                response.setHeader("Allow", "GET, POST, DELETE" if operation == "IMAGE" else "GET")
                response.setStatusCode(405)
                result = {"errors": ["Unsupported HTTP method."]}
            else:
                raise ValueError("Unknown OGITO request.")
            if operation == "IMAGE" and method in (QgsServerRequest.PostMethod, QgsServerRequest.DeleteMethod):
                result["date"] = datetime.now(timezone.utc).isoformat()
        except ImageError as exc:
            response.setStatusCode(exc.status)
            result = {"message": str(exc)}
        except FileNotFoundError:
            missing_image = method in (QgsServerRequest.GetMethod, QgsServerRequest.DeleteMethod)
            response.setStatusCode(404 if missing_image else 500)
            result = {"message": "Image not found." if missing_image else "Image storage unavailable."}
        except ValueError as exc:
            response.setStatusCode(400)
            result = {"errors": [str(exc)]}
        except GeocoderServiceError as exc:
            QgsMessageLog.logMessage(type(exc).__name__, "OGITO", Qgis.Warning)
            response.setStatusCode(502)
            result = {"errors": ["Geocoding provider unavailable."]}
        except OSError as exc:
            QgsMessageLog.logMessage(str(exc), "OGITO", Qgis.Critical)
            response.setStatusCode(500)
            result = {"message": "Image storage unavailable."}

        response.setHeader("Content-Type", "application/json")
        response.write(json.dumps(result).encode("utf-8"))
