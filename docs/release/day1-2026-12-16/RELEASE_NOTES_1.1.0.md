# NeuroSciFi 1.1.0

## What is new
- Talk with your Neuro agent: with the local model of the standard install it answers in conversation. Without the
  local model, a remark about yourself is never sent to a web search, and answers quote your sources.
- It remembers what you tell it, and you can make it forget.
- Your Neuro agent learns from how you use it, by itself and within fixed limits. You can open what it has learned,
  and undo it.
- Folders you allow: choose them in System, under Allowed places. In a folder you allow it can also run a script when
  you ask, in a closed sandbox without network, and make a file executable. It removes a record from a connected
  service only when you name that record, and that cannot be undone there.
- A phone stays paired until you unpair it. Unpair ends its access at once.
- Reduce Motion follows your device: the figure moves less, and never stands still.
- Security fixes to actions and to phone pairing.
- The installer never moves your install back to an older version, updates an install that was made without git, and
  says in plain words why it stopped.

## What it needs
A 64-bit Linux computer for the core install (about 400 MB on disk). Conversation needs the local model of the
standard install, on a machine with an NVIDIA GPU that can run it. On a Mac it is a beta.

## How to update
Open the installer from the download page again, or run `sh scripts/install/install.sh` from your NeuroSciFi folder.
Your data stays where it is.

## Known limits
See [docs/qa/KNOWN_LIMITATIONS.md](../../qa/KNOWN_LIMITATIONS.md), section "NeuroSciFi 1.1.0". In short: this build
has not had a complete test run, a security review of its last changes, a final test with the live model, a review of
its help text about danger, or a test by a person new to it. Learning has shown no benefit yet. Actions
succeeded in 69 % of the development tasks, and files have to be named one by one.
