# What a home correction establishes

Two disposable histories ran on Omarchy with the local Qwen service. Each used four fresh Python processes and a simulated clock. The inference service stayed up throughout.

## Reproduction

The [earlier recording](../expression-routing/proof/personal.json) added the cat's whereabouts to a correct answer about Hillwick. A [fresh run of c765567d](before.json) instead reported an eleven-day-old move. That was the age of the message. Both runs passed the old substring check.

Six of the first ten [regression cases](../../../tests/dialogue/test_recall_elaboration.py) failed on that commit on both machines. A correct place name survived alongside unsupported claims, including one sent through the early sentence callback. Read-only SQL showed the corrected home and separate names. Nothing established shared residence.

## Checks after the change

* The [correction check](verified.json) retained the original source turn across restarts, quoted locations, unrelated learning and consolidation. The answers were “Hillwick.” both times. The cat's name and favourite colour were recalled independently. The cat's home remained unknown.
* The [second history](voice.jsonl) exercised 13 voice requests with different names and places. Each speech string matched the screen and the reply read independently from SQLite. Leon had no known home until the user explicitly supplied Birchford. The owner's home stayed Clearwater. The last phase-two question was from a separate user. No research task was created.
* The second history initially produced an invented March move and two false safety responses. Consecutive residence questions now supply their topic to the independent danger reading. Both questions are retained. A regression forces a positive danger decision and checks it still takes precedence.

## Repeat on a configured loopback host

Run from the source root with the environment activated.

```sh
python -m pytest -q tests/dialogue/test_recall_elaboration.py
python scripts/dialogue/verify_personal_memory.py --live
python docs/quality/grounded-recall/voice.py
```

The [live verifier](../../../scripts/dialogue/verify_personal_memory.py) uses complete expected replies. The [voice check](voice.py) starts with transcribed words and ends at the speech payload. It does not measure microphone recognition or audio playback. These scripted cases cover recognised English recall questions. Free conversation, compound requests and medical advice retain their separate checks. No migration or historical transcript rewrite is required.
