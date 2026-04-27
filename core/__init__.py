"""Core package init — applies macOS SSL fix before any HTTP call."""

import os
import ssl

try:
    import certifi
    cafile = certifi.where()
    os.environ.setdefault("SSL_CERT_FILE", cafile)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", cafile)
    # urllib (used by FinanceDataReader) sometimes uses default context
    ssl._create_default_https_context = lambda: ssl.create_default_context(cafile=cafile)
except Exception:
    pass
