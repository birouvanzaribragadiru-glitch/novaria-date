"""Clipul zilnic al Sofiei, de la cap la coadă, fără om și fără credite din planul Claude. Rulează pe GitHub Actions
(.github/workflows/sofia.yml): textul prin API-ul Claude, vocea și verificarea ei prin API-ul ElevenLabs, randarea aici,
apoi release-ul „sofia-<data>”, de unde Mac mini-ul ia clipul și îl postează (postare.py, la fiecare tură).

  python3 automat.py      -> zilele de mâine până peste 3 zile care nu sunt gata (cel mult 2 pe rulare), fiecare cap-coadă

Cheile vin din mediu (secretele depozitului): ANTHROPIC_API_KEY, ELEVENLABS_API_KEY. Nu apar în jurnal.
Regulile din SARCINA_ZILNICA.md rămân: o voce se reface o singură dată, doar sub 85% potrivire; un pas care cade
oprește ziua (fără .livrat, o reia rularea următoare), iar zilele de după ea așteaptă, pentru că textul lor pornește
de la teaserul ei.
"""
import glob, json, os, re, sys, urllib.error, urllib.request, uuid

import zilnic

CLAUDE_API = os.environ.get("CLAUDE_API", "https://api.anthropic.com/v1/messages")
ELEVEN_API = os.environ.get("ELEVENLABS_API", "https://api.elevenlabs.io/v1")
MODEL_TEXT = "claude-sonnet-5-5"            # textul zilei; aceeași alegere ca la clipper (4 dec.): bun și ieftin
MODEL_SCRIBE = "scribe_v2"
INCERCARI_TEXT = 3                           # după fiecare încercare greșită, modelul primește erorile validatorului
EXEMPLU = "2026-12-04"                       # ziua de referință din SCENARIU.md
EXEMPLU4 = "2026-12-10"                      # ziua de referință din SCENARIU4.md (formatul 4)
MAX_ZILE = 2


def cheie(nume):
    v = os.environ.get(nume, "").strip()
    if not v:
        raise RuntimeError(f"lipsește secretul {nume} (Settings → Secrets and variables → Actions în depozit)")
    return v


