#!/bin/sh
# A stand-in for scripts/install/install.sh, used only by the site's tests (tests/test_site.py,
# tests/e2e/test_get_e2e.py): the build copies whichever script it is given, prints its sha256 on the guided page, and
# makes the two downloads from it with the line below set to 1.
FROM_DOWNLOAD=0
echo "placeholder installer: the real one is scripts/install/install.sh"
exit 2
