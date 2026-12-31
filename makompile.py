#    _____          __                        .__.__          
#   /     \ _____  |  | ______   _____ ______ |__|  |   ____  
#  /  \ /  \\__  \ |  |/ /  _ \ /     \\____ \|  |  | _/ __ \ 
# /    Y    \/ __ \|    <  <_> )  Y Y  \  |_> >  |  |_\  ___/ 
# \____|__  (____  /__|_ \____/|__|_|  /   __/|__|____/\___  >
#         \/     \/     \/           \/|__|                \/ 
# A static website / personal wiki generator based on txt files.
# 24L25
# TO-DO:
# - If the file is a local link and is not found (relative), become red and crossed.
# - If the file is external, add an arrow or something.

from typing import List, Dict, Any
from enum import Enum
import re
import sys
from pathlib import Path
from datetime import date, datetime
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
import shutil
from tempfile import TemporaryDirectory, mkdtemp


SOURCE_DIRECTORY = "source"
RESULT_DIRECTORY = "docs"
INCLUDED_FOLDER = "include"
CHANGE_HISTORY_FILE = "makompile-changes.txt"
FINGERPRINTS_HEADER = "# Source fingerprints\n"
LATEST_CHANGES_COMMAND = re.compile(r"\{\{\{\s*latest changes\s*:\s*(.*?)\s*\}\}\}")


class SCSET(Enum):  # "Section Compilation Settings"
    NO_TITLES = 1
    NO_LISTS = 2
    LIST_DEPTH = 3
    NO_PARAGRAPH = 4
    NO_RESTORE_CODE = 5


class MakompileError(Exception):
    pass


class TitleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: List[str] = []

    def handle_data(self, data: str):
        self.parts.append(data)


def make_link(text: str, destination: str) -> str:
    if destination.lower().strip() in document_names:
        destination = translate_page_name(Path(destination.lower().strip()))
        return f"<a href=\"{destination}\">{text}</a>"
    return f"<a href=\"{destination}\" target=_blank>{text}</a>"


