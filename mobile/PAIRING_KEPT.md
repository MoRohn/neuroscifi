# A phone stays paired: threat review (Day 1 package 7, owner decision O-3)

Status: written before the code, 2026-12-16. **Waits for a security reviewer** before it is accepted.

## What changes

Until now Pocket held the pairing credential in tab memory only (POC-07, DD-2): a reload or a closed tab unpaired the
phone, and the pairing stayed on your machine as an orphan (DAY1-M01). Keeping it across a reload took a passphrase
vault, for 24 hours.

From now on:

1. **On the phone.** After pairing, Pocket keeps the credential and the pinned signing key of your machine in the
   browser's IndexedDB for this origin, sealed (AES-GCM) with a device key that the browser generates
   **non-extractable** (`crypto.subtle.generateKey(..., false, ...)`) and keeps beside it. On load, Pocket unseals it
   and checks it with your machine before it says "Paired" (as the vault's copy is checked today, P-02).
2. **On the machine.** The console's **Add a phone** page lists every paired device (name, when it was paired, whether
   it is your own) with **Unpair**. Unpair removes the device row at once; the next request of that phone gets 403, and
   the phone then deletes its sealed copy. When the device was the last of its family, the family's conversation,
   research and what was learned from them go through the one forget (`pocket.server.forget_family`), as
   `nsf pocket erase-pairing` does.
3. **Unchanged.** The service worker never holds or reads the credential (ADR-039/040, DD-2: an empty push only). The
   credential is revocable on the machine; Pocket talks only to your machine, over TLS with your own CA. The passphrase
   vault stays for episodes and saved findings.

## What a non-extractable key does and does not protect

- **Does:** no script, of this origin or any other, can read the device key's bytes (`exportKey` fails). The credential
  is never written to storage as plain text. A page of **another origin** cannot open this origin's IndexedDB at all
  (same-origin policy), so it can neither read the sealed copy nor use the key.
- **Does not:** a script running **in Pocket's own origin** can still ask the browser to decrypt with the key, so the
  seal is no defence against code injected into Pocket (Pocket's CSP is `script-src 'self'`, no inline script, no third
  party, which is the defence there). On disk, browsers keep a non-extractable key in the profile's storage: anyone who
  copies the **whole browser profile** copies the key with the sealed credential. The seal does not tie the credential
  to the hardware (WebCrypto has no hardware-bound key for web pages).

## Threats

| Case | What happens | What protects | What is left |
|---|---|---|---|
| A lost **unlocked** phone | Whoever holds it opens Pocket and is paired, as with any signed-in app. It could also make a link code and pair another device of the finder's (K-1). | **Unpair** on the console (immediate). Unpair now also removes every device that was linked through the phone, directly or further down, and the console's list shows who linked whom (K-1). The device goes before its family is forgotten, so nothing asked in between is left behind (K-3). | Until you unpair, the finder can ask and read what that family may. Unpair it as soon as you miss the phone. The console now shows who linked a device, its last use and what Unpair takes, before the press (K-4). Not built, and not required (owner O-8, 2026-12-17: K-1 is closed by Unpair taking every linked device): a link code that needs a fresh code from your machine, and a name per device. A finder can still link a device until you unpair. |
| The owner's **own phone**, unlocked in someone else's hand (K-2) | A phone marked as your own talks as you and follows your tasks: whoever holds it unlocked sees what you told your Neuro agent about yourself and the last 20 exchanges of your conversation, and talks as you. Keeping the pairing makes this last beyond one tab. | The phone's own lock (owner O-8, 2026-12-17). Pairing now says plainly that whoever holds the phone unlocked can read what you told your Neuro agent and your last exchanges, and talk to it as you, and asks "Keep this phone paired?" with "Only for now". An optional code seals the kept pairing; see "What a short code protects" below. Unpair on the console. | Without a code, a kept pairing on your own phone is as private as that phone's lock screen. |
| A lost **locked** phone | The browser's storage is encrypted by the phone's own lock (iOS data protection, Android file-based encryption). | The phone's lock; Unpair. | A phone with a weak lock code; a phone that was never locked. |
| A **shared phone** (one browser profile, several people) | Everyone who uses that browser on that phone is paired, and so can read that pairing's conversation and research (K-5). | Pairing asks "Is this your own phone?" (package 2): a shared phone should answer **No**, so it keeps its own history and never talks as you. **Forget this pairing** on the phone; Unpair on the console. **Lock and clear view** now also drops the kept pairing (K-5). | Pairing now asks "Keep this phone paired?", says that everyone who uses this browser could then read the conversation, and offers "Only for now" (this tab only) and an optional code (K-5, O-8). Nothing is kept until the answer. A phone used by others should not be marked as your own. |
| A **copied browser profile** (a backup tool, malware, another user account with access to the files) | The copy carries the key and the sealed credential, so it is paired too. | Unpair on the console revokes every copy at once (the credential, not the copy, is what the machine accepts). | The copy works on your network until you unpair it. The machine cannot always tell two copies of one pairing apart: both send the same credential, so no list can promise to show a copy (K-4). Malware on the phone is out of scope: it could read tab memory as well. |
| A **malicious page of another origin** | Cannot read Pocket's IndexedDB or its key; cannot call Pocket's API with the credential (it does not have it; the bridge refuses other origins, `Origin` check, and requires the bearer credential). | Same-origin policy; the bridge's Origin check; CSP `frame-ancestors 'none'`. | Nothing new compared with tab memory. |
| An **attacker on the network** | Sees only TLS to your machine; the credential is never sent in a URL. | TLS with your own CA; the pinned signing key of your machine checks every research reply. | A phone that trusted a wrong CA certificate at setup (code 1); unchanged by this change. |
| An **unpaired phone that comes back** (unpaired on the console while it was off, or out of range) | It still holds the sealed copy; at its first request your machine answers 403, Pocket says the pairing was removed and deletes its copy. | The machine decides; the phone's copy is only a key that no longer opens anything. | Nothing: it must be paired again with a new code. |
| A **restored backup** (a phone backup restored to the same or another phone) | If the backup carries the browser's site data (some full-device backups do), the restored phone is paired with the same credential, and both answer to it. | The device list shows each pairing; Unpair revokes it everywhere. | Two phones using one credential are not told apart by the machine. Unpair and pair the new phone again if you restored a backup elsewhere. |

