"""Unit tests for Gemini Decision 1 Manager, Editorial Agent, Zero-Em-Dash Guard,
Articles API, and Multi-Plan Stripe Checkout."""
from __future__ import annotations

import base64
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import gemini_manager as gm  # noqa: E402
from tools import editorial_agent as ea  # noqa: E402
import articles_feed as af  # noqa: E402


class TestZeroEmDashSanitizer:
    def test_strips_all_em_and_en_dashes(self):
        raw = "Arsenal — unbeaten in five — beat Chelsea 2–1 in 2025–26 -- huge result!"
        cleaned = ea.sanitize_editorial_text(raw)
        assert '\u2014' not in cleaned
        assert '\u2013' not in cleaned
        assert '--' not in cleaned
        assert '2-1' in cleaned
        assert '2025-26' in cleaned

    def test_strips_ai_cliches_and_sanitizes_nested_article(self):
        art = {
            'slug': '2026-12-04-arsenal-vs-chelsea',
            'headline': "Arsenal — Chelsea Preview: 2–1 Trend",
            'deck': "In today's exciting clash, it is worth noting that goals flow — fast.",
            'sections': [
                {'heading': 'Form — Last 5', 'paragraphs': ['In conclusion, Arsenal won 3–1.']},
            ],
        }
        clean = ea.sanitize_article_obj(art)
        blob = json.dumps(clean, ensure_ascii=False)
        assert '\u2014' not in blob
        assert '\u2013' not in blob
        assert 'worth noting' not in clean['deck'].lower()
        assert 'in conclusion' not in clean['sections'][0]['paragraphs'][0].lower()


class TestGeminiDecisionManager:
    def test_decide_rotates_on_403_and_returns_calibrated_answers(self, monkeypatch):
        gm._cooldowns.clear()
        monkeypatch.setenv('GEMINI_API_KEYS', 'free_key,pro_key')
        monkeypatch.delenv('GEMINI_API_KEY', raising=False)
        monkeypatch.delenv('GEMINI_API_KEY_2', raising=False)
        monkeypatch.delenv('GEMINI_PRO_API_KEY', raising=False)

        calls = []

        class FakeResp:
            def __init__(self, code, body):
                self.status_code = code
                self._body = body

            def json(self):
                return self._body

        def fake_post(url, headers=None, json=None, timeout=30):
            key = headers['x-goog-api-key']
            calls.append((url, key))
            if key == 'free_key':
                return FakeResp(403, {'error': 'not enabled'})
            return FakeResp(200, {
                'answers': {
                    'approve_pick': {'type': 'noul', 'noul': 0.84, 'confidence': 0.91},
                    'action': {'type': 'choice', 'choice': 'PUBLISH_STRONG', 'confidence': 0.88},
                    'trap_risk': {'type': 'score', 'score': 0, 'confidence': 0.85},
                    'editorial_worthy': {'type': 'noul', 'noul': 0.92, 'confidence': 0.9},
                }
            })

        monkeypatch.setattr(gm.requests, 'post', fake_post)
        res = gm.evaluate_pick({'home': 'Arsenal', 'away': 'Chelsea', 'grade': 'A', 'edgePct': 9.2})
        assert len(calls) == 2
        assert calls[1][0] == gm.DECISIONS_URL
        assert res['source'] == gm.DECISION_MODEL
        assert res['action'] == 'PUBLISH_STRONG'
        assert res['trapRisk'] == 'low'
        assert res['approveProb'] == pytest.approx(0.84, abs=0.01)
        assert res['editorialScore'] == pytest.approx(0.92, abs=0.01)

    def test_evaluate_pick_falls_back_cleanly_without_keys(self, monkeypatch):
        for var in ('GEMINI_PRO_API_KEY', 'GEMINI_API_KEYS', 'GEMINI_API_KEY', 'GEMINI_API_KEY_2'):
            monkeypatch.delenv(var, raising=False)
        res = gm.evaluate_pick({'home': 'Arsenal', 'away': 'Chelsea', 'league': 'Premier League', 'grade': 'A', 'edgePct': 8.5})
        assert res['source'] == 'heuristic'
        assert res['action'] in ('PUBLISH_STRONG', 'PUBLISH_STANDARD')
        assert 0.0 < res['approveProb'] < 1.0

    def test_generate_cover_image_extracts_interactions_image_bytes(self, tmp_path, monkeypatch):
        gm._cooldowns.clear()
        monkeypatch.setenv('GEMINI_API_KEY', 'k_img')
        monkeypatch.delenv('GEMINI_API_KEYS', raising=False)
        monkeypatch.delenv('GEMINI_PRO_API_KEY', raising=False)
        fake_jpg = b'\xff\xd8\xff' + b'A' * 3000

        class FakeResp:
            status_code = 200

            def json(self):
                return {
                    'steps': [{
                        'type': 'model_output',
                        'content': [{
                            'type': 'image',
                            'mime_type': 'image/jpeg',
                            'data': base64.b64encode(fake_jpg).decode('ascii'),
                        }],
                    }],
                }

        monkeypatch.setattr(gm.requests, 'post', lambda *a, **k: FakeResp())
        out_file = tmp_path / 'cover.jpg'
        ok, model = gm.generate_cover_image('stadium floodlights', out_file)
        assert ok is True
        assert model == 'gemini-nano-banana-2.1'
        assert out_file.read_bytes() == fake_jpg


