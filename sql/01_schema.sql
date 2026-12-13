-- PostgreSQL DDL corresponding to lab 2. Run inside pawnshop DB.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TABLE accounts (
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	email VARCHAR(320) NOT NULL, 
	password_hash TEXT NOT NULL, 
	full_name VARCHAR(200) NOT NULL, 
	role VARCHAR(16) NOT NULL, 
	email_confirmed BOOLEAN DEFAULT false NOT NULL, 
	is_logged_in BOOLEAN DEFAULT false NOT NULL, 
	is_blocked BOOLEAN DEFAULT false NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (role IN ('USER','OPERATOR','ADMIN')), 
	UNIQUE (email)
);

CREATE TABLE categories (
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	description VARCHAR(500), 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);

CREATE TABLE item_statuses (
	code VARCHAR(32) NOT NULL, 
	title VARCHAR(100) NOT NULL, 
	redemption_percent SMALLINT NOT NULL, 
	sort_order SMALLINT NOT NULL, 
	PRIMARY KEY (code), 
	CHECK (redemption_percent between 0 and 100), 
	UNIQUE (title), 
	UNIQUE (sort_order)
);

CREATE TABLE transaction_statuses (
	code VARCHAR(32) NOT NULL, 
	title VARCHAR(100) NOT NULL, 
	sort_order SMALLINT NOT NULL, 
	PRIMARY KEY (code), 
	UNIQUE (title), 
	UNIQUE (sort_order)
);

CREATE TABLE pledge_items (
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	category_id UUID DEFAULT gen_random_uuid() NOT NULL, 
	name VARCHAR(200) NOT NULL, 
	description VARCHAR(1000), 
	estimated_price NUMERIC(10, 2) NOT NULL, 
	weight_grams INTEGER NOT NULL, 
	is_accepted BOOLEAN DEFAULT true NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (estimated_price > 0), 
	CHECK (weight_grams > 0), 
	FOREIGN KEY(category_id) REFERENCES categories (id) ON DELETE RESTRICT
);

CREATE TABLE transactions (
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	account_id UUID DEFAULT gen_random_uuid() NOT NULL, 
	status_code VARCHAR(32) NOT NULL, 
	issue_date DATE DEFAULT current_date NOT NULL, 
	return_date DATE NOT NULL, 
	loan_ratio_percent SMALLINT NOT NULL, 
	daily_rate_percent NUMERIC(5, 2) NOT NULL, 
	comment VARCHAR(500), 
	completed_at TIMESTAMP WITH TIME ZONE, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CHECK (return_date > issue_date), 
	CHECK (loan_ratio_percent between 1 and 100), 
	CHECK (daily_rate_percent between 0 and 10), 
	FOREIGN KEY(account_id) REFERENCES accounts (id) ON DELETE RESTRICT, 
	FOREIGN KEY(status_code) REFERENCES transaction_statuses (code)
);

CREATE TABLE transaction_items (
	id UUID DEFAULT gen_random_uuid() NOT NULL, 
	transaction_id UUID DEFAULT gen_random_uuid() NOT NULL, 
	pledge_item_id UUID DEFAULT gen_random_uuid() NOT NULL, 
	quantity INTEGER NOT NULL, 
	unit_value NUMERIC(10, 2) NOT NULL, 
	status_code VARCHAR(32) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_transaction_pledge UNIQUE (transaction_id, pledge_item_id), 
	CHECK (quantity between 1 and 1000), 
	CHECK (unit_value > 0), 
	FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE CASCADE, 
	FOREIGN KEY(pledge_item_id) REFERENCES pledge_items (id) ON DELETE RESTRICT, 
	FOREIGN KEY(status_code) REFERENCES item_statuses (code)
);

-- Automatic updated_at timestamps
CREATE OR REPLACE FUNCTION touch_updated_at() RETURNS TRIGGER AS $$ BEGIN NEW.updated_at = now(); RETURN NEW; END $$ LANGUAGE plpgsql;
CREATE TRIGGER trg_accounts_touch BEFORE UPDATE ON accounts FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_categories_touch BEFORE UPDATE ON categories FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_pledge_items_touch BEFORE UPDATE ON pledge_items FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_transactions_touch BEFORE UPDATE ON transactions FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_transaction_items_touch BEFORE UPDATE ON transaction_items FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
