"""Verified page metadata: printed page number, section, sub-system, document version.

Only values that are actually present in the page header/footer text are returned; everything else is None.
"""
from __future__ import annotations

import re
from typing import Any

from .pdf_extractor import PageData

FOOTER_PAGE_RE = re.compile(r"(\d{1,2}-\d{1,2}-\d{1,2})\s*$|^\s*(\d{1,2}-\d{1,2}-\d{1,2})\b")
HEADER_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<section>\d{2}\.\d{2})\)\s*$")
VERSION_RE = re.compile(r"(Version\s+\d+,\s+\w+\s+\d{4}|Issue\s+\d+,\s+\w+\s+\d{4}|(?:January|February|March|April|May|June|July|"
                        r"August|September|October|November|December)\s+\d{4})")


def extract_page_metadata(page: PageData) -> dict[str, Any]:
    footer = page.footer_text
    printed = None
    m = FOOTER_PAGE_RE.search(footer)
    if m:
        printed = m.group(1) or m.group(2)
    version = None
    vm = VERSION_RE.search(footer)
    if vm:
        version = vm.group(1)

    subsystem = section = None
    for h in page.header_lines:
        hm = HEADER_RE.match(h)
        if hm:
            subsystem, section = hm.group("name").strip(), hm.group("section")
            break
    if subsystem is None:  # page 1 (contents) has a 24pt title instead of a header band
        for ln in sorted(page.lines, key=lambda l: -l.size)[:8]:
            hm = HEADER_RE.match(ln.text)
            if hm:
                subsystem, section = hm.group("name").strip(), hm.group("section")
                break
    flags: list[str] = []
    if printed is None:
        flags.append("printed_page_not_identified")
    if version is None:
        flags.append("document_version_not_identified")
    return {"pdf_page": page.pdf_page, "printed_page": printed, "section": section, "subsystem": subsystem,
            "document_version": version, "flags": flags}
