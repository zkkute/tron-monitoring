import requests
import time
import json
import logging
import os
from datetime import timedelta, datetime
import yaml
from psycopg2.extras import execute_values
import psycopg2
from psycopg2 import OperationalError

# -------------------------------------------------
# 1. Конфигурация
# -------------------------------------------------
with open("config.yaml", "r", encoding="utf-8") as f:
    cfg = yaml.safe_load(f)

API_URL = "https://apilist.tronscanapi.com/api/transaction"
API_KEY = cfg.get("api_key")
BATCH_SIZE = cfg["batch"]["transaction_limit"]   # 50
WRITE_BATCH = cfg["batch"]["write_batch"]        # 500
PROGRESS_DIR = cfg["progress_dir"]
DB_CFG = cfg["db"]

os.makedirs(PROGRESS_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[logging.StreamHandler()]
)

# -------------------------------------------------
# 2. Подключение к БД
# -------------------------------------------------
def db_connect():
    for i in range(10):
        try:
            conn = psycopg2.connect(**DB_CFG)
            conn.autocommit = False
            return conn
        except OperationalError as e:
            logging.warning(f"DB not ready (attempt {i+1}/10): {e}")
            time.sleep(3)
    raise RuntimeError("Cannot connect to DB after 10 attempts")

# -------------------------------------------------
# 3. Прогресс
# -------------------------------------------------
def load_progress(key: str) -> int:
    p = f"{PROGRESS_DIR}/{key}.json"
    if os.path.exists(p):
        return json.load(open(p, "r")).get("offset", 0)
    return 0

def save_progress(key: str, offset: int, total: int):
    json.dump({"offset": offset, "total": total}, open(f"{PROGRESS_DIR}/{key}.json", "w"))

def clear_progress(key: str):
    p = f"{PROGRESS_DIR}/{key}.json"
    if os.path.exists(p):
        os.remove(p)

# -------------------------------------------------
# 4. Нормализация транзакции
# -------------------------------------------------
def normalize(tx, wallet_addr, chain_id):
    direction = "outgoing" if tx["contractData"]["owner_address"] == wallet_addr else "incoming"

    # --- ИСПРАВЛЕНИЕ: USDT по contract_address ---
    token = "TRX"
    amount = 0.0
    contract_addr = tx["contractData"].get("contract_address")

    # TRC-20 (USDT и др.)
    if "trc20Transaction" in tx and tx["trc20Transaction"]:
        for t in tx["trc20Transaction"]:
            if t.get("tokenName") == "USDT" or contract_addr == "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t":
                token = "USDT"
                amount += float(t.get("amount_str", 0)) / 1e6
                if t["from"] == wallet_addr:
                    direction = "outgoing"
                else:
                    direction = "incoming"

    # TRX нативный
    elif not contract_addr and tx["contractType"] in [1, 2]:
        token = "TRX"
        amount = float(tx["contractData"].get("amount", 0)) / 1e6

    # Gas
    burned = float(tx["cost"].get("net_fee", 0)) / 1e6 if tx.get("cost") else 0.0

    return {
        "blockchain_id": chain_id,
        "tx_hash": tx["hash"],
        "timestamp": datetime.fromtimestamp(tx["timestamp"] / 1000),
        "from_address": tx["contractData"]["owner_address"],
        "to_address": tx["contractData"].get("to_address"),
        "direction": direction,
        "token_symbol": token,
        "contract_address": contract_addr,
        "amount": amount,
        "gas_fee": burned,
        "tx_type": tx["contractType"],
        "is_suspicious": False,
        "usdt_volume": amount if token == "USDT" else None,
        "btc_volume": None,
    }

# -------------------------------------------------
# 5. Запись в БД
# -------------------------------------------------
def write_batch(recs, conn):
    if not recs:
        return
    with conn.cursor() as cur:
        execute_values(
            cur,
            """
            INSERT INTO transactions (
                blockchain_id, tx_hash, timestamp, from_address, to_address,
                direction, token_symbol, contract_address, amount, gas_fee,
                tx_type, is_suspicious, usdt_volume, btc_volume
            ) VALUES %s
            ON CONFLICT (tx_hash) DO NOTHING
            """,
            [(r["blockchain_id"], r["tx_hash"], r["timestamp"], r["from_address"], r["to_address"],
              r["direction"], r["token_symbol"], r["contract_address"], r["amount"], r["gas_fee"],
              r["tx_type"], r["is_suspicious"], r["usdt_volume"], r["btc_volume"]) for r in recs],
            page_size=WRITE_BATCH,
        )
    conn.commit()

