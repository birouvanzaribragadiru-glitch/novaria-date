#!/usr/bin/env python3
# Înregistrează un live TikTok care rulează acum, până se termină, cu recorderul open-source
# Michele0303/tiktok-live-recorder (în ~/ClipperTikTok/vendor), folosit ca bibliotecă: fără bannerul și instalările lui automate.
# Ia fluxul video direct de la TikTok (nu ecranul): fără comentarii, inimioare sau butoane pe imagine.
# La final face remux în MP4 fără re-encodare (-c copy).
# Folosire: clipper_inregistreaza.py <cont> <folder> [camera_live]      (oprire curată: SIGINT)
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clipper_comun import ACASA, FFMPEG, RECORDER  # noqa: E402

sys.path.insert(0, RECORDER)
COOKIES = os.path.join(ACASA, 'cookies_tiktok.json')   # contul de urmărire (live-urile 18+ cer cont logat); îl pune Lucian


def cookies():
    try:
        c = json.load(open(COOKIES, encoding='utf-8'))
    except (OSError, ValueError):
        c = {}
    return {'sessionid_ss': str(c.get('sessionid_ss') or ''), 'tt-target-idc': str(c.get('tt-target-idc') or 'useast2a')}


def main():
    cont, folder = sys.argv[1].lstrip('@'), sys.argv[2]
    camera = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3].isdigit() else None
    os.makedirs(folder, exist_ok=True)
    from core.tiktok_recorder import TikTokRecorder
    from utils.enums import Mode
    from utils.recorder_config import RecorderConfig
    config = RecorderConfig(mode=Mode.MANUAL, user=cont, room_id=camera, output=folder, ffmpeg_path=FFMPEG,
                            cookies=cookies())
    try:
        TikTokRecorder(config).run()
    except KeyboardInterrupt:
        pass
    except Exception as e:                                # nu e live, TikTok a refuzat etc.: supraveghetorul decide ce face
        print(f'EROARE {type(e).__name__}: {e}', flush=True)
        sys.exit(2)


if __name__ == '__main__':
    main()
