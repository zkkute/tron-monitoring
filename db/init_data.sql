-- Добавляем TRON
INSERT INTO blockchains (name, symbol) 
VALUES ('TRON', 'TRX') 
ON CONFLICT (symbol) DO UPDATE SET name = EXCLUDED.name;

-- Получаем ID
WITH tron AS (
    SELECT id FROM blockchains WHERE symbol = 'TRX'
)
INSERT INTO wallets (blockchain_id, address, label)
SELECT 
    (SELECT id FROM tron),
    'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t',
    'Exchange A – hot'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t')

UNION ALL

SELECT 
    (SELECT id FROM tron),
    'TAJfA3X5fM4g5h6i7j8k9l0m1n2o3p4q5r6s7t8u9v0',
    'Exchange B – hot'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TAJfA3X5fM4g5h6i7j8k9l0m1n2o3p4q5r6s7t8u9v0')

UNION ALL

SELECT 
    (SELECT id FROM tron),
    'TPD2N7N2gA3X4Y5Z6A7B8C9D0E1F2G3H4I5J6K7L8M9N',
    'Exchange C – hot'
WHERE NOT EXISTS (SELECT 1 FROM wallets WHERE address = 'TPD2N7N2gA3X4Y5Z6A7B8C9D0E1F2G3H4I5J6K7L8M9N');
