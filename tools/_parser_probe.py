import pathlib
import sys

from lxml import etree, html

print("lxml", etree.LXML_VERSION, "libxml2 runtime", etree.LIBXML_VERSION, "compiled", etree.LIBXML_COMPILED_VERSION)
for name in sys.argv[1:]:
    parser = html.HTMLParser(encoding="utf-8", no_network=True, recover=True)
    text = pathlib.Path(name).read_text(encoding="utf-8")
    html.document_fromstring(text.encode("utf-8"), ensure_head_body=True, parser=parser)
    print(name, len(parser.error_log))
    for e in parser.error_log:
        print("  ", e.type_name, e.domain_name, e.level_name, e.line, e.column, repr(e.message))
