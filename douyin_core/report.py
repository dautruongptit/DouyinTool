"""Báo cáo danh sách video: số liệu từng video, hashtag gốc và tiếng Việt, tổng hợp, xuất Excel (.xlsx).
Không có giao diện, không cần thư viện ngoài."""
import re
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from .douyin import format_count, video_stats
from .hashtags import TAG_RE, as_hashtag, count_tags, video_tags

NUMBERS = (("like", "Like", "digg_count"), ("comment", "Bình luận", "comment_count"),
           ("collect", "Lưu", "collect_count"), ("share", "Chia sẻ", "share_count"))


def video_numbers(a):
    """Số liệu của video: like, comment, collect (lưu), share, view. None = Douyin không trả."""
    s = a.get("statistics") or {}
    out = {key: (int(s[field]) if s.get(field) is not None else None) for key, _, field in NUMBERS}
    out["view"] = video_stats(a)[1]
    return out


def video_seconds(a):
    ms = a.get("duration") or (a.get("video") or {}).get("duration")
    return round(ms / 1000) if ms else None


def clean_title(desc):
    """Tiêu đề bỏ các hashtag (đã có cột riêng). Tiêu đề chỉ toàn hashtag thì giữ nguyên."""
    return " ".join(TAG_RE.sub(" ", desc or "").split()) or " ".join((desc or "").split())


def video_row(a, known):
    """Mọi thông tin một dòng của báo cáo. known: {hashtag gốc: tiếng Việt}."""
    tags = video_tags(a)
    created = a.get("create_time")
    return dict(video_numbers(a), id=a["aweme_id"], seconds=video_seconds(a),
                date=datetime.fromtimestamp(created).strftime("%d/%m/%Y") if created else "",
                title=clean_title(a.get("desc")),
                tags=" ".join("#" + t for t in tags),
                tags_vi=" ".join(dict.fromkeys(filter(None, (as_hashtag(known.get(t, "")) for t in tags)))),
                link=f"https://www.douyin.com/video/{a['aweme_id']}")


def totals(items):
    """Tổng từng loại số liệu; None nếu không video nào có số đó."""
    rows = [video_numbers(a) for a in items]
    out = {}
    for key in [k for k, _, _ in NUMBERS] + ["view"]:
        have = [r[key] for r in rows if r[key] is not None]
        out[key] = sum(have) if have else None
    return out


def summary_text(items, known, top=5):
    """Hai dòng tổng hợp để hiện dưới bảng."""
    if not items:
        return ""
    total = totals(items)
    tags = count_tags(items)
    parts = [f"Tổng {len(items)} video"] + [f"{name} {format_count(total[key])}"
                                            for key, name, _ in NUMBERS if total[key] is not None]
    parts.append(f"{len(tags)} hashtag (đã dịch {sum(1 for r in tags if known.get(r['tag']))})")
    text = "  •  ".join(parts)
    if tags:
        often = ", ".join(f"#{r['tag']}" + (f" = {known[r['tag']]}" if known.get(r["tag"]) else "")
                          + f" ({r['videos']})" for r in tags[:top])
        text += f"\nHashtag dùng nhiều (số video): {often}"
    return text


def report_sheets(items, known, downloaded=(), channel=None):
    """Ba trang của báo cáo: Video, Hashtag, Tổng hợp -> [(tên, [độ rộng cột], [dòng, dòng đầu là tiêu đề])]."""
    rows = [video_row(a, known) for a in items]
    has_view = any(r["view"] is not None for r in rows)
    columns = ([("#", 6, None), ("Ngày đăng", 12, "date"), ("Trạng thái", 11, "state"), ("Thời lượng (giây)", 10, "seconds")]
               + [(name, 11, key) for key, name, _ in NUMBERS] + ([("View", 11, "view")] if has_view else [])
               + [("Tiêu đề", 70, "title"), ("Hashtag gốc", 45, "tags"), ("Hashtag tiếng Việt", 45, "tags_vi"),
                  ("Link", 45, "link"), ("ID video", 22, "id")])
    videos = [[c[0] for c in columns]]
    for n, r in enumerate(rows, 1):
        r["state"] = "Đã tải" if r["id"] in downloaded else "Chưa tải"
        videos.append([n if key is None else r[key] for _, _, key in columns])
    tags = [["Hashtag gốc", "Tiếng Việt", "Hashtag tiếng Việt", "Số video", "Tổng like"]]
    for r in count_tags(items):
        vi = known.get(r["tag"], "")
        tags.append(["#" + r["tag"], vi, as_hashtag(vi), r["videos"], r["likes"]])
    total = totals(items)
    info = [["Mục", "Giá trị"]]
    if channel:
        info += [["Kênh", channel.get("name")], ["ID kênh", str(channel.get("id") or "")],
                 ["Username", str(channel.get("username") or "")]]
    info += [["Số video trong báo cáo", len(items)], ["Đã tải", sum(1 for r in rows if r["id"] in downloaded)],
             ["Số hashtag", len(tags) - 1]]
    info += [[f"Tổng {name.lower()}", total[key]] for key, name, _ in NUMBERS]
    info.append(["Xuất lúc", datetime.now().strftime("%H:%M %d/%m/%Y")])
    return [("Video", [c[1] for c in columns], videos), ("Hashtag", [32, 32, 32, 11, 13], tags),
            ("Tổng hợp", [26, 40], info)]


# ---------------------------------------------------------------- ghi .xlsx
_BAD_XML = re.compile("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]")
_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_STYLES = (f'<styleSheet xmlns="{_NS}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
           '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill '
           'patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1">'
           '<border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="3"><xf/>'
           '<xf fontId="1" applyFont="1"/><xf numFmtId="3" applyNumberFormat="1"/></cellXfs></styleSheet>')


