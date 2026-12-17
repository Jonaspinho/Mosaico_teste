"""Gera o site estático para o GitHub Pages na pasta _site."""
import json, shutil
from pathlib import Path
from servidor import ler_csv, perfil

site = Path("_site")
site.mkdir(exist_ok=True)
dados = [perfil(linha, 6) for linha in ler_csv()]
for p in dados:
    print(p["nome"], len(p["videos"]), "vídeos", p.get("erro", ""))
(site / "videos.json").write_text(json.dumps(dados), encoding="utf-8")
shutil.copy("index.html", site / "index.html")
