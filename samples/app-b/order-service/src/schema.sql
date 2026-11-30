CREATE TABLE orders (id BIGINT PRIMARY KEY, customer_id BIGINT, total NUMERIC, status VARCHAR(20));
CREATE TABLE order_items (id BIGINT PRIMARY KEY, order_id BIGINT, sku VARCHAR(40), qty INT);
