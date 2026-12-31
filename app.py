"""
AASHTO LRFD Reinforced Concrete Section Design - Standalone Application
Wraps the HTML/JS UI in a native desktop window.
Calculations run in Python via the pywebview JS↔Python bridge.
"""
import webview
import os
import sys
from api import Api


def get_html():
    """Load HTML from file next to the exe/script, or from embedded fallback."""
    if getattr(sys, 'frozen', False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))

    html_path = os.path.join(base, 'index.html')
    # The window gets the HTML as a string (no base URL), so a relative
    # <script src> cannot load: inline colshaft.js (Column on Shaft tab).
    # Without colshaft.js the tag is left unchanged.
    js_path = os.path.join(base, 'colshaft.js')
    if os.path.exists(html_path) and os.path.exists(js_path):
        with open(html_path, 'r', encoding='utf-8') as f:
            html = f.read()
        with open(js_path, 'r', encoding='utf-8') as f:
            js = f.read()
        return html.replace('<script src="colshaft.js"></script>',
                            '<script>\n' + js + '\n</script>', 1)
    if os.path.exists(html_path):
        with open(html_path, 'r', encoding='utf-8') as f:
            return f.read()
    raise FileNotFoundError(f"index.html not found at {html_path}")


if __name__ == '__main__':
    html_content = get_html()
    api = Api()
    window = webview.create_window(
        'Concrete App - Biaxial Preview | RC and bonded prestress',
        html=html_content,
        width=1400,
        height=900,
        min_size=(900, 600),
        resizable=True,
        text_select=True,
        js_api=api,
    )
    api.window = window

    def on_started():
        window.maximize()

    webview.start(on_started, debug=False)
