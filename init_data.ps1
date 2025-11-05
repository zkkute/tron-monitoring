# init_data.ps1
$DB_CONTAINER = "tron-monitoring-db-1"
$DB_USER = "monitor"
$DB_NAME = "monitor_db"

$SQL = @"
-- Добавляем TRON
INSERT INTO blockchains (name, symbol) 
VALUES ('TRON', 'TRX') 
ON CONFLICT (symbol) DO UPDATE SET name = EXCLUDED.name;

-- Добавляем кошельки
WITH tron AS (
    SELECT id FROM blockchains WHERE symbol = 'TRX'
)
INSERT INTO wallets (blockchain_id, address, label)
SELECT 
    (SELECT id FROM tron),
    'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t',
    'Exchange A - hot'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t')

UNION ALL

SELECT 
    (SELECT id FROM tron),
    'TAJfA3X5fM4g5h6i7j8k9l0m1n2o3p4q5r6s7t8u9v0',
    'Exchange B - hot'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TAJfA3X5fM4g5h6i7j8k9l0m1n2o3p4q5r6s7t8u9v0')

UNION ALL

SELECT 
    (SELECT id FROM tron),
    'TPD2N7N2gA3X4Y5Z6A7B8C9D0E1F2G3H4I5J6K7L8M9N',
    'Exchange C - hot'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TPD2N7N2gA3X4Y5Z6A7B8C9D0E1F2G3H4I5J6K7L8M9N')

UNION ALL

SELECT 
    (SELECT id FROM tron),
    'TXF1xDbVGdxFGbovmmmXvBGu8ZiE3Lq4mR',
    'Hot Wallet #1'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TXF1xDbVGdxFGbovmmmXvBGu8ZiE3Lq4mR');
"@

Write-Host "Добавляем TRON и кошельки в БД..." -ForegroundColor Green
docker exec -i $DB_CONTAINER psql -U $DB_USER -d $DB_NAME -c $SQL
if ($LASTEXITCODE -eq 0) { Write-Host "Успешно!" -ForegroundColor Green } else { Write-Host "Ошибка!" -ForegroundColor Red }

Write-Host "`nСодержимое wallets:" -ForegroundColor Yellow
docker exec -it $DB_CONTAINER psql -U $DB_USER -d $DB_NAME -c "
SELECT w.id, w.address, w.label, b.symbol FROM wallets w JOIN blockchains b ON w.blockchain_id = b.id ORDER BY w.id;
"
