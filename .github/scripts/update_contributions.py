"""Rewrite the project list between the contributions markers in README.md.

Lists each public project outside the owner's account that merged a pull
request from the owner, side by side on one line, newest merge first. If the
search fails, is incomplete or finds nothing, the current list stays as it is.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

START = "<!-- contributions:start -->"
END = "<!-- contributions:end -->"
REPO_URL = re.compile(r"https://api\.github\.com/repos/([A-Za-z0-9._-]+)/([A-Za-z0-9._-]+)")
PER_PAGE = 100
MAX_RESULTS = 1000  # the search API returns no more than this
# Repository names that say nothing on their own: show the owner instead.
GENERIC_NAMES = {"api", "app", "backend", "docs", "frontend", "server", "web", "website"}

# Accepted contributions that the search misses, because the maintainer merged
# the commit through another pull request: (owner, name) and the merge date.
EXTRA_PROJECTS = {
    ("NexaFlowFrance", "OpenCare"): "2027-01-01T20:12:41Z",  # PR 102, merged through PR 105
}


def fetch_page(user, page):
    query = f"author:{user} is:pr is:merged is:public -user:{user}"
    params = urllib.parse.urlencode({"q": query, "per_page": PER_PAGE, "page": page})
    request = urllib.request.Request(
        f"https://api.github.com/search/issues?{params}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "User-Agent": "profile-contributions",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def merged_pull_requests(user, fetch=fetch_page):
    items, page = [], 1
    while True:
        data = fetch(user, page)
        if data.get("incomplete_results"):
            raise RuntimeError("the search came back incomplete")
        batch = data["items"]
        items += batch
        if not batch or len(items) >= min(data["total_count"], MAX_RESULTS):
            return items
        page += 1


def label(owner, name):
    return owner if name.lower() in GENERIC_NAMES else name


def project_list(items):
    latest = dict(EXTRA_PROJECTS)
    for item in items:
        match = REPO_URL.fullmatch(item["repository_url"])
        if not match:
            raise RuntimeError("unexpected repository address in the search result")
        merged_at = item["pull_request"]["merged_at"]
        latest[match.groups()] = max(merged_at, latest.get(match.groups(), ""))
    newest_first = sorted(sorted(latest), key=latest.get, reverse=True)
    return " · ".join(f"[{label(owner, name)}](https://github.com/{owner}/{name})" for owner, name in newest_first)


def replace_list(readme, projects):
    if readme.count(START) != 1 or readme.count(END) != 1 or readme.index(START) > readme.index(END):
        raise RuntimeError("the contributions markers are missing or repeated")
    before, rest = readme.split(START)
    after = rest.split(END)[1]
    return f"{before}{START}\n{projects}\n{END}{after}"


def main(path="README.md"):
    items = merged_pull_requests(os.environ["GITHUB_REPOSITORY_OWNER"])
    if not items:
        print("The search found nothing; keeping the current list.")
        return
    with open(path, encoding="utf-8", newline="") as file:
        readme = file.read()
    updated = replace_list(readme, project_list(items))
    if updated == readme:
        print("The list is already up to date.")
        return
    with open(path, "w", encoding="utf-8", newline="") as file:
        file.write(updated)
    print("The list changed.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(f"Keeping the current list: {error}")
