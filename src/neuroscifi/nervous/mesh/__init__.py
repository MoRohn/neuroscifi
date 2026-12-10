"""The device mesh (NERVOUS SPEC 15, lane N13): one Neuro, one developing connectome, several points of embodiment.

The home is the individual: it holds the memory, the grants, the skills and every decision. A device that embodies
the agent holds a key, a home-signed copy of the grants that name it, home-signed skill copies, and its own owner's
allow-list; it never decides, never widens anything and does nothing without its home.

- `protocol`: the messages: canonical JSON bodies signed with webcortex/signing.py's NSF-ACT-* forms, the caps, and
  the screen of what may cross devices (SPEC 15.6).
- `home`: the home's side: the owner's invite, approval and revocation, the request handler and the optional manual
  loopback listener (`nsf nervous mesh serve`).
- `store`: the device's own small database (`<individual>.embodiment.sqlite`): its home, its owner's allow-list, the
  grant and skill copies, and the requests it performed (at most once).
- `embody`: the device's side: enrolment, adverts, and the pull loop that performs one operation at a time.
- `delegate`: the home's provider for an environment of an enrolled device (levels/__init__.py hands it over).
- `sync`: skill copies with version vectors (SPEC 15.7).
- `cli`: `nsf nervous devices | enrol | approve | revoke-device` and `nsf nervous mesh ...`.

Transport in this landing: HTTP on loopback only; no TLS, no discovery, no scanning, no listener started by anything
but the owner's command.
"""
