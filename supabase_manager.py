"""
Supabase Database Manager
--------------------------
Zarządza połączeniem z Supabase i zapisuje:
- Predykcje z wszystkich źródeł (LiveSport, Forebet, SofaScore, Gemini)
- Rzeczywiste wyniki meczów
- Accuracy tracking dla każdego źródła
- ROI calculations

Database: Configured via environment variables
"""

from supabase import create_client, Client
from typing import Any, Dict, List, Optional, cast
from datetime import datetime, timedelta, timezone
import os

# Supabase credentials from environment (with fallback)
# NOTE: Use `or` instead of default param — GitHub Actions sets env vars to empty
# string '' when secrets are missing, which bypasses os.environ.get() defaults.
# Priority: SERVICE_ROLE_KEY (bypasses RLS) > SUPABASE_KEY > SUPABASE_ANON_KEY > hardcoded
DEFAULT_SUPABASE_URL = 'https://suqysbmuisffeqwgvymp.supabase.co'


def resolve_supabase_url() -> str:
    """Project URL from the environment, read at call time."""
    return os.environ.get('SUPABASE_URL') or DEFAULT_SUPABASE_URL


def resolve_supabase_key() -> Optional[str]:
    """API key from the environment, read at call time.

    Deliberately a function rather than a module constant. As a constant this
    was fixed at import time, so anything that imported the module before the
    environment was ready — dotenv loading late, a test reloading api_server
    with the keys cleared — pinned the key to None for the rest of the process
    and every later SupabaseManager() raised, no matter what the environment
    said by then.
    """
    return (
        os.environ.get('SUPABASE_SERVICE_ROLE_KEY')
        or os.environ.get('SUPABASE_KEY')
        or os.environ.get('SUPABASE_ANON_KEY')
        or None  # Requires env var — no hardcoded fallback key
    )


# Kept as module attributes because other modules import them by name. They are
# a snapshot of import time; SupabaseManager itself no longer relies on them.
SUPABASE_URL = resolve_supabase_url()
SUPABASE_KEY = resolve_supabase_key()


# Statuses that grant premium (Grade A) access while the period is still valid
_ACTIVE_SUB_STATUSES = {'active', 'trialing'}


def is_subscription_active(sub: Optional[Dict[str, Any]]) -> bool:
    """
    Return True when a subscription row grants premium access right now.

    A subscription is active when its status is active/trialing AND its
    current_period_end (if present) is in the future.
    """
    if not sub:
        return False
    status = str(sub.get('status') or '').strip().lower()
    if status not in _ACTIVE_SUB_STATUSES:
        return False
    period_end = sub.get('current_period_end')
    if not period_end:
        # No end date recorded — trust the status.
        return True
    try:
        from datetime import timezone
        if isinstance(period_end, (int, float)):
            end_dt = datetime.fromtimestamp(float(period_end), tz=timezone.utc)
        else:
            # ISO string, tolerate trailing 'Z'
            end_dt = datetime.fromisoformat(str(period_end).replace('Z', '+00:00'))
        now = datetime.now(tz=end_dt.tzinfo) if end_dt.tzinfo else datetime.now()
        return end_dt > now
    except (ValueError, TypeError):
        # Unparseable date — fall back to trusting the status
        return True