def compile_section(section: str, settings: Dict[SCSET, Any] = {}, code_match_replacements = []) -> str:
    if not section:
        return ""

    # +-----------------------------+
    # | Title and subtitle sections |
    # +-----------------------------+
    if SCSET.NO_TITLES not in settings:
        # -- Title --
        if len(section) > 1 and section[0] == "#" and section[1] != "#":
            return "<h1>" + compile_section(
                section[1:].strip(),
                {
                    SCSET.NO_TITLES: True,
                    SCSET.NO_LISTS: True,
                    SCSET.NO_PARAGRAPH: True,
                }
            ) + "</h1>"

        # -- Subtitle --
        if len(section) > 2 and section[0:2] == "##" and section[2] != "#":
            return "<h2>" + compile_section(
                section[2:].strip(), 
                {
                    SCSET.NO_TITLES: True,
                    SCSET.NO_LISTS: True,
                    SCSET.NO_PARAGRAPH: True,
                }
            ) + "</h2>"

        # -- Subsubtitle --
        if len(section) > 3 and section[0:3] == "###" and section[3] != "#":
            return "<h3>" + compile_section(
                section[3:].strip(), 
                {
                    SCSET.NO_TITLES: True,
                    SCSET.NO_LISTS: True,
                    SCSET.NO_PARAGRAPH: True,
                }
            ) + "</h3>"

    # +------+
    # | Code |
    # +------+
    code_matches = re.findall(r'`.*?`', section, re.DOTALL)
    for code_match in code_matches:
        tag_contents = code_match[1:-1].strip()
        code_match_replacements.append(tag_contents)
        section = section.replace(code_match, f"<CODE:{len(code_match_replacements) - 1}>")

    # +-----------+
    # | Bold Text |
    # +-----------+
    code_matches = re.findall(r'\*\*.*?\*\*', section, re.DOTALL)
    for code_match in code_matches:
        tag_contents = code_match[2:-2].strip()
        section = section.replace(code_match, f"<b>{tag_contents}</b>")

    # +------------+
    # | Small Text |
    # +------------+
    code_matches = re.findall(r'_\*.*?\*_', section, re.DOTALL)
    for code_match in code_matches:
        tag_contents = code_match[2:-2].strip()
        section = section.replace(code_match, f"<small>{tag_contents}</small>")

    # +------------+
    # | List Items |
    # +------------+
    if SCSET.NO_LISTS not in settings:
        if section[0] == "*" or section[0] == "%":
            list_bullet = section[0]
            section_lines = section.split("\n")
            list_items = []
            for line in section_lines:
                if line[0] == list_bullet:
                    list_items.append(line)
                else:
                    list_items[-1] += f"\n{line}"
            if list_bullet == "*":
                list_html = "<ul>"
            else:
                list_html = "<ol>"
            for list_item in list_items:
                content = list_item[1:].strip()
                content_lines = content.split("\n")
                list_html += "\n<li>"
                sublist_parts = [""]
                depth = 2 if SCSET.LIST_DEPTH not in settings else settings[SCSET.LIST_DEPTH] + 2
                for content_line in content_lines:
                    if len(content_line) >= depth + 1 and content_line[0:depth+1] == f"{depth * ' '}{list_bullet}":
                        content_line = content_line[depth:]
                        if len(sublist_parts) == 1:
                            sublist_parts.append("")
                    sublist_parts[-1] += f"\n{content_line}"
                for sublist_part in sublist_parts:
                    list_html += "\n" + compile_section(
                        sublist_part.strip(),
                        {
                            SCSET.NO_TITLES: True,
                            SCSET.LIST_DEPTH: depth,
                            SCSET.NO_PARAGRAPH: True,
                            SCSET.NO_RESTORE_CODE: True,
                        }
                    )
                list_html += "\n</li>"
            if list_bullet == "*":
                list_html += "\n</ul>"
            else:
                list_html += "\n</ol>"
            return compile_section(
                list_html,
                {
                    SCSET.NO_TITLES: True,
                    SCSET.NO_LISTS: True,
                    SCSET.NO_PARAGRAPH: True,
                },
                code_match_replacements
            )

    # +--------+
    # | Images |
    # +--------+
    image_matches = re.findall(r'\[\[.*?\]\]', section, re.DOTALL)
    for image_match in image_matches:
        tag_contents = image_match[2:-2].strip()
        if not tag_contents:
            raise MakompileError(f"The image tag '{image_match}' is empty.")
        tokens = tag_contents.split("|")
        image_info = {
            "img": "",
            "alt": "",
            "link": "",
            "class": ""
        }
        for token in tokens:
            token = token.strip()
            parts = token.split(" ", 1)
            command = parts[0].lower()
            if command in image_info:
                if len(parts) != 2:
                    raise MakompileError(f"The image tag '{image_match}' has an invalid parameter: '{token}'.")
                if image_info[command]:
                    raise MakompileError(f"The image tag '{image_match}' has duplicated too many '{command}' parameters.")
                else:
                    image_info[command] = parts[1]
            elif command == "expand":
                # TODO add this to full Makompile
                image_info["link"] = image_info["img"]
            else:
                raise MakompileError(f"The image tag '{image_match}' has an unknown parameter '{command}'.")
        if not image_info["img"]:
            raise MakompileError(f"The image tag '{image_match}' is missing the image path.")
        html_image_tag = f"<img src=\"{image_info['img']}\""
        if image_info["alt"]:
            html_image_tag += f" alt=\"{image_info['alt']}\""
        if image_info["class"]:
            html_image_tag += f" class=\"{image_info['class']}\""
        html_image_tag += ">"
        if image_info["link"]:
            html_image_tag = make_link(html_image_tag, image_info["link"])
        section = section.replace(image_match, html_image_tag)

    # +-------+
    # | Links |
    # +-------+
    link_matches = re.findall(r'\[.*?\]', section, re.DOTALL)
    for link_match in link_matches:
        tag_contents = link_match[1:-1].strip()
        if not tag_contents:
            raise MakompileError(f"The link tag '{link_match}' is empty.")
        tokens = tag_contents.split("|")
        if len(tokens) > 2:
            raise MakompileError(f"The link tag '{link_match}' has too many arguments.")
        if len(tokens) == 1:
            section = section.replace(link_match, make_link(tag_contents, tag_contents))
        else:
            text = tokens[0].strip()
            destination = tokens[1].strip()
            section = section.replace(link_match, make_link(text, destination))

    # +---------+
    # | Italics |
    # +---------+
    code_matches = re.findall(r'__.*?__', section, re.DOTALL)
    for code_match in code_matches:
        tag_contents = code_match[2:-2].strip()
        section = section.replace(code_match, f"<i>{tag_contents}</i>")

    # +-----------------------+
    # | Restore Code Sections |
    # +-----------------------+
    if SCSET.NO_RESTORE_CODE not in settings:
        for i in range(0, len(code_match_replacements)):
            section = section.replace(f"<CODE:{i}>", f"<code>{code_match_replacements[i]}</code>")

    if SCSET.NO_PARAGRAPH not in settings:
        section = f"<p>{section}</p>"

    return section


