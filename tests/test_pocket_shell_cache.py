"""Pocket's offline shell and its cache name (package W).

The service worker (src/neuroscifi/pocket/web/sw.js) precaches the files in `shell` under the cache name `CACHE`. An
installed Pocket fetches them again only when that name changes, so a change to any precached file without a new name
leaves phones on the old file. This test pins the digest of the shell's files for each cache name: a file that changes
fails here until `CACHE` is bumped and a line for the new name is added to SHELL (every later package that changes a
shell file appends one)."""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "neuroscifi"
SW = WEB / "pocket" / "web" / "sw.js"
# (cache name, sha256 of the shell's files under that name), oldest first; the last line is today's.
SHELL = [
    ("neuroscifi-pocket-shell-38", "f484316e4a5d96445a5e9f3f45bb58c37c4b1ec83a258767800118d82e305c27"),
    ("neuroscifi-pocket-shell-39", "75be6363c78cbf0b0aa55ab6166f910ecebb95bd37809b9363673c99c5002830"),
    ("neuroscifi-pocket-shell-40", "df1352bf988b7532ed53b2f7026f9b2bc604dc86685e1fbf8a7053b7f2864aba"),
    ("neuroscifi-pocket-shell-41", "f49ce11d7b86c43b07b1ab767b4a64ad985ac23b5fee2fb55e19cb8ff93f9e8a"),
    ("neuroscifi-pocket-shell-42", "bfc4da56bfb9b086ce4a71b8ce57ce87ae2d6c072b445198eb982c70e008f37c"),
    ("neuroscifi-pocket-shell-43", "bbb459150216c7cc33b195689e3bf1e4d474b9cc5e26e05a0502ee01131e4345"),
    ("neuroscifi-pocket-shell-44", "e520e57badd173c0b5d8fd8ebc466bcd76e278cba177adf55a4e3f1e9791f0ef"),
    ("neuroscifi-pocket-shell-45", "1548e23d11a28b13572efd07b15275e619720ed11e3bee623ce1dbe56f2028f1"),
    ("neuroscifi-pocket-shell-46", "c465f83fdd79bee73d971e773ecbd46d30358d1941d1ba8130d3fc239a8c3c93"),
    ("neuroscifi-pocket-shell-47", "74b87d02982488d21adb896bc06b02fa0e6b8eb1c0e7a70bc137dc316a1229cd"),   # LIVING S3a
    ("neuroscifi-pocket-shell-48", "977ddb6ec013bbc02fbf8b6033fd76e07f69220e2a2a2d4a4505bcb4726fc61b"),
    ("neuroscifi-pocket-shell-49", "9d5eb074f95804314e4edb1b14d889f18d967a91e35a2e235eca88305192c1b5"),   # LIVING S2b-2
    ("neuroscifi-pocket-shell-50", "33bdbf06e57529744990aba732e49bb1022b1699b631e8730cc5a1df149090c7"),   # LIVING L2b
    ("neuroscifi-pocket-shell-51", "78c5adc0043b8f341a256af99cf248044b9ad18aed585c3b59b299fcd656ac66"),
    ("neuroscifi-pocket-shell-52", "4033ad87ddb21db9f198fc51670b3e0941b70d5169277eae85f90954457dcad3"),   # NERVOUS (research-ui.mjs: the act statuses)
    ("neuroscifi-pocket-shell-53", "4bc81e7705837760af243450623db3ad44b954887385cb9219be9ac4ac0c623c"),   # E2 (ask.mjs: the focused control is brought clear after a page move the person did not make)
    ("neuroscifi-pocket-shell-54", "878b1fd5d999bac932a15519da3b75c6a7b5839b6dd05b36f5e16878a2a02f30"),   # V1 P-c/P-a (channel.mjs: seq order, fast pace after a send; the answer forms)
    ("neuroscifi-pocket-shell-55", "c69653014aa3f048669e045aec2e81d2e2531b2ae93fa9e92d84ad305664b623"),   # V1 P-b/P-d/P-e (continuity on the line, the structured forms, read-only following)
    ("neuroscifi-pocket-shell-56", "59d53fbece79905fee6262fb84c33c622579c3f41dfa75d6189cc3fa53bf443d"),   # V1 w1 (the kept what-if on Pocket's report, read only; the research discard words)
    ("neuroscifi-pocket-shell-57", "787b2d420c54a4263066f48068138582be38c4911308723d6671bef55897ff6b"),   # V1 s1 ("No project" only beside a continuation or its card)
    ("neuroscifi-pocket-shell-58", "e8ec678681d7ff60b95b26de684e4d9a43a6921a6d75a49e24f0a30dc65cb658"),   # V1 f2 (no Discard for a report finished with gaps)
    ("neuroscifi-pocket-shell-59", "72b2cc44107248048b36acd3a6ba39bbde2be29f639b976d105ebb249acacc47"),   # V1 f3 (the card's permissions: what it may do next)
    ("neuroscifi-pocket-shell-60", "6620cb9375229b30e31b10a4c3ab959a0cf067b08070eec906d9ed2b87bab32e"),   # the living body (morphology, nerve, expression, organism, living; docs/presence/MORPHOGENESIS.md)
    ("neuroscifi-pocket-shell-61", "b7768765a7fc0324d10327708cc94d19cbe899c5f962578f0229c3b6ac8a7960"),   # the conversation bubble (bubble.mjs; ADR-149)
    ("neuroscifi-pocket-shell-62", "4ce5dcb6a9554bc502e90d9b8b753743c1cf3aeaa3d283b5d877392c8f0b3593"),   # who drives this research stays reachable beside its open report
    ("neuroscifi-pocket-shell-63", "98d577c5cdb966cac432dbc50928435b2ddc0fd01b9ccdd8d9b4accfe4d82125"),   # the bubble's fold slides in, its buttons full size from the first frame
    ("neuroscifi-pocket-shell-64", "0448a62ea0353949f7cf9d1540cb9003a57928aebc6465099030c12262e011a7"),   # RELATIONAL (talk-card.mjs, a conversation reply in the bubble; ADR-150)
    ("neuroscifi-pocket-shell-65", "742e46170b45fccb5bbd705d6586963810c7c49ebb26bd544005fa1c574ea924"),   # the conflict cautions in one sentence (ADR-151)
    ("neuroscifi-pocket-shell-66", "7ca07c1dec6edec8496ec842e4063746d7150313a6fad2f9c4c49e17bdfe6a65"),   # the form follows the conversation: five modules more (ADR-152)
    ("neuroscifi-pocket-shell-67", "c0c87f85d5a67972a0e86d396d3b1be0e1bc793fce3ca11df68b052810fe1047"),   # Day 1: How we talk lists what you told, each to forget
    ("neuroscifi-pocket-shell-68", "66eb71f1e0642037ac04da099669bfb871bef6f6239b593b9087337dbd2af5bc"),   # a phone stays paired, sealed on the device (Day 1, O-3)
    ("neuroscifi-pocket-shell-69", "871fcc0c1e97a499706c6325bf5aa524cadd7f61e5d7437d61b230e817a2aab1"),   # plain words: no HTTP status, a busy or stopped machine, a stopped action (Day 1)
    ("neuroscifi-pocket-shell-70", "e125c40bc9d3e1dc54ff616f599178f5ad5570b998fc2c5772af6f57a891d4fb"),   # day1 merged into package 7
    ("neuroscifi-pocket-shell-71", "36f9af496848a160ad14706601534cd14527403d97960a2512afbb76cb08a670"),   # packages 4, 5 and 7 joined on day1
    ("neuroscifi-pocket-shell-72", "1d19971b287f74d339277784cc5f793ab899ba4f8336c7cb24a9de243bcf9f8a"),   # package 1 joined on day1
    ("neuroscifi-pocket-shell-73", "e3a614f8a423a651223006bc5fb0a09ef8e9373bcbf71e868d662aac6d12be2b"),   # main joined: the entity makes things and holds them (ADR-153)
    ("neuroscifi-pocket-shell-74", "c74784b1d1ead1d9dd202d61779dc7eb46db1f196e37247f9e3dce194ff4f8d4"),   # Day 1 re-review N1: no offer from the server, no Look it up
    ("neuroscifi-pocket-shell-75", "7932f11e35efb79ba6840cc290e4e48d7a5c804c36c8989a5b4577a5afcc1ae7"),   # Lock and clear also drops the kept pairing (Day 1 K-5)
    ("neuroscifi-pocket-shell-76", "5361a5aacecebbc25a95b89a0892e492209e00b07285d5f7f00bbbbf57b3e474"),   # the offline line names no product (brand standard)
    ("neuroscifi-pocket-shell-77", "0445c33e4e96d8adb0cfbb5f99d66d0c77ffc3c863f3fdc613052f4b0ad68a1b"),   # packages 1 to 7, their last rounds, joined on day1
    ("neuroscifi-pocket-shell-78", "416a3535f732480efeda87150467262b9606f2942eeedc8dd4978c345a142147"),   # Day 1 package 6 part B joined: Send, three lines, Reduce Motion, Menu pages, microphone words
    ("neuroscifi-pocket-shell-79", "11eab1703fdbd94823395082a393e6505c7cb4d199b2048ceefc98f60ff052f2"),   # Day 1 packages 7 and 8 joined: keep this phone paired? and its code; learning never asks
    ("neuroscifi-pocket-shell-80", "fc27d572dc4535fb154378cf30bc9d0cb3c0b3923ad2152d5036c9dff556514d"),   # Responsive conversation and reading
    ("neuroscifi-pocket-shell-81", "168c4ac970debcb5d00682680da48d68c6e6383d069b1c57a9696e0123a7f8cc"),   # Citation Back and motion preference
    ("neuroscifi-pocket-shell-82", "5adc171093016a96cae3c9c1ee90518f7a41edbee5cbd4e520a60e994db57b69"),
    ("neuroscifi-pocket-shell-83", "445bb9e93d8f27998c611978e47e11566b226688db44bdd6e908c69382b4dd24"),
    ("neuroscifi-pocket-shell-84", "90765b712603a8ec2b86b805f261e14312e69eff61caf23e079cbde0315af67c"),
    ("neuroscifi-pocket-shell-85", "ded4334866a2ff02dab0fa545f3167ca5cbd263926286faacfa9a9b57b70bfe2"),
    ("neuroscifi-pocket-shell-86", "483e663906573642c59ddf92e3d92e729cec7ca8645091b524211f605aab6451"),
    ("neuroscifi-pocket-shell-87", "a0658373f66b5e7646558d8cb9676739d71eba3006939adb41c4980884c55b67"),
    ("neuroscifi-pocket-shell-88", "8cbdebe53870c3dced7f715391439720d47b184b02cabfa10f490e4597e812b4"),
    ("neuroscifi-pocket-shell-89", "5c425757636915e948b2653d333f9e0a453e389a37898138565221310ebe0b4d"),
]
MESSAGE = "a precached file changed: bump CACHE in sw.js and add a new line here"


