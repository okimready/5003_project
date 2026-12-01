"""Regenerate editable diagrams.net files from the checked-in MySQL schema.

Run from the repository root: python -m scripts.build_course_diagrams
The uncompressed .drawio files contain ordinary editable shapes and connectors.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "database" / "schema.sql"
OUTPUT = ROOT / "docs" / "diagrams"

TABLE_RE = re.compile(
    r"CREATE TABLE IF NOT EXISTS\s+(\w+)\s*\((.*?)\) ENGINE=InnoDB;", re.S | re.I
)
FK_RE = re.compile(r"FOREIGN KEY\s*\((\w+)\)\s*REFERENCES\s+(\w+)\s*\((\w+)\)", re.I)
TYPE_RE = re.compile(r"(BIGINT|VARCHAR\(\d+\)|DECIMAL\(\d+,\d+\)|TINYINT(?:\(\d+\))?|INT|DATETIME|TEXT|ENUM\([^)]+\))", re.I)

# Positions keep the complete model navigable; focused pages make the relationships
# legible enough to export as report figures.
FULL_ROWS = [
    ["locations", "users", "categories", "moderation_actions"],
    ["rides", "products", "wallet_accounts", "conversations"],
    ["ride_bookings", "orders", "wallet_entries", "conversation_messages"],
    ["product_images", "order_events", "order_reviews"],
]
COMMERCE_ROWS = [
    ["categories", "users", "locations"],
    ["products", "wallet_accounts", "moderation_actions"],
    ["product_images", "orders", "wallet_entries"],
    ["order_events", "order_reviews"],
]
RIDES_CHAT_ROWS = [
    ["locations", "users", "moderation_actions"],
    ["rides", "products", "conversations"],
    ["ride_bookings", "conversation_messages"],
]

POLYMORPHIC = [
    ("products", "conversations", "subject_type=product, subject_id"),
    ("rides", "conversations", "subject_type=ride, subject_id"),
    ("products", "moderation_actions", "target_type=product, target_id"),
    ("rides", "moderation_actions", "target_type=ride, target_id"),
]


def read_model():
    sql = SCHEMA.read_text(encoding="utf-8")
    tables = {}
    foreign_keys = []
    for name, body in TABLE_RE.findall(sql):
        rows = []
        fks = FK_RE.findall(body)
        fk_columns = {column for column, _, _ in fks}
        for line in body.splitlines():
            match = re.match(r"\s{2}(\w+)\s+(.+)", line)
            if not match:
                continue
            column, declaration = match.groups()
            if column.upper() in {"FOREIGN", "UNIQUE", "KEY", "CHECK", "CONSTRAINT", "PRIMARY"}:
                continue
            type_match = TYPE_RE.match(declaration)
            if not type_match:
                raise ValueError(f"Cannot parse {name}.{column}: {declaration}")
            kind = "PK" if "PRIMARY KEY" in declaration else "FK" if column in fk_columns else ""
            if kind == "PK" and column in fk_columns:
                kind = "PK/FK"
            rows.append((column, type_match.group(0), kind))
        tables[name] = rows
        foreign_keys.extend((parent, name, column, parent_column) for column, parent, parent_column in fks)
    if len(tables) != 15:
        raise ValueError(f"Expected 15 current tables, found {len(tables)}")
    return tables, foreign_keys


def root_model(page_width, page_height):
    model = ET.Element("mxGraphModel", {
        "dx": "1400", "dy": "900", "grid": "1", "gridSize": "10",
        "guides": "1", "tooltips": "1", "connect": "1", "arrows": "1",
        "fold": "1", "page": "1", "pageScale": "1",
        "pageWidth": str(page_width), "pageHeight": str(page_height),
        "math": "0", "shadow": "0",
    })
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", {"id": "0"})
    ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
    return model, root


def cell(root, identifier, value, style, x, y, width, height):
    item = ET.SubElement(root, "mxCell", {
        "id": identifier, "value": value, "style": style, "vertex": "1", "parent": "1",
    })
    ET.SubElement(item, "mxGeometry", {
        "x": str(x), "y": str(y), "width": str(width), "height": str(height), "as": "geometry",
    })
    return item


def edge(root, identifier, source, target, label, dashed=False, flow=False):
    style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;"
             "jettySize=auto;html=1;strokeWidth=1.5;strokeColor=#7290A1;"
             "startArrow=ERone;startFill=0;endArrow=ERmany;endFill=0;"
             "fontSize=10;fontColor=#435768;labelBackgroundColor=#FFFFFF;")
    if dashed:
        style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;"
                 "jettySize=auto;html=1;strokeWidth=1.5;strokeColor=#C27E54;"
                 "dashed=1;dashPattern=6 4;endArrow=open;endFill=0;"
                 "fontSize=10;fontColor=#945A3D;labelBackgroundColor=#FFFFFF;")
    if flow:
        style = ("edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;"
                 "jettySize=auto;html=1;strokeWidth=2;strokeColor=#4F8096;"
                 "endArrow=block;endFill=1;fontSize=11;fontColor=#435768;"
                 "labelBackgroundColor=#FFFFFF;")
    item = ET.SubElement(root, "mxCell", {
        "id": identifier, "value": label, "style": style,
        "edge": "1", "parent": "1", "source": source, "target": target,
    })
    ET.SubElement(item, "mxGeometry", {"relative": "1", "as": "geometry"})


def table_label(name, columns):
    title = html.escape(name)
    lines = [f'<div style="font-size:15px;font-weight:bold;color:#173C4F;margin-bottom:6px">{title}</div>']
    for column, data_type, kind in columns:
        tag = f'<b style="color:#087F8C">{html.escape(kind)}</b> ' if kind else ""
        lines.append(f'<div style="font-size:11px;line-height:17px">{tag}'
                     f'{html.escape(column)} <span style="color:#697D8B">{html.escape(data_type)}</span></div>')
    return "".join(lines)


def make_er_page(name, rows, tables, foreign_keys, full=False):
    width = 320
    col_gap = 255 if full else 210
    row_step = 485 if full else 470
    page_width = 100 + max(map(len, rows)) * (width + col_gap)
    page_height = 255 + len(rows) * row_step
    model, root = root_model(page_width, page_height)
    cell(root, "title", f"CampusConnect · {name}",
         "rounded=0;whiteSpace=wrap;html=1;strokeColor=none;fillColor=none;"
         "fontSize=24;fontStyle=1;fontColor=#173C4F;align=left;", 80, 35, 1000, 45)
    cell(root, "legend", "PK = primary key    FK = physical foreign key    solid = FK    dashed = application-validated typed reference",
         "rounded=0;whiteSpace=wrap;html=1;strokeColor=none;fillColor=none;"
         "fontSize=12;fontColor=#526777;align=left;", 80, 83, page_width - 150, 30)
    included = set()
    for row_index, row in enumerate(rows):
        for column_index, table in enumerate(row):
            included.add(table)
            x = 80 + column_index * (width + col_gap)
            y = 145 + row_index * row_step
            h = 48 + len(tables[table]) * 18
            color = "#E9F7F4" if table in {"products", "orders", "rides", "conversations"} else "#F8FBFD"
            cell(root, f"table_{table}", table_label(table, tables[table]),
                 "rounded=1;arcSize=9;whiteSpace=wrap;html=1;align=left;verticalAlign=top;"
                 f"spacing=12;fillColor={color};strokeColor=#9AB9C4;strokeWidth=1.5;shadow=0;",
                 x, y, width, h)
    index = 0
    for parent, child, fk_column, _ in foreign_keys:
        if parent in included and child in included:
            label = f"1:N · {fk_column}"
            if child == "wallet_accounts" or child == "order_reviews":
                label = f"1:0..1 · {fk_column}"
            edge(root, f"fk_{index}", f"table_{parent}", f"table_{child}", label)
            index += 1
    for parent, child, label in POLYMORPHIC:
        if parent in included and child in included:
            edge(root, f"typed_{index}", f"table_{parent}", f"table_{child}", label, True)
            index += 1
    if full:
        cell(root, "view_note",
             "Derived SQL views (not base entities): v_seller_credit ← users + products + orders + order_reviews; "
             "v_category_trend ← categories + products + orders.",
             "rounded=1;whiteSpace=wrap;html=1;align=left;verticalAlign=middle;"
             "spacing=12;fillColor=#FFF9EF;strokeColor=#E1BA75;fontSize=12;fontColor=#594D3B;",
             80, page_height - 120, page_width - 160, 60)
    return model


def make_architecture_page():
    # Layered like a conventional system architecture figure. Each colored panel,
    # module card and connector is an ordinary, independently editable draw.io cell.
    model, root = root_model(1660, 1190)
    cell(root, "arch_title", "CampusConnect · 系统架构图 / System Architecture",
         "rounded=0;whiteSpace=wrap;html=1;strokeColor=none;fillColor=none;"
         "fontSize=26;fontStyle=1;fontColor=#173C4F;align=left;", 55, 28, 1500, 45)
    cell(root, "arch_subtitle", "校园二手交易与拼车平台  ·  Flask + MySQL 8  ·  本地课程演示环境",
         "rounded=0;whiteSpace=wrap;html=1;strokeColor=none;fillColor=none;"
         "fontSize=14;fontColor=#536C7A;align=left;", 56, 74, 1450, 28)

    lanes = [
        ("client", "客户端\nCLIENT", 120, 145, "#F8FBFE", "#7FB8DB"),
        ("web", "Web 接入层\nWEB", 337, 155, "#F2F8FF", "#7FB8DB"),
        ("service", "业务服务层\nSERVICE", 548, 302, "#F5FBF8", "#7BC3B5"),
        ("storage", "数据存储层\nSTORAGE", 911, 172, "#F7F9FC", "#A8B7CB"),
    ]
    for identifier, heading, y, height, fill, stroke in lanes:
        cell(root, f"lane_{identifier}", "",
             "rounded=1;arcSize=6;whiteSpace=wrap;html=1;"
             f"fillColor={fill};strokeColor={stroke};strokeWidth=1.5;",
             165, y, 1430, height)
        cell(root, f"lane_label_{identifier}", heading.replace("\n", "<br>"),
             "rounded=0;whiteSpace=wrap;html=1;strokeColor=none;fillColor=none;"
             "fontSize=15;fontStyle=1;fontColor=#315469;align=center;verticalAlign=middle;",
             15, y + height / 2 - 30, 138, 60)
        cell(root, f"lane_rule_{identifier}", "",
             f"rounded=0;strokeColor=none;fillColor={stroke};",
             151, y + 13, 3, height - 26)

    def block(identifier, heading, detail, x, y, width, height, fill, stroke="#79B6DE"):
        value = (f'<div style="font-size:17px;font-weight:bold;color:#173C4F">{heading}</div>'
                 f'<div style="font-size:13px;color:#526A78;margin-top:7px">{detail}</div>')
        cell(root, identifier, value,
             "rounded=1;arcSize=9;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;"
             f"spacing=10;fillColor={fill};strokeColor={stroke};strokeWidth=1.6;shadow=0;",
             x, y, width, height)

    # Both roles use the same web application; there is no separate mobile app.
    block("client_students", "学生用户 · Web 浏览器",
          "二手商品、订单、拼车、私信与消息提醒", 225, 151, 540, 83, "#FDEAE8")
    block("client_staff", "管理员 / 版主 · Web 浏览器",
          "账户、分类、商品及拼车信息管理", 995, 151, 540, 83, "#FDEAE8")
    cell(root, "protocol_label", "HTTP(S) · HTML 表单 / Jinja 页面 · JSON 轮询（聊天与未读提醒）",
         "rounded=0;whiteSpace=wrap;html=1;strokeColor=none;fillColor=none;"
         "fontSize=13;fontColor=#43667A;align=center;", 305, 293, 1150, 30)

    block("flask_web", "Flask Web 应用 · 路由与页面渲染",
          "Blueprint 路由  /  Jinja 模板  /  Session 登录状态  /  表单 CSRF 校验",
          230, 359, 1300, 107, "#DDEEFF")

    block("account_admin", "账户、管理与统计",
          "auth.py  ·  admin.py  ·  dashboard.py<br>登录鉴权、分类与内容管理、SQL 视图统计",
          220, 657, 410, 105, "#E7F5EF", "#78B9AA")
    block("rides_chat", "拼车、聊天与通知",
          "rides.py  ·  messages.py<br>座位预订、私信、HTTP 轮询未读数",
          675, 657, 410, 105, "#E7F5EF", "#78B9AA")
    block("market_orders", "二手商品、订单与虚拟余额",
          "marketplace.py  ·  orders.py  ·  wallet.py<br>发布和搜索、订单状态、余额流水、图片上传",
          1130, 657, 410, 105, "#E7F5EF", "#78B9AA")
    block("business_rules", "业务校验与事务控制",
          "权限检查  ·  状态流转  ·  参数化 SQL  ·  SELECT ... FOR UPDATE  ·  回滚",
          255, 563, 1250, 65, "#DBF3E9", "#78B9AA")
    cell(root, "db_access", "db.py / PyMySQL · 数据库连接、事务与 SQL 查询",
         "rounded=1;arcSize=7;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;"
         "fontSize=14;fontColor=#315469;fillColor=#FFFFFF;strokeColor=#78B9AA;strokeWidth=1.4;",
         225, 801, 825, 41)
    cell(root, "photo_pipeline", "images.py / Pillow · 图片校验与 JPEG 转换",
         "rounded=1;arcSize=7;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;"
         "fontSize=14;fontColor=#315469;fillColor=#FFFFFF;strokeColor=#78B9AA;strokeWidth=1.4;",
         1090, 801, 455, 41)

    block("mysql_store", "MySQL 8 / InnoDB",
          "15 张表 · 主外键与唯一约束 · 复合索引 · v_seller_credit / v_category_trend",
          225, 942, 825, 105, "#E8EDF5", "#95AAC5")
    block("image_store", "本地商品图片文件",
          "images.py + Pillow 校验并转 JPEG<br>product_images 表记录文件名与顺序",
          1090, 942, 455, 105, "#E8EDF5", "#95AAC5")

    for index, (source, target, label) in enumerate([
        ("client_students", "flask_web", ""),
        ("client_staff", "flask_web", ""),
        ("flask_web", "business_rules", "调用业务逻辑"),
        ("business_rules", "account_admin", ""),
        ("business_rules", "rides_chat", ""),
        ("business_rules", "market_orders", ""),
        ("account_admin", "db_access", ""),
        ("rides_chat", "db_access", ""),
        ("market_orders", "db_access", ""),
        ("market_orders", "photo_pipeline", ""),
        ("db_access", "mysql_store", "参数化 SQL"),
        ("photo_pipeline", "image_store", "JPEG 文件"),
    ]):
        edge(root, f"arch_edge_{index}", source, target, label, flow=True)

    cell(root, "arch_footer",
         "工程支持：database/schema.sql 与 migrations · scripts/seed_demo.py · pytest · benchmark / concurrency checks",
         "rounded=1;arcSize=7;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;"
         "fontSize=13;fontColor=#526A78;fillColor=#FFFFFF;strokeColor=#C5D3DF;",
         165, 1115, 1430, 47)
    return model


def save(filename, pages):
    mxfile = ET.Element("mxfile", {
        "host": "app.diagrams.net", "type": "device", "version": "24.7.17",
    })
    for index, (name, model) in enumerate(pages, 1):
        diagram = ET.SubElement(mxfile, "diagram", {
            "id": f"campusconnect-{index}", "name": name,
        })
        diagram.append(model)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    target = OUTPUT / filename
    ET.ElementTree(mxfile).write(target, encoding="utf-8", xml_declaration=True)
    ET.parse(target)
    print(f"Wrote {target.relative_to(ROOT)} ({len(pages)} editable page(s))")


def main():
    tables, foreign_keys = read_model()
    save("CampusConnect_ER.drawio", [
        ("Complete ER", make_er_page("Complete ER (15 physical tables)", FULL_ROWS, tables, foreign_keys, True)),
        ("Marketplace and orders", make_er_page("Marketplace, orders and wallet", COMMERCE_ROWS, tables, foreign_keys)),
        ("Rides and chat", make_er_page("Rides, chat and moderation", RIDES_CHAT_ROWS, tables, foreign_keys)),
    ])
    save("CampusConnect_Architecture.drawio", [
        ("System architecture", make_architecture_page()),
    ])
    print(f"Model: {len(tables)} tables, {len(foreign_keys)} physical FKs, {len(POLYMORPHIC)} typed references")


if __name__ == "__main__":
    main()
