#!/usr/bin/env python3
# Clipperul TikTok — evaluarea zilnică (gratis, pe Mac) și reglajul automat, în limite sigure.
#
#   clipper_evaluare.py            evaluează ultimele 24 de ore, reglează pragurile pe creator, scrie raportul
#                                  în ~/ClipperTikTok/evaluari/<zi>.json și îl trimite pe Telegram
#   clipper_evaluare.py --fara-telegram    la fel, fără mesaj (pentru probe)
#
# Ce măsoară: live-uri prinse și ratate, clipuri trimise / aprobate / aruncate (pe creator și pe tip de fază), postări
# reușite și eșuate (cu motivele), cât durează de la aprobare la postare, erorile din jurnal, discul.
# Ce reglează singur (doar cu destule decizii ale lui Lucian, în pași mici și în limite):
#   • creatorul ale cărui clipuri le arunci des devine mai pretențios (scor minim mai mare, mai puține momente);
#   • cel ale cărui clipuri le aprobi des primește mai multe;
#   • ordinea creatorilor (cine se înregistrează primul când sunt prea multe live-uri) după ce aprobi și ce prinde.
# Nu atinge niciodată acordul, regulile de confidențialitate, aprobarea sau contul de postare.
import glob, json, os, re, shutil, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_comun import ACASA, DATE, JURNAL, LIVE, citeste_json, eveniment, gb_liberi, jurnal, scrie_json, trimite  # noqa: E402

EVALUARI = os.path.join(ACASA, 'evaluari')
ZI = 86400
MIN_DECIZII = 5                      # sub atâtea decizii pe creator (7 zile) nu reglăm nimic
LIMITE = {'scor_minim': (6, 9), 'momente_max': (2, 10)}


def in_fereastra(t, de_la, pana_la):
    return isinstance(t, (int, float)) and de_la <= t < pana_la


def decizii(acum, zile):
    """Pe creator și pe tip: câte clipuri ai aprobat / aruncat în ultimele `zile` zile (din registru)."""
    reg = citeste_json(os.path.join(DATE, 'clipuri.json'))
    pe_creator, pe_tip = {}, {}
    for r in reg.values():
        if not in_fereastra(r.get('trimis_la'), acum - zile * ZI, acum):
            continue
        stare = r.get('stare')
        fel = 'aprobat' if stare in ('aprobat', 'postat', 'programat', 'eroare_publicare') else \
            'aruncat' if stare in ('aruncat', 'anulat') else 'asteapta' if stare == 'trimis' else None
        if not fel:
            continue
        for cheie, d in ((r.get('creator') or 'mioara', pe_creator), (r.get('tip') or ('apel' if r.get('cid', '').startswith('apel') else 'moment'), pe_tip)):
            x = d.setdefault(cheie, {'aprobat': 0, 'aruncat': 0, 'asteapta': 0})
            x[fel] += 1
    return pe_creator, pe_tip


