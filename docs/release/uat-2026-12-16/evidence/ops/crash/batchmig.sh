# migration kill trials (crashpub, S-pub file opened by S-main)
cd "$(dirname "$0")"
P="timeout 400 /home/rohn/neuroscifi/.venv/bin/python mig.py"
$P 2 all --at upgrading
$P 3 opener --at upgrading
$P 2 sup --at upgrading
$P 4 all
