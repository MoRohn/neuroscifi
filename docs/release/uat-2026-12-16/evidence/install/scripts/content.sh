# make an individual with some content on the installed build (run as ada inside the container)
set -x
DB=$HOME/.local/share/neuroscifi/individual.sqlite
nsf knowledge assert --help >/dev/null 2>&1
nsf knowledge assert --db "$DB" "The Atlas report deadline is 14 March 2027." 2>&1 | tail -2
nsf knowledge assert --db "$DB" "The Atlas review budget is 40000 euros." 2>&1 | tail -2
nsf knowledge assert --db "$DB" "Ada's favourite tea is oolong." 2>&1 | tail -2
nsf web ask --db "$DB" "What is the boiling point of water at sea level?" 2>&1 | tail -3
nsf nervous status --db "$DB" 2>&1 | head -8
nsf checkpoint create --db "$DB" 2>&1 | tail -3
nsf checkpoint list --db "$DB" 2>&1 | tail -3
