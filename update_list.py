import re
import requests
from bs4 import BeautifulSoup

# ⚙️ CONFIGURACIÓN
CHANNEL = "mi_lista_acestream"
M3U_FILE = "ace_prueba.m3u"   # ← si tu archivo no tiene .m3u, cámbialo aquí
DEFAULT_GROUP = "Añadidos"
# -------------------------

URL = f"https://t.me/s/{CHANNEL}"
ID_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")

def fetch_updates():
    r = requests.get(URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    updates = {}
    for div in soup.select(".tgme_widget_message_text"):
        text = div.get_text(separator="\n").strip()
        for line in text.split("\n"):
            if "|" not in line:
                continue
            name, raw = [x.strip() for x in line.split("|", 1)]
            if "acestream://" in raw:
                raw = raw.split("acestream://", 1)[1].strip()
            raw = raw.split()[0] if raw else ""
            if name and ID_PATTERN.match(raw):
                updates[name] = raw
    return updates

def update_url(url_line, new_id):
    if "acestream://" in url_line:
        return re.sub(r"acestream://[0-9a-fA-F]+", f"acestream://{new_id}", url_line)
    if "id=" in url_line:
        return re.sub(r"id=[0-9a-fA-F]+", f"id={new_id}", url_line)
    return url_line

def main():
    updates = fetch_updates()
    print(f"IDs encontrados en Telegram: {len(updates)}")

    with open(M3U_FILE, "r", encoding="utf-8") as f:
        lines = f.readlines()

    new_lines, matched, i = [], set(), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF") and "," in line:
            name = line.rsplit(",", 1)[-1].strip()
            if i + 1 < len(lines) and lines[i+1].strip().startswith(("http", "acestream")):
                url_line = lines[i+1]
                if name in updates:
                    url_line = update_url(url_line, updates[name])
                    matched.add(name)
                new_lines.extend([line, url_line])
                i += 2
                continue
        new_lines.append(line)
        i += 1

    added = []
    for name, new_id in updates.items():
        if name not in matched:
            new_lines.append(f'#EXTINF:-1 group-title="{DEFAULT_GROUP}",{name}\n')
            new_lines.append(f'http://127.0.0.1:6878/ace/getstream?id={new_id}\n')
            added.append(name)

    with open(M3U_FILE, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    print(f"Actualizados: {len(matched)} | Añadidos: {len(added)}")
    for a in added:
        print(f"  + {a}")

if __name__ == "__main__":
    main()
