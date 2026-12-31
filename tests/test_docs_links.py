"""Links into the documentation from everywhere else lead somewhere.

``mkdocs build --strict`` checks the links of the pages among themselves. The
README, the changelog, the app, its messages and the comments in the code name
pages and headings too, and nothing else looks at those.

An address on the site (``https://bfer.land/ResistaMet-GUI/api/#prompts``) is
held to the headings as MkDocs names them, and a file (``docs/api.md#prompts``)
as GitHub does, which is where such a link is opened.
"""
import re
import unicodedata
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
SITE = "https://bfer.land/ResistaMet-GUI/"
ON_GITHUB = "https://github.com/PEEKPerformer/ResistaMet-GUI/"

#: Where a link can stand. Not docs/ itself, and nothing that was recorded.
PLACES = ("CHANGELOG.md", "README.md", "CONTRIBUTING.md", "CITATION.cff", "mkdocs.yml",
          "pyproject.toml", "desktop/README.md", "resistamet_gui", "contracts", "scripts", "tools",
          "tests", "docs-theme", ".github", "desktop/src", "desktop/e2e", "desktop/src-tauri/src")
KINDS = {'.md', '.py', '.ts', '.tsx', '.rs', '.json', '.yml', '.cff', '.toml', '.html'}

_ON_SITE = re.compile(re.escape(SITE) + r'([\w/.#-]*)')
_FILE = re.compile(r'(?<![\w/.-])(?:(?:\.\./)*|' + re.escape(ON_GITHUB)
                   + r'(?:blob|tree)/[\w.]+/)docs/([\w/.-]*\w(?:#[\w.*-]+)?)')
#: The headings a screen of the app points to: ``HELP`` in documentation.ts.
_OF_THE_APP = re.compile(r'"([a-z0-9-]+/#[a-z0-9_-]+)"')
#: A page named by its title, in a message.
_BY_TITLE = re.compile(r'\(see "([^"]+)" in the documentation\)')


def _plain(heading):
    """A heading's text without its Markdown."""
    text = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', heading)
    return re.sub(r'[`]|(?<!\w)[*_]+(?=\S)|(?<=\S)[*]+(?!\w)', '', text).strip()


def _mkdocs_id(heading):
    text = unicodedata.normalize('NFKD', heading).encode('ascii', 'ignore').decode()
    return re.sub(r'[-\s]+', '-', re.sub(r'[^\w\s-]', '', text).strip().lower())


def _github_id(heading):
    return re.sub(r'[^\w\- ]', '', heading.lower()).replace(' ', '-')


def headings(markdown, name_of):
    """The ids that a page has to link to."""
    markdown = re.sub(r'\A---\n.*?\n---\n', '', markdown, flags=re.S)
    markdown = re.sub(r'^( *)(```|~~~).*?^\1\2', '', markdown, flags=re.S | re.M)
    ids = set(re.findall(r'<a id="([^"]+)">', markdown))
    for heading in re.findall(r'^#{1,6} (.+)$', markdown, re.M):
        named = re.search(r'\{ *#([\w-]+) *\}$', heading)
        if named and name_of is _mkdocs_id:
            ids.add(named.group(1))
            continue
        name = taken = name_of(_plain(heading))
        again = 0
        while taken in ids:
            again += 1
            taken = f"{name}{'_' if name_of is _mkdocs_id else '-'}{again}"
        ids.add(taken)
    return ids


def _wrong(path, heading, name_of):
    if not path.suffix and any(path.parent.glob(path.name + '*')):
        return None     # a folder, or what the names of several pictures begin with
    if not path.exists():
        return f"there is no {path.relative_to(REPO).as_posix()}"
    if heading and heading not in headings(path.read_text(encoding='utf-8'), name_of):
        return f"{path.relative_to(REPO).as_posix()} has no heading #{heading}"
    return None


def broken(text):
    """Every link of ``text`` into the documentation that leads nowhere, and why."""
    found = []
    for place in _ON_SITE.findall(text) + _OF_THE_APP.findall(text):
        page, _, heading = place.partition('#')
        page = page.rstrip('.')
        path = DOCS / (page if re.search(r'\.\w+$', page) else f"{page.strip('/') or 'index'}.md")
        found.append((place, _wrong(path, heading, _mkdocs_id)))
    for place in _FILE.findall(text):
        page, _, heading = place.partition('#')
        found.append((place, _wrong(DOCS / page, heading, _github_id)))
    titles = {re.search(r'^# (.+)$', page.read_text(encoding='utf-8'), re.M).group(1)
              for page in DOCS.glob('*.md')}
    for title in _BY_TITLE.findall(text):
        found.append((title, None if title in titles else "no page has this title"))
    return [f"{place}: {why}" for place, why in found if why]


def _files():
    for place in PLACES:
        path = REPO / place
        for file in ([path] if path.is_file() else sorted(path.rglob('*'))):
            if file.suffix in KINDS and file != Path(__file__).resolve() \
                    and 'node_modules' not in file.parts and 'fixtures' not in file.parts:
                yield file


def test_every_link_into_the_documentation_leads_somewhere():
    wrong = {file.relative_to(REPO).as_posix(): found for file in _files()
             if (found := broken(file.read_text(encoding='utf-8')))}
    assert wrong == {}


def test_the_links_people_use_most_are_among_those_looked_at():
    """An empty search would pass."""
    assert _ON_SITE.search((REPO / "README.md").read_text(encoding='utf-8'))
    assert len(_FILE.findall((REPO / "CHANGELOG.md").read_text(encoding='utf-8'))) > 20
    app = (REPO / "desktop/src/lib/documentation.ts").read_text(encoding='utf-8')
    assert len(_OF_THE_APP.findall(app)) == 3


@pytest.mark.parametrize('link', [
    f'{SITE}no-such-page/',
    f'{SITE}troubleshooting/#no-such-heading',
    f'{ON_GITHUB}blob/main/docs/no_such.md',
    '[x](docs/no_such.md)',
    '[x](../docs/outputs.md#no-such-heading)',
    '# See docs/bench_stat.md.',
    'notReached: "troubleshooting/#no-such-heading"',
    '(see "No such page" in the documentation)',
])
def test_a_wrong_link_is_found(link):
    assert len(broken(link)) == 1


def test_a_click_enlarges_every_picture_that_stands_alone():
    """They show a whole window, and a page has room for a third of that."""
    alone = {page.name: found for page in DOCS.glob('*.md')
             if (found := re.findall(r'^!\[[^\]]*\]\((\S+?)\)', page.read_text(encoding='utf-8'), re.M))}
    assert alone == {}
    linked = re.findall(r'^\[!\[[^\]]*\]\((\S+?)\)\]\((\S+?)\)',
                        '\n'.join(page.read_text(encoding='utf-8') for page in DOCS.glob('*.md')), re.M)
    assert len(linked) > 10
    assert [pair for pair in linked if pair[0] != pair[1]] == []


def test_a_heading_has_the_name_that_each_of_the_two_gives_it():
    page = "# I-V / contact check\n\n## `read_back.*`: the settings\n\n```\n# no heading\n```\n"
    assert headings(page, _mkdocs_id) == {'i-v-contact-check', 'read_back-the-settings'}
    assert headings(page, _github_id) == {'i-v--contact-check', 'read_back-the-settings'}