def cache_and_shell(text):
    cache = re.search(r'^const CACHE="([^"]+)";', text, re.M).group(1)
    listed = re.search(r"^const shell=\[(.*?)\];", text, re.M | re.S).group(1)
    return cache, re.findall(r'"([^"]+)"', listed)


def source(path):
    """The file a served path of the shell comes from."""
    if path == "/":
        return WEB / "pocket" / "web" / "index.html"
    for prefix, folder in (("/presence/", "presence"), ("/voice/", "voice")):
        if path.startswith(prefix):
            return WEB / folder / "web" / path[len(prefix):]
    return WEB / "pocket" / "web" / path[1:]


def shell_digest(paths):
    h = hashlib.sha256()
    for path in sorted(paths):
        h.update(path.encode() + b"\0" + hashlib.sha256(source(path).read_bytes()).hexdigest().encode() + b"\n")
    return h.hexdigest()


def number(name):
    return int(name.rsplit("-", 1)[1])


def test_the_history_is_ordered_and_its_digests_distinct():
    names = [n for n, _ in SHELL]
    assert all(number(a) < number(b) for a, b in zip(names, names[1:])), names
    assert len({d for _, d in SHELL}) == len(SHELL)


def test_every_shell_path_is_a_file_of_the_product():
    _, paths = cache_and_shell(SW.read_text())
    assert len(paths) == len(set(paths)) == 71, paths      # Day 1 O-3: pair-keep.mjs
    assert [p for p in paths if not source(p).is_file()] == []
    assert "/presence/agent.mjs" in paths     # the agent's words, imported by Pocket's and the voice panel's modules


def test_the_cache_name_changes_with_the_shell():
    cache, paths = cache_and_shell(SW.read_text())
    name, digest = SHELL[-1]
    assert cache == name, f"sw.js says {cache}, the last line of SHELL {name}: {MESSAGE}"
    assert shell_digest(paths) == digest, f"{MESSAGE} (the shell's digest is now {shell_digest(paths)})"


def test_a_changed_shell_file_is_caught(tmp_path, monkeypatch):
    """The check itself: one byte more in one precached file changes the digest."""
    _, paths = cache_and_shell(SW.read_text())
    before = shell_digest(paths)
    copy = tmp_path / "agent.mjs"
    copy.write_bytes(source("/presence/agent.mjs").read_bytes() + b"\n")
    real = source
    monkeypatch.setattr(sys.modules[__name__], "source", lambda p: copy if p == "/presence/agent.mjs" else real(p))
    assert shell_digest(paths) != before
