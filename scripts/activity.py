"""Draw assets/activity.svg from GitHub's own contribution data.

Runs daily in .github/workflows/activity.yml. Standard library only.

Environment:
  GH_TOKEN            token for the GitHub GraphQL API (the workflow passes one)
  GH_USER             GitHub username
  SHOW_PRIVATE_NAMES  "true" to name private repos; anything else groups them
  MOCK                optional path to a saved API response, for local testing
  PLACEHOLDER         "true" to draw the panel shown before the first run
"""
import datetime as dt
import json
import os
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'assets', 'activity.svg')

INK, NAVY, PAPER, YELLOW, RED, GREEN, DGREEN = '#000000', '#1D2B53', '#FFF1E8', '#FFEC27', '#FF004D', '#00E436', '#008751'
LGRAY, ORANGE, BLUE, SLOT = '#C2C3C7', '#FFA300', '#29ADFF', '#2c3c6b'
LEVELS = [SLOT, DGREEN, GREEN, YELLOW, ORANGE]

QUERY = """
query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){
    contributionsCollection(from:$from,to:$to){
      totalCommitContributions totalPullRequestContributions
      totalPullRequestReviewContributions totalIssueContributions
      restrictedContributionsCount
      contributionCalendar{ totalContributions weeks{ contributionDays{ date contributionCount } } }
      commitContributionsByRepository(maxRepositories:25){ repository{ nameWithOwner isPrivate owner{ login } } contributions{ totalCount } }
      pullRequestContributionsByRepository(maxRepositories:25){ repository{ nameWithOwner isPrivate owner{ login } } contributions{ totalCount } }
      pullRequestReviewContributionsByRepository(maxRepositories:25){ repository{ nameWithOwner isPrivate owner{ login } } contributions{ totalCount } }
    }
    repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC){
      nodes{ name languages(first:10, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name color } } } }
    }
  }
}
"""


def esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def T(x, y, s, f='mo', size=13, fill=PAPER, anchor='start'):
    return f'<text x="{x}" y="{y}" class="{f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}">{esc(s)}</text>'


def fetch(user, token):
    to = dt.datetime.now(dt.timezone.utc)
    frm = to - dt.timedelta(days=365)
    body = json.dumps({'query': QUERY, 'variables': {'login': user, 'from': frm.isoformat(), 'to': to.isoformat()}}).encode()
    req = urllib.request.Request('https://api.github.com/graphql', body,
                                 {'Authorization': f'bearer {token}', 'Content-Type': 'application/json', 'User-Agent': 'activity-panel'})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get('errors'):
        raise SystemExit('GitHub API error: ' + json.dumps(data['errors'])[:500])
    return data['data']['user']


def streaks(days):
    longest = run = 0
    for d in days:
        run = run + 1 if d['contributionCount'] > 0 else 0
        longest = max(longest, run)
    current = 0
    for i, d in enumerate(reversed(days)):
        if d['contributionCount'] > 0:
            current += 1
        elif i == 0:
            continue  # today may not have activity yet
        else:
            break
    return current, longest


def outside_repos(cc, user, show_private):
    agg = {}
    private_total = 0
    for key, kind in (('commitContributionsByRepository', 'commits'),
                      ('pullRequestContributionsByRepository', 'PRs'),
                      ('pullRequestReviewContributionsByRepository', 'reviews')):
        for item in cc.get(key, []):
            repo = item['repository']
            n = item['contributions']['totalCount']
            if repo['owner']['login'].lower() == user.lower():
                continue
            if repo['isPrivate'] and not show_private:
                private_total += n
                continue
            agg.setdefault(repo['nameWithOwner'], {}).setdefault(kind, 0)
            agg[repo['nameWithOwner']][kind] += n
    ranked = sorted(agg.items(), key=lambda kv: -sum(kv[1].values()))
    return ranked, private_total + cc.get('restrictedContributionsCount', 0)


def languages(repos):
    tot = {}
    for r in repos:
        for e in r['languages']['edges']:
            n = e['node']['name']
            tot.setdefault(n, [0, e['node']['color'] or LGRAY])
            tot[n][0] += e['size']
    s = sum(v[0] for v in tot.values()) or 1
    return [(n, v[0] / s, v[1]) for n, v in sorted(tot.items(), key=lambda kv: -kv[1][0])][:5]