def turn_file_into_sections(file_contents: str) -> List[str]:
    sections = []
    # +--------------------------+
    # | Split file into sections |
    # +--------------------------+
    code_start_line = None
    current_section = ""
    file_contents += "\n\n"
    lines = file_contents.split("\n")
    for line_number, line in enumerate(lines, start=1):
        if code_start_line is None:
            if line.strip() == "":  # Empty Line
                if current_section:
                    sections.append(current_section)
                    current_section = ""
            elif line.strip() == "```":
                if current_section:
                    sections.append(current_section)
                current_section = "<pre>"
                code_start_line = line_number
            elif LATEST_CHANGES_COMMAND.fullmatch(line.strip()):
                if current_section:
                    sections.append(current_section)
                    current_section = ""
                sections.append(line)
            else:
                current_section += line + "\n"
        else:
            if line.strip() == "```":
                if current_section:
                    current_section += "</pre>"
                    sections.append(current_section)
                current_section = ""
                code_start_line = None
            else:
                if current_section:
                    current_section += "\n"
                current_section += line

    if code_start_line is not None:
        raise MakompileError(f"Unclosed code block starting on line {code_start_line}.")

    # +-------------------+
    # | Sanitize Sections |
    # +-------------------+
    for i in range(0, len(sections)):
        sections[i] = sections[i].strip()
    return sections


def save_page(output_directory, filename_stem, title, page_html, previous_doc, next_doc, page_number="", link_home=False):
    now = datetime.now()
    compiled_date = now.strftime("%a %b %d %H:%M:%S %z %Y")
    home_link = ""
    if link_home:
        home_link = "<a href=\"index.html\">Home</a> |"
    page_html = f"""
    <html>
    <head>
        <meta charset="utf-8">
        <title>{escape(title, quote=False)}</title>
        <meta name="viewport" content="width=device-width, initial-scale=1">
    </head>
    <style>
    {css}
    </style>
    <body>
        <div>
        <marquee>
        Welcome to the Lartunet: Lartu's corner of the internet!
        Also try <a href="https://www.eterspire.com" target=_blank>Eterspire</a>, the greatest on-line adventure!
        If you want to make your own website like this one, check <a href="https://github.com/lartu/makompile" target=_blank>Makompile</a> on the information superhighway!
        </marquee>
        </div>

    <div class="header-div">
        {home_link}
        <a href=sitemap.html>Contents</a> |
        <a href="{previous_doc}">←</a> |
        <a href="{next_doc}">→</a> |
        <span id="page-number">{escape(page_number, quote=False)}</span>
    </div>

    <!-- CONTENT -->
    {page_html}
    <!-- CONTENT END -->

    <div class="header-div">
        {home_link}
        <a href=sitemap.html>Contents</a> |
        <a href="{previous_doc}">←</a> |
        <a href="{next_doc}">→</a> |
        <span id="page-number">{escape(page_number, quote=False)}</span>
    </div>

    <div id="footer">
        <a href="my_computers.html"><img src="images/userbar_computer.gif"></a>
        <br>
        <a href="https://eterspire.com" target=_blank><img src="images/userbar_eterspire.png"></a>
        <br>
        <a href="https://github.com/lartu/makompile" target=_blank><img src="images/makompile_badge.png"></a>
        <img src="images/badge_43.gif">
        <img src="images/badge_paws.gif">
        <br>
        Page compiled using <a href="https://github.com/lartu/makompile" target=_blank>Makompile</a> on <i>{compiled_date}</i>.
    </div>
    </body>
    </html>
    """
    with open(output_directory / translate_page_name(Path(filename_stem)), "w") as f:
        f.write(page_html)


def sanitize_url_string(text):
    return re.sub(r'[^A-Za-z0-9\-._~]', '_', text)


def translate_page_name(filename):
    if str(filename) == "home":
        return "index.html"
    return sanitize_url_string(str(filename.with_suffix(".html")))


def copy_included(output_directory):
    output_directory.mkdir()
    includes = Path(INCLUDED_FOLDER)
    if includes.exists():
        for source in includes.iterdir():
            destination = output_directory / source.name
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                shutil.copy2(source, destination)