def cerere(url, corp, antet, timeout=300):
    """POST; întoarce octeții răspunsului. La eroare HTTP, motivul dat de server (fără cheie)."""
    req = urllib.request.Request(url, data=corp, headers=antet, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{url.split('?')[0]} a răspuns {e.code}: {e.read().decode(errors='replace')[:300]}")
    except (urllib.error.URLError, TimeoutError) as e:
        raise RuntimeError(f"{url.split('?')[0]} nu răspunde: {e}")


# ------------------------------------------------------------ textul zilei (API-ul Claude)
def zi_json(data):
    return os.path.join(zilnic.ROOT, "zile", f"{data}.json")


def context_text(t):
    """Ce primește modelul pentru o zi: numerele (calculate de cod), promisiunea de ieri, exemplul de referință
    și zilele trecute cu același număr (ca să nu se repete)."""
    zi = zilnic.zi_mod()
    acelasi = []
    for f in sorted(glob.glob(os.path.join(zilnic.ROOT, "zile", "*.json"))):
        d = os.path.basename(f)[:-5]
        if d != t["data"] and zi.numere(d)["zi"] == t["numere"]["zi"]:
            acelasi.append(json.load(open(f, encoding="utf-8"))["text"])
    return (f"Scrie zile/{t['data']}.json.\n\nNumerele zilei (calculate de cod, nu le schimba): {json.dumps(t['numere'])}; "
            f"în cuvinte: {json.dumps(t['nume'])}; articolul: „{t['articol']}”.\n"
            f"Promisiunea din teaserul de ieri, pe care ziua de azi trebuie s-o țină: {t['promis_ieri'] or '(nu există)'}\n\n"
            f"Exemplul de referință (forma exactă, alt număr):\n{open(zi_json(EXEMPLU4 if zilnic.FORMAT_NOU == 4 else EXEMPLU), encoding='utf-8').read()}\n\n"
            f"Zile trecute cu același număr ({len(acelasi)}): scrie altfel (alte mișcări, alte exemple, altă umbră).\n"
            + "\n".join(json.dumps(x, ensure_ascii=False) for x in acelasi[-6:])
            + ("\n\nRăspunde doar cu JSON-ul zilei (format: 4, data, numere, text, ecran), fără nimic în jur." if zilnic.FORMAT_NOU == 4
               else "\n\nRăspunde doar cu JSON-ul zilei (data, numere, text, ecran), fără nimic în jur."))


def json_din(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("răspunsul nu conține JSON")
    return json.loads(m.group(0))


def scrie_text(t):
    """Scrie zile/<data>.json prin API-ul Claude; după fiecare încercare greșită trimite înapoi erorile validatorului."""
    data = t["data"]
    sistem = ("Ești autoarea textelor zilnice ale Sofiei (canalul de numerologie „Sofia's Spiritual Journey”). "
              "Urmezi întocmai regulile de mai jos.\n\n"
              + open(os.path.join(zilnic.ROOT, "SCENARIU4.md" if zilnic.FORMAT_NOU == 4 else "SCENARIU.md"), encoding="utf-8").read())
    mesaje = [{"role": "user", "content": context_text(t)}]
    erori = []
    for _ in range(INCERCARI_TEXT):
        corp = json.dumps({"model": MODEL_TEXT, "max_tokens": 16000, "system": sistem, "messages": mesaje}).encode()
        r = json.loads(cerere(CLAUDE_API, corp, {"content-type": "application/json", "anthropic-version": "2023-06-01",
                                                 "x-api-key": cheie("ANTHROPIC_API_KEY")}))
        raspuns = "".join(b.get("text", "") for b in r.get("content") or [] if b.get("type") == "text")
        try:
            z = json_din(raspuns)
            erori = zilnic.erori_text(z, data)
        except ValueError as e:
            z, erori = None, [f"JSON nevalid: {e}"]
        if not erori:
            json.dump(z, open(zi_json(data), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            print(f"{data}: textul e bun ({len(zilnic.sablon(z).text_voce(z).split())} cuvinte rostite)")
            return z
        print(f"{data}: textul are {len(erori)} erori; îl trimit înapoi")
        mesaje += [{"role": "assistant", "content": raspuns or "{}"},
                   {"role": "user", "content": "Validatorul a găsit:\n- " + "\n- ".join(erori) + "\n\nDă JSON-ul întreg, corectat."}]
    raise RuntimeError(f"textul pentru {data} n-a trecut de validator după {INCERCARI_TEXT} încercări: {'; '.join(erori[:5])}")


# ------------------------------------------------------------ vocea și cuvintele ei (API-ul ElevenLabs)
def voce(z):
    """voice_raw.mp3 (aceeași voce ca până acum) + scribe.json (cuvintele cu timpi). Întoarce potrivirea cu textul."""
    data = z["data"]
    aud = os.path.join(zilnic.ROOT, "audio_zile", data)
    os.makedirs(aud, exist_ok=True)
    antet = {"xi-api-key": cheie("ELEVENLABS_API_KEY")}
    text = zilnic.sablon(z).text_voce(z)
    mp3 = cerere(f"{ELEVEN_API}/text-to-speech/{zilnic.VOCE['voice_id']}?output_format=mp3_44100_128",
                 json.dumps({"text": text, "model_id": zilnic.VOCE["model_id"]}).encode(), dict(antet, **{"content-type": "application/json"}))
    open(os.path.join(aud, "voice_raw.mp3"), "wb").write(mp3)
    if os.path.exists(os.path.join(aud, "voice.wav")):  # vocea veche, curățată pentru mixaj, nu mai e valabilă
        os.remove(os.path.join(aud, "voice.wav"))
    granita = uuid.uuid4().hex
    parti = [(k, v) for k, v in (("model_id", MODEL_SCRIBE), ("language_code", "en"), ("tag_audio_events", "false"),
                                 ("timestamps_granularity", "word"))]
    corp = b"".join(f"--{granita}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode() for k, v in parti)
    corp += (f"--{granita}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"voice.mp3\"\r\n"
             f"Content-Type: audio/mpeg\r\n\r\n").encode() + mp3 + f"\r\n--{granita}--\r\n".encode()
    r = json.loads(cerere(f"{ELEVEN_API}/speech-to-text", corp, dict(antet, **{"content-type": f"multipart/form-data; boundary={granita}"})))
    json.dump({"words": r.get("words") or []}, open(os.path.join(aud, "scribe.json"), "w"), ensure_ascii=False)
    try:
        zilnic.cuvinte(data, os.path.join(aud, "scribe.json"))
        return True
    except SystemExit as e:
        print(f"{data}: {e}")
        return False


def voce_gata(data):
    """O voce făcută deja (pusă în depozit de o rulare de mână) se folosește dacă trece de verificare: nu se plătește de două ori."""
    scribe = os.path.join(zilnic.ROOT, "audio_zile", data, "scribe.json")
    if not (os.path.exists(scribe) and os.path.exists(os.path.join(os.path.dirname(scribe), "voice_raw.mp3"))):
        return False
    try:
        zilnic.cuvinte(data, scribe)
        return True
    except SystemExit:
        return False


# ------------------------------------------------------------ o zi, cap-coadă
def pas(ce, f, *a):
    """zilnic.py oprește un pas greșit cu sys.exit(motiv); aici devine o eroare cu numele pasului."""
    try:
        return f(*a)
    except SystemExit as e:
        if e.code not in (None, 0):
            raise RuntimeError(f"{ce}: {e.code}")


def fa_ziua(t):
    data = t["data"]
    z = json.load(open(zi_json(data), encoding="utf-8")) if t["text_scris"] else scrie_text(t)
    pas("validatorul", zilnic.valideaza, data)
    if not voce_gata(data) and not voce(z) and not voce(z):   # refăcută o singură dată, doar sub 85%
        raise RuntimeError("vocea nu spune textul (sub 85% potrivire), nici a doua oară")
    pas("randarea", zilnic.randeaza, data)
    pas("publicarea", zilnic.publica, data)
    pas("marcarea", zilnic.marcheaza, data)


def main():
    lista = zilnic.zile_de_facut()[:MAX_ZILE]
    if not lista:
        print("nimic de făcut")
        return 0
    for t in lista:
        try:
            fa_ziua(t)
            print(f"{t['data']}: gata, publicat")
        except RuntimeError as e:
            print(f"::error::{t['data']}: {e}")
            return 1                                   # zilele de după pornesc de la teaserul acesteia: așteaptă
    return 0


if __name__ == "__main__":
    os.chdir(zilnic.ROOT)
    sys.exit(main())
