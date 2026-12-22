"""Unit tests for fail-fast circuit breaker when Forebet is blocked by Cloudflare."""
import importlib
import sys
import types

import pytest


def _load_modules():
    """Import forebet_scraper, cloudflare_bypass, and forebet_listing cleanly.

    undetected_chromedriver requires distutils (removed in Python 3.12+; CI uses 3.11).
    When distutils is unavailable locally, substitute a minimal stub for the import.
    """
    added_stub = False
    try:
        fs = importlib.import_module('forebet_scraper')
    except ModuleNotFoundError as exc:
        if exc.name != 'distutils':
            raise
        stub = types.ModuleType('undetected_chromedriver')
        stub.Chrome = type('Chrome', (), {'quit': lambda self: None})
        stub.ChromeOptions = type('ChromeOptions', (), {'add_argument': lambda self, a: None})
        sys.modules['undetected_chromedriver'] = stub
        added_stub = True
        fs = importlib.import_module('forebet_scraper')

    cb = importlib.import_module('cloudflare_bypass')
    fbl = importlib.import_module('forebet_listing')
    return fs, cb, fbl, added_stub


@pytest.fixture()
def forebet_mods():
    fs, cb, fbl, added_stub = _load_modules()
    fs.reset_forebet_circuit_breaker()
    fs._forebet_html_cache.clear()
    fs._forebet_cache.clear()
    try:
        yield fs, cb, fbl
    finally:
        fs.reset_forebet_circuit_breaker()
        fs._forebet_html_cache.clear()
        fs._forebet_cache.clear()
        if added_stub:
            for mod_name in ('undetected_chromedriver', 'cloudflare_bypass',
                             'forebet_scraper', 'forebet_listing'):
                sys.modules.pop(mod_name, None)


class _FakeResponse:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text


def _install_fake_curl_cffi(monkeypatch, handler):
    fake_requests = types.ModuleType('curl_cffi.requests')
    fake_requests.get = handler
    fake_pkg = types.ModuleType('curl_cffi')
    fake_pkg.requests = fake_requests
    monkeypatch.setitem(sys.modules, 'curl_cffi', fake_pkg)
    monkeypatch.setitem(sys.modules, 'curl_cffi.requests', fake_requests)


def test_prefetch_cf_challenge_trips_circuit_breaker(forebet_mods, monkeypatch):
    fs, _, _ = forebet_mods
    calls = []

    def fake_get(url, impersonate=None, timeout=None):
        calls.append((url, timeout))
        return _FakeResponse(403, '<html><title>Just a moment...</title></html>')

    _install_fake_curl_cffi(monkeypatch, fake_get)
    monkeypatch.setattr(
        fs,
        'fetch_forebet_with_bypass',
        lambda *a, **k: pytest.fail('fetch_forebet_with_bypass must not be called on CF block'),
    )

    assert fs.prefetch_forebet_html('football', '2026-12-22') is False
    assert fs.is_forebet_blocked() is True
    assert len(calls) == 1

    # Subsequent sport must short-circuit with zero additional HTTP calls.
    assert fs.prefetch_forebet_html('basketball', '2026-12-22') is False
    assert len(calls) == 1


def test_search_short_circuits_when_blocked(forebet_mods, monkeypatch):
    fs, _, _ = forebet_mods
    fs._mark_forebet_blocked('HTTP 403 / Cloudflare anti-bot challenge')

    _install_fake_curl_cffi(
        monkeypatch,
        lambda *a, **k: pytest.fail('curl_cffi must not be called when circuit breaker is open'),
    )
    monkeypatch.setattr(
        fs,
        'fetch_forebet_with_bypass',
        lambda *a, **k: pytest.fail('fetch_forebet_with_bypass must not be called when open'),
    )
    monkeypatch.setattr(
        fs.uc,
        'Chrome',
        lambda *a, **k: pytest.fail('uc.Chrome must not be launched when circuit breaker is open'),
    )

    res = fs.search_forebet_prediction(
        'Team A', 'Team B', '2026-12-22', sport='football', use_xvfb=True
    )
    assert res['success'] is False
    assert res['error']
    assert 'Forebet unavailable' in res['error']


def test_search_cf_challenge_trips_breaker_without_selenium(forebet_mods, monkeypatch):
    fs, _, _ = forebet_mods
    calls = []

    def fake_get(url, impersonate=None, timeout=None):
        calls.append(url)
        return _FakeResponse(403, '<html><title>Just a moment...</title></html>')

    _install_fake_curl_cffi(monkeypatch, fake_get)
    monkeypatch.setattr(
        fs,
        'fetch_forebet_with_bypass',
        lambda *a, **k: pytest.fail('fetch_forebet_with_bypass must not be called on CF block'),
    )
    monkeypatch.setattr(
        fs.uc,
        'Chrome',
        lambda *a, **k: pytest.fail('uc.Chrome must not be launched after CF block'),
    )

    first = fs.search_forebet_prediction(
        'Team A', 'Team B', '2026-12-22', sport='football', use_xvfb=False
    )
    assert first['success'] is False
    assert fs.is_forebet_blocked() is True
    assert len(calls) == 1

    second = fs.search_forebet_prediction(
        'Team C', 'Team D', '2026-12-22', sport='basketball', use_xvfb=False
    )
    assert second['success'] is False
    assert len(calls) == 1


def test_cloudflare_bypass_breaks_on_challenge_in_ci(forebet_mods, monkeypatch):
    _, cb, _ = forebet_mods
    monkeypatch.setattr(cb, 'IS_CI', True)
    monkeypatch.setattr(cb, 'start_xvfb', lambda: None)
    monkeypatch.setattr(cb, 'stop_xvfb', lambda: None)
    monkeypatch.setattr(
        cb,
        'METHODS_AVAILABLE',
        {
            'flaresolverr': True,
            'zenrows': True,
            'scraperapi': False,
            'scrapingbee': False,
            'curl_cffi': True,
            'cloudscraper': False,
        },
    )

    called = []
    challenge_html = '<html><head><title>Just a moment...</title></head><body>' + ('x' * 1200) + '</body></html>'

    bypass = cb.CloudflareBypass(debug=True)
    monkeypatch.setattr(bypass, '_try_flaresolverr', lambda url, timeout: called.append('flaresolverr') or challenge_html)
    monkeypatch.setattr(bypass, '_try_zenrows', lambda url, timeout: called.append('zenrows') or '<html>ok</html>')
    monkeypatch.setattr(bypass, '_try_curl_cffi', lambda url, timeout: called.append('curl_cffi') or '<html>ok</html>')

    html = bypass.get_page('https://www.forebet.com/en/football-tips-and-predictions-for-today', timeout=15)
    assert html is None
    assert called == ['flaresolverr']


def test_forebet_listing_skips_when_blocked(forebet_mods, monkeypatch):
    fs, _, fbl = forebet_mods
    fs._mark_forebet_blocked('HTTP 403 / Cloudflare anti-bot challenge')
    monkeypatch.setattr(
        fbl,
        '_html_from_puppeteer',
        lambda *a, **k: pytest.fail('_html_from_puppeteer must not run when Forebet is blocked'),
    )
    monkeypatch.setattr(
        fbl,
        '_html_from_cache_methods',
        lambda *a, **k: pytest.fail('_html_from_cache_methods must not run when Forebet is blocked'),
    )

    assert fbl.fetch_forebet_day_html('football', '2026-12-22') is None
