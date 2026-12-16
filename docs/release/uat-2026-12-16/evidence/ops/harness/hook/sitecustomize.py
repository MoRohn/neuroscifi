"""UAT ops lane test hook (NOT product code): when UAT_WEB_PORT is set, hosts *.uat.test resolve to a fake public
address whose connections go to the loopback fixture server; UAT_NET=offline refuses every other connection,
UAT_NET=dnsfail fails every other name lookup, UAT_NET=portal sends every host to the fixture server."""
import os
import sys

if os.environ.get("UAT_WEB_PORT"):
    import importlib.abc
    import importlib.util

    FAKE = "45.79.0.1"
    PORT = int(os.environ["UAT_WEB_PORT"])
    NET = os.environ.get("UAT_NET", "")

    def _patch(net):
        import socket
        real_resolve, real_connect = net._default_resolver, net._default_connector

        def resolver(host, port):
            h = host.lower().rstrip(".")
            if h.endswith(".uat.test") or NET == "portal":
                return [FAKE]
            if NET == "dnsfail":
                raise socket.gaierror(socket.EAI_AGAIN, "Temporary failure in name resolution (uat dnsfail)")
            return real_resolve(host, port)

        def connector(ip, port, timeout):
            if ip == FAKE:
                return socket.create_connection(("127.0.0.1", PORT), timeout=timeout)
            if NET in ("offline", "dnsfail", "portal"):
                raise OSError(101, "Network is unreachable (uat offline)")
            return real_connect(ip, port, timeout)
        net._default_resolver, net._default_connector = resolver, connector

    class _Finder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name != "neuroscifi.webcortex.net":
                return None
            sys.meta_path.remove(self)
            spec = importlib.util.find_spec(name)
            sys.meta_path.insert(0, self)
            loader = spec.loader
            orig = loader.exec_module

            def exec_module(module):
                orig(module)
                _patch(module)
            loader.exec_module = exec_module
            return spec

    sys.meta_path.insert(0, _Finder())
