"""Seekable playback of history files explicitly selected in the desktop UI."""
import re


def serve_video(handler):
    key = handler.path[6:]
    item = handler.server.studio.videos.get(key)
    if not item or handler.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin':
        return handler.reply({}, status=404)
    try:
        source = item['path'].open('rb')
    except OSError:
        return handler.reply({'error':'成片文件不可用'}, status=404)
    with source:
        length = source.seek(0, 2)
        start, end = 0, length - 1
        header = handler.headers.get('Range')
        if header:
            match = re.fullmatch(r'bytes=(\d{1,18})-(\d{0,18})', header)
            if match:
                start = int(match[1])
                end = min(int(match[2] or end), end)
            if not match or start > end:
                handler.send_response(416)
                handler.send_header('Content-Range', f'bytes */{length}')
                handler.end_headers()
                return
        handler.send_response(206 if header else 200)
        if header:
            handler.send_header('Content-Range', f'bytes {start}-{end}/{length}')
        handler.send_header('Content-Type', 'video/mp4')
        handler.send_header('Accept-Ranges', 'bytes')
        handler.send_header('Content-Length', str(end-start+1))
        handler.send_header('Cache-Control', 'no-store')
        handler.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        handler.end_headers()
        source.seek(start)
        try:
            while start <= end:
                block = source.read(min(262144, end-start+1))
                if not block:
                    break
                handler.wfile.write(block)
                start += len(block)
        except ConnectionError:
            # Browsers close an outstanding range when seeking.
            handler.close_connection = True
