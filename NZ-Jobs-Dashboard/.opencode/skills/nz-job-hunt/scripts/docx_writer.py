"""Tiny, dependency-free .docx writer.

Builds a valid Word document from simple paragraphs and runs using only the
standard library. Good enough for CVs and cover letters: no tables, no images,
which also keeps the output ATS-friendly.

Usage:
    from docx_writer import Docx, NAVY
    doc = Docx()
    doc.name("Rahul Bhaskaran")
    doc.heading("Professional Summary")
    doc.paragraph("Data analyst with ...")
    doc.save("out.docx")
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

NAVY = "1F3864"
GREY = "595959"
BLACK = "000000"
FONT = "Calibri"

_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""

_DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""

_STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults>
<w:rPrDefault><w:rPr>
<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>
<w:sz w:val="21"/><w:szCs w:val="21"/>
<w:color w:val="{BLACK}"/>
</w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr>
<w:spacing w:after="80" w:line="240" w:lineRule="auto"/>
</w:pPr></w:pPrDefault>
</w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal">
<w:name w:val="Normal"/><w:qFormat/>
</w:style>
</w:styles>"""

_CORE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:title>{title}</dc:title><dc:creator>{author}</dc:creator>
</cp:coreProperties>"""

_APP = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">
<Application>nz-job-hunt</Application>
</Properties>"""

_SECT = """<w:sectPr>
<w:pgSz w:w="11906" w:h="16838"/>
<w:pgMar w:top="1000" w:right="1000" w:bottom="1000" w:left="1000" w:header="708" w:footer="708" w:gutter="0"/>
</w:sectPr>"""


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False
    size: int | None = None          # half-points, e.g. 22 = 11pt
    color: str | None = None
    font: str | None = None


@dataclass
class Docx:
    paragraphs: list[str] = field(default_factory=list)
    title: str = ""
    author: str = ""

    # ---- low level -----------------------------------------------------
    @staticmethod
    def _run_xml(run: Run) -> str:
        props = []
        if run.font:
            props.append(f'<w:rFonts w:ascii="{run.font}" w:hAnsi="{run.font}" w:cs="{run.font}"/>')
        if run.bold:
            props.append("<w:b/><w:bCs/>")
        if run.italic:
            props.append("<w:i/><w:iCs/>")
        if run.size:
            props.append(f'<w:sz w:val="{run.size}"/><w:szCs w:val="{run.size}"/>')
        if run.color:
            props.append(f'<w:color w:val="{run.color}"/>')
        rpr = f"<w:rPr>{''.join(props)}</w:rPr>" if props else ""
        return (
            f"<w:r>{rpr}"
            f'<w:t xml:space="preserve">{escape(run.text)}</w:t></w:r>'
        )

    def _para_xml(
        self,
        runs: list[Run],
        align: str | None = None,
        space_before: int = 0,
        space_after: int = 80,
        line: int = 240,
        border_bottom: bool = False,
        indent: int | None = None,
        hanging: int | None = None,
        keep_with_next: bool = False,
    ) -> str:
        ppr = []
        ppr.append(
            f'<w:spacing w:before="{space_before}" w:after="{space_after}" '
            f'w:line="{line}" w:lineRule="auto"/>'
        )
        if align:
            ppr.append(f'<w:jc w:val="{align}"/>')
        if border_bottom:
            ppr.append(
                f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="2" w:color="{NAVY}"/></w:pBdr>'
            )
        if indent is not None or hanging is not None:
            attrs = []
            if indent is not None:
                attrs.append(f'w:left="{indent}"')
            if hanging is not None:
                attrs.append(f'w:hanging="{hanging}"')
            ppr.append(f'<w:ind {" ".join(attrs)}/>')
        if keep_with_next:
            ppr.append("<w:keepNext/>")
        body = "".join(self._run_xml(r) for r in runs) or '<w:r><w:t xml:space="preserve"> </w:t></w:r>'
        return f"<w:p><w:pPr>{''.join(ppr)}</w:pPr>{body}</w:p>"

    # ---- public API ----------------------------------------------------
    def name(self, text: str) -> "Docx":
        self.paragraphs.append(
            self._para_xml([Run(text, bold=True, size=40, color=NAVY)],
                           space_after=40, line=240)
        )
        return self

    def tagline(self, text: str) -> "Docx":
        self.paragraphs.append(
            self._para_xml([Run(text, size=22, color=GREY)], space_after=60)
        )
        return self

    def heading(self, text: str) -> "Docx":
        self.paragraphs.append(
            self._para_xml(
                [Run(text.upper(), bold=True, size=22, color=NAVY)],
                space_before=200, space_after=80, border_bottom=True, keep_with_next=True,
            )
        )
        return self

    def paragraph(
        self,
        text: str = "",
        bold: bool = False,
        italic: bool = False,
        size: int | None = None,
        color: str | None = None,
        align: str | None = None,
        space_before: int = 0,
        space_after: int = 80,
    ) -> "Docx":
        self.paragraphs.append(
            self._para_xml([Run(text, bold=bold, italic=italic, size=size, color=color)],
                           align=align, space_before=space_before, space_after=space_after)
        )
        return self

    def runs(self, parts: list[tuple[str, dict]], align: str | None = None,
             space_before: int = 0, space_after: int = 80) -> "Docx":
        runs = [Run(text, **opts) for text, opts in parts]
        self.paragraphs.append(
            self._para_xml(runs, align=align, space_before=space_before, space_after=space_after)
        )
        return self

    def bullet(self, text: str, bold_prefix: str | None = None) -> "Docx":
        runs = []
        if bold_prefix:
            runs.append(Run("\u2022  " + bold_prefix, bold=True))
            runs.append(Run(text))
        else:
            runs.append(Run("\u2022  " + text))
        self.paragraphs.append(
            self._para_xml(runs, space_after=40, indent=360, hanging=200)
        )
        return self

    def spacer(self, points: int = 60) -> "Docx":
        self.paragraphs.append(self._para_xml([Run("")], space_after=points))
        return self

    def save(self, path: str) -> None:
        document = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{''.join(self.paragraphs)}{_SECT}</w:body></w:document>"
        )
        core = _CORE.format(title=escape(self.title or ""), author=escape(self.author or ""))
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", _CT)
            z.writestr("_rels/.rels", _RELS)
            z.writestr("word/document.xml", document)
            z.writestr("word/_rels/document.xml.rels", _DOC_RELS)
            z.writestr("word/styles.xml", _STYLES)
            z.writestr("docProps/core.xml", core)
            z.writestr("docProps/app.xml", _APP)


def docx_to_text(path: str) -> str:
    """Extract plain text from a .docx (used by the ATS checker)."""
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    xml = xml.replace("</w:p>", "\n")
    xml = xml.replace("<w:br/>", "\n").replace("<w:tab/>", "\t")
    # strip all tags
    import re
    text = re.sub(r"<[^>]+>", "", xml)
    text = (
        text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        .replace("&quot;", '"').replace("&apos;", "'")
    )
    lines = [ln.strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)