def publish_site(staged_site, output_directory, staged_history, history_path):
    backup_directory = Path(mkdtemp(prefix=f".{output_directory.name}-backup-", dir=output_directory.parent))
    previous_site = backup_directory / "site"
    try:
        if output_directory.exists():
            output_directory.replace(previous_site)
        staged_site.replace(output_directory)
        staged_history.replace(history_path)
    except (OSError, KeyboardInterrupt):
        if staged_history.exists():
            try:
                if not staged_site.exists():
                    output_directory.replace(staged_site)
                if previous_site.exists():
                    previous_site.replace(output_directory)
            except OSError as exc:
                raise MakompileError(
                    f"Could not roll back '{output_directory}'. Build backup directory: '{backup_directory}': {exc}"
                ) from exc
        raise
    finally:
        if not staged_history.exists() or not previous_site.exists():
            shutil.rmtree(backup_directory, ignore_errors=True)


def read_change_history(path):
    try:
        contents = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, {}

    entries, header, fingerprint_text = contents.partition(FINGERPRINTS_HEADER)
    try:
        fingerprints = json.loads(fingerprint_text) if header else {}
        if not isinstance(fingerprints, dict):
            raise ValueError("Expected a mapping of source filenames to fingerprints.")
        changes = {}
        updated_on = None
        for line in entries.split("\n"):
            if not line.strip():
                continue
            if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", line):
                updated_on = date.fromisoformat(line).isoformat()
            else:
                filename = json.loads(line) if line.startswith('"') else line
                if updated_on is None or not isinstance(filename, str):
                    raise ValueError("Invalid change history entry.")
                pages = changes.setdefault(updated_on, [])
                if filename not in pages:
                    pages.append(filename)
        return changes, fingerprints
    except ValueError as exc:
        raise MakompileError(f"Invalid change history in '{path}': {exc}") from exc


def update_change_history(fingerprints, previous_changes, previous_fingerprints):
    if not previous_fingerprints:
        return previous_changes
    updated_pages = [
        filename
        for filename, fingerprint in fingerprints.items()
        if fingerprint != previous_fingerprints.get(filename)
    ]
    if not updated_pages:
        return previous_changes

    today = datetime.now().date().isoformat()
    pages_today = list(dict.fromkeys(updated_pages + previous_changes.get(today, [])))
    return {**previous_changes, today: pages_today}