class TestArticlesFeedAndEndpoints:
    def test_paywall_keeps_prose_free_and_locks_only_grade_a_model_box(self, tmp_path):
        articles_file = tmp_path / 'articles.json'
        sample = {
            'updatedAt': '2026-12-04T08:00:00Z',
            'count': 2,
            'articles': [
                {
                    'id': '1', 'slug': 'a-match', 'date': '2026-12-04', 'publishedAt': '2026-12-04T08:00:00Z',
                    'sport': 'football', 'league': 'Premier League', 'home': 'Arsenal', 'away': 'Chelsea',
                    'headline': 'Arsenal vs Chelsea Preview', 'deck': 'Sharp stats.',
                    'keyTakeaways': ['80% hit rate'], 'sections': [{'heading': 'Form', 'paragraphs': ['Free body.']}],
                    'coverPath': 'outputs/articles_covers/a-match.jpg',
                    'modelPick': {'grade': 'A', 'market': 'over_under', 'pickLabel': 'OVER 2.5', 'line': 2.5, 'odds': 1.95},
                },
                {
                    'id': '2', 'slug': 'b-match', 'date': '2026-12-04', 'publishedAt': '2026-12-04T08:00:00Z',
                    'sport': 'basketball', 'league': 'NBA', 'home': 'Boston Celtics', 'away': 'Miami Heat',
                    'headline': 'Celtics vs Heat Preview', 'deck': 'Pace edge.',
                    'keyTakeaways': ['70% hit rate'], 'sections': [{'heading': 'Pace', 'paragraphs': ['Free body.']}],
                    'coverPath': '',
                    'modelPick': {'grade': 'B', 'market': 'over_under', 'pickLabel': 'UNDER 218.5', 'line': 218.5, 'odds': 1.91},
                },
            ],
        }
        articles_file.write_text(json.dumps(sample), encoding='utf-8')

        visitor = af.load_articles(is_subscriber=False, path=articles_file)
        assert visitor['count'] == 2
        a_vis = visitor['articles'][0]
        assert a_vis['headline'] == 'Arsenal vs Chelsea Preview'
        assert a_vis['sections'][0]['paragraphs'] == ['Free body.']
        assert a_vis['modelPick']['locked'] is True
        assert 'pickLabel' not in a_vis['modelPick']
        assert visitor['articles'][1]['modelPick']['locked'] is False
        assert visitor['articles'][1]['modelPick']['pickLabel'] == 'UNDER 218.5'

        sub = af.load_articles(is_subscriber=True, path=articles_file)
        assert sub['articles'][0]['modelPick']['locked'] is False
        assert sub['articles'][0]['modelPick']['pickLabel'] == 'OVER 2.5'

    def test_cover_path_traversal_blocked(self, tmp_path):
        assert af.resolve_cover_file('../secret', covers_dir=tmp_path) is None
        assert af.resolve_cover_file('a/b', covers_dir=tmp_path) is None
        p = tmp_path / 'ok-slug.jpg'
        p.write_bytes(b'\xff\xd8\xff')
        assert af.resolve_cover_file('ok-slug', covers_dir=tmp_path) == p.resolve()

    def test_api_articles_endpoint(self, client):
        resp = client.get('/api/articles')
        assert resp.status_code == 200
        data = resp.get_json()
        assert 'articles' in data and isinstance(data['articles'], list)


