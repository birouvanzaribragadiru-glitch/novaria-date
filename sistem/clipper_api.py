#!/usr/bin/env python3
# Analiza clipperului prin API-ul Claude, de pe Mac mini (Lucian, 4 dec. 2026: sarcina Claude consuma prea multe credite).
# Cu `analiza_prin: api` în config, banda trimite singură cererile de analiză și verificările pe imagine la Sonnet 5.5
# și scrie fișierele pe care până acum le scria sarcina (analiza_live.json, analiza.json, verdictul din vizual/).
# Dacă API-ul refuză (fără credit, cheie greșită), sarcina Claude le preia, ca înainte, iar Lucian află.
# Testul de alegere a modelului (4 dec.): Pe cererile reale deja analizate de sarcină, întreabă Haiku 5.5 și Sonnet 5.5 cu aceleași
# instrucțiuni și compară ce aleg cu ce a ales sarcina: JSON valid, câte momente de tăiat, cât se suprapun, cât costă.
# Rezultatele: ~/ClipperTikTok/test_api/ (răspunsurile fiecărui model + rezumat.json); rezumatul pleacă și pe Telegram.
import glob, json, os, re, time

import claude_api
import clipper_dans
from clipper_comun import ACASA, DATE, LIVE, cfg, citeste_json, creator_al, jurnal, scrie_json, trimite

AICI = os.path.dirname(os.path.abspath(__file__))

TEST_DIR = os.path.join(ACASA, 'test_api')
TEST_GATA = os.path.join(TEST_DIR, 'rezumat.json')
MODELE = (claude_api.HAIKU, claude_api.SONNET)
PRET = {claude_api.HAIKU: (0.10, 0.50, 0.125, 0.01), claude_api.SONNET: (2.0, 10.0, 2.50, 0.10)}   # $/M: intrare, ieșire, cache scris, citit
CERERI_PE_ZI = 100                                        # ~79 pe 4 dec., cu 5 ore și jumătate de pauză
MAX_PERECHI = 12
MODEL = claude_api.SONNET                                 # ales pe 4 dec.: Haiku nota prea jos și sărea avertismentele
STARE = os.path.join(DATE, 'analiza_api.json')            # {ok, motiv, la}: API-ul refuză → sarcina preia o oră, apoi reîncerc
LUCRU_MAX = 3                                             # cereri la API în paralel
EFORT = 'low'                                             # Lucian, 6 dec.: „scade costul extrem de mult” (gândirea era ~80% din ieșire)
MARCAJ_VECHI = 15 * 60                                    # un marcaj de lucru mai vechi e al unui fir mort (Mini repornit)
NU_RAMANE_LA_API = 20 * 60                                # după atât fără rezultat, sarcina o ia oricum
RELUARE = 3600                                            # o cerere la care API-ul a renunțat se reia după o oră (sarcina e oprită)
REFUZ_CONT = re.compile(r'credit|authentication|x-api-key|permission|billing', re.I)


def activ():
    """Analiza merge prin API: e cerută în config și API-ul n-a refuzat în ultima oră."""
    if cfg().get('analiza_prin') != 'api':
        return False
    st = citeste_json(STARE)
    return st.get('ok') is not False or time.time() - st.get('la', 0) > 3600


def stare(ok, motiv=''):
    st = citeste_json(STARE)
    scrie_json(STARE, {'ok': ok, 'motiv': motiv, 'la': time.time()})
    if not ok and st.get('ok') is not False:
        trimite(f'⚠️ Analiza prin API-ul Claude s-a oprit: {motiv}\nCererile așteaptă și le reiau singur din oră în oră (sarcina Claude e oprită).')
    elif ok and st.get('ok') is False:
        trimite('✅ Analiza prin API-ul Claude merge din nou.', sunet=False)


def marcaj(cerere, sufix):
    """Marcajul API-ului pentru cererea de acum (cererile live au mereu același nume: unul de la cererea trecută nu contează)."""
    m = citeste_json(cerere + sufix)
    try:
        return m if m and abs(m.get('cerere_mtime', 0) - os.path.getmtime(cerere)) < 1 else {}
    except OSError:
        return {}


def la_api(cerere):
    """Cererea e a API-ului: sarcina n-o ia, decât dacă API-ul a renunțat la ea sau stă de prea mult fără rezultat."""
    if not activ() or not os.path.exists(cerere) or marcaj(cerere, '.api_esuat'):
        return False
    return time.time() - os.path.getmtime(cerere) < NU_RAMANE_LA_API


