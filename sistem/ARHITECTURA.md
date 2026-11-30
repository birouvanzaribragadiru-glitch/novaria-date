# Clipperul TikTok — arhitectură și flux (v1.24, 1 dec. 2026)

## Ce face
Urmărește live-urile a ~47 de creatori români (54 de conturi), le înregistrează curat, găsește local momentele care pot deveni virale, le taie în clipuri verticale 1080×1920 și, după aprobarea lui Lucian pe Telegram, le postează pe pagina de clipuri (Romanian Legends) prin vidIQ. Învață zilnic ce prinde.

## Fluxul (o sesiune = un live al unui cont)
```
pândă (paralel, 6 deodată) ──► înregistrare (proces separat, supraviețuiește repornirilor)
        │                              │  chat.jsonl (comentarii, cadouri) · TK_*_flv.mp4 (fluxul curat)
        ▼                              ▼
  triaj local, GRATIS: valuri de comentarii, comentarii cu râs/șoc/ceartă, vârfuri de sunet, cuvinte-semnal
        │  (cadourile și like-urile NU contează)
        ▼
  bandă AUDIO (Whisper pe GPU): Mioara = tot live-ul pe bucăți de 5 min; ceilalți = doar ferestrele fierbinți
        │
        ▼
  cerere de analiză (doar ferestrele, o dată la 30 min de live; Mioara la ~4 min) ──► sarcina Claude (Sonnet)
        │  analiza_live.json: apeluri / momente cu tip, scor, test, titlu, descriere SEO, date private de bipuit
        ▼
  bandă VIDEO (ffmpeg, videotoolbox), în paralel cu banda audio: o singură trecere scoate clipul TikTok + copia Telegram
        │  apelurile lungi se împart în părți sub limita TikTok; bip pe datele private; semnătura creatorului pe imagine
        ▼
  Telegram: ✅ Postează / 🗑 Aruncă (cu avertisment „De verificat” unde e cazul) ──► coada de postare
        │
        ▼
  sarcina Claude: postează imediat prin vidIQ pe contul de clipuri (doar creatori cu acord) ──► postari.jsonl
        │
        ▼
  învățare zilnică (la 5 postări noi): statistici pe tip/creator/lungime/oră + pagini-model ──► ghid_viral.md
        (proporții pe tipuri pentru alegerea următoare, ~20% mereu pentru teste)
```

## Cifre măsurate (1 dec. 2026, Mac mini M2, 8 GB)
| Ce | Înainte | Acum |
|---|---|---|
| Un tur de verificare (39 → 54 de conturi) | ~6 s/cont, ~4 min/tur | 6 în paralel, ~1 min/tur |
| Lucru greu | o bandă: o editare de 40 min bloca transcrierea a 13 live-uri | două benzi: audio + video în paralel |
| Editare | 2 treceri (clip + copie Telegram) | 1 trecere: un moment de 36 s în ~9 s |
| Transcriere la creatorii cu momente | tot live-ul (~9 min de Whisper pe oră de live) | doar ferestrele fierbinți (~1–2 min pe oră) |
| Live-uri deodată | 6 | 20 (o înregistrare = ~35–60 MB de memorie, ~0,3 GB pe oră pe disc) |
| Disc | brutul stătea până la decizie (≤ 3 zile), clipurile postate 2 zile | brutul pleacă după tăiere (creatorii cu momente), clipul postat imediat, copia Telegram după trimitere |
| Cost Claude | Opus, la 10 min non-stop, transcrieri întregi | Sonnet; 10 min seara/noaptea, orar ziua; doar ferestre, o dată la 30 min de live |
| Repornire pentru cod nou | doar fără live-uri (rar) | oricând nu se editează nimic; înregistrările se preiau din mers |

## Unde sunt lucrurile
- Cod: `~/SistemAI/clipper*.py` (se actualizează singur din acest depozit). Supraveghetor: job launchd `ro.lucian.clipper`.
- Local, privat (nu în depozit): `~/ClipperTikTok/config.json` (creatori, conturi, acord, setări TikTok), `ghid_viral.md`, `seo_tiktok.md`, `postari.jsonl`, `invatare.json`, `episoade.json`.
- Date: `~/Movies/ClipperTikTok/` (live-uri, clipuri, `de_publicat/`, stare pentru `/acum`).
- Sarcini Claude: `clipper-tiktok` (*/10, 16–03) și `clipper-tiktok-zi` (orar, 03–16), ambele Sonnet, instrucțiuni în `clipper_sarcina.md`.

## Reguli care nu se schimbă
Postare doar după „Postează” și doar pentru creatori cu acord; date private bipuite (ce nu se poate bipui sigur vine cu avertisment); niciodată minori, nuditate, autovătămare, ură; niciodată alt cont decât cel de clipuri.

## Următorii pași cu câștig mare
1. Un proces Whisper permanent (modelul rămâne încărcat; coadă cu priorități) — mai puține reîncărcări cu multe live-uri.
2. Postare automată doar pentru tipurile care prind sigur (după ~50 de postări), aprobare manuală pentru teste.
3. Cont TikTok secundar (sesiune) pentru live-urile care cer logare — doar dacă Lucian vrea și îl configurează el.
4. Testare A/B de titluri pe același tip de moment; ora postării aleasă din statistici.