def write_change_history(path, changes, fingerprints):
    date_groups = []
    for updated_on in sorted(changes, reverse=True):
        lines = [updated_on]
        for filename in changes[updated_on]:
            label = json.dumps(filename) if filename.startswith('"') or "\n" in filename or "\r" in filename else filename
            lines.append(label)
        date_groups.append("\n".join(lines))
    entries = "\n\n".join(date_groups) + "\n\n" if date_groups else ""
    path.write_text(
        entries + FINGERPRINTS_HEADER + json.dumps(fingerprints, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def build_site(files, output_directory, previous_changes, previous_fingerprints):
    copy_included(output_directory)
    document_titles = {}
    document_sections = {}
    fingerprints = {}
    has_home = "home" in document_names

    for file in files:
        compiled_sections = []
        title = None
        try:
            contents = file.read_text()
            fingerprints[file.name] = sha256(contents.encode("utf-8")).hexdigest()
            sections = turn_file_into_sections(contents)
            for section in sections:
                command = LATEST_CHANGES_COMMAND.fullmatch(section)
                if command:
                    count = command.group(1)
                    if not re.fullmatch(r"[0-9]+", count):
                        raise MakompileError(f"Expected a non-negative integer in '{section}'.")
                    compiled_sections.append(int(count))
                    continue
                section_html = section if section.startswith("<pre>") else compile_section(section)
                if title is None and section_html.startswith("<h1>"):
                    parser = TitleText()
                    parser.feed(section_html)
                    parser.close()
                    title = "".join(parser.parts).strip()
                compiled_sections.append(section_html)
        except (MakompileError, OSError, ValueError) as exc:
            raise MakompileError(f"{file}: {exc}") from exc
        if not title:
            title = file.stem.title()
        document_titles[file.name] = title
        document_sections[file.name] = compiled_sections

    changes = update_change_history(fingerprints, previous_changes, previous_fingerprints)
    change_items = []
    listed_pages = set()
    for updated_on in sorted(changes, reverse=True):
        for filename in changes[updated_on]:
            if filename in listed_pages or filename not in document_titles:
                continue
            listed_pages.add(filename)
            page_path = translate_page_name(Path(filename).with_suffix(""))
            page_title = escape(document_titles[filename], quote=False)
            change_items.append(f'<li><a href="{page_path}">{page_title}</a> (Updated on {updated_on})</li>')

    for i, file in enumerate(files):
        page_html = ""
        for section in document_sections[file.name]:
            if isinstance(section, int):
                if section and change_items:
                    page_html += "\n<ul>\n" + "\n".join(change_items[:section]) + "\n</ul>"
            else:
                page_html += "\n" + section
        title = document_titles[file.name]
        previous_doc = "sitemap.html"
        if i > 0:
            previous_doc = translate_page_name(Path(files[i - 1].stem))
        next_doc = "sitemap.html"
        if i < len(files) - 1:
            next_doc = translate_page_name(Path(files[i + 1].stem))
        page_number = f"{i + 1} / {len(files)}"
        if file.stem != "home":
            page_number += f" – {title}"
        else:
            page_number += f" – Homepage"
        save_page(output_directory, file.stem, title, page_html, previous_doc, next_doc, page_number, has_home)

    # Create table of contents
    page_html = "<h1>Table of Contents</h1>"
    index_image = Path("images") / "index_image.png"
    page_html += '\n<ol id="table-of-contents">'
    for file in sorted(files, key=lambda file: document_titles[file.name]):
        page_path = translate_page_name(Path(file.stem))
        page_title = escape(document_titles[file.name], quote=False)
        if file.stem == "home":
            page_title += " (Homepage)"
        page_html += f'\n<li><a href="{page_path}">{page_title}</a></li>'
    page_html += "\n</ol>"
    previous_doc = translate_page_name(Path(files[- 1].stem))
    next_doc = translate_page_name(Path(files[0].stem))
    pager_text = "Table of Contents"
    if len(document_names) != 1:
        pager_text += f" ({len(document_names)} pages)"
    else:
        pager_text += f" ({len(document_names)} page)"
    if (output_directory / index_image).is_file():
        page_html += f'\n<p><img src="{index_image.as_posix()}" alt=""></p>'
    save_page(output_directory, "sitemap", "Table of Contents", page_html, previous_doc, next_doc, pager_text, has_home)
    return changes, fingerprints


def main():
    global css, document_names
    try:
        css = Path("styles.css").read_text()
    except FileNotFoundError:
        raise MakompileError("CSS file 'styles.css' not found.")

    source_directory = Path(SOURCE_DIRECTORY)
    if not source_directory.is_dir():
        raise MakompileError(f"Source directory at '{SOURCE_DIRECTORY}' not found.")

    files = sorted(source_directory.glob("*.txt"))
    if not files:
        raise MakompileError(f"Source directory at '{SOURCE_DIRECTORY}' doesn't contain any .txt files.")

    document_names = [file.stem.lower() for file in files]
    if "index" in document_names:
        raise MakompileError(f"You cannot have a file called 'index.txt' in your '{SOURCE_DIRECTORY}' source directory.")

    output_names = {"sitemap.html": "the generated table of contents"}
    for file in files:
        if str(file) != str(file).lower():
            raise MakompileError(f"The filename '{file}' is not in lowercase.")
        output_name = translate_page_name(Path(file.stem))
        if output_name in output_names:
            raise MakompileError(f"'{file}' and {output_names[output_name]} both produce '{output_name}'.")
        output_names[output_name] = f"'{file}'"

    output_directory = Path(RESULT_DIRECTORY).resolve()
    if output_directory.exists() and not output_directory.is_dir():
        raise MakompileError(f"Output path '{RESULT_DIRECTORY}' is not a directory.")
    history_path = Path(__file__).resolve().with_name(CHANGE_HISTORY_FILE)
    previous_changes, previous_fingerprints = read_change_history(history_path)
    with TemporaryDirectory(
        prefix=f".{output_directory.name}-build-", dir=output_directory.parent
    ) as temporary_directory, TemporaryDirectory(
        prefix=".makompile-history-", dir=history_path.parent
    ) as history_directory:
        staged_site = Path(temporary_directory) / "site"
        staged_history = Path(history_directory) / CHANGE_HISTORY_FILE
        changes, fingerprints = build_site(files, staged_site, previous_changes, previous_fingerprints)
        write_change_history(staged_history, changes, fingerprints)
        publish_site(staged_site, output_directory, staged_history, history_path)


if __name__ == "__main__":
    try:
        main()
    except (MakompileError, OSError, UnicodeError) as exc:
        print("+------------------+")
        print("| Makompile Error! |")
        print("+------------------+")
        print(exc)
        sys.exit(1)