def de_luat(cerere):
    """API-ul poate începe acum cererea (n-o lucrează alt fir, a trecut pauza după o eroare). Una la care a renunțat
    o reia după o oră: sarcina Claude e oprită (Lucian, 7 dec.), deci altfel n-ar mai lua-o nimeni."""
    renuntat = marcaj(cerere, '.api_esuat')
    if renuntat:
        return time.time() - renuntat.get('la', 0) > RELUARE
    m = marcaj(cerere, '.api')
    if not m:
        return True
    return time.time() - m.get('la', 0) > (60 if m.get('eroare') else MARCAJ_VECHI)


def cost_logat(model, uz, ce):
    c = cost(model, uz)
    try:
        with open(os.path.join(ACASA, 'api_cost.jsonl'), 'a', encoding='utf-8') as f:
            f.write(json.dumps({'la': round(time.time()), 'model': model, 'ce': ce, 'cost': round(c, 5)}) + '\n')
    except OSError:
        pass
    return c


def esuat(cale_m, cerere, m, e):
    """Încercarea a căzut: a doua oară (sau dacă API-ul refuză contul), cererea rămâne sarcinii."""
    m.update(eroare=str(e)[:300], la=time.time())
    if REFUZ_CONT.search(str(e)):
        stare(False, str(e)[:200])
    if m.get('incercari', 0) >= 2 or REFUZ_CONT.search(str(e)):
        scrie_json(cerere + '.api_esuat', m)
        if os.path.exists(cale_m):
            os.remove(cale_m)
        jurnal(f'{cerere}: API-ul n-a reușit ({e}); o ia sarcina')
    else:
        scrie_json(cale_m, m)


def analizeaza_cererea(cerere, iesire):
    """O cerere de analiză (cerere_live.md / cerere_analiza.md) → fișierul pe care îl citește banda."""
    cale_m = cerere + '.api'
    m = marcaj(cerere, '.api')
    try:
        m.update(la=time.time(), incercari=m.get('incercari', 0) + 1, cerere_mtime=os.path.getmtime(cerere))
    except OSError:                                       # cererea a dispărut între timp (live încheiat, refăcută)
        return False
    m.pop('eroare', None)
    scrie_json(cale_m, m)
    t0 = time.time()
    try:
        text = open(cerere, encoding='utf-8').read()
        analiza, uz = analizeaza(text, MODEL, efort_pentru(cerere), clipper_dans.planse(os.path.dirname(cerere), text))
    except (OSError, RuntimeError, ValueError) as e:
        esuat(cale_m, cerere, m, e)
        return False
    for f in (cale_m, cerere + '.api_esuat'):
        if os.path.exists(f):
            os.remove(f)
    scrie_json(iesire, analiza)
    stare(True)
    c = cost_logat(MODEL, uz, os.path.basename(cerere))
    folder = os.path.basename(os.path.dirname(cerere))
    jurnal(f'{folder}: {os.path.basename(cerere)} analizată prin API în {time.time() - t0:.0f} s ({c:.3f} $)')
    return True


def verifica_imaginea(cale):
    """Verificarea pe imagine a unui moment (vizual/<id>.json): planșa + ce se spune → ok / scor / motiv în același fișier."""
    v = citeste_json(cale)
    md = open(os.path.join(AICI, 'clipper_sarcina.md'), encoding='utf-8').read()
    reguli = md[md.index('## 6.'):]
    sistem = ('Ești verificatorul pe imagine al clipperului TikTok al lui Lucian. Primești planșa cu 4 cadre a unui moment și datele '
              'lui. Decizi după regulile de mai jos și răspunzi DOAR cu JSON-ul {"ok": true sau false, "scor": 1-10, "motiv": "…"}, '
              'fără alt text. Pașii despre fișiere nu te privesc.\n\n' + reguli)
    date = {k: v.get(k) for k in ('creator', 'titlu', 'tip', 'scor_analiza', 'durata', 'text')}
    try:
        text, uz = claude_api.intreaba(MODEL, [claude_api.imagine(v['plansa']), {'type': 'text', 'text': json.dumps(date, ensure_ascii=False)}],
                                       sistem=sistem, max_tokens=8000, efort=EFORT)
        r = raspuns_json(text)
        scor = float(r.get('scor'))
    except (OSError, KeyError, TypeError, RuntimeError, ValueError) as e:
        if REFUZ_CONT.search(str(e)):
            stare(False, str(e)[:200])
        v = citeste_json(cale)
        v.update(api_esuat=str(e)[:200])                  # o face sarcina (sau pleacă neverificat după 3 ore)
        scrie_json(cale, v)
        return False
    v = citeste_json(cale)                                # poate s-a schimbat între timp (sarcina, expirare)
    if 'ok' in v or v.get('expirat_la'):
        return False
    v.update(ok=bool(r.get('ok')) and scor >= 6, scor=round(scor, 1), motiv=str(r.get('motiv') or '')[:120],
             verificat_la=time.time(), prin='api')
    scrie_json(cale, v)
    cost_logat(MODEL, uz, 'vizual')
    return True


