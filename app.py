"""外贸业务运营工作台（NiceGUI）

启动：python app.py  →  http://localhost:8088
数据保存在同目录 data.json，删除该文件即可恢复演示数据。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date, timedelta
from pathlib import Path

from fastapi import Request, Response
from fastapi.responses import RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware
from nicegui import app, ui

# ---------------------------------------------------------------- 常量

TODAY = date.today().isoformat()
STAGES = ["生产", "物流", "财务结算"]
STATUS_COLOR = {"已完成": "positive", "进行中": "primary", "待启动": "grey-5", "异常": "negative"}
CUSTOMER_STAGES = ["市场开拓", "客户开发", "商务谈判", "已成交"]
STAGE_COLOR = {"市场开拓": "grey-6", "客户开发": "amber-7", "商务谈判": "primary", "已成交": "positive"}
REGIONS = ["欧洲", "北美", "中东", "东南亚", "南美", "大洋洲"]
POLICY_LEVELS = ["高", "中", "低"]
POLICY_STATUS = ["待评估", "已制定应对", "已落实"]
LEVEL_COLOR = {"高": "negative", "中": "amber-7", "低": "positive"}
POLICY_STATUS_COLOR = {"待评估": "negative", "已制定应对": "amber-7", "已落实": "positive"}
EXPO_COLOR = {"筹备中": "amber-7", "进行中": "primary", "已结束": "grey-6"}
INCOTERMS = ["FOB", "CIF", "EXW", "DDP"]
PAYMENTS = ["T/T 电汇", "L/C 信用证", "D/P 付款交单"]
FOLLOW_METHODS = ["邮件", "视频会议", "电话", "展会面谈", "客户来访"]
USERS = ["冯永川", "李婷", "王磊", "周琪"]
FOLLOW_UP_DAYS = 14
ROLE_LABEL = {"manager": "经理", "sales": "业务员", "finance": "财务"}
USERS_FILE = Path(__file__).with_name("users.json")


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()


def load_accounts() -> dict:
    try:
        data = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        return {u["username"]: u for u in data["users"]}
    except (OSError, ValueError, KeyError):
        return {}


ACCOUNTS = load_accounts()


def current_user() -> dict | None:
    username = app.storage.user.get("username")
    return ACCOUNTS.get(username) if username else None


def user_name() -> str:
    u = current_user()
    return u["name"] if u else ""


def user_role() -> str:
    u = current_user()
    return u["role"] if u else ""


def is_manager() -> bool:
    return user_role() == "manager"


def can_manage(record: dict) -> bool:
    return is_manager() or record.get("owner") == user_name()


def can_add_records() -> bool:
    return user_role() in ("manager", "sales")


def can_advance_stage(stage: str) -> bool:
    r = user_role()
    if r == "manager":
        return True
    if r == "sales":
        return stage != "财务结算"
    if r == "finance":
        return stage == "财务结算"
    return False


def advance_hint(stage: str) -> str:
    return "财务结算环节需财务人员处理" if stage == "财务结算" else "请先由业务人员推进生产与物流环节"


def visible_customers() -> list[dict]:
    return DATA["customers"] if is_manager() else [c for c in DATA["customers"] if c.get("owner") == user_name()]


def visible_orders() -> list[dict]:
    return DATA["orders"] if is_manager() else [o for o in DATA["orders"] if o.get("owner") == user_name()]


def visible_expos() -> list[dict]:
    return DATA["exhibitions"] if is_manager() else [e for e in DATA["exhibitions"] if e.get("owner") == user_name()]


# ---------------------------------------------------------------- 演示数据与存储

def seed() -> dict:
    return {
        "customers": [
            {"id": 1, "company": "Nordwind Handels GmbH", "region": "欧洲", "country": "德国", "contact": "Anna Weber",
             "email": "anna.weber@nordwind.de", "stage": "商务谈判", "owner": "冯永川", "last": "2026-12-12",
             "amount": 1860000, "note": "等待客户确认 FOB 上海报价",
             "followups": [{"date": "2026-12-12", "method": "邮件", "by": "冯永川", "content": "发送修订后的报价单，等待客户确认"}]},
            {"id": 2, "company": "Atlas Medical Supply", "region": "北美", "country": "美国", "contact": "Michael Ross",
             "email": "m.ross@atlasmed.com", "stage": "已成交", "owner": "李婷", "last": "2026-12-11",
             "amount": 3250000, "note": "年度框架协议执行中",
             "followups": [{"date": "2026-12-11", "method": "视频会议", "by": "李婷", "content": "确认下一批次交货计划"}]},
            {"id": 3, "company": "Comércio Brasil Ltda", "region": "南美", "country": "巴西", "contact": "Carlos Lima",
             "email": "carlos@comerciobrasil.com.br", "stage": "客户开发", "owner": "王磊", "last": "2026-12-09",
             "amount": 760000, "note": "广交会初次接触，已发送样品",
             "followups": [{"date": "2026-12-09", "method": "邮件", "by": "王磊", "content": "寄出样品，预计两周后跟进反馈"}]},
            {"id": 4, "company": "Saudi Falcon Trading", "region": "中东", "country": "沙特阿拉伯", "contact": "Omar Al-Harbi",
             "email": "omar@saudifalcon.sa", "stage": "商务谈判", "owner": "冯永川", "last": "2026-12-10",
             "amount": 2480000, "note": "谈判焦点：付款方式 L/C 即期",
             "followups": [{"date": "2026-12-10", "method": "视频会议", "by": "冯永川", "content": "就信用证条款进行第二轮沟通，客户倾向 90 天远期"}]},
            {"id": 5, "company": "Southern Cross Pty Ltd", "region": "大洋洲", "country": "澳大利亚", "contact": "Emma Davis",
             "email": "emma@southerncross.com.au", "stage": "客户开发", "owner": "周琪", "last": "2026-11-20",
             "amount": 540000, "note": "需要 SAA 认证，认证办理中",
             "followups": [{"date": "2026-11-20", "method": "电话", "by": "周琪", "content": "告知认证办理进度，客户表示等待"}]},
            {"id": 6, "company": "Minh Phat Import Export", "region": "东南亚", "country": "越南", "contact": "Nguyen Van Minh",
             "email": "minh@minhphat.vn", "stage": "市场开拓", "owner": "王磊", "last": "2026-12-05",
             "amount": 310000, "note": "东南亚市场拓展目标客户", "followups": []},
            {"id": 7, "company": "PT Sinar Niaga", "region": "东南亚", "country": "印度尼西亚", "contact": "Siti Rahma",
             "email": "siti@sinarniaga.co.id", "stage": "市场开拓", "owner": "李婷", "last": "2026-11-24",
             "amount": 280000, "note": "RCEP 关税优惠潜力客户", "followups": []},
            {"id": 8, "company": "Maison Lumière SAS", "region": "欧洲", "country": "法国", "contact": "Claire Dubois",
             "email": "claire@maisonlumiere.fr", "stage": "已成交", "owner": "周琪", "last": "2026-12-13",
             "amount": 1120000, "note": "关注碳边境调节机制申报",
             "followups": [{"date": "2026-12-13", "method": "邮件", "by": "周琪", "content": "确认 CBAM 申报材料已由我方准备"}]},
        ],
        "orders": [
            {"no": "SO-2612-018", "customer": "Atlas Medical Supply", "product": "医用监护仪", "amount": 1280000,
             "order_date": "2026-12-02", "delivery_date": "2027-01-15", "incoterm": "FOB", "payment": "T/T 电汇",
             "status": {"生产": "进行中", "物流": "待启动", "财务结算": "待启动"}, "note": "生产进度 60%",
             "logs": [{"time": "2026-12-02 10:20", "user": "李婷", "text": "创建订单"},
                      {"time": "2026-12-03 09:05", "user": "冯永川", "text": "生产环节已启动"}]},
            {"no": "SO-2612-016", "customer": "Maison Lumière SAS", "product": "智能家居面板", "amount": 1120000,
             "order_date": "2026-11-28", "delivery_date": "2027-01-05", "incoterm": "CIF", "payment": "T/T 电汇",
             "status": {"生产": "已完成", "物流": "进行中", "财务结算": "待启动"}, "note": "待订舱，CBAM 申报材料已备齐",
             "logs": [{"time": "2026-11-28 14:00", "user": "周琪", "text": "创建订单"},
                      {"time": "2026-12-08 16:40", "user": "周琪", "text": "生产环节已完成"},
                      {"time": "2026-12-09 09:30", "user": "周琪", "text": "物流环节已启动"}]},
            {"no": "SO-2611-042", "customer": "Nordwind Handels GmbH", "product": "工业传感器", "amount": 1860000,
             "order_date": "2026-11-15", "delivery_date": "2027-01-20", "incoterm": "FOB", "payment": "L/C 信用证",
             "status": {"生产": "异常", "物流": "待启动", "财务结算": "待启动"}, "note": "原材料到货延迟",
             "logs": [{"time": "2026-11-15 11:00", "user": "冯永川", "text": "创建订单"},
                      {"time": "2026-12-06 10:10", "user": "冯永川", "text": "生产环节标记为异常：原材料到货延迟"}]},
            {"no": "SO-2611-037", "customer": "Saudi Falcon Trading", "product": "LED 照明设备", "amount": 2480000,
             "order_date": "2026-11-02", "delivery_date": "2026-12-28", "incoterm": "CIF", "payment": "L/C 信用证",
             "status": {"生产": "已完成", "物流": "已完成", "财务结算": "进行中"}, "note": "L/C 单据已提交，等待银行议付",
             "logs": [{"time": "2026-11-02 09:00", "user": "冯永川", "text": "创建订单"},
                      {"time": "2026-12-01 15:30", "user": "冯永川", "text": "物流环节已完成，单据提交银行"}]},
            {"no": "SO-2610-029", "customer": "Comércio Brasil Ltda", "product": "小家电配件", "amount": 760000,
             "order_date": "2026-10-09", "delivery_date": "2026-11-25", "incoterm": "FOB", "payment": "T/T 电汇",
             "status": {"生产": "已完成", "物流": "已完成", "财务结算": "已完成"}, "note": "已收汇，退税办理中",
             "logs": [{"time": "2026-10-09 10:00", "user": "王磊", "text": "创建订单"},
                      {"time": "2026-11-22 11:00", "user": "王磊", "text": "财务结算环节已完成"}]},
            {"no": "SO-2610-021", "customer": "Southern Cross Pty Ltd", "product": "户外储能电源", "amount": 540000,
             "order_date": "2026-10-03", "delivery_date": "2026-12-30", "incoterm": "EXW", "payment": "T/T 电汇",
             "status": {"生产": "已完成", "物流": "异常", "财务结算": "待启动"}, "note": "SAA 认证未下发，清关受阻",
             "logs": [{"time": "2026-10-03 10:00", "user": "周琪", "text": "创建订单"},
                      {"time": "2026-12-05 14:00", "user": "周琪", "text": "物流环节标记为异常：SAA 认证未下发"}]},
        ],
        "exhibitions": [
            {"id": 1, "name": "法兰克福春季消费品展（Ambiente）", "place": "德国·法兰克福", "start": "2027-02-12",
             "end": "2027-02-16", "target": 45, "progress": 70, "owner": "冯永川",
             "meetings": [{"customer": "Nordwind Handels GmbH", "when": "2027-02-12", "owner": "冯永川",
                           "goal": "确认工业传感器订单报价", "note": "准备新版样品册"},
                          {"customer": "Maison Lumière SAS", "when": "2027-02-13", "owner": "周琪",
                           "goal": "介绍智能家居新品线", "note": ""}]},
            {"id": 2, "name": "中东国际电力及新能源展（MEE）", "place": "阿联酋·迪拜", "start": "2027-03-01",
             "end": "2027-03-03", "target": 80, "progress": 50, "owner": "冯永川",
             "meetings": [{"customer": "Saudi Falcon Trading", "when": "2027-03-01", "owner": "冯永川",
                           "goal": "推进 LED 照明设备合同签署", "note": "携带信用证草案"}]},
            {"id": 3, "name": "中国国际医疗器械博览会（CMEC）", "place": "上海", "start": "2027-04-08",
             "end": "2027-04-11", "target": 60, "progress": 35, "owner": "李婷", "meetings": []},
            {"id": 4, "name": "中国进出口商品交易会（秋季）", "place": "广州", "start": "2026-11-04",
             "end": "2026-11-08", "target": 100, "progress": 100, "owner": "王磊",
             "meetings": [{"customer": "Comércio Brasil Ltda", "when": "2026-11-05", "owner": "王磊",
                           "goal": "初次接触，介绍产品线", "note": "已转为客户开发阶段"},
                          {"customer": "Minh Phat Import Export", "when": "2026-11-06", "owner": "王磊",
                           "goal": "交换名片与产品资料", "note": ""}]},
        ],
        "policies": [
            {"id": 1, "date": "2026-12-10", "region": "欧洲", "level": "高", "title": "碳边境调节机制（CBAM）申报要求更新",
             "summary": "出口钢铁、铝制品相关供应链需提供更细的碳排放数据。", "status": "已制定应对",
             "action": "已联系法国客户确认申报模板；组织生产与外贸团队核对数据口径。"},
            {"id": 2, "date": "2026-12-06", "region": "北美", "level": "高", "title": "部分商品加征关税清单调整",
             "summary": "小家电及配件类商品税率上调。", "status": "待评估", "action": ""},
            {"id": 3, "date": "2026-11-28", "region": "东南亚", "level": "中", "title": "RCEP 原产地证书电子化全面推行",
             "summary": "出口东盟可在线申请原产地证，享受关税优惠。", "status": "已落实",
             "action": "对越南、印尼客户报价时同步提供优惠税率说明。"},
            {"id": 4, "date": "2026-11-20", "region": "中东", "level": "低", "title": "沙特进口商品认证清单微调",
             "summary": "照明类产品认证要求有少量更新。", "status": "已落实", "action": "已通知质量部门核对现有认证。"},
        ],
        "monthly_sales": {"2026": [620, 580, 710, 760, 690, 820, 880, 940, 1010, 980, 1120, 1260],
                          "2025": [540, 510, 630, 640, 600, 710, 750, 800, 860, 850, 960, 1020]},
    }


DATA_FILE = Path(__file__).with_name("data.json")


def save_all() -> None:
    DATA_FILE.write_text(json.dumps(DATA, ensure_ascii=False, indent=2), encoding="utf-8")


def load() -> dict:
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        assert all(k in data for k in ("customers", "orders", "exhibitions", "policies", "monthly_sales"))
        return data
    except (OSError, ValueError, AssertionError):
        data = seed()
        return data


DATA = load()


def migrate_owners() -> None:
    """给旧数据补上归属字段，用于按员工隔离数据。"""
    owner_of = {c["company"]: c.get("owner", "") for c in DATA["customers"]}
    for o in DATA["orders"]:
        if not o.get("owner"):
            o["owner"] = owner_of.get(o["customer"], "")
    for e in DATA["exhibitions"]:
        e.setdefault("owner", "")
    save_all()


migrate_owners()


def next_id(items: list[dict]) -> int:
    return max((x["id"] for x in items), default=0) + 1


def now() -> str:
    return date.today().strftime("%Y-%m-%d %H:%M")


def log_order(order: dict, user: str, text: str) -> None:
    order.setdefault("logs", []).append({"time": now(), "user": user, "text": text})


# ---------------------------------------------------------------- 业务计算

def money(v: float) -> str:
    return f"¥{v:,.0f}"


def current_stage(order: dict) -> tuple[str, str]:
    for s in STAGES:
        if order["status"][s] != "已完成":
            return s, order["status"][s]
    return "全部完成", "已完成"


def is_done(order: dict) -> bool:
    return all(order["status"][s] == "已完成" for s in STAGES)


def is_overdue(c: dict) -> bool:
    limit = (date.today() - timedelta(days=FOLLOW_UP_DAYS)).isoformat()
    return c.get("stage") != "已成交" and c.get("last", "") < limit


def expo_status(e: dict) -> str:
    if TODAY < e["start"]:
        return "筹备中"
    return "进行中" if TODAY <= e["end"] else "已结束"


def pending_policies() -> list[dict]:
    if user_role() == "sales":
        return []
    return [p for p in DATA["policies"] if p["status"] == "待评估"]


def customer_row(c: dict) -> dict:
    return {**c, "amount_text": money(c["amount"]), "stage_color": STAGE_COLOR.get(c.get("stage"), "grey-6"),
            "overdue": is_overdue(c)}


def order_row(o: dict) -> dict:
    return {**o, "amount_text": money(o["amount"]), "stage": current_stage(o)[0], "done": is_done(o),
            "sc": {s: STATUS_COLOR[o["status"][s]] for s in STAGES}}


# ---------------------------------------------------------------- 样式

ui.add_head_html("""
<style>
:root {
  --bg: #f3f5f9; --surface: #ffffff; --surface-2: #f8fafc; --border: #e6eaf0;
  --text: #0f172a; --muted: #64748b; --primary: #0369a1; --primary-soft: #e3f0fd;
}
body.body--dark {
  --bg: #0b1220; --surface: #151d2e; --surface-2: #1c2638; --border: #27324a;
  --text: #f1f5f9; --muted: #94a3b8; --primary: #7dd3fc; --primary-soft: #164e63;
}
html, body { background: var(--bg) !important; color: var(--text) !important;
  font-family: "Inter", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif !important; font-size: 14px !important; }
