from flask import Flask, render_template, request, redirect, url_for
import sqlite3
import os
from datetime import date

app = Flask(__name__)
DB_PATH = os.path.join(os.path.dirname(__file__), "library.db")


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    if not os.path.exists(DB_PATH):
        conn = get_db_connection()
        with open(os.path.join(os.path.dirname(__file__), "schema.sql")) as f:
            conn.executescript(f.read())
        conn.commit()
        conn.close()


@app.route("/")
def index():
    conn = get_db_connection()

    # JOIN query: currently issued books with book + borrower details
    issued = conn.execute("""
        SELECT issued_books.id, books.title, books.author,
               borrowers.name AS borrower_name, borrowers.member_id,
               issued_books.issue_date, issued_books.status
        FROM issued_books
        JOIN books ON issued_books.book_id = books.id
        JOIN borrowers ON issued_books.borrower_id = borrowers.id
        WHERE issued_books.status = 'Issued'
        ORDER BY issued_books.issue_date DESC
    """).fetchall()

    # GROUP BY / aggregate: number of books currently issued per borrower
    borrower_counts = conn.execute("""
        SELECT borrowers.name, COUNT(issued_books.id) AS books_issued
        FROM borrowers
        LEFT JOIN issued_books ON borrowers.id = issued_books.borrower_id
                                AND issued_books.status = 'Issued'
        GROUP BY borrowers.id
        ORDER BY books_issued DESC
    """).fetchall()

    books = conn.execute("SELECT * FROM books ORDER BY title").fetchall()

    conn.close()
    return render_template("index.html", issued=issued, borrower_counts=borrower_counts, books=books)


@app.route("/add_book", methods=["GET", "POST"])
def add_book():
    if request.method == "POST":
        title = request.form["title"]
        author = request.form["author"]
        isbn = request.form["isbn"]
        copies = int(request.form["copies"])

        conn = get_db_connection()
        conn.execute(
            "INSERT INTO books (title, author, isbn, total_copies, available_copies) VALUES (?, ?, ?, ?, ?)",
            (title, author, isbn, copies, copies)
        )
        conn.commit()
        conn.close()
        return redirect(url_for("index"))

    return render_template("add_book.html")


@app.route("/add_borrower", methods=["GET", "POST"])
def add_borrower():
    if request.method == "POST":
        name = request.form["name"]
        member_id = request.form["member_id"]
        department = request.form["department"]

        conn = get_db_connection()
        conn.execute(
            "INSERT INTO borrowers (name, member_id, department) VALUES (?, ?, ?)",
            (name, member_id, department)
        )
        conn.commit()
        conn.close()
        return redirect(url_for("index"))

    return render_template("add_borrower.html")


@app.route("/issue_book", methods=["GET", "POST"])
def issue_book():
    conn = get_db_connection()

    if request.method == "POST":
        book_id = request.form["book_id"]
        borrower_id = request.form["borrower_id"]
        today = date.today().isoformat()

        available = conn.execute(
            "SELECT available_copies FROM books WHERE id = ?", (book_id,)
        ).fetchone()["available_copies"]

        if available > 0:
            conn.execute(
                "INSERT INTO issued_books (book_id, borrower_id, issue_date, status) VALUES (?, ?, ?, 'Issued')",
                (book_id, borrower_id, today)
            )
            conn.execute(
                "UPDATE books SET available_copies = available_copies - 1 WHERE id = ?",
                (book_id,)
            )
            conn.commit()

        conn.close()
        return redirect(url_for("index"))

    books = conn.execute("SELECT id, title FROM books WHERE available_copies > 0").fetchall()
    borrowers = conn.execute("SELECT id, name FROM borrowers").fetchall()
    conn.close()
    return render_template("issue_book.html", books=books, borrowers=borrowers)


@app.route("/return_book/<int:issue_id>")
def return_book(issue_id):
    conn = get_db_connection()
    record = conn.execute("SELECT book_id FROM issued_books WHERE id = ?", (issue_id,)).fetchone()

    if record:
        today = date.today().isoformat()
        conn.execute(
            "UPDATE issued_books SET status = 'Returned', return_date = ? WHERE id = ?",
            (today, issue_id)
        )
        conn.execute(
            "UPDATE books SET available_copies = available_copies + 1 WHERE id = ?",
            (record["book_id"],)
        )
        conn.commit()

    conn.close()
    return redirect(url_for("index"))


@app.route("/search")
def search():
    query = request.args.get("q", "")
    conn = get_db_connection()
    results = conn.execute(
        "SELECT * FROM books WHERE title LIKE ? OR author LIKE ?",
        (f"%{query}%", f"%{query}%")
    ).fetchall()
    conn.close()
    return render_template("search.html", results=results, query=query)


if __name__ == "__main__":
    init_db()
    app.run(debug=True)