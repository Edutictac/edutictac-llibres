"""An add_header inside a location drops the server ones, the CSP included."""
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).parents[1]


def locations(name):
    text = (ROOT / name).read_text()
    return {path: body for path, body in re.findall(r'location (?:= )?(\S+) \{\n(.*?)\n\s*\}\n', text, re.S)}


@pytest.mark.parametrize('name', ['nginx.production.conf', 'nginx.commons.conf', 'nginx.rebost.conf', 'nginx.publication.conf'])
def test_proxied_content_cannot_run_as_a_page(name):
    expected = {'/api/assets/v1/': 'sandbox', '/api/assets/v1/items': 'sandbox', '/api/llibres/': "script-src 'none'"}
    checked = 0
    for path, body in locations(name).items():
        if path in expected:
            checked += 1
            assert f'add_header Content-Security-Policy "{expected[path]}' in body, path
            assert 'add_header X-Content-Type-Options nosniff always;' in body, path
    assert checked


@pytest.mark.parametrize('name', ['nginx.production.conf', 'nginx.commons.conf', 'nginx.publication.conf'])
def test_publication_proxy_clears_client_identity_headers(name):
    body = locations(name)['/api/llibres/']
    for header in ['Authorization', 'X-Llibres-Publisher', 'X-Llibres-Group']:
        assert f'proxy_set_header {header} "";' in body
