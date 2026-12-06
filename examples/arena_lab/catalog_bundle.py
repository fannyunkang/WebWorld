"""Package the frozen catalog's static CSS and widget scripts without changing book data."""
from functools import lru_cache
from pathlib import Path
import re
from urllib.parse import urljoin

BUNDLE = "/book-snapshot/vendor/catalog-widgets.js"
STYLESHEET = "/book-snapshot/vendor/catalog.css"
WIDGETS = ("static/oscar/js/bootstrap3/bootstrap.min.js", "static/oscar/js/oscar/ui.js",
           "static/oscar/js/bootstrap-datetimepicker/bootstrap-datetimepicker.js",
           "static/oscar/js/bootstrap-datetimepicker/locales/bootstrap-datetimepicker.all.js")
STYLES = ("static/oscar/css/styles.css", "static/oscar/js/bootstrap-datetimepicker/bootstrap-datetimepicker.css",
          "static/oscar/css/datetimepicker.css")


@lru_cache(maxsize=1)
def widgets(root):
    return b"\n;\n".join((root/path).read_bytes() for path in WIDGETS)


@lru_cache(maxsize=1)
def styles(root):
    blocks = []
    for path in STYLES:
        css = (root/path).read_text(encoding="utf8")
        def absolute_url(match):
            resource = match[1].strip("\"'")
            return "url('" + urljoin("/book-snapshot/"+path, resource) + "')"
        blocks.append(re.sub(r"url\(([^)]+)\)", absolute_url, css))
    return "\n".join(blocks).encode("utf8")


def package(root: Path, body: bytes, *, shared_css=False):
    # Restrict rewriting to the known, complete asset lists. Unknown templates
    # keep the original delivery order. Preparation runs inside the HTTP request.
    links = re.findall(rb'<link\b[^>]*rel="stylesheet"[^>]*>', body)
    scripts = re.findall(rb'<script\b[^>]*src="[^"]*"[^>]*></script>', body)
    scripts = [tag for tag in scripts if any(path.encode() in tag for path in WIDGETS)]
    if (len(links) != len(STYLES) or len(scripts) != len(WIDGETS)
            or not all(path.encode() in tag for path,tag in zip(STYLES,links))
            or not all(path.encode() in tag for path,tag in zip(WIDGETS,scripts))):
        return body
    sheet = (f'<link rel="stylesheet" href="{STYLESHEET}">'.encode() if shared_css
             else b"<style>" + styles(root) + b"</style>")
    for index, tag in enumerate(links):
        body = body.replace(tag, sheet if index==0 else b"", 1)
    for index, tag in enumerate(scripts):
        body = body.replace(tag, f'<script src="{BUNDLE}"></script>'.encode() if index==0 else b"", 1)
    return body

def defer_offscreen_covers(body):
    """Keep the first two desktop rows eager; load remaining covers on approach."""
    tags = list(re.finditer(rb'<img\b[^>]+class="thumbnail"[^>]*>', body))
    if len(tags) <= 8:
        return body
    offset = tags[8].start()
    tail = re.sub(rb'(<img\s+)src=("[^"]*")([^>]*class="thumbnail"[^>]*>)',
                  rb'\1data-cover-src=\2\3', body[offset:])
    observer = b"""<script>
    (() => {
      const observer = new IntersectionObserver(records => {
        for (const {target, isIntersecting} of records) {
          if (isIntersecting) { target.src = target.dataset.coverSrc; observer.unobserve(target); }
        }
      }, {rootMargin: '180px'});
      for (const cover of document.querySelectorAll('[data-cover-src]')) observer.observe(cover);
    })();
    </script>"""
    return body[:offset] + tail.replace(b"</body>", observer + b"</body>", 1)