def _letter(i):
    name = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        name = chr(65 + r) + name
    return name


def _cell(ref, value, bold):
    if value is None or value == "":
        return ""
    if isinstance(value, bool):                                  # ô đúng/sai (Google Trang tính hiện TRUE / FALSE)
        return f'<c r="{ref}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}" s="2"><v>{value}</v></c>'
    text = escape(_BAD_XML.sub("", str(value))[:32000])
    style = ' s="1"' if bold else ""
    return f'<c r="{ref}"{style} t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'


def _sheet(widths, rows):
    cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths, 1))
    data = "".join(f'<row r="{n}">' + "".join(_cell(f"{_letter(i)}{n}", v, n == 1) for i, v in enumerate(row)) + "</row>"
                   for n, row in enumerate(rows, 1))
    return (f'<worksheet xmlns="{_NS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" '
            f'activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{cols}</cols>'
            f'<sheetData>{data}</sheetData><autoFilter ref="A1:{_letter(len(widths) - 1)}{len(rows)}"/></worksheet>')


def _column(ref):
    """"C12" -> 2 (cột bắt đầu từ 0)."""
    n = 0
    for ch in re.match(r"[A-Z]*", ref or "").group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path, sheet=0):
    """Đọc trang thứ `sheet` của file .xlsx (không cần thư viện ngoài) -> [dòng], mỗi dòng là [giá trị ô]: chữ (str),
    số (int / float; ô ngày giờ của Excel cũng là số), đúng/sai (bool) hoặc None. Dòng trống giữa chừng là []."""
    import xml.etree.ElementTree as ET
    tag = lambda name: f"{{{_NS}}}{name}"                      # noqa: E731
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise RuntimeError("File không phải Excel .xlsx (hoặc bị hỏng). Lưu lại bằng Excel dạng .xlsx rồi thử lại.")
    with z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(tag("si")):
                shared.append("".join(t.text or "" for t in si.iter(tag("t"))))
        book = ET.fromstring(z.read("xl/workbook.xml"))
        pages = list(book.iter(tag("sheet")))
        if not pages or sheet >= len(pages):
            raise RuntimeError("File Excel không có trang nào.")
        rid = pages[sheet].get(f"{{{_REL}}}id")
        links = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next((r.get("Target") for r in links if r.get("Id") == rid), "worksheets/sheet1.xml").lstrip("/")
        root = ET.fromstring(z.read(target if target.startswith("xl/") else "xl/" + target))
    rows = []
    for row in root.iter(tag("row")):
        number = int(row.get("r") or len(rows) + 1)
        while len(rows) < number - 1:
            rows.append([])
        values = []
        for c in row.findall(tag("c")):
            col = _column(c.get("r")) if c.get("r") else len(values)
            kind, v = c.get("t"), c.find(tag("v"))
            text = v.text if v is not None else None
            if kind == "s" and text is not None:
                value = shared[int(text)]
            elif kind == "inlineStr":
                value = "".join(t.text or "" for t in c.iter(tag("t")))
            elif kind == "b":
                value = text == "1"
            elif kind in ("str", "e"):
                value = text or ""
            elif text is not None:
                number_ = float(text)
                value = int(number_) if number_.is_integer() else number_
            else:
                value = None
            values.extend([None] * (col - len(values)))
            values.append(value)
        rows.append(values)
    return rows


def write_xlsx(path, sheets):
    """sheets: [(tên trang, [độ rộng cột], [dòng])]. Ghi ra file tạm rồi mới thay, để lỗi giữa chừng không hỏng file cũ."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.stem + ".part.xlsx")
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    numbers = range(1, len(sheets) + 1)
    types = ('<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" '
             'ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" '
             f'ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{kind}.sheet.main+xml"/>'
             f'<Override PartName="/xl/styles.xml" ContentType="{kind}.styles+xml"/>'
             + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{kind}.worksheet+xml"/>'
                       for i in numbers) + "</Types>")
    package = "http://schemas.openxmlformats.org/package/2006/relationships"
    root = (f'<Relationships xmlns="{package}"><Relationship Id="rId1" Type="{_REL}/officeDocument" '
            'Target="xl/workbook.xml"/></Relationships>')
    book = (f'<workbook xmlns="{_NS}" xmlns:r="{_REL}"><sheets>'
            + "".join(f'<sheet name={quoteattr(s[0])} sheetId="{i}" r:id="rId{i}"/>' for i, s in zip(numbers, sheets))
            + "</sheets></workbook>")
    links = (f'<Relationships xmlns="{package}">'
             + "".join(f'<Relationship Id="rId{i}" Type="{_REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                       for i in numbers)
             + f'<Relationship Id="rId{len(sheets) + 1}" Type="{_REL}/styles" Target="styles.xml"/></Relationships>')
    files = {"[Content_Types].xml": types, "_rels/.rels": root, "xl/workbook.xml": book,
             "xl/_rels/workbook.xml.rels": links, "xl/styles.xml": _STYLES}
    files.update({f"xl/worksheets/sheet{i}.xml": _sheet(s[1], s[2]) for i, s in zip(numbers, sheets)})
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for name, text in files.items():
                z.writestr(name, _HEAD + text)
        part.replace(path)
    except PermissionError:
        raise RuntimeError(f"Không ghi được {path.name}: file đang mở. Đóng Excel rồi xuất lại.") from None
    finally:
        part.unlink(missing_ok=True)
    return path
