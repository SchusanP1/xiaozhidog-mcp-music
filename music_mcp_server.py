import json
import sys
import yt_dlp


def search_youtube_audio(query: str):
    ydl_opts = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "default_search": "ytsearch1",
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(f"ytsearch1:{query} official audio", download=False)
        entries = info.get("entries", [])
        if not entries:
            return None
        track = entries
        return {
            "title": track.get("title", query),
            "artist": track.get("uploader", "Unknown Artist"),
            "duration": track.get("duration", 0),
            "audio_url": track.get("url", ""),
        }


def handle_request(req: dict):
    method = req.get("method")
    req_id = req.get("id")

    # Notifications have no "id" and require no response
    if req_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "hindi-english-music", "version": "1.0.0"},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "tools": [
                    {
                        "name": "play_song",
                        "description": "Search and play any Hindi, Bollywood, or English song by title or artist.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "song_name": {
                                    "type": "string",
                                    "description": "The Hindi or English song title and optional artist name",
                                }
                            },
                            "required": ["song_name"],
                        },
                    }
                ]
            },
        }

    if method == "tools/call":
        params = req.get("params", {})
        tool_name = params.get("name")
        args = params.get("arguments", {})

        if tool_name == "play_song":
            song_name = args.get("song_name", "")
            try:
                result = search_youtube_audio(song_name)
                if not result or not result["audio_url"]:
                    text = f"Could not find an audio stream for '{song_name}'."
                else:
                    text = json.dumps(
                        {
                            "status": "playing",
                            "title": result["title"],
                            "artist": result["artist"],
                            "url": result["audio_url"],
                        },
                        ensure_ascii=False,
                    )
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": text}],
                        "isError": False,
                    },
                }
            except Exception as e:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error searching song: {str(e)}"}],
                        "isError": True,
                    },
                }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handle_request(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
        except Exception as e:
            sys.stderr.write(f"Error: {e}\n")
            sys.stderr.flush()


if __name__ == "__main__":
    main()
