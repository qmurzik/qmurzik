"""Refresh public project cards and release links. No private repo data is read."""
from datetime import datetime, timezone, timedelta
from html import escape
import json, os, re
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
USER = "qmurzik"
PROJECTS = [
    ("Kira", "Kira", "Виртуальный персонаж · GDScript", "01"),
    ("Kira-Companion", "Kira Companion", "Компаньон для Android · Kotlin", "02"),
    ("AnixQ", "AnixQ", "Аниме-приложение · Android, TV, Windows", "03"),
]
API = "https://api.github.com"
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "qmurzik-profile-refresh"}
# All requests are to public endpoints, no credential is necessary.
# In Actions, authentication is used only by git to push this repository.
def get(path):
    with urlopen(Request(API + path, headers=HEADERS), timeout=30) as r:
        return json.load(r)

def esc(value):
    return escape(str(value), quote=True)

def svg_text(x,y,size,content,fill,weight=400):
    return f'<text x="{x}" y="{y}" font-family="system-ui,Segoe UI,Arial,sans-serif" font-size="{size}" font-weight="{weight}" fill="{fill}">{esc(content)}</text>'

def svg_start(w,h,dark,accent):
    bg1,bg2,edge = ("#21162d","#302043","#654278") if dark else ("#f8f4ff","#ede5fa","#d7c5eb")
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{bg1}"/><stop offset="1" stop-color="{bg2}"/></linearGradient></defs><rect x="1" y="1" width="{w-2}" height="{h-2}" rx="17" fill="url(#bg)" stroke="{edge}" stroke-width="2"/><rect x="17" y="18" width="4" height="{h-36}" rx="2" fill="{accent}"/>'

def card(repo,title,desc,num,release,dark):
    main,secondary,accent = ("#f5eaff","#d3bfdf","#ca93ed") if dark else ("#34164a","#654977","#8a4fb1")
    latest=(release.get("tag_name") or "") if release else ""
    status=f"Релиз · {latest}" if latest else "Исходный код"
    if len(status)>35: status=status[:32]+"…"
    svg=svg_start(800,115,dark,accent)
    svg+=svg_text(40,28,14,f"PROJECT / {num}",accent,600)
    svg+=svg_text(40,63,31,title,main,700)
    svg+=svg_text(40,92,19,desc,secondary)
    svg+=svg_text(774,28,15,status,accent,600).replace('x="774"','x="774" text-anchor="end"')
    svg+=svg_text(774,87,28,"↗",accent,500).replace('x="774"','x="774" text-anchor="end"')
    return svg+"</svg>"

def stats(repos,releases,dark):
    main,secondary,accent = ("#f5eaff","#d3bfdf","#ca93ed") if dark else ("#34164a","#654977","#8a4fb1")
    active=[r for r in repos if r["name"]!=USER and not r.get("archived")]
    languages={r.get("language") for r in active if r.get("language")}
    after=datetime.now(timezone.utc)-timedelta(days=30)
    recent=sum(datetime.fromisoformat(r["published_at"].replace("Z","+00:00"))>=after for r in releases if r.get("published_at"))
    v=[(len(active),"публичных проектов"),(len(languages),"языков в проектах"),(recent,"релизов за 30 дней*")]
    svg=svg_start(800,114,dark,accent)
    for i,(n,label) in enumerate(v):
        x=42+i*253
        svg+=svg_text(x,58,38,n,main,700)+svg_text(x,87,16,label,secondary,500)
        if i<2: svg+=f'<path d="M{x+230} 28 v60" stroke="{accent}" opacity=".3"/>'
    return svg+"</svg>"

def md_label(text):
    return str(text).replace("\n"," ").replace("\r"," ").replace("[","\\[").replace("]","\\]").replace("(","\\(").replace(")","\\)").replace("|","\\|").replace("<","&lt;").replace(">","&gt;")

def run():
    repos=get(f"/users/{USER}/repos?type=owner&per_page=100")
    public={r["name"]:r for r in repos if not r.get("private")}
    all_releases=[]; output={}
    for repo,title,desc,num in PROJECTS:
        if repo not in public: continue
        releases=[]
        for page in range(1,11):
            batch=get(f"/repos/{USER}/{repo}/releases?per_page=100&page={page}")
            releases.extend(r for r in batch if not r.get("draft") and not r.get("prerelease") and r.get("published_at") and r.get("tag_name"))
            if len(batch)<100: break
            if page==10: raise RuntimeError("Release pagination exceeded 1000 entries")
        if repo in ("Kira","Kira-Companion"):
            releases=[r for r in releases if "kira" in (r["tag_name"]+" "+(r.get("name") or "")).lower() or re.match(r"^v?\d+\.", r["tag_name"])]
        releases.sort(key=lambda r:r["published_at"],reverse=True)
        for r in releases: all_releases.append(dict(r,repo=repo))
        slug=repo.lower()
        for dark in (True,False):
            output[f"card-{slug}-{'dark' if dark else 'light'}.svg"]=card(repo,title,desc,num,releases[0] if releases else None,dark)
    all_releases.sort(key=lambda r:r["published_at"],reverse=True)
    for dark in (True,False):
        output[f"activity-{'dark' if dark else 'light'}.svg"]=stats(list(public.values()),all_releases,dark)
    latest=[]; channels=set()
    for r in all_releases:
        match=re.match(r"^(android|tv|windows|desktop)-",r["tag_name"],re.I)
        if r["repo"]=="AnixQ" and not match: continue
        channel=(r["repo"],match.group(1).lower() if match and r["repo"]=="AnixQ" else "main")
        if channel in channels: continue
        channels.add(channel)
        if len(latest)>=5: break
        repo=r["repo"]; tag=r["tag_name"]; title=r.get("name") or tag
        url=f"https://github.com/{USER}/{repo}/releases/tag/{quote(tag,safe='')}"
        latest.append(f"- **[{md_label(title)}]({url})** · {r['published_at'][:10]}")
    text=(ROOT/"README.md").read_text(encoding="utf-8")
    block="<!-- releases:start -->\n"+"\n".join(latest or ["Публичных релизов пока нет."])+"\n<!-- releases:end -->"
    new=re.sub(r"<!-- releases:start -->.*?<!-- releases:end -->",lambda _:block,text,flags=re.S)
    if new==text and "<!-- releases:start -->" not in text: raise ValueError("Release markers missing")
    output["README.md"]=new
    for name,data in output.items():
        (ROOT/name).write_text(data,encoding="utf-8")
    print(f"Refreshed {len(output)} files; {len(all_releases)} public releases.")
if __name__=="__main__": run()
