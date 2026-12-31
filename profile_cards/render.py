"""Generate a Markdown disclosure with linked, self-contained SVG cards."""
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime
from html import escape
from urllib.parse import urlencode

from .art import BRANDS, ICONS, LOGOS, art, games_info, pricon, repoicon
from .common import clean
from .steam import ITEM, WORKSHOP


def crop(value, limit):
    width = 0
    for i, ch in enumerate(value):
        width += 2 if unicodedata.east_asian_width(ch) in "WFA" or ch in "WM" else 1
        if width > limit:
            return value[:max(0, i-1)].rstrip() + "…"
    return value


def pull_status(pr):
    """Keep the GitHub state intact while displaying verified adoptions separately."""
    sha = pr.get("adopted_sha")
    if pr["state"] == "closed" and isinstance(sha, str) and re.fullmatch(r"[a-fA-F0-9]{40}", sha):
        return "adopted"
    return pr["state"]


# Reference metric: https://github.com/Sagargupta16/oss-contributions-card-action/blob/9ddba621c1c7f5b814de06d823732e6145ceb6ff/oss_contributions_card.py#L366-L385
def reach(rows, *, include_adopted=False):
    accepted = {r["repo"].casefold(): r["stars"] for r in rows
                if r["state"] == "merged" or (include_adopted and pull_status(r) == "adopted")}
    return len(accepted), sum(accepted.values())


