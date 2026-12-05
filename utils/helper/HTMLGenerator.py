import os
from pathlib import Path
from utils.logging_utils.logger import setup_logging

logger = setup_logging("HTMLGenerator")

SKYBRIDGE_MIME = "text/html+skybridge"

# Resolve paths relative to this file
_UI_DIR = Path(__file__).parent.parent.parent / "src" / "mcp_server" / "ui"
_VIEWS_DIR = _UI_DIR / "views"

_VIEW_LOAD_ORDER = ["products.html", "cart.html", "payment.html", "receipt.html", "modals.html", "fallback.html"]

def _extract_section(content: str, start_marker: str, end_marker: str) -> str:
    start_idx = content.find(start_marker)
    end_idx = content.find(end_marker)
    if start_idx == -1 or end_idx == -1:
        return ""
    return content[start_idx + len(start_marker):end_idx].strip()

def load_shopping_app_html() -> str:
    base_path = _UI_DIR / "base.html"
    if not base_path.exists():
        logger.error(f"[UI] Base template not found: {base_path}")
        return "<html><body><p>UI template not found.</p></body></html>"

    base_html = base_path.read_text(encoding="utf-8")
    logger.debug(f"[UI] Loaded base template ({len(base_html)} chars)")

    all_css = []
    all_html = []
    all_js = []
    loaded_views = []

    for view_file in _VIEW_LOAD_ORDER:
        view_path = _VIEWS_DIR / view_file
        if not view_path.exists():
            logger.warning(f"[UI] View file not found: {view_path}")
            continue

        content = view_path.read_text(encoding="utf-8")
        loaded_views.append(view_file)

        css = _extract_section(content, "<!--VIEW_CSS_START-->", "<!--VIEW_CSS_END-->")
        if css:
            all_css.append(f"  /* ── {view_file} ── */\n{css}")

        js = _extract_section(content, "<!--VIEW_JS_START-->", "<!--VIEW_JS_END-->")
        if js:
            all_js.append(f"  // ── {view_file} ──\n{js}")

        css_end_idx = content.find("<!--VIEW_CSS_END-->")
        js_start_idx = content.find("<!--VIEW_JS_START-->")

        if css_end_idx != -1 and js_start_idx != -1:
            html_block = content[css_end_idx + len("<!--VIEW_CSS_END-->"):js_start_idx].strip()
        elif css_end_idx != -1:
            html_block = content[css_end_idx + len("<!--VIEW_CSS_END-->"):].strip()
        else:
            if js_start_idx != -1:
                html_block = content[:js_start_idx].strip()
            else:
                html_block = content.strip()

        if html_block:
            all_html.append(f"<!-- ── {view_file} ── -->\n{html_block}")

    logger.debug(f"[UI] Loaded {len(loaded_views)} views: {', '.join(loaded_views)}")
    
    azure_hostname = os.getenv("WEBSITE_HOSTNAME")
    if azure_hostname:
        app_url = f"https://{azure_hostname}"
    else:
        app_url = os.getenv("MCP_BASE_URL") or os.getenv("MCP_SERVER_URL", "http://localhost:8000")
        if app_url.endswith("/mcp"):
            app_url = app_url[:-4]
    app_url = app_url.rstrip("/")
        
    assembled = base_html
    assembled = assembled.replace("<!-- INJECT_VIEW_CSS_HERE -->", "\n".join(all_css))
    assembled = assembled.replace("<!-- INJECT_VIEWS_HERE -->", "\n\n".join(all_html))
    assembled = assembled.replace("<!-- INJECT_VIEW_JS_HERE -->", "\n".join(all_js))
    assembled = assembled.replace("<!-- INJECT_BASE_URL_HERE -->", app_url)
    assembled = assembled.replace("<!-- INJECT_IMAGE_VARS_HERE -->", "")

    logger.debug(f"[UI] Template assembled: {len(assembled)} chars total")
    return assembled