def render(user_data, user, show_private, placeholder=False):
    W = 840
    b = []
    cc = user_data['contributionsCollection'] if user_data else None
    weeks = cc['contributionCalendar']['weeks'] if cc else [{'contributionDays': [{'date': '', 'contributionCount': 0}] * 7}] * 53
    days = [d for w in weeks for d in w['contributionDays']]
    mx = max([d['contributionCount'] for d in days] + [1])

    b.append(T(36, 52, 'GITHUB ACTIVITY', 'ps', 18, YELLOW))
    stamp = 'first update runs after upload' if placeholder else 'last 12 months · updated ' + dt.date.today().strftime('%d %b %Y')
    b.append(T(W - 36, 52, stamp, 'mo', 12, LGRAY, 'end'))

    # calendar
    cell, gap, x0, y0 = 11, 3, 46, 76
    for wi, w in enumerate(weeks[-53:]):
        for di, d in enumerate(w['contributionDays']):
            c = d['contributionCount']
            lvl = 0 if c == 0 else min(4, 1 + int(3 * c / mx))
            b.append(f'<rect x="{x0 + wi * (cell + gap)}" y="{y0 + di * (cell + gap)}" width="{cell}" height="{cell}" fill="{LEVELS[lvl]}"/>')
    for i, lab in ((1, 'Mon'), (3, 'Wed'), (5, 'Fri')):
        b.append(T(40, y0 + i * (cell + gap) + 9, lab, 'mo', 9, LGRAY, 'end'))
    ly = y0 + 7 * (cell + gap) + 14
    b.append(T(W - 140, ly, 'less', 'mo', 10, LGRAY, 'end'))
    for i, c in enumerate(LEVELS):
        b.append(f'<rect x="{W - 134 + i * 15}" y="{ly - 10}" width="11" height="11" fill="{c}"/>')
    b.append(T(W - 54, ly, 'more', 'mo', 10, LGRAY))

    # stats
    if cc:
        cur, lng = streaks(days)
        stats = [(f"{cc['contributionCalendar']['totalContributions']:,}", 'contributions'),
                 (f'{cur} days', 'current streak'), (f'{lng} days', 'longest streak'),
                 (str(cc['totalPullRequestContributions']), 'pull requests'),
                 (str(cc['totalPullRequestReviewContributions']), 'code reviews')]
    else:
        stats = [('--', 'contributions'), ('--', 'current streak'), ('--', 'longest streak'), ('--', 'pull requests'), ('--', 'code reviews')]
    sy = ly + 18
    bw = (W - 72 - 4 * 10) // 5
    for i, (v, l) in enumerate(stats):
        x = 36 + i * (bw + 10)
        b.append(f'<rect x="{x}" y="{sy}" width="{bw}" height="58" fill="{INK}"/>')
        b.append(T(x + 12, sy + 28, v, 'ps', 14, YELLOW) + T(x + 12, sy + 46, l, 'mo', 11, PAPER))

    # languages + outside contributions
    ty = sy + 92
    b.append(T(36, ty, 'TOP LANGUAGES', 'ps', 10, ORANGE))
    b.append(T(440, ty, 'CONTRIBUTED TO', 'ps', 10, ORANGE))
    langs = languages(user_data['repositories']['nodes']) if user_data else []
    x = 36
    for n, share, col in langs:
        w = max(4, int(370 * share))
        b.append(f'<rect x="{x}" y="{ty + 12}" width="{w}" height="14" fill="{col}"/>')
        x += w
    if not langs:
        b.append(f'<rect x="36" y="{ty + 12}" width="370" height="14" fill="{SLOT}"/>')
    for i, (n, share, col) in enumerate(langs):
        yy = ty + 48 + i * 20
        b.append(f'<rect x="36" y="{yy - 9}" width="10" height="10" fill="{col}"/>' + T(54, yy, n, 'mo', 12) + T(406, yy, f'{share * 100:.0f}%', 'mo', 12, LGRAY, 'end'))
    rows = []
    if cc:
        ranked, priv = outside_repos(cc, user, show_private)
        for name, kinds in ranked[:4]:
            parts = [f'{kinds[k]} {k}' for k in ('commits', 'PRs', 'reviews') if kinds.get(k)]
            rows.append((name, ' · '.join(parts)))
        if priv:
            rows.append((f'+ {priv} contributions in private repos', ''))
        if not rows:
            rows.append(('No contributions to other repos yet this year', ''))
    else:
        rows.append(('Appears after the first daily run', ''))
    for i, (n, d) in enumerate(rows[:5]):
        yy = ty + 30 + i * 30
        name = n if len(n) <= 44 else n[:42] + '…'
        b.append(T(440, yy, name, 'mb' if d else 'mo', 12, PAPER if d else LGRAY))
        if d:
            b.append(T(440, yy + 15, d, 'mo', 11, BLUE))
    H = ty + 30 + max(len(langs) * 20 + 30, len(rows[:5]) * 30) + 26

    frame = (f'<rect width="{W}" height="{H}" fill="{INK}"/><rect x="4" y="4" width="{W - 8}" height="{H - 8}" fill="{PAPER}"/>'
             f'<rect x="8" y="8" width="{W - 16}" height="{H - 16}" fill="{INK}"/><rect x="12" y="12" width="{W - 24}" height="{H - 24}" fill="{NAVY}"/>')
    fonts = open(os.path.join(HERE, 'fonts.css')).read()
    desc = f'GitHub activity for {user} over the last 12 months.'
    if cc:
        desc += f" {stats[0][0]} contributions, longest streak {stats[2][0]}, {stats[3][0]} pull requests, {stats[4][0]} code reviews."
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" shape-rendering="crispEdges">'
           f'<title>GitHub activity</title><desc>{esc(desc)}</desc><style>{fonts}</style>{frame}{"".join(b)}</svg>')
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(svg)
    print('wrote', OUT, len(svg) // 1024, 'KB')


if __name__ == '__main__':
    user = os.environ.get('GH_USER', 'johnsonnyimbo')
    show_private = os.environ.get('SHOW_PRIVATE_NAMES', '').lower() == 'true'
    if os.environ.get('PLACEHOLDER', '').lower() == 'true':
        render(None, user, show_private, placeholder=True)
    elif os.environ.get('MOCK'):
        render(json.load(open(os.environ['MOCK'])), user, show_private)
    else:
        render(fetch(user, os.environ['GH_TOKEN']), user, show_private)
