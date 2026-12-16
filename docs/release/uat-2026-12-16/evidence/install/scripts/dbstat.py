import sqlite3, sys, json, hashlib
p = sys.argv[1]
c = sqlite3.connect(f'file:{p}?mode=ro', uri=True)
out = {'user_version': c.execute('pragma user_version').fetchone()[0],
       'integrity': c.execute('pragma integrity_check').fetchone()[0], 'tables': {}}
for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name"):
    try: out['tables'][t] = c.execute(f'select count(*) from "{t}"').fetchone()[0]
    except Exception as e: out['tables'][t] = str(e)
for k in ():
    if k in out['tables']:
        try: out[k] = c.execute(f'select * from "{k}"').fetchall()[-5:]
        except Exception: pass
print(json.dumps(out))
