#!/usr/bin/env python3
# Citește chatul și cadourile unui live TikTok, doar ca date pentru găsirea momentelor tari.
# Nu ajunge niciodată pe imagine și nu păstrează cine a scris: doar momentul (ora exactă, „w”, transformată mai târziu
# în secunda din video), felul (comentariu / cadou / like-uri / privitori) și textul comentariului.
# Fișierul se șterge odată cu înregistrarea.
# Folosire: clipper_chat.py <cont> <folder>      (se oprește la SIGTERM)
import asyncio, json, logging, os, signal, sys, time

logging.disable(logging.CRITICAL)                     # TikTokLive scrie erori interne la evenimente pe care nu le folosim

cont, folder = sys.argv[1].lstrip('@'), sys.argv[2]
iesire = open(os.path.join(folder, 'chat.jsonl'), 'a', encoding='utf-8')


def scrie(tip, **date):
    date.update({'w': round(time.time(), 1), 'tip': tip})
    iesire.write(json.dumps(date, ensure_ascii=False) + '\n')
    iesire.flush()


def client_nou():
    from TikTokLive import TikTokLiveClient
    from TikTokLive.events import CommentEvent, GiftEvent, LikeEvent, RoomUserSeqEvent, LiveEndEvent
    c = TikTokLiveClient(unique_id='@' + cont)
    c.logger.setLevel(logging.CRITICAL)

    @c.on(CommentEvent)
    async def _com(e):
        scrie('com', text=(e.comment or '')[:300])

    @c.on(GiftEvent)
    async def _cadou(e):
        if getattr(e, 'streaking', False):                # se numără o singură dată, la sfârșitul seriei
            return
        g = e.gift
        scrie('cadou', nume=getattr(g, 'name', ''), diamante=int(getattr(g, 'diamond_count', 0) or 0) * int(getattr(e, 'repeat_count', 1) or 1))

    @c.on(LikeEvent)
    async def _like(e):
        scrie('like', n=int(getattr(e, 'count', 0) or 0))

    @c.on(RoomUserSeqEvent)
    async def _privitori(e):
        n = getattr(e, 'm_total', None) or getattr(e, 'total', None) or getattr(e, 'total_user', None)
        if n:
            scrie('privitori', n=int(n))

    @c.on(LiveEndEvent)
    async def _gata(_e):
        scrie('sfarsit')
    return c


async def main():
    oprit = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, oprit.set)
    while not oprit.is_set():                             # dacă legătura cade cât timp înregistrăm, ne reconectăm
        c = client_nou()
        try:
            sarcina = asyncio.create_task(c.connect(fetch_room_info=False))
            asteapta = asyncio.create_task(oprit.wait())
            await asyncio.wait({sarcina, asteapta}, return_when=asyncio.FIRST_COMPLETED)
            if oprit.is_set():
                await c.disconnect()
                sarcina.cancel()
                break
            sarcina.result()
        except Exception as e:
            scrie('eroare', text=f'{type(e).__name__}: {str(e)[:200]}')
        try:
            await asyncio.wait_for(oprit.wait(), timeout=30)
        except asyncio.TimeoutError:
            pass


asyncio.run(main())
