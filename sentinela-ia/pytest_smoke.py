from datetime import date
from app.services.article_finder import _datas_intervalo

assert _datas_intervalo('24-30 DE AGOSTO DE 2026', 2026) == (date(2026, 8, 24), date(2026, 8, 30))
assert _datas_intervalo('31 DE AGOSTO–6 DE SETEMBRO DE 2026', 2026) == (date(2026, 8, 31), date(2026, 9, 6))
assert _datas_intervalo('5-11 DE OUTUBRO DE 2026', 2026) == (date(2026, 10, 5), date(2026, 10, 11))
print('smoke tests ok')
