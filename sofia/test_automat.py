# Teste pentru automat.py (fluxul zilnic de pe GitHub), cu un server local care joacă API-ul Claude și API-ul ElevenLabs.
# Comportamentul verificat: textul trece de validator (cu erorile trimise înapoi), vocea și cuvintele ei ajung unde le
# caută randarea, vocea se reface doar sub 85%, iar cheile nu apar nicăieri în afara antetelor.
# Fără randare și fără publicare (acelea sunt pașii din zilnic.py, rulați pe clipurile reale).
import http.server, io, json, os, shutil, sys, tempfile, threading
from contextlib import redirect_stdout

AICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AICI)
import zilnic  # noqa: E402

zilnic.zi_mod()                                           # modulele zilei se încarcă din depozit, înainte de mutare
TMP = tempfile.mkdtemp()
shutil.copytree(os.path.join(AICI, "zile"), os.path.join(TMP, "zile"))
shutil.copy(os.path.join(AICI, "SCENARIU.md"), TMP)
zilnic.ROOT = TMP
zilnic.FORMAT_NOU = 3                                    # ziua de probă e un text real de format 3
ZI = "2026-12-08"
BUN = json.load(open(os.path.join(TMP, "zile", f"{ZI}.json"), encoding="utf-8"))   # text real, validat
os.remove(os.path.join(TMP, "zile", f"{ZI}.json"))
if os.path.exists(os.path.join(TMP, "zile", f"{ZI}.livrat")):   # ziua de probă a fost livrată de-adevăratelea
    os.remove(os.path.join(TMP, "zile", f"{ZI}.livrat"))

cereri, raspunsuri_claude, cuvinte_scribe = [], [], []


class Fals(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        corp = self.rfile.read(int(self.headers["Content-Length"]))
        cereri.append({"cale": self.path, "antet": dict(self.headers), "corp": corp})
        if self.path == "/v1/messages":
            raspuns = json.dumps({"content": [{"type": "text", "text": raspunsuri_claude.pop(0)}]}).encode()
        elif self.path.startswith("/v1/text-to-speech/"):
            raspuns = b"ID3-voce-falsa"
        elif self.path == "/v1/speech-to-text":
            raspuns = json.dumps({"words": cuvinte_scribe.pop(0)}).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(raspuns)

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fals)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BAZA = f"http://127.0.0.1:{srv.server_port}/v1"
os.environ.update(CLAUDE_API=BAZA + "/messages", ELEVENLABS_API=BAZA, ANTHROPIC_API_KEY="cheie-claude-test",
                  ELEVENLABS_API_KEY="cheie-eleven-test")
import automat  # noqa: E402

reusite = 0


def verifica(conditie, ce):
    global reusite
    if not conditie:
        print("PICAT:", ce)
        sys.exit(1)
    reusite += 1
    print("ok  ", ce)


def tinta():
    return dict(data=ZI, numere=BUN["numere"], nume={k: zilnic.zi_mod().NUME[v] for k, v in BUN["numere"].items()},
        articol="a", text_scris=False, promis_ieri="And tomorrow? December eighth is a three.")


def cuvinte_din(z):
    t, w = 0.0, []
    for s in zilnic.zi_mod().text_voce(z).replace("[whispers]", "").replace("[confidently]", "").split():
        w.append({"text": s, "start": t, "end": t + 0.3, "type": "word"})
        t += 0.35
    return w


# 1. textul: primul răspuns greșit → erorile validatorului se trimit înapoi; al doilea e bun și se salvează
gresit = json.loads(json.dumps(BUN))
gresit["text"]["hook"] = "Hello there."
raspunsuri_claude += ["```json\n" + json.dumps(gresit) + "\n```", json.dumps(BUN)]
with redirect_stdout(io.StringIO()):
    z = automat.scrie_text(tinta())
claude = [c for c in cereri if c["cale"] == "/v1/messages"]
verifica(z == BUN and json.load(open(os.path.join(TMP, "zile", f"{ZI}.json"), encoding="utf-8")) == BUN,
         "textul corectat după erorile validatorului se salvează în zile/<data>.json")
a_doua = json.loads(claude[1]["corp"])
verifica(len(claude) == 2 and a_doua["messages"][-1]["role"] == "user" and "hook" in a_doua["messages"][-1]["content"]
         and a_doua["model"] == "claude-sonnet-5-5" and "Cum scrii textul zilei" in a_doua["system"],
         "a doua cerere conține erorile validatorului; regulile din SCENARIU.md merg ca instrucțiuni")
