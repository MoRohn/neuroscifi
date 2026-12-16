# The kill -9 matrix on individual crash1 (S-main, stand-ins). Each line: KIND TARGET N [--delay S]
cd "$(dirname "$0")"
T="timeout 600 /home/rohn/neuroscifi/.venv/bin/python trial.py crash1"
$T act worker 1 --delay 1
$T act worker 2 --delay 4.5
$T act all 1 --delay 4.5
$T searching worker 2
$T reading worker 3
$T synth worker 3
$T queued worker 2
$T searching console 2
$T reading all 3
$T synth sup 2
$T searching pocket 2
$T talk console 3
$T talk all 1
$T checkpoint console 1 --delay 0.05
$T checkpoint console 1 --delay 0.2
$T checkpoint console 1 --delay 0.5
$T checkpoint all 1 --delay 0.15
$T forget console 1 --delay 0.05
$T forget console 1 --delay 0.2
$T forget all 1 --delay 0.1
$T idle sup 1
