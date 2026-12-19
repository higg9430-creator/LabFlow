"""从 FastAPI 应用对象自动导出 OpenAPI JSON 与静态阅读版 HTML。

用法：python -m scripts.export_api_doc
文档内容完全来自 app.openapi()，不手工编写接口定义。
"""
from __future__ import annotations

import html
import json
from pathlib import Path

from app.core.config import APP_TITLE
from app.main import app

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
METHODS = ("get", "post", "put", "patch", "delete")
METHOD_LABELS = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}
TAG_INTRO = {
    "账号认证": "注册、登录、退出与当前用户信息。",
    "统计看板": "管理员查看全局统计，学生仅查看本人相关统计。",
    "设备台账": "设备查询、新增、编辑、停用/启用；停用为软删除。",
    "借用流转": "申请、取消、审批、驳回、办理借出和归还完整流程。",
    "耗材库存": "耗材资料与库存管理、入库出库和流水查询。",
    "审计日志": "管理员查询关键操作日志。",
    "系统": "服务健康检查。",
}


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def schema_text(schema) -> str:
    if not schema:
        return "—"
    if isinstance(schema, dict):
        if "$ref" in schema:
            return schema["$ref"].rsplit("/", 1)[-1]
        if "anyOf" in schema:
            return " 或 ".join(schema_text(item) for item in schema["anyOf"])
        return schema.get("type", "任意") + (
            "（" + ", ".join(map(str, schema.get("enum", []))) + "）" if schema.get("enum") else ""
        )
    return str(schema)


def response_rows(operation: dict) -> str:
    rows = []
    for status, response in sorted(operation.get("responses", {}).items()):
        schema = response.get("content", {}).get("application/json", {}).get("schema")
        rows.append(
            f"<tr><td><span class='status-code'>{esc(status)}</span></td>"
            f"<td>{esc(response.get('description', ''))}</td><td><code>{esc(schema_text(schema))}</code></td></tr>"
        )
    return "".join(rows)


def parameter_rows(operation: dict, schema: dict) -> str:
    rows = []
    for parameter in operation.get("parameters", []):
        details = parameter.get("schema", {})
        name = parameter.get("name", "")
        # Path 参数已经显示在接口路径中，同时列出以说明类型和约束。
        default = details.get("default", "—")
        constraints = []
        for key, label in (("minimum", "≥"), ("maximum", "≤"), ("minLength", "最短"), ("maxLength", "最长")):
            if key in details:
                constraints.append(f"{label} {details[key]}")
        if details.get("enum"):
            constraints.append("可选值：" + "/".join(map(str, details["enum"])))
        if "anyOf" in details:
            constraints.append(schema_text(details))
        rows.append(
            f"<tr><td><code>{esc(name)}</code></td><td>{esc(parameter.get('in', ''))}</td>"
            f"<td>{'是' if parameter.get('required') else '否'}</td>"
            f"<td><code>{esc(schema_text(details))}</code></td><td>{esc(default)}</td>"
            f"<td>{esc('；'.join(constraints) or parameter.get('description', '—'))}</td></tr>"
        )
    if not rows:
        return "<p class='muted'>无查询或路径参数。</p>"
    return "<table><thead><tr><th>参数</th><th>位置</th><th>必填</th><th>类型</th><th>默认值</th><th>约束 / 说明</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def request_section(operation: dict, schema: dict) -> str:
    body = operation.get("requestBody")
    if not body:
        return "<p class='muted'>无请求体。</p>"
    content = body.get("content", {})
    parts = [f"<p><b>是否必填：</b>{'是' if body.get('required') else '否'}</p>"]
    for mime, media in content.items():
        body_schema = media.get("schema", {})
        model_name = schema_text(body_schema)
        parts.append(f"<p><b>媒体类型：</b><code>{esc(mime)}</code>　<b>模型：</b><code>{esc(model_name)}</code></p>")
        ref_name = body_schema.get("$ref", "").rsplit("/", 1)[-1] if isinstance(body_schema, dict) else ""
        definition = schema.get("components", {}).get("schemas", {}).get(ref_name)
        if definition:
            required_fields = set(definition.get("required", []))
            rows = []
            for field, details in definition.get("properties", {}).items():
                constraints = []
                if details.get("type") == "integer":
                    for key, mark in (("minimum", "≥"), ("maximum", "≤")):
                        if key in details:
                            constraints.append(f"{mark} {details[key]}")
                for key, label in (("minLength", "最短"), ("maxLength", "最长")):
                    if key in details:
                        constraints.append(f"{label} {details[key]}")
                if "default" in details:
                    constraints.append(f"默认 {details['default']!r}")
                rows.append(
                    f"<tr><td><code>{esc(field)}</code>{' <span class=required>*</span>' if field in required_fields else ''}</td>"
                    f"<td><code>{esc(schema_text(details))}</code></td><td>{esc('；'.join(constraints) or '—')}</td></tr>"
                )
            parts.append("<table><thead><tr><th>字段</th><th>类型</th><th>约束 / 默认值</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>")
        else:
            parts.append("<pre>" + esc(json.dumps(body_schema, ensure_ascii=False, indent=2)) + "</pre>")
    return "".join(parts)


