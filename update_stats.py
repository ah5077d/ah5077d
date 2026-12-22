"""GitHub Stats를 계산해 light_mode.svg / dark_mode.svg의 <!--STATS--> 구간을 갱신한다.

- 토큰: 환경변수 GH_TOKEN (워크플로에서 STATS_TOKEN 시크릿, 없으면 GITHUB_TOKEN)
- Repos: 본인 소유 레포 수 {Contributed: 본인 커밋이 있는 레포 수}
- Contributions: 가입 연도부터 올해까지 잔디(contribution calendar) 합계 — Private contributions 설정 시 private 활동 수 포함
- Lines: 토큰으로 볼 수 있는 레포의 기본 브랜치에서 본인 커밋만 집계
"""
import json, os, re, sys, urllib.request

USER = os.environ.get("GH_USER", "ah5077d")
TOKEN = os.environ["GH_TOKEN"]
WIDTH = 58


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def user_info():
    d = gql("query($login:String!){user(login:$login){id createdAt repositories(ownerAffiliations:OWNER){totalCount}}}",
            {"login": USER})["user"]
    return d["id"], d["repositories"]["totalCount"], int(d["createdAt"][:4])


def contributions(since_year):
    import datetime
    q = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
      contributionsCollection(from:$from,to:$to){contributionCalendar{totalContributions}}}}"""
    total = 0
    for year in range(since_year, datetime.date.today().year + 1):
        d = gql(q, {"login": USER, "from": f"{year}-01-01T00:00:00Z", "to": f"{year}-12-31T23:59:59Z"})
        total += d["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    return total


def all_repos():
    q = """query($login:String!,$cursor:String){user(login:$login){
      repositories(first:100,after:$cursor,ownerAffiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]){
        pageInfo{hasNextPage endCursor}
        nodes{nameWithOwner isFork defaultBranchRef{name}}}}}"""
    cursor, out = None, []
    while True:
        r = gql(q, {"login": USER, "cursor": cursor})["user"]["repositories"]
        out += [n for n in r["nodes"] if n["defaultBranchRef"] and not n["isFork"]]
        if not r["pageInfo"]["hasNextPage"]:
            return out
        cursor = r["pageInfo"]["endCursor"]


def repo_stats(name_with_owner, author_id):
    owner, name = name_with_owner.split("/")
    q = """query($owner:String!,$name:String!,$author:ID!,$cursor:String){repository(owner:$owner,name:$name){
      defaultBranchRef{target{... on Commit{history(first:100,after:$cursor,author:{id:$author}){
        totalCount pageInfo{hasNextPage endCursor} nodes{additions deletions}}}}}}}"""
    cursor, add, dele, total = None, 0, 0, 0
    while True:
        h = gql(q, {"owner": owner, "name": name, "author": author_id, "cursor": cursor})
        h = h["repository"]["defaultBranchRef"]["target"]["history"]
        total = h["totalCount"]
        for n in h["nodes"]:
            add += n["additions"]
            dele += n["deletions"]
        if not h["pageInfo"]["hasNextPage"]:
            return total, add, dele
        cursor = h["pageInfo"]["endCursor"]


def row(y, key, value):
    dots = "." * max(WIDTH - len(key) - len(value) - 3, 2)
    return (f'<tspan x="390" y="{y}" class="d">. </tspan><tspan class="k">{key}</tspan>:'
            f'<tspan class="d"> {dots} </tspan><tspan class="v">{value}</tspan>')


def main():
    author_id, owned, since = user_info()
    contrib = contributions(since)
    commits = add = dele = contributed = 0
    for repo in all_repos():
        try:
            c, a, d = repo_stats(repo["nameWithOwner"], author_id)
        except Exception as e:  # 빈 레포 등은 건너뜀
            print(f"skip {repo['nameWithOwner']}: {e}", file=sys.stderr)
            continue
        if c:
            contributed += 1
            commits, add, dele = commits + c, add + a, dele + d
    rows = "\n".join([
        row(530, "Repos", f"{owned} {{Contributed: {contributed}}}"),
        row(550, "Contributions", f"{contrib:,}"),
        row(570, "Lines of Code", f"{add - dele:,} ( +{add:,}, -{dele:,} )"),
    ])
    for path in ("light_mode.svg", "dark_mode.svg"):
        s = open(path, encoding="utf-8").read()
        s = re.sub(r"<!--STATS-->.*?<!--/STATS-->", f"<!--STATS-->\n{rows}\n<!--/STATS-->", s, flags=re.S)
        open(path, "w", encoding="utf-8").write(s)
    print(f"repos={owned} contributed={contributed} contributions={contrib} commits={commits} +{add} -{dele}")


if __name__ == "__main__":
    main()