font='Segoe UI, -apple-system, BlinkMacSystemFont, Arial, Microsoft YaHei, sans-serif'
def text(x,y,t,size,weight=450,color="#fafaff",spacing=0,align="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" letter-spacing="{spacing}" text-anchor="{align}">{escape(str(t))}</text>'
def line(x,y,d,col="#fff",scale=1,stroke=1.7):
    return f'<path transform="translate({x} {y}) scale({scale})" stroke="{col}" fill="none" stroke-width="{stroke}" stroke-linejoin="round" stroke-linecap="round" d="{d}"/>'
def svg(title,body,w=340,h=240):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><title>{escape(title)}</title><g font-family="{font}" style="font-variant-numeric:tabular-nums">{body}</g></svg>'


def make_card(name,title,base,accent,primary,subtitle,values):
    a=[f'''<defs><clipPath id="frame"><rect width="340" height="240" rx="16"/></clipPath>
    <linearGradient id="shade"><stop stop-color="{base}"/><stop offset=".28" stop-color="{base}" stop-opacity=".96"/><stop offset=".49" stop-color="{base}" stop-opacity=".77"/><stop offset=".72" stop-color="{base}" stop-opacity=".04"/></linearGradient>
    <linearGradient id="dark" x2="0" y2="1"><stop stop-color="{base}" stop-opacity="0"/><stop offset="1" stop-color="{base}"/></linearGradient></defs>
    <g clip-path="url(#frame)"><rect width="340" height="240" fill="{base}"/>''',art(name),
       f'''<rect width="340" height="166" fill="url(#shade)"/>
       <rect y="111" width="340" height="55" fill="url(#dark)"/>
       <rect y="166" width="340" height="74" fill="{base}"/>
       <path d="M18 163h304" stroke="#fff" opacity=".13"/>
       ''' ]
    if name=='prs':
        a.append(line(19,16,pricon,'#fff',1.32,1.9))
    else:
        a.append(f'<path transform="translate(19 17) scale(1.04)" fill="white" d="{LOGOS[title]}"/>')
    a+= [text(54,36,title,17,630,spacing=-.25),hero_text(name, primary),
          text(20,132,subtitle,14.2,520,"#eceef8")]
    for x,(ico,v,label) in zip([19,131,234],values):
        color=('#bd98ff' if label=='Merged' else '#68d8a6' if label=='Open' else accent)
        a+= [line(x,182,ico,color,.83),text(x+21,198,v,min(18.5,128/len(str(v))),650,spacing=-.4),
             text(x,221,label,12.7,450,'#c1c8dc')]
    a+=['</g><rect x=".5" y=".5" width="339" height="239" rx="15.5" fill="none" stroke="#b2c9ea" opacity=".17"/>']
    alt=title+" · "+primary+" "+subtitle+" · "+", ".join(f"{l} {n}" for _,n,l in values)
    return svg(alt,''.join(a))

def count_text(n, label):
    return f"{n:,} {label}" + ("" if n == 1 else "s")


def pull_row(pr, index, group_size):
    status = pull_status(pr).title()
    adopted = status == "Adopted"
    color, muted, bg = {
        "Merged": ("#cba4ff", "#352455", "#1c1931"),
        "Adopted": ("#82ddfa", "#17435c", "#131f30"),
        "Open": ("#6cd7a1", "#12332e", "#141426"),
        "Closed": ("#ff979e", "#4c2339", "#191426"),
    }[status]
    owner, name = pr["repo"].split("/")
    title = clean(pr["title"])
    desc = crop(title, 31 if adopted else 45)
    tag = f"#{pr['number']}"
    full = f"{pr['repo']} {tag} · {status} · {pr['stars']:,} stars · {title}"
    art = f'<rect width="420" height="87" fill="{bg}"/>'
    if index:
        art += '<path stroke="#2b2a42" d="M52 0h348"/>'
        art += line(28, 0, "M0 0v12", "#423d60", 1, 1.4)
    if index + 1 < group_size:
        art += line(28, 40, "M0 0v47", "#423d60", 1, 1.4)
    art += f'<circle cx="28" cy="26" r="13" fill="{muted}"/>'
    icon = ICONS["Commits"] if adopted else ICONS["Merged"] if status == "Merged" else pricon
    art += line(20, 18, icon, color, .8, 1.85)
    art += text(52, 30, crop(name, 22 if adopted else 24), 17, 650, spacing=-.25)
    art += line(324 if adopted else 318, 17, ICONS["Stars"], "#f8c76c", .8, 1.8)
    stars = f"{pr['stars']:,}"
    art += text(399, 30, stars, min(14, 96 / len(stars)) if adopted else 14,
                600, "#f3d399", align="end")
    art += text(52, 52, desc, 14, 430, "#d1d1e3")
    art += text(52, 73, status, 12.5, 600, color)
    if adopted:
        art += text(115, 73, crop(tag + "  ·  " + owner, 24), 12.5, 440, "#a7a8c4")
        art += f'<rect x="324" y="49" width="82" height="27" rx="8" fill="{muted}"/>'
        art += text(334, 67, "Commit", 12.5, 600, color)
        art += line(388, 57, "M0 10 10 0M1 0h9v9", color, .88, 1.5)
    else:
        art += text(108, 73, crop(tag + "  ·  " + owner, 36), 12.5, 440, "#a7a8c4")
        art += line(387, 62, "M0 10 10 0M1 0h9v9", "#9d9abc", 1, 1.45)
    return svg(full, art, 420, 87)


def steam_row(i, item, maximum):
    default = (f"Steam App {item['game']}", "#235786", "#102a41", "#89dbef",
               '<circle cx="18" cy="18" r="11" fill="url(#emblem)"/>')
    game, top, bottom, tone, glyph = games_info.get(item["game"], default)
    if item.get("game_name"):
        game = crop(item["game_name"], 40)
    if item.get("game_jpg"):
        glyph = ('<clipPath id="gameIcon"><rect width="36" height="36" rx="8"/></clipPath>'
                 '<image width="36" height="36" clip-path="url(#gameIcon)" '
                 f'href="data:image/jpeg;base64,{item["game_jpg"]}"/>')
    title = clean(item["title"])
    display = crop(title, 27)
    amount = item["active"]
    full = f"{title} · {game} · {amount:,} active subscriptions"
    art = f"""<defs>
      <linearGradient id="tile" x2=".7" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>
      <linearGradient id="emblem" x2=".25" y2="1"><stop stop-color="#fff8de"/><stop offset="1" stop-color="{tone}"/></linearGradient>
      <linearGradient id="rank"><stop stop-color="#438bfc"/><stop offset="1" stop-color="#7fe4fe"/></linearGradient>
    </defs><rect width="420" height="87" fill="#0c182b"/>"""
    if i:
        art += '<path d="M19 0h382" stroke="#1e3046"/>'
    art += text(24, 46, f"{i+1:02d}", 13, 650, "#8bddff" if i < 3 else "#90a5be", align="middle")
    art += f'<g transform="translate(42 21) scale(1.08)"><rect width="36" height="36" rx="9" fill="url(#tile)" stroke="{top}"/>{glyph}</g>'
    art += text(93, 32, display, 15, 600)
    art += text(399, 33, f"{amount:,}", 17, 650, "#f0f8ff", -.3, "end")
    art += text(93, 53, game, 12.5, 420, "#a4b9d0")
    art += line(387, 44, "M0 10 10 0M1 0h9v9", "#7a9ab8", 1, 1.45)
    art += '<rect x="93" y="65" width="306" height="4" rx="2" fill="#21334b"/>'
    if amount:
        art += f'<rect x="93" y="65" width="{306*amount/maximum:.2f}" height="4" rx="2" fill="url(#rank)"/>'
    return svg(full, art, 420, 87)


def search_link(terms, kind):
    return "https://github.com/search?" + urlencode({"q": terms, "type": kind})


def totals(gh):
    prs = gh["prs"]
    merged, merged_stars = reach(prs)
    accepted, accepted_stars = reach(prs, include_adopted=True)
    return dict(commits=gh["commits"], repos=len(gh["repos"]), stars=sum(gh["repos"].values()),
                issues=gh["issues"], prs=len(prs), projects=len({p["repo"].casefold() for p in prs}),
                merged=sum(p["state"] == "merged" for p in prs),
                open=sum(p["state"] == "open" for p in prs),
                closed=sum(p["state"] == "closed" for p in prs),
                adopted=sum(pull_status(p) == "adopted" for p in prs),
                merged_projects=merged, merged_project_stars=merged_stars,
                accepted_projects=accepted, accepted_project_stars=accepted_stars)


# The summary and every row share the same three 352-unit slots.
# Each lower image remains a separate link, without a Markdown table.
PANELS = ("#16162b", "#1d192a", "#0c192c")
ACCENTS = ("#c8abff", "#ffce9b", "#90dbff")
TINTS = ("#382d59", "#48283b", "#183b59")


def hero_text(name, primary):
    if name != "github":
        return text(18,104,primary,min(44, 388/len(primary)),700,spacing=-1.2)
    # Retain the full display name in the SVG title and alt text.
    visible = crop(primary, 21)
    units = sum(1 if unicodedata.east_asian_width(c) in "WFA" or c in "WM" else
                .77 if c.isupper() else .60 for c in visible)
    size = min(32, round(252 / max(1, units), 1))
    return text(18,104,visible,size,700,spacing=-1.2 if size==32 else -.5)


def embedded(source, prefix, x, y, width, height):
    """Scope gradient and clipping IDs in a nested viewBox."""
    art = re.sub(r"<title>.*?</title>", "", source, flags=re.S)
    art = art[art.index(">")+1:art.rindex("</svg>")]
    art = art.replace('id="', f'id="{prefix}-').replace('url(#', f'url(#{prefix}-')
    box = re.search(r'viewBox="([^"]+)"', source)[1]
    return f'<svg x="{x}" y="{y}" width="{width}" height="{height}" viewBox="{box}" preserveAspectRatio="xMidYMid meet">{art}</svg>'


def workshop_toggle(count):
    """The native disclosure marker sits immediately before the blue label."""
    art = """<defs>
    <linearGradient id="sky" x2="1" y2=".2"><stop stop-color="#112a46"/>
    <stop offset=".75" stop-color="#17456b"/><stop offset="1" stop-color="#162f50"/></linearGradient>
    <clipPath id="trim"><rect x="4" y="8" width="313" height="45" rx="11"/></clipPath>
    </defs><g clip-path="url(#trim)"><rect x="4" y="8" width="313" height="45" fill="url(#sky)"/>
    <path fill="#25587d" d="M132 53l55-19 18 5 37-23 17 14 16-7 42 20v10Z"/>
    <path fill="#112d4d" d="M162 53l32-12 9 4 39-21 9 12 24-9 42 21v5Z"/>
    <path fill="#7198b4" opacity=".45" d="M229 24l13-8 9 8-10-4-2 3-2-2z"/>
    <path stroke="#a3d5ff" d="M202 15h1m14 4h1m-27-2h1m68-3h1m43 3h1"/>
    <rect x="257" y="19" width="48" height="23" rx="11.5" fill="#0c1e37" opacity=".86"/></g>"""
    art += f'<path d="{LOGOS["Steam Workshop"]}" transform="translate(18 20) scale(.9)" fill="#99deff"/>'
    art += text(50,36,"More Workshop items",15,610,"#eef8ff",-.15)
    art += text(281,35,f"{count:,}",13.5,650,"#9ae2ff",align="middle")
    return svg(f"More Workshop items · {count} · Ranks 06–{count+5:02d}",art,352,59)


def collection_bar(label, count, hint):
    """Single native disclosure marker, with a state-neutral label."""
    fade = "#392941"
    ink = "#ffca9d"
    base = "#191627"
    art = f'''<defs>
    <linearGradient id="ribbon"><stop stop-color="{base}"/><stop offset=".6" stop-color="{fade}"/><stop offset="1" stop-color="{base}"/></linearGradient>
    <clipPath id="clip"><rect x="6" y="9" width="1044" height="51" rx="12"/></clipPath>
    </defs><g clip-path="url(#clip)"><rect x="6" y="9" width="1044" height="51" fill="url(#ribbon)"/>'''
    art += line(26, 24, pricon if "pull" in label else repoicon, ink, 1.1)
    art += text(60, 40, label, 16, 600, "#ebf6ff", -.2)
    x = 241
    art += f'<rect x="{x}" y="23" width="48" height="23" rx="11.5" fill="{ink}" opacity=".15"/>'
    art += text(x+24, 39, f"{count:,}", 13.5, 650, ink, align="middle")
    art += text(1030, 39, hint, 14, 550, ink, align="end")
    art += '</g><rect x="6.5" y="9.5" width="1043" height="50" rx="11.5" fill="none" stroke="#a8d6ff" stroke-opacity=".17"/>'
    return svg(f"{label} · {count:,} · {hint}", art, 1056, 66)


def panel_heading(col, label, metric):
    art = f'''<defs><linearGradient id="t"><stop stop-color="{PANELS[col]}"/><stop offset="1" stop-color="{TINTS[col]}"/></linearGradient></defs>
    <path fill="url(#t)" d="M0 46V14Q0 0 14 0H326Q340 0 340 14V46Z"/>'''
    art += text(16, 29, label, 15.6, 650)
    size = min(12.1, 515 / len(metric)) if label == "PRs" else 12.1
    art += text(324, 28, metric, size, 600, ACCENTS[col], align="end")
    return svg(f"{label} · {metric}", art, 340, 46)


def activity_row(name, count, subtitle, accent, symbol):
    art = f'<rect width="340" height="72" fill="{PANELS[0]}"/><path stroke="#292942" d="M15 0h310"/>'
    art += line(15, 17, symbol, accent, .86)
    art += text(43, 30, crop(name, 30), 13.7, 600)
    art += text(324, 30, str(count), 14.3, 650, accent, align="end")
    art += text(43, 51, subtitle, 12, 440, "#aeb2cb")
    art += line(314, 42, "M0 10 10 0M1 0h9v9", "#9b9fbe", .87, 1.35)
    return svg(f"{name} · {subtitle} · {count}", art, 340, 72)


def panel_note(col, line1, line2, bar=""):
    art = f'<rect width="340" height="66" fill="{PANELS[col]}"/><path stroke="#ffffff" stroke-opacity=".09" d="M15 0h310"/>'
    art += text(16, 23 if bar else 27, line1, 13.2, 600, ACCENTS[col])
    art += text(16, 42 if bar else 47, line2, 12, 440, "#bcc5db")
    return svg(line1+" · "+line2, art+bar, 340, 66)


def foot(col, caption, langs=None):
    art = f'<path fill="{TINTS[col]}" d="M0 0H340V33Q340 47 326 47H14Q0 47 0 33Z"/>'
    art += text(16, 29, caption, 13.4, 600)
    art += line(312, 18, "M0 10 10 0M1 0h9v9", ACCENTS[col], 1, 1.55)
    if langs:
        colors = {"Go":"#50d1ed", "TypeScript":"#69b6ff", "Python":"#ffdc67", "Rust":"#ffac91"}
        used = [name for name in colors if name in langs]
        for i, name in enumerate(used):
            size = .99 if name == "Go" else .64
            x = 282 - 26*(len(used)-1-i)
            art += f'<path d="{BRANDS[name]}" transform="translate({x} 24) scale({size}) translate(-12 -12)" fill="{colors[name]}"/>'
        caption += " · Changed files · " + ", ".join(sorted(langs))
    return svg(caption,art,340,47)


def render(sid, day, gh, stats, steam, items):
    user = gh["login"]
    assets = {}
    has_steam = bool(sid)

    def image(name, source, url=None, width=32):
        title = escape(ET.fromstring(source)[0].text)
        assets[name + ".svg"] = source
        tag = f'<img src="./profile/cards/{name}.svg" width="{width}%" align="middle" alt="{title}">'
        if url:
            return f'<a href="{escape(url)}" title="{title}">{tag}</a>'
        return f'<a id="daily-{name}">{tag}</a>'

    def tile(name, source, url, column, band=72, wide=False):
        # Each inline PNG/JPEG is already embedded in its own SVG by steam_row().
        h = band
        w = 528 if wide else 352
        inner = w - 12
        art = ""
        if band in (66, 72):
            art += f'<rect x="6" width="{inner}" height="{h}" fill="{PANELS[column]}"/>'
        if source:
            art += embedded(source, name, 6, 0, inner, h)
        title = ET.fromstring(source)[0].text if source else " "
        width = 46.5 if wide or not has_steam else 31
        if isinstance(url, tuple):
            # GitHub renders each SVG as one image. Two adjacent crops give the PR
            # and its upstream commit independent links within the same column.
            left = 3 * w // 4
            commit = f'<g transform="translate(-{left} 0)">{art}</g>'
            return (image(name, svg(title, art, left, h), url[0], width * .75)
                    + image(name + "-commit", svg("Upstream commit · " + title, commit, w-left, h),
                            url[1], width * .25))
        return image(name, svg(title, art, w, h), url, width)

    def row(entries):
        # One em mirrors the native disclosure marker. No inter-image whitespace.
        return '<div align="center">&emsp;'+''.join(entries)+'</div>'

    def summary(key, source):
        return '<div align="center"><details><summary>'+image(key,source,width=93)+'</summary>'

    prs = gh["prs"]
    author = f"author:{user} is:public"
    external = author + f" -user:{user}"
    joined = datetime.fromisoformat(gh["created_at"].replace("Z", "+00:00")).strftime("%b %Y")
    merged = {pr["repo"].split("/")[-1] for pr in prs if pr["state"] == "merged"}
    sole = next(iter(merged), "")
    label = sole+" stars" if stats["merged_projects"]==1 and len(sole)<=7 else "Repo stars"
    sub = ("PR" if len(prs)==1 else "PRs")+" across "+count_text(stats["projects"],"project")
    pr_metric = f"{stats['merged']} merged · {stats['open']} open"
    note_text = "Each project with a merged PR counts once."
    if stats["adopted"]:
        label = "Repo stars"
        sub = ("PR" if len(prs)==1 else "PRs") + " · " + count_text(stats["projects"], "project")
        sub += f" · {stats['adopted']:,} adopted"
        pr_metric = f"{stats['merged']:,} merged · {stats['adopted']:,} adopted · {stats['open']:,} open"
        note_text = "Each repo with a merged or adopted PR counts once."
    cards = [
        make_card("github", "GitHub", "#141426", "#d1afff", clean(gh.get("display_name") or "") or user, f"Member since {joined}", [
            (ICONS["Commits"], f"{gh['commits']:,}", "Commits"),
            (repoicon,stats["repos"],"Repo" if stats["repos"]==1 else "Repos"),
            (ICONS["Stars"], f"{stats['stars']:,}", "Stars")]),
        make_card("prs", "External PRs", "#211826", "#ffd18b", f"{len(prs):,}", sub, [
            (ICONS["Merged"],stats["merged"],"Merged"),(pricon,stats["open"],"Open"),
            (ICONS["Stars"],f"{stats['accepted_project_stars']:,}",label)])]
    if has_steam:
        cards.append(make_card("workshop", "Steam Workshop", "#0c182b", "#83daff", f"{steam['active']:,}", "Active subscriptions", [
            (ICONS["Lifetime subs"],f"{steam['lifetime']:,}","Lifetime subs"),
            (ICONS["Favorites"],f"{steam['favorites']:,}","Favorites"),
            (ICONS["Views"],f"{steam['views']:,}","Views")]))
    cover = ''.join(embedded(card, f"hero{i}", 6+352*i, 0, 340, 240) for i,card in enumerate(cards))
    alt = " · ".join(ET.fromstring(card)[0].text for card in cards)
    html = [summary("overview",svg(alt,cover,352 * len(cards),250))]
    commits = sorted(gh["by_repo"].items(), key=lambda kv:(-kv[1],kv[0]))
    repos = sorted(gh["repos"].items(), key=lambda kv:(-kv[1],kv[0]))
    palette = ["#bf9cff","#7bcfff","#75dabe","#ffcf8a","#ff91b1"]
    personal, projects, workshop_rows = [], [], []
    chart = ""
    x = 16
    for i,(name,n) in enumerate(commits):
        color = palette[i%len(palette)]
        personal.append((f"commit-{i+1}", activity_row(name,f"{n:,}","Public commits",
                         color,ICONS["Commits"]), search_link(f"author:{user} repo:{name}", "commits")))
        length = 308*n/max(1,gh["commits"])
        chart += f'<rect x="{x:.2f}" y="52" width="{length:.2f}" height="4" fill="{color}"/>'
        x += length
    owned = [(f"repo-{i+1}",activity_row(name, f"☆ {n:,}", "Personal repository", ACCENTS[0], repoicon),
              "https://github.com/"+name) for i,(name,n) in enumerate(repos)]
    issue = ("issues", activity_row("Issues opened",f"{stats['issues']:,}", "In other repositories",
            "#b9adff",ICONS["Issues"]), search_link(external+" is:issue","issues"))
    lead = personal[:3] + owned[:1]
    extra_personal = personal[3:] + owned[1:]
    take = 4-len(lead)
    personal = lead + extra_personal[:take] + [issue]
    extra_personal = extra_personal[take:]
    ranks = dict.fromkeys(("merged", "adopted", "open", "closed"), 0)
    for statuses in (("merged", "adopted"), ("open",), ("closed",)):
        group = sorted((pr for pr in prs if pull_status(pr) in statuses),
                       key=lambda pr:(-pr["stars"],pr["repo"],-pr["number"]))
        if "adopted" in statuses and stats["adopted"]:
            first = next(i for i, pr in enumerate(group) if pull_status(pr) == "adopted")
            if first >= 5:
                group.insert(4, group.pop(first))
        for i,pr in enumerate(group):
            status = pull_status(pr)
            ranks[status] += 1
            url = pr["url"]
            if status == "adopted":
                url = (url, f"https://github.com/{pr['repo']}/commit/{pr['adopted_sha']}")
            projects.append((f"{status}-{ranks[status]}",pull_row(pr,i,len(group)),url))
    ordered = sorted(items.items(),key=lambda kv:(-kv[1]["active"],kv[0]))
    for i,(fid,item) in enumerate(ordered):
        workshop_rows.append((f"item-{i+1}",steam_row(i,item,ordered[0][1]["active"]),ITEM+fid))
    details = [("Public activity",count_text(gh["commits"],"commit")),
               ("Pull requests" if len(pr_metric) <= 31 else "PRs", pr_metric),
               ("Most subscribed",f"Top 5 of {len(items)}" if len(items)>5 else count_text(len(items),"item"))]
    html.append(row([tile(key,panel_heading(i,*details[i]),None,i,46)
                     for i,key in enumerate(("activity","pulls","rank")[:len(cards)])]))
    columns = (personal,projects,workshop_rows)[:len(cards)]
    for i in range(min(5,max(map(len,columns)))):
        html.append(row([tile(*(col[i] if i<len(col) else (f"empty-{j}-{i}",None,None)),j)
                         for j,col in enumerate(columns)]))
    note = panel_note(0, "Commits by repository", "Public default branches", chart)
    info = panel_note(1, f"{stats['accepted_project_stars']:,} project stars", note_text)
    notes = [tile("scope", note, search_link(author,"commits"), 0, 66),
             tile("pr-note", info, None, 1, 66)]
    used = {lang for pr in prs for lang in pr["languages"]}
    links = [tile("profile", foot(0,"Open GitHub profile"), "https://github.com/"+user, 0, 47),
             tile("all-prs", foot(1,"All pull requests",used),
                  search_link(external+" is:pr","pullrequests"), 1, 47)]
    if has_steam:
        top = sum(it["active"] for _,it in ordered[:5])
        share = top/max(steam["active"],1)
        bar = '<rect x="16" y="52" width="308" height="4" rx="2" fill="#21334b"/>'
        bar += f'<rect x="16" y="52" width="{share*308:.2f}" height="4" rx="2" fill="#72cdf9"/>'
        catalogue = panel_note(2, f"Top {min(5,len(items))} share · {share:.1%}",
                               f"{top:,} of {steam['active']:,} active subscriptions", bar)
        notes.append(tile("share", catalogue, None, 2, 66))
        links.append(tile("workshop-link", foot(2,"Open Steam Workshop"), WORKSHOP.format(sid), 2, 47))
    html.extend((row(notes), row(links)))

    def gallery(key, title, hint, entries, col):
        if not entries:
            return
        html.append(summary(key,collection_bar(title,len(entries),hint)))
        for i in range(0,len(entries),2):
            pair = entries[i:i+2]
            html.append(row([tile(*entry,col,107,True) for entry in pair]))
        html.append("</details></div>")

    if len(workshop_rows) > 5:
        button = image("more-items",workshop_toggle(len(workshop_rows)-5),width=31)
        html.append('<div align="right"><details><summary>'+button+'</summary>')
        # Leave the GitHub and PR slots empty without extending the item link into them.
        assets["inset.svg"] = svg(" ", "", 704, 1)
        for index, entry in enumerate(workshop_rows[5:],6):
            inset = (f'<a id="daily-inset-{index}"><img src="./profile/cards/inset.svg" '
                     'width="62%" height="1" align="middle" alt=""></a>')
            html.append(row([inset,tile(*entry,2)]))
        html.append("</details></div>")
    gallery("more-prs","More pull requests",count_text(len(projects),"PR")+" in total",projects[5:],1)
    gallery("more-repos","More GitHub activity","Public repositories",extra_personal,0)
    html += ["</details></div>", "",
             f'<sub>Updated {day} (UTC+8) · '
             '<a href="./profile/history.json">History</a></sub>']
    return "\n".join(html), assets