class SupabaseManager:
    """Zarządza operacjami na bazie Supabase"""
    
    def __init__(self):
        """Inicjalizuje połączenie z Supabase"""
        url = resolve_supabase_url()
        key = resolve_supabase_key()
        if key is None:
            raise RuntimeError('SUPABASE_KEY not configured – set SUPABASE_SERVICE_ROLE_KEY, SUPABASE_KEY, or SUPABASE_ANON_KEY env var')
        self.url = url
        self.client: Client = create_client(url, key)
        print(f"[OK] Connected to Supabase: {url}")
    
    
    def save_prediction(self, match_data: Dict[str, Any]) -> bool:
        """
        Zapisuje predykcję meczu do tabeli 'predictions'
        
        Args:
            match_data: Dict z danymi meczu zawierający:
                - match_date: str (YYYY-MM-DD)
                - match_time: str (HH:MM)
                - home_team: str
                - away_team: str
                - sport: str
                - league: str (optional)
                
                # LiveSport data
                - livesport_h2h_home_wins: int
                - livesport_h2h_away_wins: int
                - livesport_win_rate: float (%)
                - livesport_home_form: str
                - livesport_away_form: str
                
                # Forebet data
                - forebet_prediction: str (1/X/2 lub 1/2)
                - forebet_probability: float (%)
                - forebet_home_odds: float
                - forebet_draw_odds: float (lub None)
                - forebet_away_odds: float
                
                # SofaScore data
                - sofascore_home_win_prob: float (%)
                - sofascore_draw_prob: float (% lub None)
                - sofascore_away_win_prob: float (%)
                - sofascore_total_votes: int
                
                # Gemini AI data
                - gemini_prediction: str
                - gemini_confidence: float (%)
                - gemini_recommendation: str (HIGH/MEDIUM/LOW/SKIP)
                - gemini_reasoning: str
                
                # Metadata
                - qualifies: bool
                - match_url: str
                - created_at: str (timestamp)
        
        Returns:
            True jeśli sukces, False jeśli błąd
        """
        try:
            # Guard: refuse inserts with missing required identifiers
            home = match_data.get('home_team')
            away = match_data.get('away_team')
            if not home or not away:
                print(f"[SKIP] Refusing Supabase insert — missing team names "
                      f"(home={home!r}, away={away!r}, url={match_data.get('match_url', '?')})")
                return False

            # Prepare data for insert
            raw_date = match_data.get('match_date')
            if not raw_date or (isinstance(raw_date, float) and str(raw_date) == 'nan'):
                raw_date = datetime.now().strftime('%Y-%m-%d')
            prediction_record: Dict[str, Any] = {
                'match_date': raw_date,
                'match_time': match_data.get('match_time'),
                'home_team': match_data.get('home_team'),
                'away_team': match_data.get('away_team'),
                'sport': match_data.get('sport', 'football'),
                'league': match_data.get('league'),
                
                # LiveSport
                'livesport_h2h_home_wins': match_data.get('home_wins_in_h2h_last5'),
                'livesport_h2h_away_wins': match_data.get('away_wins_in_h2h_last5'),
                'livesport_win_rate': match_data.get('win_rate'),
                'livesport_home_form': match_data.get('home_form'),
                'livesport_away_form': match_data.get('away_form'),
                
                # Forebet
                'forebet_prediction': match_data.get('forebet_prediction'),
                'forebet_probability': match_data.get('forebet_probability'),
                'forebet_home_odds': match_data.get('home_odds'),
                'forebet_draw_odds': match_data.get('draw_odds'),
                'forebet_away_odds': match_data.get('away_odds'),
                
                # SofaScore
                'sofascore_home_win_prob': match_data.get('sofascore_home_win_prob'),
                'sofascore_draw_prob': match_data.get('sofascore_draw_prob'),
                'sofascore_away_win_prob': match_data.get('sofascore_away_win_prob'),
                'sofascore_total_votes': match_data.get('sofascore_total_votes', 0),
                
                # Gemini
                'gemini_prediction': match_data.get('gemini_prediction'),
                'gemini_confidence': match_data.get('gemini_confidence'),
                'gemini_recommendation': match_data.get('gemini_recommendation'),
                'gemini_reasoning': match_data.get('gemini_reasoning'),
                
                # Metadata
                'qualifies': match_data.get('qualifies', False),
                'match_url': match_data.get('match_url'),
                'created_at': datetime.now().isoformat(),
            }

            # Extra columns added in migration 002 (prediction_grade + scoring engine).
            # Kept separate so we can retry without them if the migration hasn't
            # been applied yet — guarantees no pipeline regression.
            grade_raw = match_data.get('prediction_grade')
            extra_fields: Dict[str, Any] = {
                'prediction_grade': (str(grade_raw).strip().upper() or None) if grade_raw else None,
                'scoring_pick': match_data.get('scoring_pick'),
                'scoring_prob': match_data.get('scoring_prob'),
                'scoring_ev': match_data.get('scoring_ev'),
                'scoring_edge': match_data.get('scoring_edge'),
                'scoring_kelly': match_data.get('scoring_kelly'),
                'scoring_confidence': match_data.get('scoring_confidence'),
                'scoring_data_quality': match_data.get('scoring_data_quality'),
                'scoring_prob_a': match_data.get('scoring_prob_a'),
                'scoring_prob_b': match_data.get('scoring_prob_b'),
                'surface': match_data.get('surface'),
                'ranking_a': match_data.get('ranking_a'),
                'ranking_b': match_data.get('ranking_b'),
            }
            # Only include keys that actually carry a value, to keep inserts lean
            extra_fields = {k: v for k, v in extra_fields.items() if v is not None}

            # Insert do Supabase (with grade/scoring columns)
            try:
                self.client.table('predictions').insert({**prediction_record, **extra_fields}).execute()
            except Exception as insert_err:
                # Most likely cause: migration 002 not applied yet (unknown column).
                # Fall back to the legacy record so the pipeline keeps working.
                if extra_fields:
                    print(f"[WARN] Insert with grade/scoring columns failed ({insert_err}); "
                          f"retrying without them. Apply migrations/002 to persist grade.")
                    self.client.table('predictions').insert(prediction_record).execute()
                else:
                    raise

            print(f"[OK] Saved to Supabase: {match_data.get('home_team')} vs {match_data.get('away_team')}")
            return True
            
        except Exception as e:
            print(f"[ERROR] Error saving to Supabase: {e}")
            import traceback
            traceback.print_exc()  # Print full stack trace for debugging
            return False
    
    
    def save_bulk_predictions(self, matches_data: List[Dict[str, Any]]) -> int:
        """
        Zapisuje wiele predykcji naraz (batch insert)
        
        Args:
            matches_data: Lista dictów z danymi meczów
        
        Returns:
            Liczba zapisanych rekordów
        """
        success_count = 0
        
        for match in matches_data:
            if self.save_prediction(match):
                success_count += 1
        
        print(f"[STATS] Saved {success_count}/{len(matches_data)} predictions to Supabase")
        return success_count
    
    
    def get_predictions(self, date: Optional[str] = None, sport: Optional[str] = None, limit: int = 500) -> List[Dict[str, Any]]:
        """
        Pobiera predykcje z tabeli 'predictions'.
        
        Args:
            date: Data meczu (YYYY-MM-DD). Jeśli None, zwraca najnowsze.
            sport: Filtr sportu (football, basketball, ...). None = wszystkie.
            limit: Maks. rekordów.
        
        Returns:
            Lista dictów z danymi meczów.
        """
        try:
            query = self.client.table('predictions').select('*')
            
            if date:
                query = query.eq('match_date', date)
            if sport and sport != 'all':
                query = query.eq('sport', sport)
            
            query = query.order('match_date', desc=True).order('match_time', desc=False).limit(limit)
            response = query.execute()
            
            return cast(List[Dict[str, Any]], response.data) if response.data else []
        except Exception as e:
            print(f"[ERROR] Error fetching predictions: {e}")
            return []
    
    
    def get_available_dates(self) -> List[str]:
        """Zwraca listę dat dla których istnieją predykcje (desc).

        Sorted and bounded on the server. A bare ``select('match_date')`` is
        capped by PostgREST at 1 000 rows in storage order, so the "latest" date
        was the latest among the oldest thousand predictions — production showed
        2026-03-10 in October while newer rows sat in the table.
        """
        try:
            response = (
                self.client.table('predictions')
                .select('match_date')
                .order('match_date', desc=True)
                .limit(5000)
                .execute()
            )
            rows = cast(List[Dict[str, Any]], response.data)
            dates: List[str] = sorted(set(r['match_date'] for r in rows if r.get('match_date')), reverse=True)
            return dates
        except Exception as e:
            print(f"[ERROR] Error fetching dates: {e}")
            return []
    
    
    def get_sport_counts(self, date: Optional[str] = None) -> Dict[str, int]:
        """Zwraca liczbę meczów per sport dla danej daty."""
        try:
            query = self.client.table('predictions').select('sport')
            if date:
                query = query.eq('match_date', date)
            response = query.execute()
            counts: Dict[str, int] = {}
            rows = cast(List[Dict[str, Any]], response.data)
            for r in rows:
                s = str(r.get('sport', 'football'))
                counts[s] = counts.get(s, 0) + 1
            return counts
        except Exception as e:
            print(f"[ERROR] Error fetching sport counts: {e}")
            return {}
    
    
    def update_match_result(
        self,
        match_id: int,
        actual_result: str,
        home_score: int,
        away_score: int
    ) -> bool:
        """
        Aktualizuje wynik meczu po jego zakończeniu
        
        Args:
            match_id: ID predykcji w bazie
            actual_result: '1' (home win), 'X' (draw), '2' (away win)
            home_score: Bramki gospodarzy
            away_score: Bramki gości
        
        Returns:
            True jeśli sukces
        """
        try:
            update_data: Dict[str, Any] = {
                'actual_result': actual_result,
                'home_score': home_score,
                'away_score': away_score,
                'result_updated_at': datetime.now().isoformat(),
            }
            
            self.client.table('predictions').update(update_data).eq('id', match_id).execute()
            
            print(f"[OK] Updated result for match ID {match_id}: {actual_result} ({home_score}-{away_score})")
            return True
            
        except Exception as e:
            print(f"[ERROR] Error updating result: {e}")
            return False
    
    
    def get_source_accuracy(self, source: str, days: int = 30) -> Dict[str, Any]:
        """
        Oblicza accuracy danego źródła za ostatnie N dni
        
        Args:
            source: 'livesport', 'forebet', 'sofascore', 'gemini'
            days: Ile dni wstecz sprawdzać
        
        Returns:
            Dict z metrykami:
            - total_predictions: int
            - correct_predictions: int
            - accuracy: float (%)
            - roi: float (%)
        """
        try:
            # Pobierz predykcje z ostatnich N dni z wynikami
            from datetime import timedelta
            cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
            
            response = self.client.table('predictions')\
                .select('*')\
                .gte('match_date', cutoff_date)\
                .not_.is_('actual_result', 'null')\
                .execute()
            
            predictions = cast(List[Dict[str, Any]], response.data)
            
            if not predictions:
                return {
                    'total_predictions': 0,
                    'correct_predictions': 0,
                    'accuracy': 0.0,
                    'roi': 0.0
                }
            
            total = len(predictions)
            correct = 0
            total_stake = 0
            total_return = 0
            
            for pred in predictions:
                actual = pred['actual_result']
                
                # Determine source prediction
                source_pred = None
                source_odds = 1.0
                
                if source == 'livesport':
                    # LiveSport predicts based on H2H win rate
                    if pred['livesport_win_rate'] >= 60:
                        source_pred = '1'  # Home win
                        source_odds = pred.get('forebet_home_odds', 1.0) or 1.0
                
                elif source == 'forebet':
                    source_pred = pred['forebet_prediction']
                    if source_pred == '1':
                        source_odds = pred.get('forebet_home_odds', 1.0) or 1.0
                    elif source_pred == 'X':
                        source_odds = pred.get('forebet_draw_odds', 1.0) or 1.0
                    elif source_pred == '2':
                        source_odds = pred.get('forebet_away_odds', 1.0) or 1.0
                
                elif source == 'sofascore':
                    # SofaScore predicts based on highest probability
                    probs: Dict[str, Any] = {
                        '1': pred.get('sofascore_home_win_prob', 0) or 0,
                        'X': pred.get('sofascore_draw_prob', 0) or 0,
                        '2': pred.get('sofascore_away_win_prob', 0) or 0,
                    }
                    source_pred = max(probs, key=lambda k: float(probs[k]))
                    
                    if source_pred == '1':
                        source_odds = pred.get('forebet_home_odds', 1.0) or 1.0
                    elif source_pred == '2':
                        source_odds = pred.get('forebet_away_odds', 1.0) or 1.0
                
                elif source == 'gemini':
                    # Gemini recommends HIGH only
                    if pred.get('gemini_recommendation') == 'HIGH':
                        # Determine if home or away based on prediction text
                        gemini_text = (pred.get('gemini_prediction') or '').lower()
                        if 'home' in gemini_text or pred.get('home_team', '').lower() in gemini_text:
                            source_pred = '1'
                            source_odds = pred.get('forebet_home_odds', 1.0) or 1.0
                        else:
                            source_pred = '2'
                            source_odds = pred.get('forebet_away_odds', 1.0) or 1.0
                
                # Check if correct
                if source_pred and source_pred == actual:
                    correct += 1
                    total_return += source_odds
                
                if source_pred:
                    total_stake += 1
            
            accuracy = (correct / total * 100) if total > 0 else 0
            roi = ((total_return - total_stake) / total_stake * 100) if total_stake > 0 else 0
            
            return {
                'total_predictions': total,
                'correct_predictions': correct,
                'accuracy': round(accuracy, 2),
                'roi': round(roi, 2)
            }
            
        except Exception as e:
            print(f"[ERROR] Error calculating accuracy: {e}")
            return {
                'total_predictions': 0,
                'correct_predictions': 0,
                'accuracy': 0.0,
                'roi': 0.0
            }
    
    
    def get_all_sources_accuracy(self, days: int = 30) -> Dict[str, Any]:
        """
        Pobiera accuracy wszystkich źródeł
        
        Returns:
            Dict z accuracy dla każdego źródła
        """
        sources = ['livesport', 'forebet', 'sofascore', 'gemini']
        
        results: Dict[str, Any] = {}
        for source in sources:
            results[source] = self.get_source_accuracy(source, days)
        
        return results
    
    
    # ========================================================================
    # USER BETS METHODS
    # ========================================================================
    
    def save_user_bet(self, bet_data: Dict[str, Any]) -> Optional[int]:
        """
        Zapisuje zakład użytkownika do tabeli 'user_bets'
        
        Args:
            bet_data: Dict zawierający:
                - prediction_id: int (opcjonalne - referencja do predykcji)
                - match_date: str (YYYY-MM-DD)
                - match_time: str (HH:MM)
                - home_team: str
                - away_team: str
                - sport: str
                - league: str (opcjonalne)
                - bet_selection: str ('1', 'X', '2')
                - odds_at_bet: float
                - stake: float (domyślnie 10.00)
                - notes: str (opcjonalne)
        
        Returns:
            ID nowego zakładu lub None jeśli błąd
        """
        try:
            bet_record: Dict[str, Any] = {
                'user_id': bet_data.get('user_id'),
                'prediction_id': bet_data.get('prediction_id'),
                'match_date': bet_data.get('match_date'),
                'match_time': bet_data.get('match_time'),
                'home_team': bet_data.get('home_team'),
                'away_team': bet_data.get('away_team'),
                'sport': bet_data.get('sport', 'football'),
                'league': bet_data.get('league'),
                'bet_selection': bet_data.get('bet_selection'),
                'odds_at_bet': bet_data.get('odds_at_bet'),
                'stake': bet_data.get('stake', 10.00),
                'status': 'pending',
                'notes': bet_data.get('notes'),
                'created_at': datetime.now().isoformat(),
            }
            
            response = self.client.table('user_bets').insert(bet_record).execute()
            
            if response.data:
                row = cast(Dict[str, Any], response.data[0])
                bet_id = int(row['id'])
                print(f"[OK] Saved bet: {bet_data.get('home_team')} vs {bet_data.get('away_team')} - {bet_data.get('bet_selection')} @ {bet_data.get('odds_at_bet')}")
                return bet_id
            return None
            
        except Exception as e:
            print(f"[ERROR] Error saving bet: {e}")
            return None
    
    
    def get_user_bets(
        self,
        status: Optional[str] = None,
        days: Optional[int] = None,
        limit: int = 100,
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Pobiera zakłady użytkownika
        
        Args:
            status: Filtruj po statusie ('pending', 'won', 'lost', 'void')
            days: Ile dni wstecz (None = wszystkie)
            limit: Maksymalna liczba rekordów
            user_id: Filtruj po user_id (None = wszystkie)
        
        Returns:
            Lista zakładów
        """
        if not user_id or user_id == 'anonymous':
            return []  # never an unfiltered query over everyone's bets
        try:
            query = self.client.table('user_bets').select('*').eq('user_id', user_id)
            
            if status:
                query = query.eq('status', status)
            
            if days:
                from datetime import timedelta
                cutoff_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
                query = query.gte('match_date', cutoff_date)
            
            query = query.order('created_at', desc=True).limit(limit)
            
            response = query.execute()
            return cast(List[Dict[str, Any]], response.data or [])
            
        except Exception as e:
            print(f"[ERROR] Error fetching bets: {e}")
            return []
    
    
    def update_bet_result(
        self,
        bet_id: int,
        actual_result: Optional[str] = None,
        home_score: Optional[int] = None,
        away_score: Optional[int] = None,
        user_id: Optional[str] = None,
        status_override: Optional[str] = None,
    ) -> bool:
        """
        Aktualizuje wynik zakładu po zakończeniu meczu (1X2, Double Chance, O/U, BTTS lub ręcznie).
        """
        if not user_id or user_id == 'anonymous':
            return False
        try:
            # Pobierz zakład aby obliczyć profit
            response = self.client.table('user_bets').select('*').eq('id', bet_id).eq('user_id', user_id).execute()
            
            if not response.data:
                print(f"[ERROR] Bet ID {bet_id} not found")
                return False
            
            bet = cast(Dict[str, Any], response.data[0])
            bet_selection = bet['bet_selection']
            odds = float(bet['odds_at_bet'])
            stake = float(bet['stake'])
            
            from tools.settle_user_bets import evaluate_bet
            status, derived_result, profit = evaluate_bet(
                bet_selection,
                stake=stake,
                odds=odds,
                home_score=home_score,
                away_score=away_score,
                actual_result=actual_result,
                explicit_status=status_override,
            )
            
            update_data: Dict[str, Any] = {
                'status': status,
                'profit': round(profit, 2),
                'settled_at': datetime.now().isoformat(),
            }
            if derived_result:
                update_data['actual_result'] = derived_result
            if home_score is not None:
                update_data['home_score'] = int(home_score)
            if away_score is not None:
                update_data['away_score'] = int(away_score)
            
            self.client.table('user_bets').update(update_data).eq('id', bet_id).eq('user_id', user_id).execute()
            
            print(f"[OK] Updated bet ID {bet_id}: {status} (profit: {profit:+.2f})")
            return True
            
        except Exception as e:
            print(f"[ERROR] Error updating bet result: {e}")
            return False
    
    
    def get_user_betting_stats(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Pobiera statystyki zakładów użytkownika
        
        Returns:
            Dict z metrykami:
            - total_bets: int
            - pending_bets: int
            - won_bets: int
            - lost_bets: int
            - total_staked: float
            - total_profit: float
            - win_rate: float (%)
            - roi: float (%)
        """
        try:
            if not user_id or user_id == 'anonymous':
                bets: List[Dict[str, Any]] = []
            else:
                response = self.client.table('user_bets').select('*').eq('user_id', user_id).execute()
                bets = cast(List[Dict[str, Any]], response.data or [])
            
            if not bets:
                return {
                    'total_bets': 0,
                    'pending': 0,
                    'won': 0,
                    'lost': 0,
                    'void_count': 0,
                    'pending_bets': 0,
                    'won_bets': 0,
                    'lost_bets': 0,
                    'total_staked': 0.0,
                    'total_profit': 0.0,
                    'win_rate': 0.0,
                    'roi': 0.0
                }
            
            total = len(bets)
            pending = sum(1 for b in bets if b['status'] == 'pending')
            won = sum(1 for b in bets if b['status'] == 'won')
            lost = sum(1 for b in bets if b['status'] == 'lost')
            void_count = sum(1 for b in bets if b['status'] == 'void')
            
            settled_bets = [b for b in bets if b['status'] in ('won', 'lost')]
            total_staked = sum(float(b['stake'] or 0) for b in settled_bets)
            total_profit = sum(float(b['profit'] or 0) for b in settled_bets)
            
            win_rate = (won / len(settled_bets) * 100) if settled_bets else 0
            roi = (total_profit / total_staked * 100) if total_staked > 0 else 0
            
            return {
                'total_bets': total,
                'pending': pending,
                'won': won,
                'lost': lost,
                'void_count': void_count,
                'pending_bets': pending,
                'won_bets': won,
                'lost_bets': lost,
                'total_staked': round(total_staked, 2),
                'total_profit': round(total_profit, 2),
                'win_rate': round(win_rate, 2),
                'roi': round(roi, 2)
            }
            
        except Exception as e:
            print(f"[ERROR] Error fetching betting stats: {e}")
            return {
                'total_bets': 0,
                'pending_bets': 0,
                'won_bets': 0,
                'lost_bets': 0,
                'total_staked': 0.0,
                'total_profit': 0.0,
                'win_rate': 0.0,
                'roi': 0.0
            }
    
    
    # ========================================================================
    # SUBSCRIPTIONS (Stripe weekly $5 premium — Grade A access)
    # ========================================================================

    def get_subscription(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Return the subscription row for a user, or None if none exists."""
        if not user_id or user_id == 'anonymous':
            return None
        try:
            resp = (
                self.client.table('subscriptions')
                .select('*')
                .eq('user_id', user_id)
                .limit(1)
                .execute()
            )
            rows = cast(List[Dict[str, Any]], resp.data) if resp.data else []
            return rows[0] if rows else None
        except Exception as e:
            print(f"[ERROR] Error fetching subscription: {e}")
            return None

    def get_subscription_by_customer(self, stripe_customer_id: str) -> Optional[Dict[str, Any]]:
        """Return the subscription row for a Stripe customer id, or None."""
        if not stripe_customer_id:
            return None
        try:
            resp = (
                self.client.table('subscriptions')
                .select('*')
                .eq('stripe_customer_id', stripe_customer_id)
                .limit(1)
                .execute()
            )
            rows = cast(List[Dict[str, Any]], resp.data) if resp.data else []
            return rows[0] if rows else None
        except Exception as e:
            print(f"[ERROR] Error fetching subscription by customer: {e}")
            return None

    def upsert_subscription(self, user_id: str, **fields: Any) -> bool:
        """
        Insert or update a user's subscription row.

        Accepted fields: stripe_customer_id, stripe_subscription_id,
        status, current_period_end.
        """
        if not user_id:
            print("[WARN] upsert_subscription called without user_id")
            return False
        record: Dict[str, Any] = {'user_id': user_id, 'updated_at': datetime.now().isoformat()}
        for key in ('stripe_customer_id', 'stripe_subscription_id', 'status', 'current_period_end', 'plan', 'stripe_price_id'):
            if key in fields and fields[key] is not None:
                record[key] = fields[key]
        try:
            self.client.table('subscriptions').upsert(record, on_conflict='user_id').execute()
            return True
        except Exception as e:
            print(f"[ERROR] Error upserting subscription: {e}")
            return False

    # ------------------------------------------------------------------
    # VIP MCP Tokens (migration: add_vip_plan_and_mcp_tokens)
    # ------------------------------------------------------------------

    def insert_vip_mcp_token(
        self,
        user_id: str,
        user_email: Optional[str],
        token_hash: str,
        token_kind: str,
        token_prefix: str,
        label: str = 'Default',
        expires_at: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        if not user_id or not token_hash:
            return None
        row: Dict[str, Any] = {
            'user_id': str(user_id),
            'user_email': (user_email or '').strip().lower() or None,
            'token_hash': token_hash,
            'token_kind': token_kind or 'api_key',
            'token_prefix': token_prefix,
            'label': (label or 'Default')[:80],
            'expires_at': expires_at,
        }
        try:
            resp = self.client.table('vip_mcp_tokens').insert(row).execute()
            data = cast(List[Dict[str, Any]], resp.data) if resp.data else []
            return data[0] if data else row
        except Exception as e:
            print(f"[ERROR] Error inserting vip_mcp_token: {e}")
            return None

    def get_vip_mcp_token_by_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        if not token_hash:
            return None
        try:
            resp = (
                self.client.table('vip_mcp_tokens')
                .select('id, user_id, user_email, token_kind, token_prefix, label, expires_at, revoked_at, last_used_at, created_at')
                .eq('token_hash', token_hash)
                .is_('revoked_at', 'null')
                .limit(1)
                .execute()
            )
            rows = cast(List[Dict[str, Any]], resp.data) if resp.data else []
            return rows[0] if rows else None
        except Exception as e:
            print(f"[ERROR] Error fetching vip_mcp_token: {e}")
            return None

    def touch_vip_mcp_token(self, token_hash: str) -> None:
        if not token_hash:
            return
        try:
            self.client.table('vip_mcp_tokens').update(
                {'last_used_at': datetime.now().isoformat()}
            ).eq('token_hash', token_hash).execute()
        except Exception:
            pass

    def list_active_vip_mcp_tokens(self, user_id: str) -> List[Dict[str, Any]]:
        if not user_id:
            return []
        try:
            resp = (
                self.client.table('vip_mcp_tokens')
                .select('id, token_kind, token_prefix, label, expires_at, last_used_at, created_at')
                .eq('user_id', str(user_id))
                .is_('revoked_at', 'null')
                .order('created_at', desc=True)
                .limit(20)
                .execute()
            )
            return cast(List[Dict[str, Any]], resp.data) if resp.data else []
        except Exception as e:
            print(f"[ERROR] Error listing vip_mcp_tokens: {e}")
            return []

    def revoke_vip_mcp_tokens(self, user_id: str, token_kind: Optional[str] = None) -> bool:
        if not user_id:
            return False
        try:
            q = (
                self.client.table('vip_mcp_tokens')
                .update({'revoked_at': datetime.now().isoformat()})
                .eq('user_id', str(user_id))
                .is_('revoked_at', 'null')
            )
            if token_kind:
                q = q.eq('token_kind', token_kind)
            q.execute()
            return True
        except Exception as e:
            print(f"[ERROR] Error revoking vip_mcp_tokens: {e}")
            return False

    def revoke_vip_mcp_token_by_hash(self, token_hash: str) -> bool:
        if not token_hash:
            return False
        try:
            (
                self.client.table('vip_mcp_tokens')
                .update({'revoked_at': datetime.now().isoformat()})
                .eq('token_hash', token_hash)
                .is_('revoked_at', 'null')
                .execute()
            )
            return True
        except Exception as e:
            print(f"[ERROR] Error revoking vip_mcp_token_by_hash: {e}")
            return False

    # ------------------------------------------------------------------
    # Match comments (migration 004)
    # ------------------------------------------------------------------

    def get_match_comments(self, match_key: str, limit: int = 100) -> List[Dict[str, Any]]:
        """Visible comments for one match, newest first."""
        if not match_key:
            return []
        try:
            resp = (
                self.client.table('match_comments')
                .select('id, match_key, user_id, author_label, body, created_at')
                .eq('match_key', str(match_key))
                .eq('is_hidden', False)
                .order('created_at', desc=True)
                .limit(limit)
                .execute()
            )
            return cast(List[Dict[str, Any]], resp.data) if resp.data else []
        except Exception as e:
            print(f"[ERROR] Error fetching comments: {e}")
            return []

    def count_recent_comments(self, user_id: str, seconds: int = 60) -> int:
        """How many comments this author posted recently, for rate limiting.

        Returns -1 when the count cannot be established, so a caller can tell
        "none" apart from "unknown" and avoid letting a failed check wave
        everything through.
        """
        if not user_id or user_id == 'anonymous':
            return -1
        try:
            since = (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()
            resp = (
                self.client.table('match_comments')
                .select('id')
                .eq('user_id', user_id)
                .gte('created_at', since)
                .execute()
            )
            return len(resp.data) if resp.data else 0
        except Exception as e:
            print(f"[ERROR] Error counting recent comments: {e}")
            return -1

    def add_match_comment(self, match_key: str, user_id: str, body: str,
                          author_label: str = '') -> Optional[Dict[str, Any]]:
        """Insert one comment. Returns the stored row, or None on failure."""
        if not match_key or not user_id or user_id == 'anonymous':
            return None
        text = (body or '').strip()
        if not text:
            return None
        try:
            resp = (
                self.client.table('match_comments')
                .insert({
                    'match_key': str(match_key),
                    'user_id': user_id,
                    'author_label': (author_label or '').strip()[:80] or None,
                    'body': text[:1000],
                })
                .execute()
            )
            rows = cast(List[Dict[str, Any]], resp.data) if resp.data else []
            return rows[0] if rows else None
        except Exception as e:
            print(f"[ERROR] Error adding comment: {e}")
            return None

    def delete_match_comment(self, comment_id: int, user_id: str) -> bool:
        """Delete a comment, but only if it belongs to *user_id*."""
        if not comment_id or not user_id or user_id == 'anonymous':
            return False
        try:
            resp = (
                self.client.table('match_comments')
                .delete()
                .eq('id', comment_id)
                .eq('user_id', user_id)
                .execute()
            )
            return bool(resp.data)
        except Exception as e:
            print(f"[ERROR] Error deleting comment: {e}")
            return False

    # ------------------------------------------------------------------
    # Reader preferences (migration 004)
    # ------------------------------------------------------------------

    def get_user_preferences(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Followed sports and leagues for a reader, or None if never set."""
        if not user_id or user_id == 'anonymous':
            return None
        try:
            resp = (
                self.client.table('user_preferences')
                .select('*')
                .eq('user_id', user_id)
                .limit(1)
                .execute()
            )
            rows = cast(List[Dict[str, Any]], resp.data) if resp.data else []
            return rows[0] if rows else None
        except Exception as e:
            print(f"[ERROR] Error fetching preferences: {e}")
            return None

    def upsert_user_preferences(self, user_id: str, sports: List[str],
                                leagues: List[str], onboarded: bool = True) -> bool:
        """Store a reader's followed sports and leagues."""
        if not user_id or user_id == 'anonymous':
            return False
        record = {
            'user_id': user_id,
            # Deduplicated and capped: the questionnaire is a short list, and an
            # unbounded array here would be an easy way to bloat a row.
            'sports': sorted({s.strip() for s in (sports or []) if s and s.strip()})[:20],
            'leagues': sorted({l.strip() for l in (leagues or []) if l and l.strip()})[:100],
            'onboarded': bool(onboarded),
            'updated_at': datetime.now(timezone.utc).isoformat(),
        }
        try:
            self.client.table('user_preferences').upsert(
                record, on_conflict='user_id').execute()
            return True
        except Exception as e:
            print(f"[ERROR] Error saving preferences: {e}")
            return False

    def delete_bet(self, bet_id: int, user_id: Optional[str] = None) -> bool:
        """
        Usuwa zakład użytkownika
        
        Args:
            bet_id: ID zakładu
        
        Returns:
            True jeśli sukces
        """
        try:
            if not user_id or user_id == 'anonymous':
                return False
            response = self.client.table('user_bets').delete().eq('id', bet_id).eq('user_id', user_id).execute()
            if not response.data:
                return False
            print(f"[OK] Deleted bet ID {bet_id}")
            return True
        except Exception as e:
            print(f"[ERROR] Error deleting bet: {e}")
            return False

    # ========================================================================
    # TELEGRAM DAILY STATS
    # ========================================================================

    def get_telegram_daily_stats(self, hours: int = 24,
                                  manifest_matches: list | None = None,
                                  grade_filter: Optional[set] = None,
                                  match_dates: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Pobiera statystyki skuteczności typów wysłanych na Telegramie.

        When *manifest_matches* is provided (list of dicts with home_team,
        away_team, sport, match_date, scoring_pick, forebet_prediction,
        focus_team, favorite, prediction_grade), only those specific
        matches are checked.  Otherwise falls back to the last *hours*
        qualifying predictions.

        Pick jest wyznaczany jak w telegram_notifier._canonical_pick():
        scoring_pick > forebet_prediction > focus_team > favorite.

        Status meczu jest klasyfikowany w trybie **Draw No Bet** dla
        zakładów na 1 lub 2:
          - actual == pick  -> 'win'
          - pick in {1,2} and actual == 'X' -> 'push' (zwrot stawki w DNB)
          - actual is empty -> 'pending'
          - inne sprzeczności -> 'loss'

        Pushy NIE wpływają na win_rate (są neutralne, jak w prawdziwym DNB).

        Args:
            hours: Lookback window (ignorowany gdy manifest podany).
            manifest_matches: Lista wpisów z manifestu Telegrama (preferowana).
            grade_filter: Zbiór dozwolonych prediction_grade (np. {"A"}).
                Gdy None — bez filtrowania po grade.

        Returns:
            Dict:
              global: {total, win, loss, push, pending, settled, win_rate}
              per_sport: {sport: {... per status ..., win_rate}}
              matches: [{home_team, away_team, sport, pick, actual_result,
                         home_score, away_score, status, odds, grade}]
        """
        from datetime import timedelta

        try:
            # Fast lookup z manifestu — pola pomocnicze gdy w bazie brak np.
            # scoring_pick (legacy rekordy) albo gdy chcemy użyć focus_team.
            manifest_index: Dict[tuple, Dict[str, Any]] = {}
            if manifest_matches:
                for mm in manifest_matches:
                    key = (
                        (mm.get('home_team') or '').strip(),
                        (mm.get('away_team') or '').strip(),
                        (mm.get('match_date') or '').strip(),
                    )
                    if key[0] and key[1]:
                        manifest_index[key] = mm

            if manifest_matches:
                # Query by specific matches from the Telegram manifest
                predictions: List[Dict[str, Any]] = []
                for mm in manifest_matches:
                    ht = (mm.get("home_team") or "").strip()
                    at = (mm.get("away_team") or "").strip()
                    md = (mm.get("match_date") or "").strip()
                    if not ht or not at:
                        continue
                    q = (
                        self.client.table('predictions')
                        .select('*')
                        .eq('home_team', ht)
                        .eq('away_team', at)
                    )
                    if md:
                        q = q.eq('match_date', md)
                    resp = q.limit(1).execute()
                    if resp.data:
                        predictions.extend(resp.data)
                    else:
                        # Mecz wysłany na Telegram, ale brak go w Supabase
                        # (np. zapis się nie udał) — i tak go uwzględniamy
                        # na podstawie samego manifestu, status: pending.
                        synthetic = {
                            'id': None,
                            'home_team': ht,
                            'away_team': at,
                            'match_date': md or None,
                            'match_time': mm.get('match_time'),
                            'sport': mm.get('sport') or 'football',
                            'league': mm.get('league'),
                            'forebet_prediction': mm.get('forebet_prediction'),
                            'forebet_home_odds': mm.get('home_odds'),
                            'forebet_draw_odds': mm.get('draw_odds'),
                            'forebet_away_odds': mm.get('away_odds'),
                            'actual_result': None,
                            '_synthetic': True,
                        }
                        predictions.append(synthetic)
                print(f"   📋 Manifest lookup: {len(predictions)}/{len(manifest_matches)} matches resolved")
            elif match_dates:
                # Fallback: nie mamy manifestów, ale wiemy w jakim oknie
                # dat ma być raport. Bierzemy wszystko co qualifies=true
                # i match_date in window.
                response = (
                    self.client.table('predictions')
                    .select('*')
                    .eq('qualifies', True)
                    .in_('match_date', list(match_dates))
                    .order('match_date', desc=True)
                    .order('match_time', desc=False)
                    .execute()
                )
                predictions = cast(List[Dict[str, Any]], response.data or [])
                print(f"   📋 Date-window fallback: {len(predictions)} qualifying matches in {match_dates}")
            else:
                cutoff = (datetime.now() - timedelta(hours=hours)).isoformat()
                response = (
                    self.client.table('predictions')
                    .select('*')
                    .eq('qualifies', True)
                    .gte('created_at', cutoff)
                    .order('match_date', desc=True)
                    .order('match_time', desc=False)
                    .execute()
                )
                predictions = cast(List[Dict[str, Any]], response.data or [])

            # --- classify each prediction --------------------------------
            matches_detail: List[Dict[str, Any]] = []
            sport_agg: Dict[str, Dict[str, int]] = {}
            g_win = g_loss = g_pending = g_push = 0

            for pred in predictions:
                # Manifest enrichment — pola, których baza może nie mieć.
                key = (
                    (pred.get('home_team') or '').strip(),
                    (pred.get('away_team') or '').strip(),
                    (pred.get('match_date') or '').strip(),
                )
                manifest_entry = manifest_index.get(key) if manifest_index else None

                # Grade — bierzemy z manifestu (Telegram zapisuje tylko A/B
                # więc to jedyne wiarygodne źródło). Predictions table go
                # nie ma — kolumna prediction_grade nie istnieje.
                grade = None
                if manifest_entry:
                    grade = (manifest_entry.get('prediction_grade') or '').strip().upper() or None

                if grade_filter is not None:
                    if (grade or 'F') not in grade_filter:
                        # Mecz pomijamy w statystykach.
                        # Wyjątek: gdy używamy fallbacku (brak manifestu),
                        # baza nie ma kolumny prediction_grade, więc filtr
                        # wyrzuciłby wszystko. W tym trybie ignorujemy filtr.
                        if manifest_index:
                            continue
                        # else: fallback mode — log once below, accept match.

                sport = pred.get('sport', 'football') or 'football'

                # Pick: scoring_pick > forebet_prediction > focus_team > favorite.
                # Manifest jest źródłem prawdy o tym co pojawiło się w wiadomości.
                def _normalize_pick(raw: str, sport: str) -> str:
                    raw = (raw or '').strip().upper()
                    if raw in ('1', 'H', '1X', 'HOME'):
                        return '1'
                    if raw in ('2', 'A', 'X2', 'AWAY'):
                        return '2'
                    if raw == 'X' or raw == 'DRAW':
                        return 'X'
                    return ''

                pick = ''
                if manifest_entry:
                    pick = _normalize_pick(manifest_entry.get('scoring_pick'), sport)
                    if not pick:
                        pick = _normalize_pick(manifest_entry.get('forebet_prediction'), sport)
                    if not pick:
                        focus = (manifest_entry.get('focus_team') or '').strip().lower()
                        if focus == 'home':
                            pick = '1'
                        elif focus == 'away':
                            pick = '2'
                    if not pick:
                        fav = (manifest_entry.get('favorite') or '').strip().upper()
                        if fav in ('A', 'AWAY'):
                            pick = '2'
                        elif fav in ('H', 'HOME'):
                            pick = '1'
                if not pick:
                    pick = _normalize_pick(pred.get('scoring_pick'), sport)
                if not pick:
                    pick = _normalize_pick(pred.get('forebet_prediction'), sport)

                actual = (pred.get('actual_result') or '').strip().upper()

                # Determine status (Draw No Bet for 1/2 picks)
                if not actual:
                    status = 'pending'
                    g_pending += 1
                elif pick and pick == actual:
                    status = 'win'
                    g_win += 1
                elif pick in ('1', '2') and actual == 'X':
                    # Draw No Bet — remis = zwrot stawki, nie loss.
                    status = 'push'
                    g_push += 1
                else:
                    status = 'loss'
                    g_loss += 1

                # Odds for the pick
                odds_val: Any = None
                if pick == '1':
                    odds_val = pred.get('forebet_home_odds')
                    if odds_val is None and manifest_entry:
                        odds_val = manifest_entry.get('home_odds')
                elif pick == '2':
                    odds_val = pred.get('forebet_away_odds')
                    if odds_val is None and manifest_entry:
                        odds_val = manifest_entry.get('away_odds')
                elif pick == 'X':
                    odds_val = pred.get('forebet_draw_odds')
                    if odds_val is None and manifest_entry:
                        odds_val = manifest_entry.get('draw_odds')
                try:
                    odds_val = float(odds_val) if odds_val else None
                except (ValueError, TypeError):
                    odds_val = None

                matches_detail.append({
                    'home_team': pred.get('home_team'),
                    'away_team': pred.get('away_team'),
                    'sport': sport,
                    'league': pred.get('league'),
                    'match_date': pred.get('match_date'),
                    'match_time': pred.get('match_time'),
                    'pick': pick,
                    'actual_result': actual or None,
                    'home_score': pred.get('home_score'),
                    'away_score': pred.get('away_score'),
                    'status': status,
                    'odds': odds_val,
                    'grade': grade,
                })

                # Aggregate per sport
                agg = sport_agg.setdefault(
                    sport,
                    {'total': 0, 'win': 0, 'loss': 0, 'push': 0, 'pending': 0},
                )
                agg['total'] += 1
                agg[status] = agg.get(status, 0) + 1

            total = g_win + g_loss + g_push + g_pending
            # W DNB pushe są neutralne — wypadają z win_rate.
            settled_for_rate = g_win + g_loss
            settled = g_win + g_loss + g_push
            win_rate = round((g_win / settled_for_rate) * 100, 1) if settled_for_rate > 0 else 0.0

            # win_rate per sport
            per_sport: Dict[str, Any] = {}
            for sp, agg in sport_agg.items():
                sp_settled_rate = agg.get('win', 0) + agg.get('loss', 0)
                per_sport[sp] = {
                    **agg,
                    'win_rate': round((agg.get('win', 0) / sp_settled_rate) * 100, 1)
                                if sp_settled_rate > 0 else 0.0,
                }

            return {
                'global': {
                    'total': total,
                    'win': g_win,
                    'loss': g_loss,
                    'push': g_push,
                    'pending': g_pending,
                    'settled': settled,
                    'win_rate': win_rate,
                },
                'per_sport': per_sport,
                'matches': matches_detail,
            }

        except Exception as e:
            print(f"[ERROR] Error fetching telegram daily stats: {e}")
            return {
                'global': {
                    'total': 0, 'win': 0, 'loss': 0, 'push': 0,
                    'pending': 0, 'settled': 0, 'win_rate': 0.0,
                },
                'per_sport': {},
                'matches': [],
            }

    # ========================================================================
    # NEWSLETTER SUBSCRIBERS METHODS
    # ========================================================================

    def upsert_newsletter_subscriber(
        self,
        email: str,
        source: str,
        unsubscribe_token: str,
    ) -> Optional[Dict[str, Any]]:
        """Subscribe or reactivate an email address in public.newsletter_subscribers."""
        clean_email = (email or '').strip().lower()
        clean_source = (source or 'web').strip()[:40] or 'web'
        if not clean_email or not unsubscribe_token:
            return None
        try:
            existing = (
                self.client.table('newsletter_subscribers')
                .select('id,email,unsubscribe_token,status,source,created_at')
                .eq('email', clean_email)
                .limit(1)
                .execute()
            )
            if existing.data:
                row = cast(Dict[str, Any], existing.data[0])
                upd = (
                    self.client.table('newsletter_subscribers')
                    .update({
                        'status': 'active',
                        'unsubscribed_at': None,
                        'source': clean_source,
                    })
                    .eq('email', clean_email)
                    .execute()
                )
                return cast(Dict[str, Any], upd.data[0]) if upd.data else row
            now_iso = datetime.now(timezone.utc).isoformat()
            ins = (
                self.client.table('newsletter_subscribers')
                .insert({
                    'email': clean_email,
                    'source': clean_source,
                    'status': 'active',
                    'unsubscribe_token': unsubscribe_token,
                    'created_at': now_iso,
                })
                .execute()
            )
            return cast(Dict[str, Any], ins.data[0]) if ins.data else None
        except Exception as e:
            print(f"[ERROR] Error upserting newsletter subscriber: {e}")
            return None

    def unsubscribe_newsletter_by_token(self, token: str) -> bool:
        """Mark a newsletter subscriber unsubscribed using their opaque token."""
        clean_token = (token or '').strip()
        if len(clean_token) < 16:
            return False
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            resp = (
                self.client.table('newsletter_subscribers')
                .update({
                    'status': 'unsubscribed',
                    'unsubscribed_at': now_iso,
                })
                .eq('unsubscribe_token', clean_token)
                .execute()
            )
            return bool(resp.data)
        except Exception as e:
            print(f"[ERROR] Error unsubscribing newsletter token: {e}")
            return False

    def list_active_newsletter_subscribers(self, limit: int = 1000) -> List[Dict[str, Any]]:
        """Return active newsletter subscribers ordered by signup time."""
        try:
            resp = (
                self.client.table('newsletter_subscribers')
                .select('email,unsubscribe_token,source,created_at')
                .eq('status', 'active')
                .order('created_at', desc=False)
                .limit(limit)
                .execute()
            )
            return cast(List[Dict[str, Any]], resp.data or [])
        except Exception as e:
            print(f"[ERROR] Error listing newsletter subscribers: {e}")
            return []

    def record_funnel_event(
        self,
        event_name: str,
        page_path: Optional[str] = None,
        source: Optional[str] = None,
        meta: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Record a lightweight conversion funnel event in public.funnel_events."""
        clean_name = (event_name or '').strip()[:60]
        if not clean_name:
            return False
        try:
            self.client.table('funnel_events').insert({
                'event_name': clean_name,
                'page_path': (page_path or '').strip()[:200] or None,
                'source': (source or '').strip()[:60] or None,
                'meta': meta if isinstance(meta, dict) else {},
                'created_at': datetime.now(timezone.utc).isoformat(),
            }).execute()
            return True
        except Exception as e:
            print(f"[ERROR] Error recording funnel event: {e}")
            return False


# ============================================================================
# DATABASE SCHEMA (SQL)
# ============================================================================

# Uruchom to w Supabase SQL Editor aby stworzyć tabelę:
"""
CREATE TABLE predictions (
    id BIGSERIAL PRIMARY KEY,
    
    -- Match info
    match_date DATE NOT NULL,
    match_time TIME,
    home_team TEXT NOT NULL,
    away_team TEXT NOT NULL,
    sport TEXT NOT NULL DEFAULT 'football',
    league TEXT,
    
    -- LiveSport data
    livesport_h2h_home_wins INT,
    livesport_h2h_away_wins INT,
    livesport_win_rate DECIMAL(5,2),
    livesport_home_form TEXT,
    livesport_away_form TEXT,
    
    -- Forebet data
    forebet_prediction TEXT,
    forebet_probability DECIMAL(5,2),
    forebet_home_odds DECIMAL(6,2),
    forebet_draw_odds DECIMAL(6,2),
    forebet_away_odds DECIMAL(6,2),
    
    -- SofaScore data
    sofascore_home_win_prob DECIMAL(5,2),
    sofascore_draw_prob DECIMAL(5,2),
    sofascore_away_win_prob DECIMAL(5,2),
    sofascore_total_votes INT,
    
    -- Gemini AI data
    gemini_prediction TEXT,
    gemini_confidence DECIMAL(5,2),
    gemini_recommendation TEXT,
    gemini_reasoning TEXT,
    
    -- Actual result (filled after match ends)
    actual_result TEXT,  -- '1', 'X', '2'
    home_score INT,
    away_score INT,
    result_updated_at TIMESTAMPTZ,
    
    -- Metadata
    qualifies BOOLEAN DEFAULT FALSE,
    match_url TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Indexes
    INDEX idx_match_date (match_date),
    INDEX idx_sport (sport),
    INDEX idx_actual_result (actual_result)
);

-- Enable Row Level Security (RLS)
ALTER TABLE predictions ENABLE ROW LEVEL SECURITY;

-- Policy: Allow public read
CREATE POLICY "Allow public read" ON predictions
    FOR SELECT USING (true);

-- Policy: Allow authenticated insert/update
CREATE POLICY "Allow authenticated insert" ON predictions
    FOR INSERT WITH CHECK (true);

CREATE POLICY "Allow authenticated update" ON predictions
    FOR UPDATE USING (true);
"""


# ============================================================================
# CLI TESTING
# ============================================================================

if __name__ == "__main__":
    print("\n" + "="*60)
    print("TESTING SUPABASE CONNECTION")
    print("="*60 + "\n")
    
    manager = SupabaseManager()
    
    # Test save prediction
    test_match: Dict[str, Any] = {
        'match_date': '2025-11-18',
        'match_time': '20:00',
        'home_team': 'Test Home',
        'away_team': 'Test Away',
        'sport': 'football',
        'home_wins_in_h2h_last5': 3,
        'away_wins_in_h2h_last5': 1,
        'win_rate': 60.0,
        'forebet_prediction': '1',
        'forebet_probability': 65.0,
        'home_odds': 1.85,
        'away_odds': 2.10,
        'sofascore_home_win_prob': 62.0,
        'sofascore_away_win_prob': 38.0,
        'gemini_confidence': 85.0,
        'gemini_recommendation': 'HIGH',
        'qualifies': True,
        'match_url': 'https://test.com/match',
    }
    
    success = manager.save_prediction(test_match)
    print(f"\n{'[OK]' if success else '[FAIL]'} Test save: {success}")
    
    # Test accuracy (może być puste jeśli brak danych)
    print("\n" + "="*60)
    print("SOURCE ACCURACY (Last 30 days)")
    print("="*60 + "\n")
    
    accuracy = manager.get_all_sources_accuracy(days=30)
    for source, stats in accuracy.items():
        print(f"{source.upper()}:")
        print(f"  Total: {stats['total_predictions']}")
        print(f"  Correct: {stats['correct_predictions']}")
        print(f"  Accuracy: {stats['accuracy']}%")
        print(f"  ROI: {stats['roi']}%")
        print()
