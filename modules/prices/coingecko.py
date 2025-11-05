import requests
import time
import logging
from datetime import datetime, timedelta
import psycopg2
from psycopg2.extras import execute_values
import yaml
import os

# === Конфиг ===
with open("config.yaml", "r", encoding="utf-8") as f:
    config = yaml.safe_load(f)

DB_CONFIG = config["db"]
os.makedirs("progress", exist_ok=True)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")

# === Подключение к БД ===
def get_conn():
    return psycopg2.connect(**DB_CONFIG)

# === Скачиваем цену TRX за день ===
def get_trx_price(date_str: str):
    date = datetime.strptime(date_str, "%Y-%m-%d")
    unix = int(date.timestamp())
    url = "https://api.coingecko.com/api/v3/coins/tron/market_chart/range"
    params = {"vs_currency": "usd", "from": unix, "to": unix + 86400}
    for i in range(5):
        try:
            r = requests.get(url, params=params, timeout=10)
            if r.status_code == 429:
                time.sleep(60)
                continue
            r.raise_for_status()
            data = r.json()
            if data.get("prices") and len(data["prices"]) > 0:
                return data["prices"][0][1]
            return None
        except Exception as e:
            logging.warning(f"Retry {i+1}/5 for {date_str}: {e}")
            time.sleep(2 ** i)
    return None

# === Запись в БД ===
def save_prices(prices, conn):
    with conn.cursor() as cur:
        # TRX
        execute_values(
            cur,
            """
            INSERT INTO token_prices (contract_address, token_symbol, timestamp, price_usdt)
            VALUES %s
            ON CONFLICT (token_symbol, date) DO UPDATE SET price_usdt = EXCLUDED.price_usdt
            """,
            [(None, "TRX", f"{d} 00:00:00", p) for d, p in prices if p is not None]
        )
        # USDT — всегда 1.0
        execute_values(
            cur,
            """
            INSERT INTO token_prices (contract_address, token_symbol, timestamp, price_usdt)
            VALUES %s
            ON CONFLICT (token_symbol, date) DO UPDATE SET price_usdt = 1.0
            """,
            [("TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", "USDT", f"{d} 00:00:00", 1.0) for d, _ in prices]
        )
    conn.commit()

# === Основной цикл ===
def main():
    conn = get_conn()

    # УБЕДИТЕСЬ, ЧТО ПОЛЕ `date` И ИНДЕКС СУЩЕСТВУЮТ (выполняется каждый раз — безопасно)
    with conn.cursor() as cur:
        cur.execute("DROP INDEX IF EXISTS uq_token_prices_symbol_date;")
        cur.execute("""
            ALTER TABLE token_prices 
            ADD COLUMN IF NOT EXISTS date DATE GENERATED ALWAYS AS (timestamp::date) STORED;
        """)
        cur.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_token_prices_symbol_date 
            ON token_prices (token_symbol, date);
        """)
    conn.commit()

    start = datetime(2025, 9, 1)
    end = datetime(2025, 9, 30)
    prices = []

    for d in range((end - start).days + 1):
        date_str = (start + timedelta(d)).strftime("%Y-%m-%d")
        price = get_trx_price(date_str)
        prices.append((date_str, price))
        status = f"TRX = ${price:.6f}" if price else "NO DATA"
        logging.info(f"{date_str}: {status}")
        time.sleep(1.2)

    save_prices(prices, conn)
    conn.close()
    logging.info("All prices saved for TRX and USDT!")

if __name__ == "__main__":
    main()