def instructiuni(cerere):
    """Ce primește modelul ca instrucțiuni: regulile analizei din clipper_sarcina.md (1A și 1B) și ghidul SEO al creatorului."""
    md = open(os.path.join(AICI, 'clipper_sarcina.md'), encoding='utf-8').read()
    reguli = md[md.index('## 1A.'):md.index('## 2.')]
    m = re.search(r'ghidul SEO: `([^`]+)`', cerere)
    ghid = ''
    for cale in ([m.group(1)] if m else []) + [os.path.join(ACASA, 'ghid_viral.md')]:
        cale = os.path.expanduser(cale)
        if os.path.exists(cale):
            ghid = open(cale, encoding='utf-8').read()
            break
    return ('Ești analistul clipperului TikTok al lui Lucian. Primești o cerere (cererea de analiză a unui live) și răspunzi '
            'DOAR cu obiectul JSON pe care sarcina l-ar scrie în fișier (`analiza_live.json` pentru o cerere „ÎN CURS”, '
            '`analiza.json` pentru cererea de după live): fără niciun text înainte sau după, fără ```. Pașii despre fișiere '
            '(citește, scrie .tmp, mv, verifică) și uneltele (vidIQ) nu te privesc: ai tot ce-ți trebuie aici; doar conținutul JSON.\n\n' + reguli
            + ('\n\n# Ghidul SEO al creatorului\n\n' + ghid if ghid else ''))


def raspuns_json(text):
    """JSON-ul din răspunsul modelului (tolerează ``` sau un rând în plus în jur)."""
    text = text.strip()
    if '{' not in text:
        raise ValueError('niciun JSON în răspuns')
    return json.loads(text[text.index('{'):text.rindex('}') + 1])


def efort_pentru(cerere):
    """Efortul cererii: cel din profilul creatorului (`efort_api`; Mioara: „high”, Lucian, 6 dec.), altfel EFORT."""
    cont = str(citeste_json(os.path.join(os.path.dirname(cerere), 'sesiune.json')).get('cont') or '').lower()
    p = creator_al(cont=cont) if cont else {}
    return p.get('efort_api') if p.get('efort_api') and cont in [a.lower() for a in p.get('conturi', [])] else EFORT


def analizeaza(cerere, model, efort=EFORT, planse=()):
    """Analiza unei cereri cu un model, cu planșele ei de cadre, [(numărul, calea)]. Întoarce (analiza, uz)."""
    continut = cerere
    if planse:
        continut = [b for k, cale in planse for b in ({'type': 'text', 'text': f'Planșa {k}:'}, claude_api.imagine(cale))]
        continut.append({'type': 'text', 'text': cerere})
    text, uz = claude_api.intreaba(model, continut, sistem=instructiuni(cerere), max_tokens=32000, timeout=600, efort=efort)
    analiza = raspuns_json(text)
    if not isinstance(analiza.get('momente', []), list) or not isinstance(analiza.get('apeluri', []), list):
        raise ValueError('lipsesc listele `momente` / `apeluri`')
    return analiza, uz


