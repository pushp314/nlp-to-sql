import sqlite3
from pathlib import Path
from django.conf import settings


SAMPLE_DB_PATH = Path(settings.BASE_DIR) / "sample_ecommerce.sqlite3"


def ensure_sample_database(force_recreate: bool = False) -> Path:
    """
    Create and seed a realistic relational SQLite database (e-commerce domain)
    with foreign keys, constraints, and varied sample rows for immediate testing,
    ER diagram visualization, ORM generation, and Text-to-SQL evaluation.
    """
    if SAMPLE_DB_PATH.exists() and not force_recreate:
        return SAMPLE_DB_PATH

    if SAMPLE_DB_PATH.exists():
        SAMPLE_DB_PATH.unlink()

    conn = sqlite3.connect(str(SAMPLE_DB_PATH))
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(100) NOT NULL UNIQUE,
            description TEXT
        );

        CREATE TABLE customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name VARCHAR(80) NOT NULL,
            last_name VARCHAR(80) NOT NULL,
            email VARCHAR(150) NOT NULL UNIQUE,
            city VARCHAR(100) NOT NULL,
            country VARCHAR(100) NOT NULL,
            signup_date DATE NOT NULL
        );

        CREATE TABLE products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name VARCHAR(150) NOT NULL,
            category_id INTEGER NOT NULL,
            price DECIMAL(10, 2) NOT NULL,
            stock_quantity INTEGER NOT NULL DEFAULT 0,
            is_active BOOLEAN NOT NULL DEFAULT 1,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        );

        CREATE TABLE orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            order_date DATETIME NOT NULL,
            status VARCHAR(30) NOT NULL,
            total_amount DECIMAL(10, 2) NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price DECIMAL(10, 2) NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE TABLE reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            customer_id INTEGER NOT NULL,
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            comment TEXT,
            created_at DATE NOT NULL,
            FOREIGN KEY (product_id) REFERENCES products(id),
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );
        """
    )

    categories = [
        ("Electronics", "Laptops, smartphones, audio gear, and accessories"),
        ("Books", "Computer science, AI, databases, and engineering textbooks"),
        ("Home Office", "Ergonomic chairs, standing desks, and lighting"),
        ("Wearables", "Smartwatches, fitness trackers, and smart rings"),
    ]
    cur.executemany("INSERT INTO categories (name, description) VALUES (?, ?)", categories)

    customers = [
        ("Lukas", "Weber", "lukas.weber@example.de", "Munich", "Germany", "2025-01-12"),
        ("Hannah", "Mueller", "hannah.mueller@example.de", "Berlin", "Germany", "2025-02-03"),
        ("Jonas", "Schmidt", "jonas.schmidt@example.de", "Aachen", "Germany", "2025-03-19"),
        ("Sophie", "Becker", "sophie.becker@example.de", "Hamburg", "Germany", "2025-04-22"),
        ("Maximilian", "Fischer", "max.fischer@example.de", "Karlsruhe", "Germany", "2025-05-10"),
        ("Elena", "Rossi", "elena.rossi@example.it", "Milan", "Italy", "2025-06-14"),
        ("Liam", "OConnor", "liam.oconnor@example.ie", "Dublin", "Ireland", "2025-07-08"),
        ("Amelie", "Laurent", "amelie.laurent@example.fr", "Paris", "France", "2025-08-25"),
    ]
    cur.executemany(
        "INSERT INTO customers (first_name, last_name, email, city, country, signup_date) VALUES (?, ?, ?, ?, ?, ?)",
        customers,
    )

    products = [
        ("ThinkPad X1 Carbon", 1, 1499.00, 18, 1),
        ("Noise-Cancelling Headphones", 1, 299.50, 45, 1),
        ("USB-C Docking Station", 1, 179.00, 32, 1),
        ("Designing Data-Intensive Applications", 2, 48.00, 60, 1),
        ("Deep Learning Foundations", 2, 64.50, 25, 1),
        ("Database Internals", 2, 52.00, 40, 1),
        ("Ergonomic Mesh Chair", 3, 420.00, 12, 1),
        ("Motorized Standing Desk", 3, 590.00, 8, 1),
        ("LED Desk Lamp Pro", 3, 75.00, 55, 1),
        ("PulseTrack Smartwatch", 4, 249.00, 22, 1),
    ]
    cur.executemany(
        "INSERT INTO products (name, category_id, price, stock_quantity, is_active) VALUES (?, ?, ?, ?, ?)",
        products,
    )

    orders = [
        (1, "2026-09-05 10:15:00", "delivered", 1547.00),
        (2, "2026-09-12 14:30:00", "delivered", 347.50),
        (3, "2026-09-20 09:05:00", "delivered", 1010.00),
        (1, "2026-10-02 18:45:00", "delivered", 249.00),
        (4, "2026-10-11 11:20:00", "shipped", 420.00),
        (5, "2026-10-18 16:00:00", "delivered", 116.50),
        (6, "2026-11-01 13:10:00", "processing", 1678.00),
        (7, "2026-11-09 15:50:00", "cancelled", 299.50),
        (2, "2026-11-15 19:25:00", "delivered", 665.00),
        (8, "2026-11-20 08:40:00", "shipped", 96.00),
    ]
    cur.executemany(
        "INSERT INTO orders (customer_id, order_date, status, total_amount) VALUES (?, ?, ?, ?)",
        orders,
    )

    order_items = [
        (1, 1, 1, 1499.00),
        (1, 4, 1, 48.00),
        (2, 2, 1, 299.50),
        (2, 4, 1, 48.00),
        (3, 7, 1, 420.00),
        (3, 8, 1, 590.00),
        (4, 10, 1, 249.00),
        (5, 7, 1, 420.00),
        (6, 5, 1, 64.50),
        (6, 6, 1, 52.00),
        (7, 1, 1, 1499.00),
        (7, 3, 1, 179.00),
        (8, 2, 1, 299.50),
        (9, 8, 1, 590.00),
        (9, 9, 1, 75.00),
        (10, 4, 2, 48.00),
    ]
    cur.executemany(
        "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
        order_items,
    )

    reviews = [
        (1, 1, 5, "Lightweight and fast build quality for Linux development.", "2026-09-15"),
        (4, 1, 5, "Essential distributed systems reference.", "2026-09-16"),
        (2, 2, 4, "Great ANC, battery lasts all week.", "2026-09-21"),
        (8, 3, 5, "Smooth dual-motor desk adjustment.", "2026-10-01"),
        (10, 1, 4, "Accurate sleep and heart-rate metrics.", "2026-10-12"),
        (5, 5, 5, "Clear mathematical derivations.", "2026-10-28"),
        (7, 4, 3, "Comfortable lumbar support but firm armrests.", "2026-11-02"),
    ]
    cur.executemany(
        "INSERT INTO reviews (product_id, customer_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?)",
        reviews,
    )

    conn.commit()
    conn.close()
    return SAMPLE_DB_PATH
