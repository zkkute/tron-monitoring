-- Удаляем и создаём заново
DROP TABLE IF EXISTS aggregated_volumes;
CREATE TABLE aggregated_volumes (
    id SERIAL PRIMARY KEY,
    wallet_id INT REFERENCES wallets(id),
    date_volume DATE,
    total_outgoing_usdt DECIMAL DEFAULT 0,
    total_outgoing_btc DECIMAL DEFAULT 0,
    UNIQUE (wallet_id, date_volume)
);

-- Заполняем USDT + TRX в USD
INSERT INTO aggregated_volumes (wallet_id, date_volume, total_outgoing_usdt)
SELECT
    w.id,
    t.timestamp::date,
    SUM(
        CASE
            WHEN t.token_symbol = 'USDT' THEN t.amount
            WHEN t.token_symbol = 'TRX' THEN t.amount * COALESCE(p.price_usdt, 0.3)
            ELSE 0
        END
    )
FROM transactions t
JOIN wallets w ON t.from_address = w.address
LEFT JOIN token_prices p ON p.token_symbol = 'TRX' AND p.date = t.timestamp::date
WHERE t.direction = 'outgoing'
  AND t.token_symbol IN ('TRX', 'USDT')
  AND t.timestamp::date BETWEEN '2025-09-01' AND '2025-09-30'
GROUP BY w.id, t.timestamp::date
ON CONFLICT (wallet_id, date_volume) DO UPDATE
SET total_outgoing_usdt = EXCLUDED.total_outgoing_usdt;

-- Индекс
CREATE INDEX IF NOT EXISTS idx_agg_usdt ON aggregated_volumes(total_outgoing_usdt DESC);