prima = json.loads(claude[0]["corp"])["messages"][0]["content"]
verifica("2026-12-04" in prima and "December eighth is a three" in prima and '"zi": 3' in prima,
         "modelul primește exemplul de referință, numerele calculate de cod și promisiunea de ieri")
verifica(all(c["antet"].get("X-Api-Key") == "cheie-claude-test" for c in claude), "cheia Claude merge doar în antet")

# 2. textul nu trece de 3 ori → eroare clară, nimic salvat
os.remove(os.path.join(TMP, "zile", f"{ZI}.json"))
raspunsuri_claude += ["nu e json"] * 3
try:
    with redirect_stdout(io.StringIO()):
        automat.scrie_text(tinta())
    verifica(False, "trebuia să cadă")
except RuntimeError as e:
    verifica("după 3 încercări" in str(e) and not os.path.exists(os.path.join(TMP, "zile", f"{ZI}.json")),
             "după 3 texte greșite ziua se oprește cu motivul, fără fișier pe jumătate")

# 3. vocea: TTS cu vocea și modelul Sofiei, apoi Scribe; cuvintele ajung unde le caută randarea
json.dump(BUN, open(os.path.join(TMP, "zile", f"{ZI}.json"), "w"))
cereri.clear()
cuvinte_scribe.append(cuvinte_din(BUN))
with redirect_stdout(io.StringIO()):
    ok = automat.voce(BUN)
tts = [c for c in cereri if "/text-to-speech/" in c["cale"]][0]
verifica(ok and tts["cale"].startswith("/v1/text-to-speech/ZeAKNwnCUSUXxwxcIW97") and json.loads(tts["corp"])["model_id"] == "eleven_v4"
         and json.loads(tts["corp"])["text"] == zilnic.zi_mod().text_voce(BUN),
         "vocea: aceeași voce și același model ca până acum, cu textul exact al validatorului")
stt = [c for c in cereri if c["cale"] == "/v1/speech-to-text"][0]
verifica(b'name="model_id"\r\n\r\nscribe_v2' in stt["corp"] and b"ID3-voce-falsa" in stt["corp"]
         and all(c["antet"].get("Xi-Api-Key") == "cheie-eleven-test" for c in cereri),
         "Scribe primește vocea generată; cheia ElevenLabs merge doar în antet")
aud = os.path.join(TMP, "audio_zile", ZI)
verifica(open(os.path.join(aud, "voice_raw.mp3"), "rb").read() == b"ID3-voce-falsa" and os.path.exists(os.path.join(aud, "words.json")),
         "voice_raw.mp3 și words.json stau unde le ia randarea")

# 3b. o voce deja făcută și verificată (pusă în depozit) nu se mai plătește încă o dată
cereri.clear()
with redirect_stdout(io.StringIO()):
    gata = automat.voce_gata(ZI)
verifica(gata and not cereri, "vocea deja făcută, care trece de verificare, se folosește fără apel la ElevenLabs")
shutil.rmtree(aud)
verifica(not automat.voce_gata(ZI), "fără voce în depozit → se face una nouă")

# 4. vocea care nu spune textul → refăcută o singură dată; a doua oară greșită → ziua se oprește
cereri.clear()
cuvinte_scribe += [[{"text": "bla", "start": 0, "end": 1, "type": "word"}]] * 2
try:
    with redirect_stdout(io.StringIO()):
        automat.fa_ziua(dict(tinta(), text_scris=True))
    verifica(False, "trebuia să cadă")
except RuntimeError as e:
    verifica("sub 85%" in str(e) and len([c for c in cereri if "/text-to-speech/" in c["cale"]]) == 2
             and not os.path.exists(os.path.join(TMP, "zile", f"{ZI}.livrat")),
             "vocea greșită se reface o singură dată, apoi ziua se oprește nemarcată")

# 5. fără secret → spune exact unde se pune
del os.environ["ELEVENLABS_API_KEY"]
try:
    automat.voce(BUN)
    verifica(False, "trebuia să cadă")
except RuntimeError as e:
    verifica("ELEVENLABS_API_KEY" in str(e) and "Secrets" in str(e), "fără cheia ElevenLabs: mesaj cu numele secretului și locul lui")

srv.shutdown()
shutil.rmtree(TMP)
print(f"\n{reusite} verificări trecute")