def perechi():
    """Cererile deja analizate de sarcină: (folder, cerere, analiza sarcinii), cele mai noi întâi."""
    gasite = []
    for folder in sorted(glob.glob(os.path.join(LIVE, '*')), reverse=True):
        for cerere in sorted(glob.glob(os.path.join(folder, 'cerere_live_*.md'))) + [os.path.join(folder, 'cerere_analiza.md')]:
            n = re.search(r'cerere_live_(\d+)\.md$', cerere)
            analiza = os.path.join(folder, f'analiza_live_{n.group(1)}.json' if n else 'analiza.json')
            if os.path.exists(cerere) and os.path.exists(analiza):
                gasite.append((folder, cerere, analiza))
    return gasite[:MAX_PERECHI]


def de_taiat(analiza):
    """Ce s-ar tăia: apelurile și momentele cu scor de la 8 în sus, ca intervale (start, end)."""
    return [(float(x.get('start') or 0), float(x.get('end') or 0)) for x in (analiza.get('apeluri') or []) + (analiza.get('momente') or [])
            if (x.get('scor') or 0) >= 8]


def se_suprapun(a, b):
    return min(a[1], b[1]) - max(a[0], b[0]) > 0.3 * min(a[1] - a[0], b[1] - b[0])


def cost(model, uz):
    intrare, iesire, scris, citit = PRET[model]
    return (uz.get('input_tokens', 0) * intrare + uz.get('output_tokens', 0) * iesire
            + uz.get('cache_creation_input_tokens', 0) * scris + uz.get('cache_read_input_tokens', 0) * citit) / 1e6


def test(trimite):
    """Testul o dată: fiecare model pe aceleași cereri; rezumatul pe Telegram și în test_api/rezumat.json."""
    os.makedirs(TEST_DIR, exist_ok=True)
    lista = perechi()
    if not lista:
        trimite('ℹ️ Testul API: n-am găsit încă cereri analizate de sarcină cu care să compar. Îl reiau mai târziu.', sunet=False)
        return None
    trimite(f'🧪 Pornesc testul Haiku 5.5 față de Sonnet 5.5 pe {len(lista)} cereri reale (câteva minute).', sunet=False)
    rez = {m: {'cereri': 0, 'json_bun': 0, 'de_taiat': 0, 'comune': 0, 'cost': 0.0, 'secunde': 0.0, 'erori': []} for m in MODELE}
    sarcina_total = 0
    for folder, cerere, cale_sarcina in lista:
        text = open(cerere, encoding='utf-8').read()
        ale_sarcinii = de_taiat(json.load(open(cale_sarcina, encoding='utf-8')))
        sarcina_total += len(ale_sarcinii)
        for model in MODELE:
            r = rez[model]
            r['cereri'] += 1
            t0 = time.time()
            try:
                analiza, uz = analizeaza(text, model)
            except (RuntimeError, ValueError) as e:
                r['erori'].append(f'{os.path.basename(folder)}/{os.path.basename(cerere)}: {str(e)[:120]}')
                continue
            r['secunde'] += time.time() - t0
            r['json_bun'] += 1
            r['cost'] += cost(model, uz)
            ale_lui = de_taiat(analiza)
            r['de_taiat'] += len(ale_lui)
            r['comune'] += sum(1 for a in ale_lui if any(se_suprapun(a, b) for b in ale_sarcinii))
            nume = f"{os.path.basename(folder)}__{os.path.basename(cerere)[:-3]}__{model}.json"
            json.dump({'analiza': analiza, 'uz': uz}, open(os.path.join(TEST_DIR, nume), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    linii = [f'🧪 Testul API, pe {len(lista)} cereri reale (sarcina a ales {sarcina_total} clipuri de tăiat):']
    for model in MODELE:
        r = rez[model]
        bune = max(1, r['json_bun'])
        r['pe_luna'] = round(r['cost'] / bune * CERERI_PE_ZI * 30, 1)
        linii.append(f"• {model}: {r['json_bun']}/{r['cereri']} răspunsuri bune, {r['de_taiat']} clipuri de tăiat "
                     f"({r['comune']} la fel ca sarcina), ~{r['secunde'] / bune:.0f} s pe cerere, ~{r['pe_luna']} $/lună"
                     + (f", {len(r['erori'])} erori" if r['erori'] else ''))
    json.dump({'la': time.time(), 'perechi': [[os.path.basename(f), os.path.basename(c)] for f, c, _ in lista], 'sarcina': sarcina_total,
               'modele': rez}, open(TEST_GATA, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    trimite('\n'.join(linii) + '\n\nClaude citește și răspunsurile, ca să judece și calitatea, nu doar cifrele.', sunet=False)
    return rez
