#!/usr/bin/env python3
# Analiza clipperului prin API-ul Claude, de pe Mac mini (Lucian, 4 dec. 2026: sarcina Claude consuma prea multe credite).
# Pasul 1 (acesta): testul. Pe cererile reale deja analizate de sarcină, întreabă Haiku 5.5 și Sonnet 5.5 cu aceleași
# instrucțiuni și compară ce aleg cu ce a ales sarcina: JSON valid, câte momente de tăiat, cât se suprapun, cât costă.
# Rezultatele: ~/ClipperTikTok/test_api/ (răspunsurile fiecărui model + rezumat.json); rezumatul pleacă și pe Telegram.
import glob, json, os, re, time

import claude_api
from clipper_comun import ACASA, LIVE

AICI = os.path.dirname(os.path.abspath(__file__))

TEST_DIR = os.path.join(ACASA, 'test_api')
TEST_GATA = os.path.join(TEST_DIR, 'rezumat.json')
MODELE = (claude_api.HAIKU, claude_api.SONNET)
PRET = {claude_api.HAIKU: (0.10, 0.50, 0.125, 0.01), claude_api.SONNET: (2.0, 10.0, 2.50, 0.10)}   # $/M: intrare, ieșire, cache scris, citit
CERERI_PE_ZI = 100                                        # ~79 pe 4 dec., cu 5 ore și jumătate de pauză
MAX_PERECHI = 12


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
            '(citește, scrie .tmp, mv, verifică) nu te privesc: doar conținutul JSON.\n\n' + reguli
            + ('\n\n# Ghidul SEO al creatorului\n\n' + ghid if ghid else ''))


def raspuns_json(text):
    """JSON-ul din răspunsul modelului (tolerează ``` sau un rând în plus în jur)."""
    text = text.strip()
    if '{' not in text:
        raise ValueError('niciun JSON în răspuns')
    return json.loads(text[text.index('{'):text.rindex('}') + 1])


def analizeaza(cerere, model):
    """Analiza unei cereri cu un model. Întoarce (analiza, uz)."""
    text, uz = claude_api.intreaba(model, cerere, sistem=instructiuni(cerere), max_tokens=8000)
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