class TestNewsroomTokensRssAndVault:
    def test_token_usage_recorded_and_confidence_capped(self, monkeypatch):
        gm.reset_usage_stats()
        gm._cooldowns.clear()
        monkeypatch.setenv('GEMINI_EDITORIAL_API_KEY', 'ed_key_first')
        monkeypatch.setenv('GEMINI_API_KEY', 'shared_key')
        assert gm.all_gemini_keys()[0] == 'ed_key_first'

        res = gm._heuristic_pick_decision({'home': 'A', 'away': 'B', 'league': 'NBA', 'grade': 'A', 'edgePct': 18.0})
        assert res['confidence'] <= 0.95

        class FakeResp:
            status_code = 200

            def json(self):
                return {
                    'candidates': [{'content': {'parts': [{'text': '{"headline":"OK","sections":[{"heading":"H","paragraphs":["P"]}]}'}]}}],
                    'usageMetadata': {'promptTokenCount': 900, 'candidatesTokenCount': 650, 'totalTokenCount': 1550},
                }

        monkeypatch.setattr(gm.requests, 'post', lambda *a, **k: FakeResp())
        txt, model, _ = gm.generate_text('test prompt', use_google_search=False)
        assert txt and model == gm.EDITORIAL_MODELS[0]
        st = gm.get_usage_stats()
        assert st['inputTokens'] == 900 and st['outputTokens'] == 650 and st['totalTokens'] == 1550
        assert st['textCalls'] == 1

    def test_rss_matching_and_compact_brief_grade_a_gate(self):
        rss = {
            'football': [
                {'source': 'BBC', 'title': 'Arsenal injury boost ahead of London derby', 'snippet': 'Saka returns to training'},
                {'source': 'BBC', 'title': 'Unrelated rugby headline', 'snippet': 'Nothing about football'},
            ],
        }
        hits = ea._match_rss_snippets('football', 'Arsenal', 'Chelsea', rss)
        assert len(hits) == 1 and 'Arsenal' in hits[0]['title']

        brief = ea._build_compact_prompt_brief({
            'home': 'Arsenal', 'away': 'Chelsea', 'sport': 'football', 'league': 'Premier League',
            'date': '2026-12-04', 'grade': 'A', 'market': 'over_under', 'line': 2.5,
            'pickLabel': 'OVER 2.5', 'odds': 1.95, 'bookmaker': 'pinnacle', 'newsSnippets': hits,
        })
        assert 'pickLabel' not in brief
        assert 'paywallNote' in brief
        assert brief['breakingNewsRss'] == hits

    def test_articles_vault_decrypts_for_pro_and_redacts_public_file(self, tmp_path, monkeypatch):
        from tools import pro_vault
        monkeypatch.setenv('PICKLY_DATA_KEY', 'articles-vault-secret')
        full = {
            'updatedAt': '2026-12-04T10:00:00Z',
            'count': 1,
            'articles': [{
                'id': '1', 'slug': 'arsenal-vs-chelsea', 'date': '2026-12-04', 'publishedAt': '2026-12-04T10:00:00Z',
                'sport': 'football', 'league': 'Premier League', 'home': 'Arsenal', 'away': 'Chelsea',
                'headline': 'Arsenal vs Chelsea Preview', 'deck': 'Public SEO lead.',
                'sections': [{'heading': 'Form', 'paragraphs': ['Public SEO text.']}],
                'modelPick': {'grade': 'A', 'market': 'over_under', 'pickLabel': 'OVER 2.5', 'line': 2.5, 'odds': 1.95},
            }],
        }
        pub_path = tmp_path / 'articles.json'
        pro_vault.write_vault(tmp_path / 'vault' / 'articles.enc', full)
        pub_path.write_text(json.dumps(ea._redact_articles_for_public(full)), encoding='utf-8')
        assert 'OVER 2.5' not in pub_path.read_text(encoding='utf-8')
        assert 'Public SEO text.' in pub_path.read_text(encoding='utf-8')

        pro_view = af.load_articles(is_subscriber=True, path=pub_path)
        assert pro_view['articles'][0]['modelPick']['pickLabel'] == 'OVER 2.5'
        free_view = af.load_articles(is_subscriber=False, path=pub_path)
        assert free_view['articles'][0]['modelPick']['locked'] is True
        assert 'pickLabel' not in free_view['articles'][0]['modelPick']


