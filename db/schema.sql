-- blockchains
CREATE TABLE IF NOT EXISTS blockchains (
    id SERIAL PRIMARY KEY,
    updated_at DATE,
    name VARCHAR,
    symbol VARCHAR
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_blockchains_symbol ON blockchains(symbol);

-- wallets
CREATE TABLE IF NOT EXISTS wallets (
    id SERIAL PRIMARY KEY,
    blockchain_id INT REFERENCES blockchains(id),
    address TEXT,
    label TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_wallets_address ON wallets(address);

-- transactions
CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    blockchain_id INT REFERENCES blockchains(id),
    tx_hash VARCHAR,
    timestamp TIMESTAMP,
    from_address VARCHAR,
    to_address VARCHAR,
    direction VARCHAR(10),
    token_symbol VARCHAR,
    contract_address VARCHAR,
    amount DECIMAL,
    gas_fee DECIMAL,
    tx_type VARCHAR,
    is_suspicious BOOLEAN DEFAULT FALSE,
    usdt_volume DECIMAL,
    btc_volume DECIMAL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_transactions_tx_hash ON transactions(tx_hash);

-- token_prices
CREATE TABLE IF NOT EXISTS token_prices (
    id SERIAL PRIMARY KEY,
    contract_address VARCHAR,
    token_symbol VARCHAR,
    timestamp TIMESTAMP,
    price_usdt DECIMAL,
    price_btc DECIMAL
);

-- aggregated_volumes
CREATE TABLE IF NOT EXISTS aggregated_volumes (
    id SERIAL PRIMARY KEY,
    wallet_id INT REFERENCES wallets(id),
    date_volume DATE,
    total_outgoing_usdt DECIMAL,
    total_outgoing_btc DECIMAL
);

-- tech_wallet
CREATE TABLE IF NOT EXISTS tech_wallet (
    id SERIAL PRIMARY KEY,
    wallet_address TEXT,
    reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_tx_timestamp ON transactions(timestamp);
CREATE INDEX IF NOT EXISTS idx_tx_suspicious ON transactions(is_suspicious);

-- Уникальный индекс для цен (token_symbol + день)
CREATE UNIQUE INDEX IF NOT EXISTS uq_token_prices_symbol_date
ON token_prices (token_symbol, (timestamp::date));