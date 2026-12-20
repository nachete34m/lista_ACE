import re
import requests
from bs4 import BeautifulSoup

# ⚙️ CONFIGURACIÓN
CHANNEL = "mi_lista_acestream"
M3U_FILE = "ace_prueba.m3u"
DEFAULT_GROUP = "Añadidos"
# -------------------------

URL = f"https://t.me/s/{CHANNEL}"
ID_PATTERN = re.compile(r"^[0-9a-fA-F]{40}$")

def clean_id(raw):
    raw = raw.strip()
    if "acestream://" in raw:
        raw = raw.split("acestream://", 1)[1].strip()
    if "id=" in raw:
        raw = raw.split("id=", 1)[1].strip()
    raw = raw.split("&")[0].split()[0] if raw else ""
    return raw

def parse_message_text(text):
    updates = {}
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    i = 0
    while i < len(lines):
        line = lines[i]

        # 1) Formato M3U completo (#EXTINF + URL)
        if line.startswith("#EXTINF") and "," in line:
            name = line.rsplit(",", 1)[-1].strip()
            group_m = re.search(r'group-title="([^"]*)"', line)
            logo_m = re.search(r'tvg-logo="([^"]*)"', line)
            tvg_m = re.search(r'tvg-id="([^"]*)"', line)

            raw_id = None
            if i + 1 < len(lines):
                candidate = clean_id(lines[i + 1])
                if "acestream://" in lines[i+1] or "id=" in lines[i+1] or ID_PATTERN.match(candidate):
                    raw_id = candidate
                    i += 1

            if raw_id and ID_PATTERN.match(raw_id):
                updates[name] = {
                    "id": raw_id,
                    "group": group_m.group(1) if group_m else None,
                    "logo": logo_m.group(1) if logo_m else None,
                    "tvg_id": tvg_m.group(1) if tvg_m else None,
                    "raw_extinf": line,
                }
            i += 1
            continue

        # 2) Formato con | (une si el ID cayó en la línea siguiente)
        if "|" in line:
            combined = line
            if combined.endswith("|") and i + 1 < len(lines):
                combined += " " + lines[i + 1]
                i += 1

            parts = [p.strip() for p in combined.split("|")]
            name = parts[0]
            raw_id = clean_id(parts[1]) if len(parts) > 1 else ""
            group = parts[2] if len(parts) > 2 and parts[2] else None
            logo = parts[3] if len(parts) > 3 and parts[3] else None
            tvg_id = parts[4] if len(parts) > 4 and parts[4] else None

            if name and ID_PATTERN.match(raw_id):
                updates[name] = {
                    "id": raw_id,
                    "group": group,
                    "logo": logo,
                    "tvg_id": tvg_id,
                    "raw_extinf": None,
                }
        i += 1
    return updates

def fetch_updates():
    r = requests.get(URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")

    updates = {}
    # Al recorrer en orden, el mensaje más reciente sobrescribe al anterior
    for div in soup.select(".tgme_widget_message_text"):
        text = div.get_text(separator="\n").strip()
        updates.update(parse_message_text(text))
    return updates

def update_url(url_line, new_id):
    if "acestream://" in url_line:
        return re.sub(r"acestream://[0-9a-fA-F]+", f"acestream://{new_id}", url_line)
    if "id=" in url_line:
        return re.sub(r"id=[0-9a-fA-F]+", f"id={new_id}", url_line)
    return url_line

def update_extinf(line, group=None, logo=None, tvg_id=None):
    if tvg_id is not None:
        tvg_id = tvg_id.replace('"', "")
        if 'tvg-id="' in line:
            line = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{tvg_id}"', line)
        else:
            line = line.replace("#EXTINF:-1", f'#EXTINF:-1 tvg-id="{tvg_id}"', 1)
    if logo is not None:
        logo = logo.replace('"', "")
        if 'tvg-logo="' in line:
            line = re.sub(r'tvg-logo="[^"]*"', f'tvg-logo="{logo}"', line)
        else:
            line = line.replace("#EXTINF:-1", f'#EXTINF:-1 tvg-logo="{logo}"', 1)
    if group is not None:
        group = group.replace('"', "")
        if 'group-title="' in line:
            line = re.sub(r'group-title="[^"]*"', f'group-title="{group}"', line)
        else:
            line = line.replace("#EXTINF:-1", f'#EXTINF:-1 group-title="{group}"', 1)
    return line

def build_extinf(name, group=DEFAULT_GROUP, logo=None, tvg_id=None):
    attrs = []
    if tvg_id:
        attrs.append(f'tvg-id="{tvg_id.replace(chr(34), "")}"')
    if logo:
        attrs.append(f'tvg-logo="{logo.replace(chr(34), "")}"')
    attrs.append(f'group-title="{(group or DEFAULT_GROUP).replace(chr(34), "")}"')
    return f'#EXTINF:-1 {" ".join(attrs)},{name}\n'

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
                    u = updates[name]
                    url_line = update_url(url_line, u["id"])
                    line = update_extinf(
                        line,
                        group=u["group"],
                        logo=u["logo"],
                        tvg_id=u["tvg_id"],
                    )
                    matched.add(name)
                new_lines.extend([line, url_line])
                i += 2
                continue
        new_lines.append(line)
        i += 1

    added = []
    for name, u in updates.items():
        if name not in matched:
            if u.get("raw_extinf"):
                new_lines.append(u["raw_extinf"] + "\n")
            else:
                new_lines.append(
                    build_extinf(
                        name,
                        group=u["group"],
                        logo=u["logo"],
                        tvg_id=u["tvg_id"],
                    )
                )
            new_lines.append(f'http://127.0.0.1:6878/ace/getstream?id={u["id"]}\n')
            added.append(name)

    with open(M3U_FILE, "w", encoding="utf-8") as f:
        f.writelines(new_lines)

    print(f"Actualizados: {len(matched)} | Añadidos: {len(added)}")
    for a in added:
        print(f"  + {a}")

if __name__ == "__main__":
    main()
