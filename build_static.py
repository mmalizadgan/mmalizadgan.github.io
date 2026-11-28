#!/usr/bin/env python3
"""Build and validate the Django resume template as a root-hosted static site."""

from __future__ import annotations

import argparse
import posixpath
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


PROJECT_DIR = Path(__file__).resolve().parent
DEFAULT_SOURCE_PROJECT = PROJECT_DIR / "source"
TEMPLATE_RELATIVE_PATH = Path("resume/templates/resume/index.html")
STATIC_RELATIVE_PATH = Path("resume/static")
STATIC_URL_PREFIX = "/static/"
STATIC_TAG = re.compile(r"{%\s*static\s+(['\"])(.*?)\1\s*%}")
DJANGO_SYNTAX = re.compile(r"{%|{{|}}")
CSS_URL = re.compile(r"url\(\s*(?:(['\"])(.*?)\1|([^)]*?))\s*\)", re.IGNORECASE)
STATIC_ALIASES = {
    "resume/img/nftmarketplace.jpg":
        "resume/img/Screenshot_2026-11-27-04-34-11-673_com.example.nftmarketplace.jpg"
}
CONTACT_HANDLER = """

(function () {
    var form = document.getElementById("contact-form");
    if (!form) {
        return;
    }

    form.addEventListener("submit", function (event) {
        event.preventDefault();
        var subject = form.elements.subject.value.trim();
        var body = [
            "Name: " + form.elements.name.value.trim(),
            "Email: " + form.elements.email.value.trim(),
            "",
            form.elements.message.value.trim()
        ].join("\\n");
        var parameters = new URLSearchParams({
            subject: subject,
            body: body
        });
        window.location.href = "mailto:mmalizadgann@gmail.com?" + parameters.toString();
    });
})();
"""


class BuildError(Exception):
    """An expected input or generated-site validation error."""


