"""Local HTTP servers that bind without a name lookup.

`http.server.HTTPServer.server_bind` calls `socket.getfqdn(host)` to fill `server_name`. On a Mac whose name service
answers slowly that reverse lookup stalled the first server of every process for 35 s (GitHub's macOS runner, run
47928308980). The product never reads `server_name` (only CGI handlers do), so its servers put `NoLookupBind` before
their HTTP server class: it binds exactly as `socketserver.TCPServer` does, then sets `server_name` to the address
as given and `server_port` to the bound port.
"""
import socketserver


class NoLookupBind:
    def server_bind(self):
        host = self.server_address[0]      # as given: the literal address, an IPv6 one has a 4-tuple
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = host, self.server_address[1]