class TestGeminiResilienceAndTimeouts:
    def test_generate_text_cools_down_network_exceptions_and_5xx(self, monkeypatch):
        from tools import gemini_manager as gm
        gm._cooldowns.clear()
        for var in ('GEMINI_EDITORIAL_API_KEY', 'GEMINI_PRO_API_KEY', 'GEMINI_API_KEY', 'GEMINI_API_KEY_2'):
            monkeypatch.delenv(var, raising=False)
        monkeypatch.setenv('GEMINI_API_KEYS', 'keyA')

        calls = []

        def fake_post(url, headers=None, json=None, timeout=None):
            calls.append((url, timeout))
            raise RuntimeError('simulated connection stall')

        monkeypatch.setattr(gm.requests, 'post', fake_post)
        txt, model, sources = gm.generate_text(
            'test prompt',
            models=['m1'],
            use_google_search=False,
            timeout=15,
            max_total_s=10.0,
        )
        assert (txt, model, sources) == (None, None, [])
        assert len(calls) == 1
        assert calls[0][1] == 15
        assert gm._on_cooldown('keyA', 'm1:std')

        # Second call while cooled down makes zero HTTP calls
        txt2, _, _ = gm.generate_text('test prompt', models=['m1'], use_google_search=False)
        assert txt2 is None
        assert len(calls) == 1

    def test_select_stories_short_circuits_when_decisions_offline(self, monkeypatch):
        from tools import editorial_agent as ea
        from tools import gemini_manager as gm

        calls = []

        def fake_eval(candidate):
            calls.append(candidate.get('home'))
            return gm._heuristic_pick_decision(candidate)

        monkeypatch.setattr(gm, 'evaluate_pick', fake_eval)
        cands = [
            {'date': '2026-12-05', 'sport': 'football', 'league': 'Premier League', 'home': f'Team{i}', 'away': f'Opp{i}', '_preScore': 50.0 - i}
            for i in range(12)
        ]
        chosen = ea.select_stories_with_manager(cands, limit=6)
        assert len(chosen) == 6
        assert len(calls) == 1, 'Should short-circuit after first heuristic fallback'


class TestPillowCoverLayout:
    def test_renders_16_9_cover_full_payload(self, tmp_path, monkeypatch):
        from PIL import Image

        monkeypatch.setattr(ea.tlr, 'resolve_media', lambda *a, **k: None)
        out = tmp_path / 'cover_full.jpg'
        payload = {
            'sport': 'football',
            'league': 'International Clubs - UEFA Europa Conference League Group Stage',
            'home': 'Borussia Mönchengladbach',
            'away': 'Wolverhampton Wanderers',
            'date': '2026-12-19',
            'line': 2.5,
            'bookmaker': 'pinnacle',
            'coverage': {'combinedPct': 64.0},
            'decisionManager': {'approveProb': 0.82},
        }
        assert ea._render_pillow_cover(payload, out) is True
        assert out.exists() and out.stat().st_size > 5000
        with Image.open(out) as im:
            assert im.format == 'JPEG'
            assert im.size == (1280, 720)

    def test_renders_16_9_cover_minimal_payload(self, tmp_path, monkeypatch):
        from PIL import Image

        monkeypatch.setattr(ea.tlr, 'resolve_media', lambda *a, **k: None)
        out = tmp_path / 'cover_min.jpg'
        payload = {
            'sport': 'basketball',
            'league': 'NBA',
            'home': 'Lakers',
            'away': 'Celtics',
            'date': '2026-12-20',
        }
        assert ea._render_pillow_cover(payload, out) is True
        assert out.exists() and out.stat().st_size > 5000
        with Image.open(out) as im:
            assert im.format == 'JPEG'
            assert im.size == (1280, 720)