class HtmlReferences(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.urls: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        element_id = attributes.get("id")
        if element_id:
            self.ids.add(element_id)
        for attribute in ("src", "href", "action"):
            value = attributes.get(attribute)
            if value:
                self.urls.append(value.strip())


def source_paths(source_project: Path) -> tuple[Path, Path]:
    template = source_project / TEMPLATE_RELATIVE_PATH
    static_root = source_project / STATIC_RELATIVE_PATH
    if not template.is_file():
        raise BuildError(f"Required Django template is missing: {template}")
    if not static_root.is_dir():
        raise BuildError(f"Required Django static directory is missing: {static_root}")
    return template, static_root


def transform_template(template_path: Path, static_root: Path) -> str:
    html = template_path.read_text(encoding="utf-8")
    html = html.replace(
        "family=Open+Sans:300;400;600;700;800&display=swap",
        "family=Open+Sans:wght@300;400;600;700;800&display=swap",
    )
    html = re.sub(
        r'href="lib/slick/slick\.css"',
        'href="{% static \'resume/lib/slick/slick.css\' %}"',
        html,
    )
    html = re.sub(
        r"\s*<link\b(?=[^>]*\brel=[\"']icon[\"'])[^>]*>",
        "",
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(
        r"(<!-- Google Fonts -->)\s*s\s*(<link\b)",
        r"\1\n    \2",
        html,
        flags=re.IGNORECASE,
    )
    html = re.sub(r"```(?:html)?", "", html, flags=re.IGNORECASE)
    html = html.replace(
        '<a href="#"><i class="fab fa-facebook-f"></i></a>', ""
    ).replace(
        '<a href="#"><i class="fab fa-linkedin-in"></i></a>', ""
    )
    html = re.sub(
        r'\s*<a\b(?=[^>]*href="YOUR_LINKEDIN_URL")[^>]*>.*?</a>',
        "",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    html = html.replace(
        "<title>Resume Website Template Free Download</title>",
        "<title>Mohammad Mahdi Alizadgan | Resume</title>",
    )
    html = html.replace(
        'content="Resume Website Template Free Download" name="keywords"',
        'content="Mohammad Mahdi Alizadgan, software developer, Flutter, Python, Django" name="keywords"',
    )
    html = html.replace(
        'content="Resume Website Template Free Download" name="description"',
        'content="Resume and portfolio of Mohammad Mahdi Alizadgan, software developer." name="description"',
    )
    html = html.replace(
        '<a href="#" class="navbar-brand">Navigation</a>',
        '<a href="#header" class="navbar-brand">Navigation</a>',
    )
    html = html.replace(
        '<a class="btn" href="#"><i class="fa fa-download"></i>Resume</a>',
        '<a class="btn" href="mailto:mmalizadgann@gmail.com?subject=Resume%20request"><i class="fa fa-download"></i>Request Resume</a>',
    )
    html = re.sub(
        r'<a class="btn" href="#"(\s*)>\s*(<i class="fa fa-hands-helping"></i>Hire Me)\s*</a\s*>',
        r'<a class="btn" href="mailto:mmalizadgann@gmail.com?subject=Work%20inquiry">\2</a>',
        html,
        flags=re.DOTALL,
    )
    html = html.replace(
        '<a class="btn" href="#">Hire Me</a>',
        '<a class="btn" href="mailto:mmalizadgann@gmail.com?subject=Work%20inquiry">Hire Me</a>',
    )
    html = html.replace(
        '<a href="#" class="back-to-top">',
        '<a href="#header" class="back-to-top">',
    )
    html = html.replace("<form>", '<form id="contact-form">')
    for placeholder, replacement in (
        ('placeholder="Your Name"', 'name="name" required placeholder="Your Name"'),
        ('placeholder="Your Email"', 'name="email" required placeholder="Your Email"'),
        ('placeholder="Subject"', 'name="subject" required placeholder="Subject"'),
        ('placeholder="Message"', 'name="message" required placeholder="Message"'),
    ):
        if placeholder not in html:
            raise BuildError(f"Expected contact form field is missing: {placeholder}")
        html = html.replace(placeholder, replacement, 1)

    def replace_static_tag(match: re.Match[str]) -> str:
        requested = match.group(2).replace("\\", "/")
        relative = PurePosixPath(requested)
        if relative.is_absolute() or ".." in relative.parts:
            raise BuildError(f"Unsafe Django static path in template: {requested}")
        normalized = relative.as_posix()
        source_path = static_root.joinpath(*relative.parts)
        if not source_path.is_file():
            alias = STATIC_ALIASES.get(normalized)
            if alias is None or not static_root.joinpath(*PurePosixPath(alias).parts).is_file():
                raise BuildError(
                    f"Template references missing static asset: "
                    f"{source_path} (requested as {requested})"
                )
            normalized = alias
        return f"{STATIC_URL_PREFIX}{normalized}"

    html = STATIC_TAG.sub(replace_static_tag, html)
    html = re.sub(r"{%\s*load\s+static\s*%}", "", html)
    if DJANGO_SYNTAX.search(html):
        raise BuildError("Unsupported Django template syntax remains after rendering")
    return html


def local_static_path(url: str) -> str | None:
    parsed = urlsplit(url)
    if parsed.scheme or parsed.netloc or not parsed.path.startswith(STATIC_URL_PREFIX):
        return None
    relative = unquote(parsed.path[len(STATIC_URL_PREFIX):])
    normalized = posixpath.normpath(relative)
    if normalized == "." or normalized.startswith("../") or normalized.startswith("/"):
        raise BuildError(f"Invalid static asset URL: {url}")
    return normalized


def copy_referenced_assets(html: str, static_root: Path, dist: Path) -> None:
    parser = HtmlReferences()
    parser.feed(html)
    pending: list[str] = []
    copied: set[str] = set()

    def copy_asset(relative_url_path: str) -> None:
        normalized = posixpath.normpath(relative_url_path)
        if normalized.startswith("../") or normalized.startswith("/"):
            raise BuildError(f"Asset reference escapes the static directory: {relative_url_path}")
        if normalized in copied:
            return
        source = static_root.joinpath(*PurePosixPath(normalized).parts)
        if not source.is_file():
            raise BuildError(f"Required static asset is missing: {source}")
        destination = dist / "static" / normalized
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.add(normalized)
        if source.suffix.lower() == ".css":
            pending.append(normalized)

    for url in parser.urls:
        relative = local_static_path(url)
        if relative is not None:
            copy_asset(relative)

    while pending:
        stylesheet = pending.pop()
        source = static_root.joinpath(*PurePosixPath(stylesheet).parts)
        css_text = source.read_text(encoding="utf-8")
        for match in CSS_URL.finditer(css_text):
            referenced_url = (match.group(2) or match.group(3) or "").strip()
            parsed = urlsplit(referenced_url)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            if parsed.path.startswith("/"):
                relative = local_static_path(referenced_url)
                if relative is None:
                    continue
            else:
                relative = posixpath.normpath(
                    posixpath.join(posixpath.dirname(stylesheet), unquote(parsed.path))
                )
            copy_asset(relative)


def apply_mobile_typography(dist: Path) -> None:
    stylesheet = dist / "static/resume/css/style.css"
    if not stylesheet.is_file():
        raise BuildError(f"Required stylesheet is missing: {stylesheet}")
    css = stylesheet.read_text(encoding="utf-8")
    css += """

@media (max-width: 576px) {
    .header .content-inner {
        padding: 40px 20px 220px;
        background-size: auto 200px;
    }

    .header h1 {
        font-size: clamp(2rem, 11vw, 3.125rem);
    }

    .content-header h2 {
        font-size: clamp(1.7rem, 9.5vw, 2.1875rem);
        letter-spacing: 2px;
    }
}
"""
    stylesheet.write_text(css, encoding="utf-8")


def local_file_for_url(url: str, dist: Path, page_path: Path) -> Path | None:
    parsed = urlsplit(url)
    if parsed.scheme or parsed.netloc:
        return None
    path = unquote(parsed.path)
    if not path:
        return None
    if path.startswith("/"):
        target = dist / path.lstrip("/")
    else:
        target = page_path.parent / path
    if path.endswith("/"):
        target /= "index.html"
    return target.resolve()


def validate_site(dist: Path) -> None:
    index = dist / "index.html"
    if not index.is_file():
        raise BuildError(f"Static output is missing: {index}")
    if not (dist / ".nojekyll").is_file():
        raise BuildError("Static output is missing .nojekyll")

    html = index.read_text(encoding="utf-8")
    if DJANGO_SYNTAX.search(html):
        raise BuildError("Django template syntax remains in dist/index.html")
    if "/my_cv/" in html or 'href="#"' in html:
        raise BuildError("A placeholder or non-root local path remains in dist/index.html")
    parser = HtmlReferences()
    parser.feed(html)
    for url in parser.urls:
        parsed = urlsplit(url)
        if parsed.path == "" and parsed.fragment:
            if parsed.fragment not in parser.ids:
                raise BuildError(f"Broken in-page link: {url}")
            continue
        if url == "#":
            raise BuildError("A placeholder link remains in dist/index.html")
        target = local_file_for_url(url, dist, index)
        if target is not None and not target.is_file():
            raise BuildError(f"Broken local HTML reference: {url}")

    for stylesheet in (dist / "static").rglob("*.css"):
        css_text = stylesheet.read_text(encoding="utf-8")
        for match in CSS_URL.finditer(css_text):
            referenced_url = (match.group(2) or match.group(3) or "").strip()
            parsed = urlsplit(referenced_url)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            if parsed.path.startswith("/"):
                target = local_file_for_url(referenced_url, dist, index)
            else:
                target = (stylesheet.parent / unquote(parsed.path)).resolve()
            if target is not None and not target.is_file():
                raise BuildError(
                    f"Broken CSS reference in {stylesheet.relative_to(dist)}: "
                    f"{referenced_url}"
                )

    if not (dist / "static/resume/css/style.css").is_file():
        raise BuildError("The main stylesheet was not included in the static output")
    print(f"Validated static site: {index}")


def build(source_project: Path, dist: Path) -> None:
    template_path, static_root = source_paths(source_project)
    html = transform_template(template_path, static_root)
    dist.mkdir(parents=True, exist_ok=True)
    copy_referenced_assets(html, static_root, dist)
    apply_mobile_typography(dist)
    (dist / "index.html").write_text(html, encoding="utf-8")
    (dist / ".nojekyll").write_text("", encoding="utf-8")
    validate_site(dist)


def main() -> int:
    command_line = argparse.ArgumentParser(description=__doc__)
    command_line.add_argument(
        "--source-project",
        type=Path,
        default=DEFAULT_SOURCE_PROJECT,
        help="Django project root (defaults to the committed source snapshot)",
    )
    command_line.add_argument(
        "--dist",
        type=Path,
        default=PROJECT_DIR / "dist",
        help="Static output directory (defaults to ./dist)",
    )
    command_line.add_argument(
        "--check",
        action="store_true",
        help="Validate an existing dist/ without building it",
    )
    args = command_line.parse_args()
    source_project = args.source_project.resolve()
    dist = args.dist.resolve()
    try:
        if args.check:
            validate_site(dist)
        else:
            build(source_project, dist)
    except BuildError as error:
        print(f"Build failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