def build_html(schema: dict) -> str:
    groups: dict[str, list[tuple[str, str, dict]]] = {}
    for path, operations in schema.get("paths", {}).items():
        for method in METHODS:
            if method in operations:
                operation = operations[method]
                tag = (operation.get("tags") or ["其他"])[0]
                groups.setdefault(tag, []).append((method, path, operation))
    total = sum(len(items) for items in groups.values())
    nav = "".join(f'<a href="#tag-{i}">{esc(tag)} <small>{len(items)}</small></a>' for i, (tag, items) in enumerate(groups.items(), 1))
    sections = []
    for i, (tag, items) in enumerate(groups.items(), 1):
        cards = []
        for method, path, operation in items:
            label = METHOD_LABELS[method]
            desc = operation.get("description") or operation.get("summary") or ""
            cards.append(
                f"<article class='endpoint' id='{esc(operation.get('operationId', label + path))}'>"
                f"<div class='endpoint-head'><span class='method method-{method}'>{label}</span><code class='path'>{esc(path)}</code></div>"
                f"<h4>{esc(operation.get('summary', ''))}</h4>"
                + (f"<p class='desc'>{esc(desc)}</p>" if desc and desc != operation.get("summary") else "")
                + "<h5>参数</h5>" + parameter_rows(operation, schema)
                + "<h5>请求体</h5>" + request_section(operation, schema)
                + "<h5>响应</h5><table><thead><tr><th>状态码</th><th>说明</th><th>JSON 模型</th></tr></thead><tbody>" + response_rows(operation) + "</tbody></table>"
                + "</article>"
            )
        sections.append(
            f"<section class='tag-section' id='tag-{i}'><div class='tag-head'><span class='tag-no'>{i:02d}</span><div><h3>{esc(tag)}</h3><p>{esc(TAG_INTRO.get(tag, ''))}</p></div></div>{''.join(cards)}</section>"
        )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(schema.get('info', {}).get('title', APP_TITLE))} · 接口文档 V{esc(schema.get('info', {}).get('version', '1.0.0'))}</title>
