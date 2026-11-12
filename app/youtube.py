"""YouTube upload using a refresh token stored as a GitHub Secret."""

TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


def service(cfg):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not (cfg["yt_client_id"] and cfg["yt_client_secret"] and cfg["yt_refresh_token"]):
        raise RuntimeError("YouTube secrets missing (YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN)")
    creds = Credentials(None, refresh_token=cfg["yt_refresh_token"], token_uri=TOKEN_URI,
                        client_id=cfg["yt_client_id"], client_secret=cfg["yt_client_secret"], scopes=SCOPES)
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _playlist(yt, state, cfg, log):
    if state.get("playlist_id"):
        return state["playlist_id"]
    pl = yt.playlists().insert(part="snippet,status", body={
        "snippet": {"title": cfg["playlist_title"], "description": f"{cfg['channel_name']} की सारी कहानियाँ",
                    "defaultLanguage": "hi"}, "status": {"privacyStatus": "public"}}).execute()
    state["playlist_id"] = pl["id"]
    log.info(f"  playlist बनाई: {cfg['playlist_title']}")
    return pl["id"]


def upload(video, thumb, srt, script, cfg, state, log):
    from googleapiclient.http import MediaFileUpload

    yt = service(cfg)
    body = {
        "snippet": {"title": script["yt_title"], "description": script["yt_description"],
                    "tags": script.get("yt_tags", []), "categoryId": "1",
                    "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
        "status": {"privacyStatus": cfg["privacy_status"], "selfDeclaredMadeForKids": True,
                   "embeddable": True, "license": "youtube"},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True,
                                                        mimetype="video/mp4"))
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log.info(f"  upload {int(status.progress() * 100)}%")
    vid = resp["id"]
    privacy = resp.get("status", {}).get("privacyStatus")
    log.info(f"  ✅ अपलोड: https://youtu.be/{vid}  ({privacy})")
    if cfg["privacy_status"] == "public" and privacy != "public":
        log.info("  ⚠ Google API audit होने तक वीडियो private रहेगा — YouTube Studio में Public कर दो।")
    for what, fn in [
        ("thumbnail", lambda: yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb),
                                                                                          mimetype="image/jpeg")).execute()),
        ("captions", lambda: yt.captions().insert(part="snippet", body={"snippet": {
            "videoId": vid, "language": "hi", "name": "हिंदी"}}, media_body=MediaFileUpload(
            str(srt), mimetype="application/octet-stream")).execute()),
        ("playlist", lambda: yt.playlistItems().insert(part="snippet", body={"snippet": {
            "playlistId": _playlist(yt, state, cfg, log),
            "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()),
    ]:
        try:
            fn()
            log.info(f"  {what} ✓")
        except Exception as e:
            log.info(f"  {what} नहीं हुआ: {str(e)[:200]}")
    return vid, privacy
