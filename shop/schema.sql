CREATE TABLE IF NOT EXISTS products (
  id          integer PRIMARY KEY,
  name        text    NOT NULL,
  price_cents integer NOT NULL CHECK (price_cents > 0),
  stock       integer NOT NULL CHECK (stock >= 0)
);
INSERT INTO products VALUES
  (1, 'Mug', 1400, 100000), (2, 'Notebook', 900, 100000), (3, 'Tote bag', 2200, 100000),
  (4, 'Poster', 1800, 100000), (5, 'Signed print', 6500, 3)
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS past_orders (
  id          integer PRIMARY KEY,
  customer_id integer NOT NULL,
  product_id  integer NOT NULL,
  note        text    NOT NULL
);
INSERT INTO past_orders
  SELECT n, n::bigint * 7919 % 100000, 1 + n % 5, repeat('.', 200) FROM generate_series(1, 1500000) AS n
  WHERE NOT EXISTS (SELECT 1 FROM past_orders);