<style>
:root{{--ink:#14213d;--muted:#687992;--blue:#2563eb;--line:#e2e9f3;--bg:#f3f6fb;}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.7 "Microsoft YaHei UI","Segoe UI",Arial,sans-serif}}header{{padding:54px clamp(22px,5vw,76px);color:white;background:radial-gradient(circle at 85% 0,#3e80e8 0,transparent 36%),linear-gradient(130deg,#0d203e,#174579)}}header .eyebrow{{font-size:12px;letter-spacing:.16em;color:#a8c8ff;font-weight:700}}h1{{font-size:clamp(28px,4vw,46px);margin:7px 0 12px;letter-spacing:-.03em}}header p{{max-width:760px;color:#cfdff4;margin:0}}.meta{{display:flex;gap:12px;flex-wrap:wrap;margin-top:23px}}.meta span{{padding:5px 12px;border:1px solid #ffffff2e;background:#ffffff12;border-radius:100px;font-size:12px}}.callout{{max-width:1260px;margin:24px auto 0;padding:15px 19px;border-radius:13px;background:#fff7e7;border:1px solid #f4dfb0;color:#704b0a;font-size:13px}}.layout{{display:grid;grid-template-columns:230px minmax(0,1fr);gap:26px;max-width:1260px;margin:24px auto 70px;padding:0 22px}}nav{{position:sticky;top:20px;align-self:start;background:white;border:1px solid var(--line);border-radius:16px;padding:15px;display:grid;gap:3px;box-shadow:0 5px 22px #17315f08}}nav strong{{font-size:11px;color:var(--muted);padding:5px 9px;letter-spacing:.1em}}nav a{{display:flex;justify-content:space-between;align-items:center;padding:9px 10px;text-decoration:none;color:#3d4e68;border-radius:9px;font-size:13px}}nav a:hover{{background:#eef4ff;color:var(--blue)}}nav small{{background:#eef2f8;color:#73829a;border-radius:7px;padding:1px 7px;font-size:10px}}.tag-section{{margin-bottom:35px;scroll-margin-top:20px}}.tag-head{{display:flex;align-items:center;gap:13px;margin-bottom:14px}}.tag-no{{width:42px;height:42px;display:grid;place-items:center;border-radius:13px;background:#174274;color:white;font-weight:750;font-size:13px}}.tag-head h3{{margin:0;font-size:21px}}.tag-head p{{margin:1px 0 0;color:var(--muted);font-size:12px}}.endpoint{{background:white;border:1px solid var(--line);border-radius:16px;padding:22px 23px;margin-top:13px;box-shadow:0 6px 24px #17315f07;scroll-margin-top:20px}}.endpoint-head{{display:flex;align-items:center;gap:10px;flex-wrap:wrap}}.method{{font-weight:800;font-size:11px;letter-spacing:.06em;border-radius:7px;padding:4px 9px;color:white}}.method-get{{background:#168369}}.method-post{{background:#2563eb}}.method-patch{{background:#b06a08}}.method-delete{{background:#d33d4b}}.path{{font-size:14px;color:#1f3352;font-weight:600;overflow-wrap:anywhere}}h4{{font-size:16px;margin:12px 0 2px}}.desc,.muted{{color:var(--muted);font-size:12px;margin:0 0 8px}}h5{{font-size:12px;color:#4c607c;margin:18px 0 7px;border-left:3px solid #7aa8f8;padding-left:8px}}table{{border-collapse:collapse;width:100%;font-size:12px;margin:6px 0}}th{{text-align:left;background:#f7f9fd;color:#708097;font-size:11px;padding:8px 10px;border-bottom:1px solid var(--line)}}td{{padding:8px 10px;border-bottom:1px solid #edf1f6;vertical-align:top}}tr:last-child td{{border-bottom:0}}code{{font-family:Consolas,"Courier New",monospace;font-size:11.5px;background:#f1f5fb;border-radius:5px;padding:2px 5px;color:#29486e;overflow-wrap:anywhere}}pre{{background:#12243f;color:#d6e3f5;padding:14px;border-radius:10px;overflow:auto;font-size:11px}}p{{margin:6px 0}}.status-code{{font-weight:750;color:#1a7c61}}.required{{color:#d33d4b}}footer{{text-align:center;color:#8493a9;font-size:11px;padding:10px}}@media(max-width:820px){{.layout{{grid-template-columns:1fr;padding:0 13px}}nav{{position:static;display:flex;flex-wrap:wrap}}nav strong{{width:100%}}nav a{{flex:1 1 auto}}header{{padding:34px 24px}}}}
</style></head><body>
<header><div class="eyebrow">LABFLOW · API REFERENCE</div><h1>{esc(schema.get('info', {}).get('title', ''))}</h1>
<p>{esc(schema.get('info', {}).get('description', ''))}</p><div class="meta"><span>版本 V{esc(schema.get('info', {}).get('version', ''))}</span><span>OpenAPI {esc(schema.get('openapi', ''))}</span><span>{total} 个接口</span><span>共 {len(groups)} 个模块</span><span>从 FastAPI 自动导出</span></div></header>
<div class="callout"><b>自动导出说明：</b>本文件由 <code>python -m scripts.export_api_doc</code> 调用 <code>app.openapi()</code> 自动生成，不是手写接口文档。权威机器可读版本为同目录的 <code>LabFlow_OpenAPI.json</code>；在线交互版启动后访问 <code>/docs</code>。除注册、登录、健康检查外均需先登录；标注“管理员”的接口由后端角色依赖保护。</div>
<div class="layout"><nav><strong>接口模块</strong>{nav}</nav><main>{''.join(sections)}</main></div>
<footer>LabFlow V1.0 · FastAPI 自动生成接口文档 · 生成时间以文件导出时运行结果为准</footer></body></html>"""


def export(output_dir: Path = DOCS) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    json_path = output_dir / "LabFlow_OpenAPI.json"
    html_path = output_dir / "LabFlow_接口文档.html"
    json_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    html_path.write_text(build_html(schema), encoding="utf-8")
    return json_path, html_path


def main() -> None:
    json_path, html_path = export()
    print("已从 FastAPI app.openapi() 导出：")
    print(" -", json_path.relative_to(ROOT))
    print(" -", html_path.relative_to(ROOT))
    print("接口路径数：", len(app.openapi()["paths"]))


if __name__ == "__main__":
    main()
