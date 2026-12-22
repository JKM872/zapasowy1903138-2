// Darmowy przekaźnik SofaScore na Google Apps Script (IP Google, nie GitHuba).
// Wdrożenie: script.google.com → Nowy projekt → wklej → Wdróż → Nowe wdrożenie
// → Typ: Aplikacja internetowa → Wykonaj jako: Ja → Dostęp: Każdy → Wdróż.
// Skopiuj URL (…/exec) do sekretu GitHub SOFASCORE_RELAY (możesz podać kilka URL-i
// z różnych kont Google oddzielonych przecinkiem — bot rozłoży zapytania po równo).
// Przepuszcza WYŁĄCZNIE oficjalne adresy API SofaScore (/api/v1/).
//
// Obsługuje:
//   1. Pojedyncze zapytanie: ?url=<encoded SofaScore API URL>
//   2. (Opcjonalnie) Batch:  ?urls=<encoded URL1>,<encoded URL2>,... (do 10 URL-i)
//      zwraca JSON tablicę odpowiedzi w tej samej kolejności.
var ALLOWED_RE = /^https:\/\/(www|api)\.sofascore\.com\/api\/v1\//;
var FETCH_HEADERS = {
  'User-Agent': 'okhttp/4.12.0',
  'Accept': 'application/json'
};

function _fetchOne(url) {
  if (!ALLOWED_RE.test(url)) {
    return '{"error":"forbidden url"}';
  }
  var r = UrlFetchApp.fetch(url, {
    muteHttpExceptions: true,
    headers: FETCH_HEADERS
  });
  var body = r.getContentText() || '';
  if (r.getResponseCode() !== 200 && body.charAt(0) !== '{') {
    body = '{"error":{"code":' + r.getResponseCode() + '}}';
  }
  return body;
}

function doGet(e) {
  var params = (e && e.parameter) || {};
  if (params.urls) {
    var parts = String(params.urls).split(',').slice(0, 10);
    var out = [];
    for (var i = 0; i < parts.length; i++) {
      var u = decodeURIComponent(parts[i].trim());
      if (!u) continue;
      try {
        out.push(JSON.parse(_fetchOne(u)));
      } catch (err) {
        out.push({ error: String(err) });
      }
    }
    return ContentService.createTextOutput(JSON.stringify(out))
      .setMimeType(ContentService.MimeType.JSON);
  }
  var url = params.url || '';
  return ContentService.createTextOutput(_fetchOne(url))
    .setMimeType(ContentService.MimeType.JSON);
}