## Safari, private windows, storage that disappears

- **Safari (iOS, macOS):** Safari may delete a site's script-written storage (IndexedDB included) after 7 days without a
  visit when the site is opened in the browser; a web app added to the Home Screen is exempt. Then the phone is simply
  unpaired again, as before this change: it shows **Not paired yet** and the pairing stays listed on the console, where
  Unpair removes it. Recommended: add Pocket to the Home Screen.
- **Private windows** (Safari, Firefox, Chrome Incognito): IndexedDB is kept only for the window's life and deleted
  when it closes. A phone paired in a private window is unpaired when the window closes; the device list shows that
  pairing until you unpair it.
- **No IndexedDB or no WebCrypto** (old browsers, some embedded views): Pocket keeps the pairing in tab memory, as
  before, and says so ("This tab is paired; a reload will forget it").
- The browser may also clear storage under storage pressure. In every case the result is the old behaviour (unpaired
  after a reload), never a pairing that cannot be revoked.

## Not changed by this review

The credential's format, its server-side storage and the pairing codes are as before (POC-07 transport rules: one-use
5-minute invitation, per-pairing revocable credential, loopback by default, LAN only with TLS). What changes in POC-07
is "in tab memory" → "on the device, sealed with a non-extractable device key, revocable on the machine".

## Open for the security reviewer

1. Whether a phone that is not marked as the owner's own should keep its pairing by default, or only after a "Keep this
   phone paired" choice at pairing.
2. Whether the device list should show when each pairing was last used, so a copied or restored credential is easier
   to spot. The review answered yes (K-4): the last use is now recorded, to the minute, and returned by the console's
   device list; showing it on the page waits for the owner's answer on new wording.

## The security review's findings (Day 1, after this review was first written)

The review found that the phone that stays paired was not safe to ship as built:
- K-1 (high): a device a stolen phone linked lived on after Unpair. Fixed in the machine: Unpair removes every device
  linked through the phone, and the console names them before the press. Not built, and not required by the owner
  (O-8): a link code that needs a fresh code from the machine.
- K-2 (high): the owner's own phone, unlocked, shows told facts and the last 20 exchanges and talks as the owner. The
  owner decided (O-8): the phone's lock protects it; pairing says so plainly and offers an optional code (built).
- K-3 (medium): a request landing during Unpair could be left behind. Fixed: the device goes first, then the forget.
- K-4 (medium): last use recorded and shown on the console with who linked whom; naming a device is not built.
- K-5 (medium): Lock and clear drops the kept pairing; pairing asks "Keep this phone paired?" with "Only for now"
  (built, O-8; the wording is package 7's, not approved by the owner).

## What a short code protects (O-8)

The optional code seals the kept pairing a second time, inside the device-key seal, under a key derived from the code
(PBKDF2-SHA-256, 600 000 rounds, a random salt; `field-model.mjs` `vaultKey`). The code is never stored or sent. Pocket
asks for it when it opens and after 5 minutes away; until then the credential is not in memory. Three wrong codes are
free, then each wait doubles from 30 seconds to at most an hour, and the count survives a reload. A forgotten code means
Forget this pairing and pairing again; Unpair on the console ends the old pairing.

- It protects against a person who holds the unlocked phone for a short while and guesses by hand: a 4-digit code
  takes days of waiting to try through the page.
- It does not protect against a copied browser profile or anyone who can read the phone's storage: the sealed copy
  and its salt can be guessed offline, where no wait applies. A 4-6 digit code falls in seconds to minutes on one
  computer; only a long passphrase resists. Unpair stays the defence: the copy is useless once the machine refuses it.
- It does not protect against code running in Pocket's page (malware, an injected script): it sees the credential once
  the code is entered. The wait is kept in the same storage, so someone who can edit that storage can reset it.
