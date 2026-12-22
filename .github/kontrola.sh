#!/usr/bin/env bash
# Kontrola před commitem i v GitHubu: žádná hesla v repozitáři, PHP bez chyb, výpočet sil sedí s referencí.
set -euo pipefail
cd "$(dirname "$0")/.."
if git ls-files | grep -E '(^|/)(tajne\.php|pokusy\.json|\.env)$|soukrome/relace/'; then echo "V repozitáři je soubor s heslem nebo daty ze serveru"; exit 1; fi
php -l web/index.php
php -l web/soukrome/tisk.php
python3 -I -m py_compile .github/over_web.py zdroj/aplikace09/sestav.py zdroj/dily/patch.py zdroj/tisk/*.py kontrola/tempo_schodu.py
grep -q 'Require all denied' web/app/.htaccess
grep -q 'Require all denied' web/soukrome/.htaccess
grep -q 'Disallow: /' web/robots.txt
test -s web/app/emil-h22.html
python3 -I zdroj/luna/sestav.py --kontrola
node --check zdroj/luna/scena.js
node --check zdroj/luna/rozhrani.js
node testy/t_luna.js
(cd testy && node t_engine.js)
(cd testy && node t_proudy.js)
(cd testy && node t_emil_eta.js)
(cd testy && node t_audit.js)
python3 -I -m py_compile kontrola/audit_serv.py kontrola/audit_plastu.py zdroj/audit/sestav.py
node --check kontrola/export_r17.js && node --check zdroj/audit/rozhrani.js && node --check zdroj/audit/vysledky.js
python3 -I -m py_compile kontrola/prepocet.py kontrola/doladeni.py .github/over_upravu.py zdroj/uprava-kloubu/revize.py zdroj/revize/nova_revize.py zdroj/revize/mezery_r17.py zdroj/r15/stranka_r15.py zdroj/r15/dynamika.py zdroj/uprava-kloubu/audit_upravy.py zdroj/uprava-kloubu/build_r14.py zdroj/revize/revize_pevnost.py zdroj/revize/stranka_r17.py zdroj/revize/zved_r17.py kontrola/pevnost/zkousky.py kontrola/pevnost/mezery_pole.py kontrola/pevnost/prelez_volne.py kontrola/pevnost/prelez_r17.py
node --check kontrola/pevnost/mezery_pole.js && node --check kontrola/pevnost/prelez_ladeni.js && node --check zdroj/dily/panel.js
cmp -s kontrola/r14engine.js zdroj/uprava-kloubu/r14engine.js || { echo "kontrola/r14engine.js se liší od zdroj/uprava-kloubu/r14engine.js"; exit 1; }
python3 -I testy/t_h22_r21.py
python3 -I testy/t_h22_r22.py
python3 -I testy/t_h22_r23.py
python3 -I testy/t_mezery_r17.py
echo "Kontrola prošla"
