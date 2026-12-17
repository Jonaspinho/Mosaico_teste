"""Servidor local do mosaico. Uso: python servidor.py  ->  http://localhost:8000"""
import csv, json, time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote
import yt_dlp

PASTA = Path(__file__).parent
CACHE = {}  # (link, n) -> (hora, videos)

def rede_de(link):
    host = (urlparse(link).hostname or "").removeprefix("www.").removeprefix("m.")
    return {"youtube.com": "YouTube", "youtu.be": "YouTube", "tiktok.com": "TikTok",
            "instagram.com": "Instagram", "facebook.com": "Facebook"}.get(host)

def video_direto(rede, link):
    """Link de um vídeo específico (não de um perfil)."""
    u = urlparse(link)
    p = [x for x in u.path.split("/") if x]
    if rede == "Instagram" and len(p) > 1 and p[-2] in ("p", "reel", "tv"):
        return {"player": f"https://www.instagram.com/{p[-2]}/{p[-1]}/embed/"}
    if rede == "Facebook" and ("videos" in p or "reel" in p or "watch" in p):
        return {"player": "https://www.facebook.com/plugins/video.php?href=" + quote(link, safe="")}
    if rede == "TikTok" and "video" in p:
        return {"player": "https://www.tiktok.com/player/v1/" + p[-1]}
    if rede == "YouTube":
        vid = parse_qs(u.query).get("v", [None])[0]
        if not vid and p and (u.hostname == "youtu.be" or p[0] == "shorts"):
            vid = p[-1]
        if vid:
            return {"player": "https://www.youtube.com/embed/" + quote(vid),
                    "capa": f"https://i.ytimg.com/vi/{quote(vid)}/hqdefault.jpg"}

def listar(link, n):
    rede = rede_de(link)
    if not rede:
        raise ValueError("Link não reconhecido")
    direto = video_direto(rede, link)
    if direto:
        return [direto]
    if rede in ("Instagram", "Facebook"):
        raise ValueError(f"{rede} não permite listar os vídeos do perfil. Use o link de um vídeo.")
    url = link.split("?")[0].rstrip("/")
    if rede == "YouTube" and not url.endswith(("/videos", "/shorts", "/streams")):
        url += "/videos"
    opcoes = {"extract_flat": True, "playlistend": n, "quiet": True, "socket_timeout": 20}
    with yt_dlp.YoutubeDL(opcoes) as y:
        itens = list(y.extract_info(url, download=False).get("entries") or [])[:n]
    videos = []
    for e in itens:
        vid = e["id"]
        capas = e.get("thumbnails") or []
        if rede == "YouTube":
            player = "https://www.youtube.com/embed/" + vid
            capa = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        else:
            player = "https://www.tiktok.com/player/v1/" + vid
            capa = capas[-1]["url"] if capas else ""
        videos.append({"player": player, "capa": capa, "titulo": e.get("title") or ""})
    return videos

def perfil(linha, n):
    link = linha.get("link", "")
    r = {"nome": linha.get("nome") or link, "rede": rede_de(link) or "", "videos": []}
    try:
        chave = (link, n)
        if chave not in CACHE or time.time() - CACHE[chave][0] > 600:
            CACHE[chave] = (time.time(), listar(link, n))
        r["videos"] = CACHE[chave][1]
    except Exception as erro:
        r["erro"] = str(erro)[:200]
    return r

def ler_csv():
    texto = (PASTA / "perfis.csv").read_text(encoding="utf-8-sig", errors="replace")
    sep = ";" if ";" in texto.split("\n")[0] else ","
    linhas = csv.DictReader(texto.splitlines(), delimiter=sep)
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in l.items() if k} for l in linhas]

class Pagina(BaseHTTPRequestHandler):
    def enviar(self, corpo, tipo, status=200):
        self.send_response(status)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self.enviar((PASTA / "index.html").read_bytes(), "text/html")
        if u.path != "/api/videos":
            return self.enviar(b"Nao encontrado", "text/plain", 404)
        try:
            n = max(1, min(12, int(parse_qs(u.query).get("n", ["3"])[0])))
            with ThreadPoolExecutor(4) as fila:
                dados = list(fila.map(lambda l: perfil(l, n), ler_csv()))
            self.enviar(json.dumps(dados).encode(), "application/json")
        except Exception as erro:
            self.enviar(str(erro).encode(), "text/plain", 500)

if __name__ == "__main__":
    print("Abra http://localhost:8000  (Ctrl+C para parar)")
    ThreadingHTTPServer(("127.0.0.1", 8000), Pagina).serve_forever()