def postari(acum):
    reusite, esuate, latente = 0, [], []
    for cale in glob.glob(os.path.join(DATE, 'de_publicat', '*', 'info.json')):
        i = citeste_json(cale)
        if i.get('stare') == 'postat' and in_fereastra(i.get('postat_la'), acum - ZI, acum):
            reusite += 1
            if i.get('aprobat_la'):
                latente.append(i['postat_la'] - i['aprobat_la'])
        elif i.get('stare') == 'eroare' and in_fereastra(i.get('anuntat') or i.get('aprobat_la'), acum - ZI, acum):
            esuate.append((i.get('eroare') or '?')[:120])
    latente.sort()
    return {'reusite': reusite, 'esuate': len(esuate), 'motive': esuate[:5],
            'minute_aprobare_postare': round(latente[len(latente) // 2] / 60, 1) if latente else None}


def jurnal_zi(acum):
    """Din clipper.log: live-uri prinse, înregistrări picate, editări, erori grupate."""
    prinse, picate, editari, erori = set(), 0, 0, {}
    motive_picate = []
    try:
        linii = open(JURNAL, encoding='utf-8', errors='replace').read().splitlines()
    except OSError:
        linii = []
    for l in linii:
        try:
            t = time.mktime(time.strptime(l[:19], '%Y-%m-%d %H:%M:%S'))
        except ValueError:
            continue
        if not in_fereastra(t, acum - ZI, acum):
            continue
        m = re.search(r'@([\w.]+) e live: pornesc', l)
        if m:
            prinse.add(m.group(1))
        if 'a picat imediat' in l:
            picate += 1
            motive_picate.append(re.sub(r'^.*?a picat imediat', 'a picat imediat', l)[:250])
        if 'pornesc taiere' in l or 'pornesc rerandare' in l:
            editari += 1
        if ('eroare' in l or 'n-a ieșit' in l) and 'TikRec' not in l and 'verificarea @' not in l:
            cheie = re.sub(r'[\d:.\-/]+|@[\w.]+|„[^”]*”', '…', l[20:])[:200]
            erori[cheie] = erori.get(cheie, 0) + 1
    return {'conturi_live': len(prinse), 'inregistrari_picate': picate, 'motive_picate': motive_picate[:10], 'editari': editari,
            'erori': sorted(erori.items(), key=lambda x: -x[1])[:6]}


def regleaza(cfg_cale, pe_creator_7z, aplica=True):
    """Reglajul automat, în pași de 1 și în LIMITE; doar pentru creatorii cu momente și cu destule decizii."""
    c = citeste_json(cfg_cale)
    schimbari = []
    for p in c.get('creatori', []):
        if p.get('tip') != 'momente':
            continue
        d = pe_creator_7z.get(p.get('id'), {})
        n = d.get('aprobat', 0) + d.get('aruncat', 0)
        if n < MIN_DECIZII:
            continue
        rata = d['aprobat'] / n
        vechi = {k: p.get(k) for k in LIMITE}
        if rata < 0.25:
            p['scor_minim'] = min(LIMITE['scor_minim'][1], int(p.get('scor_minim') or 7) + 1)
            p['momente_max'] = max(LIMITE['momente_max'][0], int(p.get('momente_max') or 6) - 1)
        elif rata > 0.75:
            p['scor_minim'] = max(LIMITE['scor_minim'][0], int(p.get('scor_minim') or 7) - 1)
            p['momente_max'] = min(LIMITE['momente_max'][1], int(p.get('momente_max') or 6) + 1)
        nou = {k: p.get(k) for k in LIMITE}
        if nou != vechi:
            schimbari.append(f"{p.get('nume')}: ai aprobat {d['aprobat']} din {n} → scor minim {vechi['scor_minim']}→{nou['scor_minim']}, "
                             f"momente {vechi['momente_max']}→{nou['momente_max']}")
    # ordinea: Mioara (apeluri) rămâne prima; ceilalți după câte clipuri le-ai aprobat în 7 zile (cine prinde, e înregistrat primul)
    prim = [p for p in c.get('creatori', []) if p.get('tip') != 'momente']
    rest = [p for p in c.get('creatori', []) if p.get('tip') == 'momente']
    ordonati = sorted(rest, key=lambda p: -pe_creator_7z.get(p.get('id'), {}).get('aprobat', 0))
    if [p['id'] for p in ordonati] != [p['id'] for p in rest]:
        sus = [p['nume'] for p in ordonati[:3] if pe_creator_7z.get(p['id'], {}).get('aprobat')]
        if sus:
            schimbari.append('primii la înregistrare când sunt prea multe live-uri: ' + ', '.join(sus))
    c['creatori'] = prim + ordonati
    c['conturi'] = [a for p in c['creatori'] if p.get('activ', True) is not False for a in p.get('conturi', [])]
    if aplica and schimbari:
        shutil.copy(cfg_cale, cfg_cale + time.strftime('.inainte_de_reglaj_%Y%m%d'))
        scrie_json(cfg_cale, c)
        os.chmod(cfg_cale, 0o600)
    return schimbari


def evalueaza(acum=None, cu_telegram=True):
    acum = acum or time.time()
    zi = time.strftime('%Y-%m-%d', time.localtime(acum - 3600))
    pe_creator, pe_tip = decizii(acum, 1)
    pe_creator_7z, _ = decizii(acum, 7)
    j = jurnal_zi(acum)
    p = postari(acum)
    schimbari = regleaza(os.path.join(ACASA, 'config.json'), pe_creator_7z)
    total = {k: sum(x[k] for x in pe_creator.values()) for k in ('aprobat', 'aruncat', 'asteapta')}
    sesiuni = [citeste_json(c) for c in glob.glob(os.path.join(LIVE, '*', 'sesiune.json'))]
    ev = {'zi': zi, 'la': acum, 'live': j['conturi_live'], 'inregistrari_picate': j['inregistrari_picate'], 'motive_picate': j['motive_picate'], 'editari': j['editari'],
          'clipuri': total, 'pe_creator': pe_creator, 'pe_tip': pe_tip, 'postari': p, 'erori': j['erori'],
          'disc_gb_liberi': round(gb_liberi(), 1), 'sesiuni_deschise': len(sesiuni), 'reglaje': schimbari, 'revizuit_de_claude': False}
    scrie_json(os.path.join(EVALUARI, zi + '.json'), ev)
    decise = total['aprobat'] + total['aruncat']
    tipuri = sorted(((k, v['aprobat'], v['aprobat'] + v['aruncat']) for k, v in pe_tip.items() if v['aprobat'] + v['aruncat']),
                    key=lambda x: -x[1] / x[2])
    linii = [f"📊 Evaluarea zilei ({zi})",
             f"🎥 {j['conturi_live']} conturi prinse live" + (f", {j['inregistrari_picate']} înregistrări picate" if j['inregistrari_picate'] else ''),
             f"✂️ {sum(total.values())} clipuri trimise: {total['aprobat']} aprobate, {total['aruncat']} aruncate, {total['asteapta']} așteaptă"
             + (f" ({round(100 * total['aprobat'] / decise)}% aprobate)" if decise else ''),
             f"📤 {p['reusite']} postate" + (f", {p['esuate']} eșuate" if p['esuate'] else '')
             + (f" · de la „Postează” la TikTok: ~{p['minute_aprobare_postare']} min" if p['minute_aprobare_postare'] is not None else '')]
    if tipuri:
        linii.append('🎯 Ce aprobi cel mai des: ' + ', '.join(f'{k} {a}/{n}' for k, a, n in tipuri[:4]))
    if j['erori']:
        linii.append(f"⚠️ Erori: {sum(n for _k, n in j['erori'])} (cea mai des: {j['erori'][0][0].strip()[:60]} ×{j['erori'][0][1]})")
    linii.append(f"💾 {ev['disc_gb_liberi']} GB liberi")
    if schimbari:
        linii += ['', '🔧 Am reglat singur:'] + ['• ' + x for x in schimbari]
    linii += ['', 'Claude citește evaluarea azi și îți propune îmbunătățiri, cu „Fă-o / Nu”.']
    if cu_telegram:
        trimite('\n'.join(linii), sunet=False)
    eveniment(f'📊 evaluarea zilei {zi}: {total["aprobat"]}/{decise} aprobate, {p["reusite"]} postate')
    jurnal(f'evaluare {zi}: {json.dumps({k: ev[k] for k in ("live", "clipuri", "postari", "reglaje")}, ensure_ascii=False)[:400]}')
    return ev


if __name__ == '__main__':
    print(json.dumps(evalueaza(cu_telegram='--fara-telegram' not in sys.argv), ensure_ascii=False, indent=1)[:3000])