# -------------------------------------------------
# 6. СБОР БЕЗ ЛИМИТА 10K (по 7 дней)
# -------------------------------------------------
def collect_wallet(wallet: str, start: str, end: str):
    conn = db_connect()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM blockchains WHERE symbol='TRX'")
        row = cur.fetchone()
        if not row:
            raise RuntimeError("TRON not found in blockchains")
        chain_id = row[0]

    start_dt = datetime.strptime(start, "%Y-%m-%d")
    end_dt = datetime.strptime(end, "%Y-%m-%d")
    if end_dt < start_dt:
        raise ValueError("end date must be >= start date")

    current_start = start_dt
    total_saved = 0
    headers = {"TRON-PRO-API-KEY": API_KEY} if API_KEY else {}

    while current_start <= end_dt:
        current_end = min(current_start + timedelta(days=6), end_dt)  # 7 дней max
        start_ts = int(current_start.timestamp() * 1000)
        end_ts = int(current_end.timestamp() * 1000) + 86399 * 1000

        progress_key = f"{wallet}_{current_start.strftime('%Y%m%d')}"
        offset = load_progress(progress_key)
        batch = []
        local_total = 0

        logging.info(f"Collecting {wallet} | {current_start.date()} → {current_end.date()} | offset {offset}")

        # Проверяем общее количество (только при offset=0)
        if offset == 0:
            try:
                count_params = {
                    "address": wallet,
                    "start_timestamp": start_ts,
                    "end_timestamp": end_ts,
                    "limit": 1,
                    "count": True,
                    "sort": "-timestamp"
                }
                r_count = requests.get(API_URL, params=count_params, headers=headers, timeout=15)
                r_count.raise_for_status()
                total_in_period = r_count.json().get("total", 0)
                logging.info(f"Total tx in this 7-day period: {total_in_period}")
                if total_in_period > 10000:
                    logging.warning(f"API 10k limit! This period has {total_in_period} tx. Breaking into smaller chunks...")
            except Exception as e:
                logging.warning(f"Could not fetch total count: {e}")

        while True:
            for attempt in range(5):
                try:
                    params = {
                        "limit": BATCH_SIZE,
                        "start": offset,
                        "address": wallet,
                        "start_timestamp": start_ts,
                        "end_timestamp": end_ts,
                        "sort": "-timestamp",
                    }
                    r = requests.get(API_URL, params=params, headers=headers, timeout=15)
                    r.raise_for_status()
                    data = r.json().get("data", [])
                    break
                except requests.exceptions.HTTPError as e:
                    wait = 2 ** attempt
                    logging.warning(f"Retry {attempt + 1}/5 after {wait}s: {e}")
                    if hasattr(e.response, 'text'):
                        logging.error(f"Response: {e.response.text}")
                    time.sleep(wait)
                except Exception as e:
                    wait = 2 ** attempt
                    logging.warning(f"Retry {attempt + 1}/5 after {wait}s: {e}")
                    time.sleep(wait)
            else:
                logging.error(f"Failed to fetch at offset {offset}")
                break

            if not data:
                logging.info(f"No more data for {current_start.date()} → {current_end.date()}")
                break

            batch.extend(normalize(tx, wallet, chain_id) for tx in data)
            local_total += len(data)

            if len(batch) >= WRITE_BATCH:
                write_batch(batch, conn)
                batch = []

            offset += len(data)
            save_progress(progress_key, offset, local_total)
            logging.info(f"{wallet} [{current_start.date()}]: +{len(data)} tx → {local_total}")
            time.sleep(0.3)

        if batch:
            write_batch(batch, conn)

        total_saved += local_total
        clear_progress(progress_key)
        current_start = current_end + timedelta(days=1)

    conn.close()
    logging.info(f"FINISHED {wallet}: {total_saved} transactions saved ")

# -------------------------------------------------
# 7. CLI
# -------------------------------------------------
if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--wallet", required=True, help="TRON wallet address")
    p.add_argument("--start", default="2025-09-01", help="Start date (YYYY-MM-DD)")
    p.add_argument("--end", default="2025-09-30", help="End date (YYYY-MM-DD)")
    args = p.parse_args()
    collect_wallet(args.wallet, args.start, args.end)