.q-layout { background: var(--bg) !important; }
.app-header { background: var(--surface) !important; color: var(--text) !important;
  border-bottom: 1px solid var(--border); box-shadow: none !important; }
.app-drawer { background: var(--surface) !important; color: var(--text) !important; border-right: 1px solid var(--border); }
.q-drawer--dark, .q-drawer--dark .q-drawer__content { background: var(--surface) !important; }
.page-wrap { width: 100%; max-width: 1240px; margin: 0 auto; padding: 28px 24px 24px; gap: 16px; }
.panel { background: var(--surface) !important; color: var(--text) !important; border: 1px solid var(--border);
  border-radius: 16px; padding: 20px; box-shadow: none !important; }
.page-title { font-size: 22px; font-weight: 700; color: var(--text); line-height: 1.3; }
.panel-title { font-size: 16px; font-weight: 700; color: var(--text); }
.muted { color: var(--muted); font-size: 13px; line-height: 1.5; }
.brand { font-size: 17px; font-weight: 700; color: var(--text); }
.kpi-value { font-size: 26px; font-weight: 700; line-height: 1.25; color: var(--text); }
.kpi-icon { width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center;
  justify-content: center; font-size: 22px; flex-shrink: 0; }
@media (min-width: 1024px) { .header-brand { display: none; } }
.nav-item { border-radius: 10px; font-weight: 500; color: var(--muted) !important; padding: 10px 14px; justify-content: flex-start; }
.nav-active { background: var(--primary-soft) !important; color: var(--primary) !important; font-weight: 600; }
.grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; width: 100%; }
.grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; width: 100%; }
.grid-2-1 { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 1fr); gap: 16px; width: 100%; }
.grid-1-1 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; width: 100%; }
@media (max-width: 1100px) { .grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 860px) { .grid-4, .grid-2, .grid-2-1, .grid-1-1 { grid-template-columns: minmax(0, 1fr); } .page-wrap { padding: 14px; } }
.q-table__container { background: transparent !important; color: var(--text) !important; }
.q-table thead th { color: var(--muted) !important; font-weight: 600 !important; font-size: 13px !important; border-color: var(--border) !important; }
.q-table tbody td { border-color: var(--border) !important; font-size: 14px !important; }
.q-table tbody tr:hover { background: var(--surface-2) !important; }
.q-table th, .q-table .q-badge { white-space: nowrap; }
.q-table tbody td { white-space: nowrap; }
.q-table td:first-child { white-space: normal; min-width: 220px; }
.q-separator { background: var(--border) !important; }
.login-wrap { position: fixed; inset: 0; display: flex; align-items: center; justify-content: center; padding: 24px; }
.login-card { width: 400px; max-width: 95vw; padding: 32px; gap: 10px; }
.login-title { font-size: 24px; font-weight: 700; color: var(--text); }
body.body--dark .text-primary { color: #7dd3fc !important; }
</style>
""", shared=True)

KPI_TONE = {
    "blue": ("#e3f0fd", "#0369a1", "#164e63", "#7dd3fc"),
    "violet": ("#ede9fe", "#6d28d9", "#3b2a63", "#c4b5fd"),
    "green": ("#dcfce7", "#15803d", "#14532d", "#86efac"),
    "amber": ("#fef3c7", "#b45309", "#78350f", "#fcd34d"),
}


def is_dark() -> bool:
    return bool(app.storage.user.get("dark"))


def chart_colors() -> dict:
    return {"text": "#cbd5e1", "line": "#334155"} if is_dark() else {"text": "#475569", "line": "#e2e8f0"}


# ---------------------------------------------------------------- 通用组件

def badge(text: str, color: str) -> None:
    ui.badge(text, color=color).props("outline")


def panel(extra: str = ""):
    return ui.card().props("flat").classes(f"panel {extra}")


def heading(title: str, sub: str = "") -> None:
    ui.label(title).classes("page-title")
    if sub:
        ui.label(sub).classes("muted")


def section_title(text: str, right=None) -> None:
    with ui.row().classes("w-full items-center justify-between no-wrap gap-2"):
        ui.label(text).classes("panel-title")
        if right:
            right()


def grid(cls: str):
    return ui.element("div").classes(cls)


def make_table(columns: list[dict], rows: list[dict], key: str):
    t = ui.table(columns=columns, rows=rows, row_key=key).classes("w-full")
    t.props('flat dense hide-pagination :pagination="{ rowsPerPage: 0 }" no-data-label="暂无数据"')
    return t


def open_form(title: str, fields: list[dict], on_save, width: str = "560px") -> None:
    """通用表单弹窗。fields: {key, label, kind(text|number|select|date|textarea), value, options, required}"""
    with ui.dialog().props("persistent") as dlg, panel().style(f"width:{width}; max-width:95vw"):
        ui.label(title).classes("panel-title").style("font-size:18px")
        inputs = {}
        with ui.column().classes("w-full gap-1 mt-2"):
            for f in fields:
                kind = f.get("kind", "text")
                label = f["label"] + (" *" if f.get("required") else "")
                value = f.get("value")
                if kind == "number":
                    el = ui.number(label, value=value or 0, min=0, format="%.0f")
                elif kind == "select":
                    el = ui.select(f["options"], label=label, value=value)
                elif kind == "date":
                    el = ui.date_input(label, value=value or TODAY)
                elif kind == "textarea":
                    el = ui.textarea(label, value=value or "")
                else:
                    el = ui.input(label, value=value or "")
                if f.get("readonly"):
                    el.props("readonly")
                inputs[f["key"]] = el.classes("w-full")
        ui.label("带 * 的为必填项").classes("muted")

        def save():
            data = {k: e.value for k, e in inputs.items()}
            for f in fields:
                if f.get("required") and not str(data.get(f["key"]) or "").strip():
                    ui.notify(f"请填写「{f['label']}」", type="warning")
                    return
            error = on_save(data)
            if dlg.id not in dlg.client.elements:  # 页面已刷新，弹窗随之销毁
                return
            if error:
                ui.notify(error, type="warning")
                return
            dlg.close()

        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button("取消", on_click=dlg.close).props("flat no-caps")
            ui.button("保存", icon="check", on_click=save).props("unelevated no-caps color=primary")
    dlg.open()


def open_confirm(message: str, on_yes) -> None:
    with ui.dialog().props("persistent") as dlg, panel().style("width:420px; max-width:95vw"):
        ui.label(message).classes("text-base")
        with ui.row().classes("w-full justify-end gap-2 mt-4"):
            ui.button("取消", on_click=dlg.close).props("flat no-caps")

            def yes():
                dlg.close()
                on_yes()

            ui.button("确认", icon="check", on_click=yes).props("unelevated no-caps color=negative")
    dlg.open()


def kpi(label: str, value: str, sub: str, icon: str, tone: str) -> None:
    bg, fg, dark_bg, dark_fg = KPI_TONE[tone]
    if is_dark():
        bg, fg = dark_bg, dark_fg
    with panel():
        with ui.row().classes("w-full items-center no-wrap gap-4"):
            ui.icon(icon).classes("kpi-icon").style(f"background:{bg};color:{fg}")
            with ui.column().classes("gap-0"):
                ui.label(label).classes("muted")
                ui.label(value).classes("kpi-value")
                ui.label(sub).classes("muted")


# ---------------------------------------------------------------- 总览

def page_overview(state, show) -> None:
    customers, orders = visible_customers(), visible_orders()
    this_year, last_year = DATA["monthly_sales"]["2026"], DATA["monthly_sales"]["2025"]
    total_this, total_last = sum(this_year), sum(last_year)
    active = [o for o in orders if not is_done(o)]
    exceptions = sum(1 for o in orders if "异常" in o["status"].values())
    negotiating = [c for c in customers if c["stage"] == "商务谈判"]
    late = [c for c in customers if is_overdue(c)]
    pending = sum(v in ("异常", "待启动") for o in orders for v in o["status"].values()) + len(pending_policies())
    growth = (total_this - total_last) / total_last * 100

    heading("总览", f"今天是 {TODAY}，以下数据全部来自客户、订单、展会和政策记录。")
    with grid("grid-4"):
        kpi("今年出口额", money(total_this * 10000), f"较上年同期 {growth:+.1f}%", "trending_up", "blue")
        kpi("在执行订单", f"{len(active)} 单", f"合同金额 {money(sum(o['amount'] for o in active))}，{exceptions} 单异常", "inventory_2", "violet")
        kpi("客户总数", f"{len(customers)} 家", f"谈判中 {len(negotiating)} 家，{FOLLOW_UP_DAYS} 天未跟进 {len(late)} 家", "group", "green")
        kpi("待处理事项", f"{pending} 项", "订单异常与待启动环节、政策待评估", "task_alt", "amber")

    c = chart_colors()
    region_total: dict[str, float] = {}
    for o in orders:
        cust = next((x for x in customers if x["company"] == o["customer"]), None)
        region_total[cust["region"] if cust else "其他"] = region_total.get(cust["region"] if cust else "其他", 0) + o["amount"]
    region_data = [{"name": k, "value": v} for k, v in sorted(region_total.items(), key=lambda kv: -kv[1])]

    with grid("grid-2-1"):
        with panel():
            section_title("月度出口额趋势", lambda: ui.label("单位：万元").classes("muted"))
            ui.echart({
                "backgroundColor": "transparent", "textStyle": {"color": c["text"]},
                "tooltip": {"trigger": "axis"},
                "legend": {"bottom": 0, "textStyle": {"color": c["text"]}},
                "grid": {"top": 20, "left": 10, "right": 16, "bottom": 44, "containLabel": True},
                "xAxis": {"type": "category", "data": [f"{m}月" for m in range(1, 13)],
                          "axisLabel": {"color": c["text"]}, "axisLine": {"lineStyle": {"color": c["line"]}}},
                "yAxis": {"type": "value", "axisLabel": {"color": c["text"]}, "splitLine": {"lineStyle": {"color": c["line"]}}},
                "series": [
                    {"name": "2026 年", "type": "bar", "data": this_year, "barWidth": 16,
                     "itemStyle": {"color": "#0284c7", "borderRadius": [6, 6, 0, 0]}},
                    {"name": "2025 年", "type": "line", "smooth": True, "data": last_year,
                     "itemStyle": {"color": "#f59e0b"}, "lineStyle": {"width": 2}},
                ],
            }).classes("w-full").style("height:330px")
        with panel():
            section_title("出口区域分布", lambda: ui.label("按在执行及历史订单金额").classes("muted"))
            ui.echart({
                "backgroundColor": "transparent", "textStyle": {"color": c["text"]},
                "tooltip": {"trigger": "item"},
                "legend": {"orient": "vertical", "right": 8, "top": "middle", "itemWidth": 12, "itemHeight": 8,
                           "textStyle": {"color": c["text"], "fontSize": 12}},
                "series": [{"type": "pie", "radius": ["52%", "76%"], "data": region_data, "center": ["36%", "50%"],
                            "label": {"show": False}, "itemStyle": {"borderRadius": 6, "borderWidth": 2}}],
            }).classes("w-full").style("height:330px")

    todo = []
    for o in orders:
        for s in STAGES:
            if o["status"][s] == "异常":
                todo.append(("error", "negative", f"{o['no']} {s}环节异常", o["note"] or "需要协调相关部门处理", "orders"))
            elif o["status"][s] == "待启动" and current_stage(o)[0] == s:
                todo.append(("schedule", "primary", f"{o['no']} 待启动{s}", "上一环节已完成，请协调相关部门排期", "orders"))
    for e in visible_expos():
        if expo_status(e) == "筹备中":
            todo.append(("event", "amber-7", e["name"], f"筹备进度 {e['progress']}%，{e['start']} 开幕", "exhibitions"))
    for p in pending_policies():
        todo.append(("policy", "negative", f"政策待评估：{p['title']}", f"{p['region']} · {p['date']}", "policies"))
    for cu in late[:3]:
        todo.append(("person_off", "orange", f"{cu['company']} 超期未跟进", f"最近跟进 {cu['last']}", "customers"))

    def go_customer(cid: int) -> None:
        state["q"]["customer_id"] = cid
        show("customers")

    with grid("grid-1-1"):
        with panel():
            section_title("待办事项", lambda: ui.label(f"共 {len(todo)} 项").classes("muted"))
            if not todo:
                ui.label("所有事项都已处理").classes("muted")
            for icon, color, title, sub, page in todo[:8]:
                with ui.row().classes("w-full items-center no-wrap gap-3 py-2"):
                    ui.icon(icon, color=color)
                    with ui.column().classes("gap-0 col-grow"):
                        ui.label(title).classes("font-medium")
                        ui.label(sub).classes("muted")
                    ui.button("去处理", on_click=lambda _, p=page: show(p)).props("flat dense no-caps color=primary")
                ui.separator()
        with panel():
            section_title("重点跟进客户", lambda: ui.label("商务谈判与客户开发阶段，按预计金额排序").classes("muted"))
            focus = [x for x in customers if x["stage"] in ("商务谈判", "客户开发")]
            for cu in sorted(focus, key=lambda x: -x["amount"])[:5]:
                with ui.row().classes("w-full items-center no-wrap gap-3 py-2"):
                    ui.avatar(cu["company"][0], color="blue-2", text_color="blue-8")
                    with ui.column().classes("gap-0 col-grow"):
                        ui.label(cu["company"]).classes("font-medium")
                        ui.label(f"{cu['country']} · {cu['owner']} · 最近跟进 {cu['last']}").classes("muted")
                    ui.label(money(cu["amount"])).classes("font-semibold mx-2")
                    badge(cu["stage"], STAGE_COLOR[cu["stage"]])
                    ui.button(icon="open_in_new").props("flat dense round color=primary").on_click(lambda _, cid=cu["id"]: go_customer(cid))
                ui.separator()


# ---------------------------------------------------------------- 客户管理

def page_customers(state, show) -> None:
    customers = visible_customers()
    q = state["q"]
    q.setdefault("customers", "")
    q.setdefault("c_stage", "全部阶段")
    q.setdefault("c_region", "全部区域")
    q.setdefault("c_owner", "全部负责人")
    heading("客户管理", f"共 {len(customers)} 家客户，超过 {FOLLOW_UP_DAYS} 天未跟进 {sum(1 for c in customers if is_overdue(c))} 家。")

    def filtered() -> list[dict]:
        text = q["customers"].lower()
        return [customer_row(c) for c in customers
                if (not text or text in (c["company"] + c["country"] + c["contact"] + c.get("email", "")).lower())
                and (q["c_stage"] == "全部阶段" or c["stage"] == q["c_stage"])
                and (q["c_region"] == "全部区域" or c["region"] == q["c_region"])
                and (q["c_owner"] == "全部负责人" or c["owner"] == q["c_owner"])
                and (not q.get("customer_id") or c["id"] == q["customer_id"])]

    columns = [
        {"name": "company", "label": "客户", "field": "company", "align": "left", "sortable": True},
        {"name": "stage", "label": "阶段", "field": "stage", "align": "left"},
        {"name": "owner", "label": "负责人", "field": "owner", "align": "left"},
        {"name": "amount", "label": "预计金额", "field": "amount", "align": "right", "sortable": True},
        {"name": "last", "label": "最近跟进", "field": "last", "align": "left", "sortable": True},
        {"name": "actions", "label": "操作", "field": "actions"},
    ]
    with ui.row().classes("w-full items-center no-wrap gap-2"):
        kw = ui.input("搜索公司、国家、联系人").props("outlined dense clearable prepend-icon=search").classes("flex-grow")
        stage_sel = ui.select(["全部阶段"] + CUSTOMER_STAGES, value=q["c_stage"], label="阶段").props("outlined dense").classes("w-36")
        region_sel = ui.select(["全部区域"] + REGIONS, value=q["c_region"], label="区域").props("outlined dense").classes("w-36")
        owner_sel = ui.select(["全部负责人"] + USERS, value=q["c_owner"], label="负责人").props("outlined dense").classes("w-36")
        export_btn = ui.button("导出", icon="download").props("outline no-caps dense")
        add_btn = ui.button("新增客户", icon="add").props("unelevated no-caps dense color=primary").on_click(lambda: customer_form())
        add_btn.visible = can_add_records()
    table = make_table(columns, filtered(), "id")

    def refresh(*_):
        q["c_stage"], q["c_region"], q["c_owner"] = stage_sel.value, region_sel.value, owner_sel.value
        table.rows = filtered()
        table.update()

    kw.bind_value(q, "customers").on_value_change(refresh)
    for sel in (stage_sel, region_sel, owner_sel):
        sel.on_value_change(refresh)
    export_btn.on_click(lambda: ui.download("/export/customers.csv"))

    table.add_slot("body-cell-company", """<td class="text-left"><div>
        <div class="font-semibold">{{ props.row.company }}</div>
        <div class="muted">{{ props.row.contact }} · {{ props.row.country }}</div></div></td>
    """)
    table.add_slot("body-cell-stage", '<td class="text-left"><q-badge :label="props.row.stage" :color="props.row.stage_color" /></td>')
    table.add_slot("body-cell-amount", '<td class="text-right"><span class="font-semibold">{{ props.row.amount_text }}</span></td>')
    table.add_slot("body-cell-last", """<td class="text-left"><div class="row items-center no-wrap">
        <span>{{ props.row.last }}</span>
        <q-icon v-if="props.row.overdue" name="warning" color="orange" size="18px" class="q-ml-xs">
          <q-tooltip>超过 """ + str(FOLLOW_UP_DAYS) + """ 天未跟进</q-tooltip></q-icon></div></td>
    """)

    def find_customer(e) -> dict | None:
        return next((c for c in customers if c["id"] == e.args), None)

    def customer_form(c=None):
        if c and not can_manage(c):
            ui.notify("只能修改自己负责的客户", type="warning")
            return
        def on_save(data):
            if c:
                if not is_manager():
                    data["owner"] = c["owner"]
                if can_manage(c):
                    c.update(data)
            else:
                DATA["customers"].append({"id": next_id(DATA["customers"]), **data, "owner": user_name(),
                                          "last": TODAY, "followups": []})
            save_all()
            ui.notify("客户已保存", type="positive")
            show("customers")

        open_form("编辑客户" if c else "新增客户", [
            {"key": "company", "label": "公司名称", "required": True, "value": c and c["company"]},
            {"key": "country", "label": "国家/地区", "required": True, "value": c and c["country"]},
            {"key": "region", "label": "所属区域", "kind": "select", "options": REGIONS,
             "value": (c and c.get("region")) or REGIONS[0]},
            {"key": "contact", "label": "联系人", "value": c and c["contact"]},
            {"key": "email", "label": "邮箱", "value": c and c["email"]},
            {"key": "stage", "label": "阶段", "kind": "select", "options": CUSTOMER_STAGES,
             "value": (c and c.get("stage")) or CUSTOMER_STAGES[0]},
            {"key": "owner", "label": "负责人", "kind": "select" if is_manager() else "text",
             "options": USERS if is_manager() else None, "value": (c and c["owner"]) or user_name(), "readonly": not is_manager()},
            {"key": "amount", "label": "预计金额", "kind": "number", "value": c and c["amount"]},
            {"key": "note", "label": "备注", "kind": "textarea", "value": c and c["note"]},
        ], on_save)

    def follow_form(c):
        if c and not can_manage(c):
            ui.notify("只能为自己负责的客户添加跟进", type="warning")
            return
        def on_save(data):
            if not can_manage(c):
                return
            if not is_manager():
                data["by"] = user_name()
            c["followups"].append({"date": data["date"], "method": data["method"], "by": data["by"], "content": data["content"]})
            if data["date"] > c["last"]:
                c["last"] = data["date"]
            save_all()
            ui.notify("跟进记录已保存", type="positive")
            show("customers")

        open_form("新增跟进记录", [
            {"key": "date", "label": "日期", "kind": "date", "value": TODAY, "required": True},
            {"key": "method", "label": "沟通方式", "kind": "select", "options": FOLLOW_METHODS, "value": "邮件"},
            {"key": "by", "label": "记录人", "kind": "select" if is_manager() else "text",
             "options": USERS if is_manager() else None, "value": user_name(), "readonly": not is_manager()},
            {"key": "content", "label": "沟通内容", "kind": "textarea", "required": True},
        ], on_save)

    def detail(c):
        if not c:
            return
        with ui.dialog().props("persistent") as dlg, panel().style("width:680px; max-width:95vw"):
            ui.label(c["company"]).classes("panel-title").style("font-size:18px")
            with ui.row().classes("w-full items-center no-wrap gap-2 mt-1"):
                badge(c["stage"], STAGE_COLOR[c["stage"]])
                ui.label(f"{c['country']} · {c['region']}").classes("muted")
            ui.label(f"联系人 {c['contact']} · {c['email']}").classes("muted")
            ui.label(f"负责人 {c['owner']} · 预计金额 {money(c['amount'])} · 最近跟进 {c['last']}").classes("muted")
            if c["note"]:
                ui.label(f"备注：{c['note']}").classes("mt-2")
            ui.separator().classes("my-3")
            section_title("跟进记录")
            for f in sorted(c.get("followups", []), key=lambda x: x["date"], reverse=True):
                with ui.row().classes("w-full items-start no-wrap gap-2 py-1"):
                    ui.label(f["date"]).classes("muted").style("min-width:96px")
                    with ui.column().classes("gap-0"):
                        ui.label(f["content"])
                        ui.label(f"{f['method']} · {f['by']}").classes("muted")
            if not c.get("followups"):
                ui.label("暂无跟进记录").classes("muted")
            with ui.row().classes("w-full justify-end gap-2 mt-3"):
                ui.button("新增跟进", icon="add").props("outline no-caps").on_click(lambda: (dlg.close(), follow_form(c)))
                ui.button("关闭", on_click=dlg.close).props("flat no-caps")
        dlg.open()

    def remove(c):
        if not c or not can_manage(c):
            ui.notify("只能删除自己负责的客户", type="warning")
            return
        def do():
            DATA["customers"].remove(c)
            save_all()
            ui.notify("客户已删除", type="positive")
            show("customers")

        open_confirm(f"确定删除客户「{c['company']}」？相关订单会保留。", do)

    table.add_slot("body-cell-actions", """<td class="text-right"><div class="row no-wrap justify-end">
        <q-btn flat dense no-caps color="primary" label="详情" @click="$parent.$emit('detail', props.row.id)" />
        <q-btn flat dense no-caps color="primary" label="编辑" @click="$parent.$emit('edit', props.row.id)" />
        <q-btn flat dense no-caps color="grey-7" icon="delete" @click="$parent.$emit('remove', props.row.id)"><q-tooltip>删除</q-tooltip></q-btn></div></td>
    """)
    table.on("detail", lambda e: detail(find_customer(e)))
    table.on("edit", lambda e: customer_form(find_customer(e)))
    table.on("remove", lambda e: remove(find_customer(e)))

    if q.get("customer_id"):
        target = next((c for c in customers if c["id"] == q["customer_id"]), None)
        if target:
            kw.value = target["company"]
        q["customer_id"] = None


# ---------------------------------------------------------------- 订单协同

def page_orders(state, show) -> None:
    orders = visible_orders()
    q = state["q"]
    q.setdefault("orders", "")
    q.setdefault("o_stage", "全部环节")
    heading("订单协同", "订单贯穿生产、物流、财务结算三个环节，每次推进都会写入协同日志。")

    def filtered() -> list[dict]:
        text = q["orders"].lower()
        return [order_row(o) for o in orders
                if (not text or text in (o["no"] + o["customer"] + o["product"]).lower())
                and (q["o_stage"] == "全部环节" or current_stage(o)[0] == q["o_stage"])]

    columns = [
        {"name": "no", "label": "订单号", "field": "no", "align": "left", "sortable": True},
        {"name": "customer", "label": "客户", "field": "customer", "align": "left"},
        {"name": "product", "label": "产品", "field": "product", "align": "left"},
        {"name": "amount", "label": "金额", "field": "amount", "align": "right", "sortable": True},
        {"name": "delivery_date", "label": "交货日期", "field": "delivery_date", "align": "left", "sortable": True},
        {"name": "status", "label": "生产 / 物流 / 财务", "field": "status", "align": "left"},
        {"name": "actions", "label": "操作", "field": "actions"},
    ]
    with ui.row().classes("w-full items-center no-wrap gap-2"):
        kw = ui.input("搜索订单号、客户、产品").props("outlined dense clearable prepend-icon=search").classes("flex-grow")
        stage_sel = ui.select(["全部环节"] + STAGES + ["全部完成"], value=q["o_stage"], label="当前环节").props("outlined dense").classes("w-40")
        export_btn = ui.button("导出", icon="download").props("outline no-caps dense")
        add_btn = ui.button("新建订单", icon="add").props("unelevated no-caps dense color=primary").on_click(lambda: order_form())
        add_btn.visible = can_add_records()
    table = make_table(columns, filtered(), "no")

    def refresh(*_):
        q["o_stage"] = stage_sel.value
        table.rows = filtered()
        table.update()

    kw.bind_value(q, "orders").on_value_change(refresh)
    stage_sel.on_value_change(refresh)
    export_btn.on_click(lambda: ui.download("/export/orders.csv"))

    table.add_slot("body-cell-amount", '<td class="text-right"><span class="font-semibold">{{ props.row.amount_text }}</span></td>')
    table.add_slot("body-cell-status", """<td class="text-left"><div class="row no-wrap">
        <q-badge v-for="s in ['生产','物流','财务结算']" :key="s" class="q-mr-sm"
                 :label="s + ' · ' + props.row.status[s]" :color="props.row.sc[s]" /></div></td>
    """)
    table.add_slot("body-cell-actions", """<td class="text-right"><div class="row no-wrap justify-end">
        <q-btn flat dense no-caps color="primary" label="推进" @click="$parent.$emit('advance', props.row.no)" />
        <q-btn flat dense no-caps color="primary" label="详情" @click="$parent.$emit('detail', props.row.no)" />
        <q-btn flat dense no-caps color="grey-7" icon="delete" @click="$parent.$emit('remove', props.row.no)"><q-tooltip>删除</q-tooltip></q-btn></div></td>
    """)

    def find(e) -> dict | None:
        return next((o for o in orders if o["no"] == e.args), None)

    def advance(o):
        if not o or not can_manage(o):
            ui.notify("只能推进自己负责的订单", type="warning")
            return
        if is_done(o):
            ui.notify("该订单已全部结算完成", type="info")
            return
        s, st = current_stage(o)
        if not can_advance_stage(s):
            ui.notify(advance_hint(s), type="warning")
            return
        finished = st == "进行中"
        o["status"][s] = "已完成" if finished else "进行中"
        text = f"{s}环节{'已完成' if finished else '已启动'}"
        log_order(o, user_name(), text)
        save_all()
        ui.notify(f"{o['no']}：{text}", type="positive")
        show("orders")

    def note_form(o):
        if not o or not can_manage(o):
            ui.notify("只能为自己负责的订单添加记录", type="warning")
            return
        def on_save(data):
            if not can_manage(o):
                return
            log_order(o, user_name(), data["content"])
            if data.get("note"):
                o["note"] = data["note"]
            save_all()
            ui.notify("协同记录已保存", type="positive")
            show("orders")

        open_form("新增协同记录", [
            {"key": "content", "label": "记录内容", "kind": "textarea", "required": True},
            {"key": "note", "label": "更新订单备注", "kind": "textarea", "value": o["note"]},
        ], on_save)

    def toggle_exception(o):
        if not o or not can_manage(o):
            ui.notify("只能处理自己负责的订单", type="warning")
            return
        s, st = current_stage(o)
        if st == "异常":
            o["status"][s] = "进行中"
            text = f"{s}环节异常已处理，恢复进行中"
        elif st in ("待启动", "进行中"):
            o["status"][s] = "异常"
            text = f"{s}环节标记为异常"
        else:
            return
        log_order(o, user_name(), text)
        save_all()
        ui.notify(f"{o['no']}：{text}", type="positive")
        show("orders")

    def detail(e):
        o = find(e)
        if not o:
            return
        with ui.dialog().props("persistent") as dlg, panel().style("width:680px; max-width:95vw"):
            ui.label(o["no"]).classes("panel-title").style("font-size:18px")
            with ui.row().classes("w-full items-center no-wrap gap-2 mt-1"):
                for s in STAGES:
                    badge(f"{s} · {o['status'][s]}", STATUS_COLOR[o["status"][s]])
            ui.label(f"{o['customer']} · {o['product']} · {money(o['amount'])}").classes("mt-2")
            ui.label(f"下单 {o['order_date']} · 交货 {o['delivery_date']} · {o['incoterm']} · {o['payment']}").classes("muted")
            if o["note"]:
                ui.label(f"备注：{o['note']}")
            ui.separator().classes("my-3")
            section_title("协同日志")
            for l in reversed(o["logs"]):
                with ui.row().classes("w-full items-start no-wrap gap-2 py-1"):
                    ui.label(l["time"]).classes("muted").style("min-width:118px")
                    with ui.column().classes("gap-0"):
                        ui.label(l["text"])
                        ui.label(f"操作人 {l['user']}").classes("muted")
            with ui.row().classes("w-full justify-end gap-2 mt-3"):
                ui.button("新增记录", icon="edit_note").props("outline no-caps").on_click(lambda: (dlg.close(), note_form(o)))
                if not is_done(o):
                    ui.button("推进当前环节", icon="arrow_forward").props("outline no-caps color=primary") \
                        .on_click(lambda o=o: (dlg.close(), advance(o)))
                    label = "恢复正常" if "异常" in o["status"].values() else "标记异常"
                    ui.button(label, icon="report_problem").props("outline no-caps color=orange-8").on_click(lambda: (dlg.close(), toggle_exception(o)))
                ui.button("关闭", on_click=dlg.close).props("flat no-caps")
        dlg.open()

    def order_form():
        if not can_add_records():
            ui.notify("当前角色不能新建订单", type="warning")
            return
        def on_save(data):
            stamp = date.today().strftime("%y%m")
            no = f"SO-{stamp}-{next_id([{'id': int(o['no'].rsplit('-', 1)[1])} for o in DATA['orders'] if stamp in o['no']] or [{'id': 0}]):03d}"
            new_order = {"no": no, **data, "owner": user_name(), "status": {s: "待启动" for s in STAGES}, "logs": []}
            log_order(new_order, user_name(), "创建订单")
            DATA["orders"].append(new_order)
            save_all()
            ui.notify(f"订单 {no} 已创建", type="positive")
            show("orders")

        names = [c["company"] for c in visible_customers()]
        open_form("新建订单", [
            {"key": "customer", "label": "客户", "kind": "select", "options": names, "required": True},
            {"key": "product", "label": "产品", "required": True},
            {"key": "amount", "label": "金额（元）", "kind": "number", "required": True},
            {"key": "order_date", "label": "下单日期", "kind": "date", "value": TODAY, "required": True},
            {"key": "delivery_date", "label": "交货日期", "kind": "date", "required": True},
            {"key": "incoterm", "label": "贸易术语", "kind": "select", "options": INCOTERMS, "value": "FOB"},
            {"key": "payment", "label": "付款方式", "kind": "select", "options": PAYMENTS, "value": "T/T 电汇"},
            {"key": "note", "label": "备注", "kind": "textarea"},
        ], on_save)

    def remove(o):
        if not o or not can_manage(o):
            ui.notify("只能删除自己负责的订单", type="warning")
            return
        def do():
            DATA["orders"].remove(o)
            save_all()
            ui.notify("订单已删除", type="positive")
            show("orders")

        open_confirm(f"确定删除订单 {o['no']}？", do)

    table.on("advance", lambda e: advance(find(e)) if find(e) else None)
    table.on("detail", detail)
    table.on("remove", lambda e: remove(find(e)) if find(e) else None)


# ---------------------------------------------------------------- 国际展会

def page_exhibitions(state, show) -> None:
    expos = visible_expos()
    heading("国际展会", f"共 {len(expos)} 个展会，筹备中 {sum(1 for e in expos if expo_status(e) == '筹备中')} 个。洽谈安排会统计为意向客户。")
    with ui.row().classes("w-full justify-end"):
        expo_add = ui.button("新增展会", icon="add").props("unelevated no-caps color=primary").on_click(lambda: expo_form())
        expo_add.visible = can_add_records()

    def progress_form(e):
        if not can_manage(e):
            ui.notify("只能修改自己负责的展会", type="warning")
            return
        def on_save(data):
            e["progress"] = int(data["progress"])
            save_all()
            ui.notify("筹备进度已更新", type="positive")
            show("exhibitions")

        open_form("更新筹备进度", [
            {"key": "progress", "label": "筹备进度（0-100）", "kind": "number", "value": e["progress"], "required": True},
        ], on_save, width="360px")

    def meeting_form(e):
        if not can_manage(e):
            ui.notify("只能为自己负责的展会安排洽谈", type="warning")
            return
        def on_save(data):
            if not is_manager():
                data["owner"] = user_name()
            e["meetings"].append(data)
            save_all()
            ui.notify("洽谈安排已保存", type="positive")
            show("exhibitions")

        open_form("新增洽谈安排", [
            {"key": "customer", "label": "客户", "kind": "select", "options": [c["company"] for c in visible_customers()], "required": True},
            {"key": "when", "label": "洽谈日期", "kind": "date", "value": e["start"], "required": True},
            {"key": "owner", "label": "负责人", "kind": "select" if is_manager() else "text",
             "options": USERS if is_manager() else None, "value": user_name(), "readonly": not is_manager()},
            {"key": "goal", "label": "洽谈目标", "required": True},
            {"key": "note", "label": "备注", "kind": "textarea"},
        ], on_save)

    def meetings(e):
        with ui.dialog().props("persistent") as dlg, panel().style("width:680px; max-width:95vw"):
            ui.label(f"洽谈安排 · {e['name']}").classes("panel-title").style("font-size:18px")
            ui.label(f"{e['place']} · {e['start']} 至 {e['end']} · 目标客户 {e['target']} 家").classes("muted")
            ui.separator().classes("my-3")

            def drop(m):
                e["meetings"].remove(m)
                save_all()
                dlg.close()
                show("exhibitions")

            for m in sorted(e["meetings"], key=lambda x: x["when"]):
                with ui.row().classes("w-full items-center no-wrap gap-2 py-1"):
                    with ui.column().classes("gap-0 col-grow"):
                        ui.label(m["customer"]).classes("font-medium")
                        ui.label(f"{m['when']} · {m['owner']} · 目标：{m['goal']}" + (f" · {m['note']}" if m.get("note") else "")).classes("muted")
                    ui.button(icon="delete").props("flat dense round color=grey-7").on_click(lambda _, m=m: drop(m))
            if not e["meetings"]:
                ui.label("暂无洽谈安排").classes("muted")
            with ui.row().classes("w-full justify-end gap-2 mt-3"):
                ui.button("新增洽谈安排", icon="add").props("outline no-caps").on_click(lambda: (dlg.close(), meeting_form(e)))
                ui.button("关闭", on_click=dlg.close).props("flat no-caps")
        dlg.open()

    def expo_form(e=None):
        if e and not can_manage(e):
            ui.notify("只能修改自己负责的展会", type="warning")
            return
        if not e and not can_add_records():
            ui.notify("当前角色不能新建展会", type="warning")
            return
        def on_save(data):
            if data["end"] < data["start"]:
                return "结束日期不能早于开始日期"
            if e:
                e.update(data)
            else:
                DATA["exhibitions"].append({"id": next_id(DATA["exhibitions"]), **data, "owner": user_name(),
                                            "progress": 0, "meetings": []})
            save_all()
            ui.notify("展会已保存", type="positive")
            show("exhibitions")

        open_form("编辑展会" if e else "新增展会", [
            {"key": "name", "label": "展会名称", "required": True, "value": e and e["name"]},
            {"key": "place", "label": "地点", "required": True, "value": e and e["place"]},
            {"key": "start", "label": "开始日期", "kind": "date", "required": True, "value": e and e["start"]},
            {"key": "end", "label": "结束日期", "kind": "date", "required": True, "value": e and e["end"]},
            {"key": "target", "label": "目标客户数", "kind": "number", "value": e and e["target"], "required": True},
            {"key": "owner", "label": "负责人", "kind": "select" if is_manager() else "text",
             "options": USERS if is_manager() else None, "value": (e and e["owner"]) or user_name(), "readonly": not is_manager()},
        ], on_save)

    def remove(e):
        if not e or not can_manage(e):
            ui.notify("只能删除自己负责的展会", type="warning")
            return
        def do():
            DATA["exhibitions"].remove(e)
            save_all()
            ui.notify("展会已删除", type="positive")
            show("exhibitions")

        open_confirm(f"确定删除展会「{e['name']}」？", do)

    with grid("grid-2"):
        for e in sorted(expos, key=lambda x: ({"筹备中": 0, "进行中": 1, "已结束": 2}[expo_status(x)], x["start"])):
            status = expo_status(e)
            with panel():
                with ui.row().classes("w-full items-start no-wrap justify-between gap-2"):
                    with ui.column().classes("gap-1"):
                        ui.label(e["name"]).classes("panel-title")
                        ui.label(f"{e['place']} · {e['start']} 至 {e['end']}").classes("muted")
                        ui.label(f"负责人 {e['owner']}").classes("muted")
                    badge(status, EXPO_COLOR[status])
                ui.separator().classes("my-3")
                with ui.row().classes("w-full items-center justify-between no-wrap"):
                    ui.label("筹备进度").classes("muted")
                    ui.label(f"{e['progress']}%").classes("font-semibold")
                ui.linear_progress(e["progress"] / 100, show_value=False, color="primary").props("size=10px").classes("w-full")
                with ui.row().classes("w-full no-wrap justify-between items-center mt-3"):
                    with ui.row().classes("no-wrap gap-6"):
                        with ui.column().classes("gap-0"):
                            ui.label(str(len(e["meetings"]))).classes("kpi-value").style("font-size:20px")
                            ui.label("已安排洽谈").classes("muted")
                        with ui.column().classes("gap-0"):
                            ui.label(str(e["target"])).classes("kpi-value").style("font-size:20px")
                            ui.label("目标客户").classes("muted")
                    with ui.row().classes("no-wrap gap-1"):
                        ui.button("洽谈安排", icon="event").props("outline no-caps dense color=primary").on_click(lambda _, e=e: meetings(e))
                        ui.button(icon="edit").props("flat dense round").on_click(lambda _, e=e: expo_form(e)).tooltip("编辑展会")
                        ui.button(icon="delete").props("flat dense round color=grey-7").on_click(lambda _, e=e: remove(e)).tooltip("删除")
                        ui.button(icon="trending_up").props("flat dense round").on_click(lambda _, e=e: progress_form(e)).tooltip("更新筹备进度")


# ---------------------------------------------------------------- 政策动态

def page_policies(state, show) -> None:
    policies = DATA["policies"]
    customers = DATA["customers"]
    q = state["q"]
    q.setdefault("p_text", "")
    q.setdefault("p_region", "全部地区")
    q.setdefault("p_level", "全部影响")
    q.setdefault("p_status", "全部状态")
    heading("政策动态", f"共 {len(policies)} 条，待评估 {len(pending_policies())} 条。每条政策会列出受影响的客户。")

    def filtered() -> list[dict]:
        text = q["p_text"].lower()
        return [p for p in sorted(policies, key=lambda x: x["date"], reverse=True)
                if (not text or text in (p["title"] + p["summary"]).lower())
                and (q["p_region"] == "全部地区" or p["region"] == q["p_region"])
                and (q["p_level"] == "全部影响" or p["level"] == q["p_level"])
                and (q["p_status"] == "全部状态" or p["status"] == q["p_status"])]

    with ui.row().classes("w-full items-center no-wrap gap-2"):
        kw = ui.input("搜索政策标题或内容").props("outlined dense clearable prepend-icon=search").classes("flex-grow")
        region_sel = ui.select(["全部地区"] + REGIONS + ["全球"], value=q["p_region"], label="地区").props("outlined dense").classes("w-36")
        level_sel = ui.select(["全部影响"] + POLICY_LEVELS, value=q["p_level"], label="影响程度").props("outlined dense").classes("w-36")
        status_sel = ui.select(["全部状态"] + POLICY_STATUS, value=q["p_status"], label="状态").props("outlined dense").classes("w-36")
        ui.button("记录政策", icon="add").props("unelevated no-caps dense color=primary").on_click(lambda: policy_form())
    lst = ui.column().classes("w-full gap-4")

    def render_list():
        lst.clear()
        with lst:
            for p in filtered():
                affected = [c["company"] for c in customers if c["region"] == p["region"] or p["region"] == "全球"]
                with panel():
                    with ui.row().classes("w-full items-center no-wrap gap-2"):
                        ui.label(p["date"]).classes("muted").style("min-width:92px")
                        badge(p["region"], "blue-grey-5")
                        badge(f"影响 {p['level']}", LEVEL_COLOR.get(p.get("level"), "grey-6"))
                        badge(p["status"], POLICY_STATUS_COLOR.get(p.get("status"), "grey-6"))
                        ui.label(p["title"]).classes("font-semibold")
                    ui.label(p["summary"]).classes("mt-2")
                    with ui.row().classes("w-full items-start no-wrap gap-2 mt-1"):
                        ui.icon("lightbulb", color="amber-7").classes("mt-1")
                        ui.label(f"应对：{p['action']}" if p["action"] else "尚未制定应对策略").classes("muted")
                    with ui.row().classes("w-full items-center no-wrap gap-2 mt-2"):
                        ui.label("受影响客户").classes("muted")
                        for name in affected[:4]:
                            ui.chip(name, icon="business").props("outline dense")
                        if not affected:
                            ui.label("暂无").classes("muted")
                    with ui.row().classes("w-full justify-end gap-2 mt-2"):
                        ui.button("制定应对" if p["status"] == "待评估" else "修改应对", icon="edit").props("outline no-caps dense color=primary") \
                            .on_click(lambda _, p=p: policy_form(p))
                        ui.button("删除", icon="delete").props("flat no-caps dense color=grey-7").on_click(lambda _, p=p: remove(p))
            if not filtered():
                ui.label("没有符合条件的政策").classes("muted")

    def refresh(*_):
        q["p_region"], q["p_level"], q["p_status"] = region_sel.value, level_sel.value, status_sel.value
        render_list()

    kw.bind_value(q, "p_text").on_value_change(refresh)
    for sel in (region_sel, level_sel, status_sel):
        sel.on_value_change(refresh)

    def policy_form(p=None):
        def on_save(data):
            if p:
                p.update(data)
            else:
                policies.append({"id": next_id(policies), **data, "status": "待评估", "action": ""})
            save_all()
            ui.notify("政策已保存", type="positive")
            show("policies")

        if p:
            fields = [{"key": "status", "label": "处理状态", "kind": "select", "options": POLICY_STATUS, "value": p["status"]},
                      {"key": "action", "label": "应对策略", "kind": "textarea", "value": p["action"], "required": True}]
        else:
            fields = [
                {"key": "date", "label": "发布日期", "kind": "date", "value": p and p["date"], "required": True},
                {"key": "region", "label": "影响地区", "kind": "select", "options": REGIONS + ["全球"],
                 "value": (p and p.get("region")) or "全球"},
                {"key": "level", "label": "影响程度", "kind": "select", "options": POLICY_LEVELS,
                 "value": (p and p.get("level")) or POLICY_LEVELS[-1]},
                {"key": "title", "label": "政策标题", "required": True, "value": p and p["title"]},
                {"key": "summary", "label": "政策内容", "kind": "textarea", "value": p and p["summary"]},
                {"key": "action", "label": "应对策略", "kind": "textarea", "value": p and p["action"]},
                {"key": "status", "label": "处理状态", "kind": "select", "options": POLICY_STATUS, "value": p and p["status"] or "待评估"},
            ]
        open_form("记录政策" if not p else "应对策略", fields, on_save)

    def remove(p):
        def do():
            policies.remove(p)
            save_all()
            ui.notify("政策已删除", type="positive")
            show("policies")

        open_confirm(f"确定删除政策「{p['title']}」？", do)

    refresh()


# ---------------------------------------------------------------- 导出

@app.get("/export/{filename}")
def export_csv(filename: str):
    buf = io.StringIO()
    w = csv.writer(buf)
    if filename == "customers.csv":
        w.writerow(["公司", "国家/地区", "区域", "联系人", "邮箱", "阶段", "负责人", "预计金额", "最近跟进", "备注"])
        for c in visible_customers():
            w.writerow([c["company"], c["country"], c["region"], c["contact"], c["email"], c["stage"], c["owner"], c["amount"], c["last"], c["note"]])
    elif filename == "orders.csv":
        w.writerow(["订单号", "客户", "产品", "金额", "下单日期", "交货日期", "贸易术语", "付款方式", "生产", "物流", "财务结算"])
        for o in visible_orders():
            w.writerow([o["no"], o["customer"], o["product"], o["amount"], o["order_date"], o["delivery_date"], o["incoterm"], o["payment"],
                        *o["status"].values()])
    else:
        return Response("not found", status_code=404)
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


# ---------------------------------------------------------------- 页面框架

PAGES = [
    ("overview", "dashboard", "总览", page_overview, ("manager", "sales", "finance")),
    ("customers", "group", "客户管理", page_customers, ("manager", "sales")),
    ("orders", "sync_alt", "订单协同", page_orders, ("manager", "sales", "finance")),
    ("exhibitions", "event", "国际展会", page_exhibitions, ("manager", "sales")),
    ("policies", "policy", "政策动态", page_policies, ("manager", "finance")),
]


PUBLIC_PATHS = {"/login", "/favicon.ico"}


@app.add_middleware
class AuthMiddleware(BaseHTTPMiddleware):
    """未登录访问任何页面都跳转到登录页。"""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in PUBLIC_PATHS or path.startswith("/_nicegui") or app.storage.user.get("username"):
            return await call_next(request)
        return RedirectResponse(f"/login?redirect_to={path}", status_code=302)


@ui.page("/login")
def login_page(redirect_to: str = "/"):
    if current_user():
        return RedirectResponse("/")

    def try_login():
        acc = ACCOUNTS.get((username.value or "").strip())
        if not acc or hash_password(password.value or "", acc["salt"]) != acc["password_hash"]:
            ui.notify("用户名或密码错误", type="negative")
            return
        app.storage.user.update(username=acc["username"], name=acc["name"], role=acc["role"])
        target = redirect_to if redirect_to.startswith("/") and not redirect_to.startswith("//") else "/"
        ui.navigate.to(target)

    with ui.column().classes("login-wrap"):
        with panel().classes("login-card"):
            ui.icon("public", color="primary").style("font-size:40px")
            ui.label("外贸运营工作台").classes("login-title")
            ui.label("请使用员工账号登录").classes("muted")
            username = ui.input("用户名").props("outlined autofocus").classes("w-full")
            password = ui.input("密码", password=True, password_toggle_button=True).props("outlined").classes("w-full")
            password.on("keydown.enter", try_login)
            ui.button("登录", icon="login", on_click=try_login).props("unelevated no-caps color=primary w-full")
            ui.label("演示账号：manager / sales / finance（密码见 README）").classes("muted")


@ui.page("/")
def index():
    if not current_user():
        return RedirectResponse("/login")
    state = {"page": "overview", "q": {}}

    def logout():
        app.storage.user.clear()
        ui.navigate.to("/login")

    dm = ui.dark_mode()
    dm.bind_value(app.storage.user, "dark")

    drawer = ui.left_drawer().classes("app-drawer").props("width=236")
    with drawer:
        with ui.row().classes("items-center gap-2 q-pa-sm"):
            ui.icon("public", color="primary").style("font-size:26px")
            with ui.column().classes("gap-0"):
                ui.label("外贸运营工作台").classes("brand header-brand")
                ui.label("客户 · 订单 · 展会 · 政策").classes("muted")
        ui.separator().classes("my-2")
        nav_buttons = {}
        for key, icon, label, _, allowed in PAGES:
            if user_role() not in allowed:
                continue
            nav_buttons[key] = ui.button(icon=icon, text=label).props("flat no-caps align=left").classes("nav-item w-full")

    header = ui.header().classes("app-header")
    with header:
        ui.button(icon="menu", on_click=drawer.toggle).props("flat dense round color=grey-7")
        ui.label("外贸运营工作台").classes("brand header-brand")
        ui.space()
        u = current_user()
        ui.label(f"{u['name']} · {ROLE_LABEL[u['role']]}").classes("muted")
        ui.button("退出", icon="logout").props("flat dense no-caps color=grey-7").on_click(logout)
        ui.label(f"今天 {TODAY}").classes("muted")
        sw = ui.switch("深色模式", value=is_dark()).props("dense")

    with ui.column().classes("page-wrap"):
        content = ui.column().classes("w-full gap-4")

    def show(key: str):
        state["page"] = key
        content.clear()
        for k, b in nav_buttons.items():
            b.classes(add="nav-active" if k == key else "", remove="nav-active" if k != key else "")
        with content:
            dict((k, fn) for k, _, _, fn, _ in PAGES)[key](state, show)

    def toggle_theme(e):
        app.storage.user["dark"] = e.value
        dm.value = e.value
        show(state["page"])

    sw.on_value_change(toggle_theme)
    for key, b in nav_buttons.items():
        b.on_click(lambda _, k=key: show(k))
    show("overview")


ui.run(port=8088, title="外贸运营工作台", reload=False, show=False, storage_secret="foreign-trade-console")
