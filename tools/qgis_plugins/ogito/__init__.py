def serverClassFactory(server_iface):
    from .service import OgitoService

    service = OgitoService(server_iface)
    server_iface.serviceRegistry().registerService(service)
    return service
