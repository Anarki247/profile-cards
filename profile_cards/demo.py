"""Fictional, deterministic data for the offline preview and regression tests."""


def sample():
    counts = {"sky-example/orbit": 94, "demo-lab/trails": 42, "demo-lab/paper": 19}
    changes = [
        ("trails", 46, "Preserve waypoints on import", "merged", 1840, "Go"),
        ("paper", 18, "Read tables with empty headings", "merged", 602, "Python"),
        ("paper", 11, "Handle UTF-8 filenames", "merged", 602, "Python"),
        ("night-map", 83, "Add keyboard navigation", "open", 975, "TypeScript"),
        ("seasons", 31, "Fix local time at midnight", "open", 390, "Rust"),
        ("trails", 22, "Document optional flags", "closed", 1840, "Go"),
    ]
    prs = [dict(repo="demo-lab/" + repo, number=num, title=title, state=state,
                url=f"https://github.com/demo-lab/{repo}/pull/{num}",
                stars=stars, languages=[lang])
           for repo, num, title, state, stars, lang in changes]
    gh = dict(login="sky-example", display_name="Sky Rivers", created_at="2021-05-10T00:00:00Z",
              repos={"sky-example/orbit": 64, "sky-example/atlas": 12},
              commits=sum(counts.values()), by_repo=counts, prs=prs, issues=14)
    workshop = [
        ("Beyond the Nebula", 281990, 7340),
        ("Crowns of the North", 1158310, 3150),
        ("The Age of Steam", 529340, 2205),
        ("Starlight Maps", 281990, 1620),
        ("Lakeside Towns", 529340, 850),
        ("Frontier Stations", 281990, 440),
        ("Royal Heraldry", 1158310, 230),
    ]
    items = {str(900000000000 + i): dict(title=name, game=game, active=n,
                                          lifetime=2*n, favorites=n//8, views=3*n)
             for i, (name, game, n) in enumerate(workshop)}
    totals = {k: sum(row[k] for row in items.values())
              for k in ("active", "lifetime", "favorites", "views")}
    totals.update(items=len(items), games=3)
    return gh, "76561190000000000", totals, items
