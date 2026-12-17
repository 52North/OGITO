#!/var/www/scripts/venv/bin/python3
"""FastCGI *authorizer* service for Apache mod_authnz_fcgi.

Runs authorize() from authorize.fcgi as a standalone FastCGI server on a TCP
port, so a gateway (Apache httpd with mod_authnz_fcgi) can check each request
before proxying it to QGIS Server:

Apache does not have an `auth request` like NGINX. 
The Apache mod_authnz_fcgi module sends `AUTHORIZER` requests which cannot be handled by the flipflop fcgi library. (flipflop only accepts `Responder` requests.)
Therefore, this FastCGI server wrapper serves as bridge between mod_authnz_fcgi and the authorize.fcgi script.

AuthnzFcgiDefineProvider authz ogito_authz fcgi://<host>:9000/


Configuration: same environment variables as authorize.fcgi (OGITO_*,
QGIS_PROJECTS_FOLDER), read from this process' environment. 
Listening port: OGITO_AUTHZ_FCGI_PORT (default 9000).
"""
import os
import socket
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from urllib.parse import quote

import flipflop

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

# authorize.fcgi has no .py extension - load it explicitly
_loader = SourceFileLoader("authorize", os.path.join(SCRIPT_DIR, "authorize.fcgi"))
authorize_module = module_from_spec(spec_from_loader("authorize", _loader))
_loader.exec_module(authorize_module)

CONFIG_PREFIXES = ("OGITO_", "QGIS_PROJECTS_FOLDER")


class AuthorizerServer(flipflop.WSGIServer):
    """flipflop only handles RESPONDER requests - handle AUTHORIZER requests
    like a responder call to /authorize?query=<original query string>."""

    def handler(self, req):
        if req.role == flipflop.FCGI_AUTHORIZER:
            original_query = req.params.get("QUERY_STRING", "")
            req.params["QUERY_STRING"] = "query=" + quote(original_query, safe="")
            req.role = flipflop.FCGI_RESPONDER #set request type to RESPONDER
        return super().handler(req) #call handler (authorize())


def main():
    port = int(os.environ.get("OGITO_AUTHZ_FCGI_PORT", "9000"))

    # flipflop serves the listening socket passed as fd 0 (as under mod_fcgid)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("0.0.0.0", port))
    listener.listen(64)
    os.dup2(listener.fileno(), 0)

    server = AuthorizerServer(authorize_module.authorize) #start server; handler is authorize() from fcgi script
    # configuration for authorize() - request parameters can't override it
    server.environ = {k: v for k, v in os.environ.items() if k.startswith(CONFIG_PREFIXES)}
    print(f"OGITO authorizer listening on port {port}", flush=True)
    server.run()


if __name__ == "__main__":
    main()
