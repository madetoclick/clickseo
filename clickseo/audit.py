from html.parser import HTMLParser


class _HeadMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_head = False
        self._in_title = False
        self._in_body = False
        self._h1_depth = 0
        self._title_parts: list[str] = []
        self.has_description = False
        self.has_h1 = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "head":
            self._in_head = True
        elif tag == "body":
            self._in_body = True
        elif tag == "title" and self._in_head:
            self._in_title = True
        elif tag == "h1" and self._in_body:
            self._h1_depth += 1
        elif tag == "meta" and self._in_head:
            attr_map: dict[str, str | None] = {}
            for key, value in attrs:
                attr_map.setdefault(key.lower(), value)
            name = attr_map.get("name")
            content = attr_map.get("content")
            if (
                name is not None
                and name.lower() == "description"
                and content is not None
                and content.strip()
            ):
                self.has_description = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "head":
            self._in_head = False
            self._in_title = False
        elif tag == "h1" and self._h1_depth > 0:
            self._h1_depth -= 1
        elif tag == "body":
            self._in_body = False
            self._h1_depth = 0

    def handle_data(self, data: str) -> None:
        if self._in_head and self._in_title:
            self._title_parts.append(data)
        if self._in_body and self._h1_depth > 0 and data.strip():
            self.has_h1 = True

    @property
    def has_title(self) -> bool:
        return bool("".join(self._title_parts).strip())


def audit_html(html: str) -> list[str]:
    parser = _HeadMetadataParser()
    parser.feed(html)
    parser.close()
    issues: list[str] = []
    if not parser.has_title:
        issues.append("missing_title")
    if not parser.has_description:
        issues.append("missing_description")
    if not parser.has_h1:
        issues.append("missing_h1")
    return issues