class TestSeoRetentionAndDedup:
    def test_article_retention_raised_to_prevent_early_404s(self):
        assert ea.MAX_STORED_ARTICLES >= 750

    def test_data_driven_article_avoids_duplicated_bookmaker_line_phrase(self):
        draft = ea._build_data_driven_article({
            'date': '2026-12-26',
            'time': '00:07',
            'sport': 'hockey',
            'league': 'NHL',
            'home': 'Montreal Canadiens',
            'away': 'Toronto Maple Leafs',
            'market': 'over_under',
            'line': 6.0,
            'odds': 2.0,
            'bookmaker': 'pinnacle',
            'grade': 'B',
            'pickLabel': 'UNDER 6',
            'edgePct': 11.8,
            'coverage': {'combinedHits': 10, 'combinedN': 17, 'combinedPct': 59.0},
            'availability': {
                'home': [{'player': 'Healthy Star', 'status': 'plays'}],
                'away': [{'player': 'Injured Wing', 'status': 'out (knee)'}],
            },
        })
        body = json.dumps(draft, ensure_ascii=False)
        assert 'around Bookmaker line' not in body
        assert 'target side' not in body.lower()
        assert 'Healthy Star' not in body  # healthy starters must NOT be reported as injury alerts
        assert 'Injured Wing' in body
        assert 'Under 6.0 goals' in body
        assert isinstance(draft.get('pl'), dict)
        assert 'Poniżej 6.0 gola' in draft['pl']['quickVerdict']
        assert draft['verdictSummary'] != draft['sections'][-1]['paragraphs'][0]

    def test_legacy_article_upgrade_strips_plays_and_adds_polish(self, tmp_path):
        articles_file = tmp_path / 'articles.json'
        legacy = {
            'updatedAt': '2027-01-01T10:00:00Z',
            'count': 1,
            'articles': [{
                'id': 'leg1',
                'slug': '2027-01-01-football-arsenal-vs-ipswich',
                'date': '2027-01-01',
                'publishedAt': '2027-01-01T10:00:00Z',
                'sport': 'football',
                'league': 'England - Premier League',
                'home': 'Arsenal',
                'away': 'Ipswich Town',
                'headline': 'Old headline',
                'deck': 'Old deck',
                'tacticalAngle': 'England - Premier League: 67% historical cover',
                'keyTakeaways': ['old'],
                'sections': [{'heading': 'Old', 'paragraphs': ['target side landed']}],
                'verdictSummary': 'target side landed',
                'writerModel': 'pickly-data-desk',
                'keyMetrics': [
                    {'label': 'H2H + Recent Cover', 'value': '14/21 (67%)'},
                    {'label': 'Lineup Alerts', 'value': '10 flagged'},
                ],
                'availability': {
                    'home': [{'player': 'David Raya', 'status': 'plays'}],
                    'away': [{'player': 'Leif Davis', 'status': 'plays'}],
                },
                'modelPick': {'grade': 'B', 'market': 'over_under', 'pickLabel': 'UNDER 3.25', 'line': 3.25, 'odds': 1.99, 'edgePct': 12.0},
            }],
        }
        articles_file.write_text(json.dumps(legacy), encoding='utf-8')
        loaded = af.load_articles(is_subscriber=False, path=articles_file)
        art = loaded['articles'][0]
        assert art['availability'] is None
        assert not any(m['label'] == 'Lineup Alerts' for m in art['keyMetrics'])
        assert isinstance(art.get('pl'), dict) and 'Poniżej 3.25 gola' in art['pl']['quickVerdict']
        assert 'target side' not in json.dumps(art).lower()

    def test_match_dedup_key_collapses_club_affixes_only(self):
        k1 = ea._match_dedup_key({'date': '2026-12-05', 'sport': 'football', 'home': 'Manta FC', 'away': 'Mushuc Runa'})
        k2 = ea._match_dedup_key({'date': '2026-12-05', 'sport': 'football', 'home': 'Manta', 'away': 'Mushuc Runa SC'})
        assert k1 == k2
        # Women/youth markers must stay distinct
        w1 = ea._match_dedup_key({'date': '2026-12-05', 'sport': 'football', 'home': 'Arsenal', 'away': 'Chelsea'})
        w2 = ea._match_dedup_key({'date': '2026-12-05', 'sport': 'football', 'home': 'Arsenal W', 'away': 'Chelsea'})
        assert w1 != w2
        u1 = ea._match_dedup_key({'date': '2026-12-05', 'sport': 'football', 'home': 'Hoffenheim', 'away': 'Freiburg'})
        u2 = ea._match_dedup_key({'date': '2026-12-05', 'sport': 'football', 'home': 'Hoffenheim U19', 'away': 'Freiburg'})
        assert u1 != u2


