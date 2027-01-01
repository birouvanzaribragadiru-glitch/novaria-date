#!/usr/bin/env python3
# Scrie versiune.json pentru actualizarea automată: versiunea din sistem.py, noutățile (argumentul) și SHA-256 pentru fiecare fișier.
# Folosire, din folderul sistem/ al depozitului: python3 publica.py "Ce e nou, pe un rând"
import hashlib, json, os, re, sys
AICI = os.path.dirname(os.path.abspath(__file__))
FISIERE = ['sistem.py',                                  # doar ce ia Mac mini-ul singur; lansatorul nu se actualizează
           'clipper.py', 'clipper_comun.py', 'clipper_inregistreaza.py', 'clipper_chat.py', 'clipper_transcrie.py',
           'clipper_analiza.py', 'clipper_dans.py', 'clipper_taie.py', 'clipper_banda.py', 'clipper_panou.py', 'clipper_evaluare.py', 'clipper_juriu.py',
           'clipper_sarcina.md',
           'sofia.py', 'postare.py', 'claude_api.py', 'clipper_api.py']
cod = open(os.path.join(AICI, 'sistem.py'), encoding='utf-8').read()
versiune = re.search(r"^VERSIUNE = '([\d.]+)'", cod, re.M).group(1)
man = {'versiune': versiune, 'noutati': ' '.join(sys.argv[1:]).strip(),
       'fisiere': [{'nume': n, 'sha256': hashlib.sha256(open(os.path.join(AICI, n), 'rb').read()).hexdigest()} for n in FISIERE]}
json.dump(man, open(os.path.join(AICI, 'versiune.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print(json.dumps(man, ensure_ascii=False, indent=1))
